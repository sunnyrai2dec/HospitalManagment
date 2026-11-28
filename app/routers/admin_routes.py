import os
from datetime import date, datetime

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.auth import log_audit_trail, require_roles
from app.database import get_db, hash_password

router = APIRouter(prefix="/admin", dependencies=[Depends(require_roles(["admin"]))])
templates = Jinja2Templates(
    directory=os.path.join(os.path.dirname(os.path.dirname(__file__)), "templates")
)


@router.get("", response_class=HTMLResponse)
async def admin_dashboard(request: Request):
    conn = get_db()
    cursor = conn.cursor()

    # Bed KPIs
    cursor.execute("SELECT COUNT(*) FROM beds")
    total_beds = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM beds WHERE status = 'Vacant'")
    vacant_beds = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM beds WHERE status = 'Occupied'")
    occupied_beds = cursor.fetchone()[0]

    cursor.execute(
        "SELECT COUNT(*) FROM beds b JOIN rooms r ON b.room_id = r.id WHERE r.room_type = 'ICU' AND b.status = 'Vacant'"
    )
    vacant_icu_beds = cursor.fetchone()[0]

    # Patient KPIs
    cursor.execute("SELECT COUNT(*) FROM patients WHERE discharge_date IS NULL")
    active_patients = cursor.fetchone()[0]

    cursor.execute(
        "SELECT COUNT(*) FROM patients WHERE discharge_date IS NULL AND is_icu = 1"
    )
    icu_patients = cursor.fetchone()[0]

    # Staff KPIs
    cursor.execute("SELECT COUNT(*) FROM staff WHERE status = 'On-Duty'")
    on_duty_staff = cursor.fetchone()[0]

    cursor.execute(
        "SELECT COUNT(*) FROM staff WHERE role = 'doctor' AND is_icu_specialist = 1"
    )
    icu_doctors_count = cursor.fetchone()[0]

    # Medicine KPIs
    cursor.execute(
        "SELECT COUNT(*) FROM medicines WHERE stock_quantity <= min_threshold"
    )
    low_stock_medicines = cursor.fetchone()[0]

    # Recent Patients
    cursor.execute("""
        SELECT p.id, p.patient_code, p.age_group, p.biological_sex, p.blood_group,
               p.current_recovery_status, p.recovery_score, p.is_icu, p.ventilator_support,
               r.room_number, b.bed_number, s.display_title as doctor_name
        FROM patients p
        LEFT JOIN rooms r ON p.assigned_room_id = r.id
        LEFT JOIN beds b ON p.assigned_bed_id = b.id
        LEFT JOIN staff doc ON p.primary_doctor_id = doc.id
        WHERE p.discharge_date IS NULL
        ORDER BY p.id DESC LIMIT 6
    """)
    recent_patients = [dict(row) for row in cursor.fetchall()]

    # Recent Audit Logs
    cursor.execute("""
        SELECT action, resource, details, username, timestamp
        FROM audit_logs
        ORDER BY id DESC LIMIT 8
    """)
    audit_logs = [dict(row) for row in cursor.fetchall()]

    conn.close()

    return templates.TemplateResponse(
        request=request,
        name="admin/dashboard.html",
        context={
            "user": {"username": "admin", "role": "admin"},
            "stats": {
                "total_beds": total_beds,
                "vacant_beds": vacant_beds,
                "occupied_beds": occupied_beds,
                "vacant_icu_beds": vacant_icu_beds,
                "active_patients": active_patients,
                "icu_patients": icu_patients,
                "on_duty_staff": on_duty_staff,
                "icu_doctors_count": icu_doctors_count,
                "low_stock_medicines": low_stock_medicines,
            },
            "recent_patients": recent_patients,
            "audit_logs": audit_logs,
        },
    )


@router.get("/beds", response_class=HTMLResponse)
async def admin_beds(
    request: Request,
    status_filter: str = "All",
    type_filter: str = "All",
    msg: str = "",
):
    conn = get_db()
    cursor = conn.cursor()

    query = """
        SELECT b.id, b.bed_number, b.bed_type, b.status, b.last_sanitized,
               r.id as room_id, r.room_number, r.room_type, r.floor,
               p.id as patient_id, p.patient_code, p.current_recovery_status, p.is_icu
        FROM beds b
        JOIN rooms r ON b.room_id = r.id
        LEFT JOIN patients p ON b.current_patient_id = p.id
        WHERE 1=1
    """
    params = []
    if status_filter != "All":
        query += " AND b.status = ?"
        params.append(status_filter)
    if type_filter != "All":
        query += " AND r.room_type = ?"
        params.append(type_filter)

    query += " ORDER BY r.floor, r.room_number, b.bed_number"
    cursor.execute(query, params)
    beds = [dict(row) for row in cursor.fetchall()]

    cursor.execute("""
        SELECT id, patient_code, age_group, biological_sex, current_recovery_status, is_icu
        FROM patients
        WHERE discharge_date IS NULL AND assigned_bed_id IS NULL
    """)
    unassigned_patients = [dict(row) for row in cursor.fetchall()]

    conn.close()

    return templates.TemplateResponse(
        request=request,
        name="admin/beds.html",
        context={
            "user": {"username": "admin", "role": "admin"},
            "beds": beds,
            "status_filter": status_filter,
            "type_filter": type_filter,
            "unassigned_patients": unassigned_patients,
            "message": msg,
        },
    )


@router.post("/beds/status")
async def update_bed_status(
    request: Request, bed_id: int = Form(...), new_status: str = Form(...)
):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT bed_number, current_patient_id FROM beds WHERE id = ?", (bed_id,)
    )
    bed = cursor.fetchone()
    if not bed:
        conn.close()
        raise HTTPException(status_code=404, detail="Bed not found")

    if new_status == "Vacant" and bed["current_patient_id"]:
        cursor.execute(
            "UPDATE patients SET assigned_bed_id = NULL WHERE id = ?",
            (bed["current_patient_id"],),
        )
        cursor.execute(
            "UPDATE beds SET status = 'Vacant', current_patient_id = NULL, last_sanitized = CURRENT_TIMESTAMP WHERE id = ?",
            (bed_id,),
        )
    elif new_status == "Sanitizing":
        cursor.execute(
            "UPDATE beds SET status = 'Sanitizing', last_sanitized = CURRENT_TIMESTAMP WHERE id = ?",
            (bed_id,),
        )
    else:
        cursor.execute("UPDATE beds SET status = ? WHERE id = ?", (new_status, bed_id))

    conn.commit()
    log_audit_trail(
        "UPDATE_BED_STATUS",
        "BEDS",
        f"Bed {bed['bed_number']} status changed to {new_status}",
        request,
    )
    conn.close()
    return RedirectResponse(url="/admin/beds?msg=BedStatusUpdated", status_code=303)


@router.post("/beds/allocate")
async def allocate_bed(
    request: Request, bed_id: int = Form(...), patient_id: int = Form(...)
):
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute(
        "SELECT id, bed_number, room_id, status FROM beds WHERE id = ?", (bed_id,)
    )
    bed = cursor.fetchone()
    if not bed:
        conn.close()
        raise HTTPException(status_code=404, detail="Bed not found")

    cursor.execute(
        "UPDATE patients SET assigned_bed_id = ?, assigned_room_id = ? WHERE id = ?",
        (bed_id, bed["room_id"], patient_id),
    )
    cursor.execute(
        "UPDATE beds SET status = 'Occupied', current_patient_id = ? WHERE id = ?",
        (patient_id, bed_id),
    )

    conn.commit()
    log_audit_trail(
        "ALLOCATE_BED",
        "BEDS",
        f"Bed {bed['bed_number']} allocated to Patient ID {patient_id}",
        request,
    )
    conn.close()
    return RedirectResponse(
        url="/admin/beds?msg=BedAllocatedSuccessfully", status_code=303
    )


@router.get("/staff", response_class=HTMLResponse)
async def admin_staff(request: Request, role_filter: str = "All", msg: str = ""):
    conn = get_db()
    cursor = conn.cursor()

    query = "SELECT s.*, u.username FROM staff s LEFT JOIN users u ON u.staff_id = s.id WHERE 1=1"
    params = []
    if role_filter != "All":
        query += " AND s.role = ?"
        params.append(role_filter)
    query += " ORDER BY s.role, s.department, s.staff_code"

    cursor.execute(query, params)
    staff_members = [dict(row) for row in cursor.fetchall()]
    conn.close()

    return templates.TemplateResponse(
        request=request,
        name="admin/staff.html",
        context={
            "user": {"username": "admin", "role": "admin"},
            "staff_members": staff_members,
            "role_filter": role_filter,
            "message": msg,
        },
    )


@router.post("/staff/create")
async def create_staff(
    request: Request,
    role: str = Form(...),
    display_title: str = Form(...),
    department: str = Form(...),
    shift: str = Form(...),
    is_icu_specialist: int = Form(0),
    password: str = Form("Staff@2026"),
):
    conn = get_db()
    cursor = conn.cursor()

    prefix = "DOC" if role == "doctor" else ("NRS" if role == "nurse" else "ADM")
    cursor.execute("SELECT COUNT(*) FROM staff WHERE role = ?", (role,))
    count = cursor.fetchone()[0] + 1
    staff_code = f"{prefix}-{department[:3].upper()}-{count:02d}"
    username = f"{role}_{count:02d}"

    cursor.execute(
        """
        INSERT INTO staff (staff_code, display_title, role, department, is_icu_specialist, shift, status)
        VALUES (?, ?, ?, ?, ?, ?, 'On-Duty')
    """,
        (staff_code, display_title, role, department, is_icu_specialist, shift),
    )
    staff_id = cursor.lastrowid

    pw_hash = hash_password(password)
    cursor.execute(
        """
        INSERT INTO users (username, password_hash, role, staff_id)
        VALUES (?, ?, ?, ?)
    """,
        (username, pw_hash, role, staff_id),
    )

    conn.commit()
    log_audit_trail(
        "CREATE_STAFF",
        "STAFF",
        f"Created staff {staff_code} ({display_title}) with login {username}",
        request,
    )
    conn.close()

    return RedirectResponse(
        url=f"/admin/staff?msg=StaffCreated_{username}", status_code=303
    )


@router.get("/room-nurses", response_class=HTMLResponse)
async def admin_room_nurses(request: Request, msg: str = ""):
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT r.id as room_id, r.room_number, r.room_type, r.floor, r.total_beds,
               rna.id as assignment_id, rna.shift, rna.assigned_date, rna.status as assignment_status, rna.notes,
               s.id as nurse_id, s.staff_code, s.display_title as nurse_name, s.department
        FROM rooms r
        LEFT JOIN room_nurse_assignments rna ON r.id = rna.room_id AND rna.status = 'Active'
        LEFT JOIN staff s ON rna.nurse_id = s.id
        ORDER BY r.floor, r.room_number, rna.shift
    """)
    assignments = [dict(row) for row in cursor.fetchall()]

    cursor.execute(
        "SELECT id, staff_code, display_title, department, shift FROM staff WHERE role = 'nurse' ORDER BY display_title"
    )
    nurses = [dict(row) for row in cursor.fetchall()]

    cursor.execute(
        "SELECT id, room_number, room_type, floor FROM rooms ORDER BY floor, room_number"
    )
    rooms = [dict(row) for row in cursor.fetchall()]

    conn.close()

    return templates.TemplateResponse(
        request=request,
        name="admin/room_nurses.html",
        context={
            "user": {"username": "admin", "role": "admin"},
            "assignments": assignments,
            "nurses": nurses,
            "rooms": rooms,
            "message": msg,
        },
    )


@router.post("/room-nurses/assign")
async def assign_room_nurse(
    request: Request,
    room_id: int = Form(...),
    nurse_id: int = Form(...),
    shift: str = Form(...),
    notes: str = Form(""),
):
    conn = get_db()
    cursor = conn.cursor()
    today_str = date.today().isoformat()

    cursor.execute(
        """
        UPDATE room_nurse_assignments
        SET status = 'Reassigned'
        WHERE room_id = ? AND shift = ? AND status = 'Active'
    """,
        (room_id, shift),
    )

    cursor.execute(
        """
        INSERT INTO room_nurse_assignments (room_id, nurse_id, shift, assigned_date, status, notes)
        VALUES (?, ?, ?, ?, 'Active', ?)
    """,
        (room_id, nurse_id, shift, today_str, notes),
    )

    conn.commit()
    log_audit_trail(
        "ASSIGN_ROOM_NURSE",
        "ROOM_NURSE",
        f"Nurse ID {nurse_id} assigned to Room ID {room_id} for shift {shift}",
        request,
    )
    conn.close()

    return RedirectResponse(
        url="/admin/room-nurses?msg=NurseAssignedSuccessfully", status_code=303
    )


@router.get("/patients", response_class=HTMLResponse)
async def admin_patients(request: Request, msg: str = ""):
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT p.*, r.room_number, r.room_type, b.bed_number,
               doc.display_title as primary_doc_name,
               icu_doc.display_title as icu_doc_name,
               u.username as patient_username
        FROM patients p
        LEFT JOIN rooms r ON p.assigned_room_id = r.id
        LEFT JOIN beds b ON p.assigned_bed_id = b.id
        LEFT JOIN staff doc ON p.primary_doctor_id = doc.id
        LEFT JOIN staff icu_doc ON p.icu_doctor_id = icu_doc.id
        LEFT JOIN users u ON u.patient_id = p.id
        ORDER BY p.id DESC
    """)
    patients = [dict(row) for row in cursor.fetchall()]

    cursor.execute("""
        SELECT b.id, b.bed_number, b.bed_type, r.room_number, r.room_type
        FROM beds b
        JOIN rooms r ON b.room_id = r.id
        WHERE b.status = 'Vacant'
        ORDER BY r.room_type, r.room_number, b.bed_number
    """)
    vacant_beds = [dict(row) for row in cursor.fetchall()]

    cursor.execute(
        "SELECT id, display_title, department, is_icu_specialist FROM staff WHERE role = 'doctor' ORDER BY display_title"
    )
    doctors = [dict(row) for row in cursor.fetchall()]

    conn.close()

    return templates.TemplateResponse(
        request=request,
        name="admin/patients.html",
        context={
            "user": {"username": "admin", "role": "admin"},
            "patients": patients,
            "vacant_beds": vacant_beds,
            "doctors": doctors,
            "message": msg,
        },
    )


@router.post("/patients/intake")
async def admit_patient(
    request: Request,
    age_group: str = Form(...),
    biological_sex: str = Form(...),
    blood_group: str = Form(...),
    admission_type: str = Form(...),
    primary_doctor_id: int = Form(...),
    icu_doctor_id: int = Form(0),
    bed_id: int = Form(...),
    is_icu: int = Form(0),
    ventilator_support: int = Form(0),
    initial_diagnosis: str = Form("Initial Observation & Inpatient Workup"),
    icd_code: str = Form("Z03.89"),
):
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM patients")
    count = cursor.fetchone()[0] + 1
    year = datetime.now().year
    patient_code = f"PAT-{year}-{count:03d}"
    username = f"pat_{count:03d}"
    plain_password = f"Patient@{count:03d}"

    cursor.execute("SELECT room_id FROM beds WHERE id = ?", (bed_id,))
    bed_row = cursor.fetchone()
    if not bed_row:
        conn.close()
        raise HTTPException(status_code=400, detail="Selected bed not found")
    room_id = bed_row["room_id"]

    icu_doc = icu_doctor_id if (is_icu and icu_doctor_id > 0) else None

    cursor.execute(
        """
        INSERT INTO patients (
            patient_code, age_group, biological_sex, blood_group, admission_type,
            primary_doctor_id, icu_doctor_id, assigned_room_id, assigned_bed_id,
            current_recovery_status, recovery_score, is_icu, ventilator_support
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Guarded', 50, ?, ?)
    """,
        (
            patient_code,
            age_group,
            biological_sex,
            blood_group,
            admission_type,
            primary_doctor_id,
            icu_doc,
            room_id,
            bed_id,
            is_icu,
            ventilator_support,
        ),
    )
    patient_id = cursor.lastrowid

    cursor.execute(
        "UPDATE beds SET status = 'Occupied', current_patient_id = ? WHERE id = ?",
        (patient_id, bed_id),
    )

    pw_hash = hash_password(plain_password)
    cursor.execute(
        """
        INSERT INTO users (username, password_hash, role, patient_id)
        VALUES (?, ?, 'patient', ?)
    """,
        (username, pw_hash, patient_id),
    )

    cursor.execute(
        """
        INSERT INTO diagnoses (patient_id, doctor_id, diagnosis_title, icd_code, category, severity, symptoms_summary, clinical_notes)
        VALUES (?, ?, ?, ?, 'General Medicine', 'Moderate', 'Inpatient admission workup', 'Patient de-identified admission complete')
    """,
        (patient_id, primary_doctor_id, initial_diagnosis, icd_code),
    )

    cursor.execute(
        """
        INSERT INTO recovery_status_logs (patient_id, recorded_by_staff_id, status, recovery_score, heart_rate, systolic_bp, diastolic_bp, spo2_percent, temperature_c, respiratory_rate, consciousness_level, clinical_summary)
        VALUES (?, ?, 'Guarded', 50, 80, 120, 80, 97, 37.0, 16, 'Alert', 'Baseline admission vitals recorded')
    """,
        (patient_id, primary_doctor_id),
    )

    conn.commit()
    log_audit_trail(
        "INTAKE_PATIENT",
        "PATIENTS",
        f"Admitted de-identified patient {patient_code} to Bed ID {bed_id}. Login: {username}",
        request,
    )
    conn.close()

    return RedirectResponse(
        url=f"/admin/patients?msg=PatientAdmitted_{patient_code}_Login_{username}_Pass_{plain_password}",
        status_code=303,
    )


@router.post("/patients/discharge")
async def discharge_patient(request: Request, patient_id: int = Form(...)):
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute(
        "SELECT patient_code, assigned_bed_id FROM patients WHERE id = ?", (patient_id,)
    )
    patient = cursor.fetchone()
    if not patient:
        conn.close()
        raise HTTPException(status_code=404, detail="Patient not found")

    bed_id = patient["assigned_bed_id"]

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute(
        """
        UPDATE patients
        SET discharge_date = ?, current_recovery_status = 'Discharged', recovery_score = 100,
            assigned_bed_id = NULL, assigned_room_id = NULL
        WHERE id = ?
    """,
        (now_str, patient_id),
    )

    if bed_id:
        cursor.execute(
            "UPDATE beds SET status = 'Sanitizing', current_patient_id = NULL WHERE id = ?",
            (bed_id,),
        )

    conn.commit()
    log_audit_trail(
        "DISCHARGE_PATIENT",
        "PATIENTS",
        f"Patient {patient['patient_code']} discharged. Bed ID {bed_id} marked Sanitizing.",
        request,
    )
    conn.close()

    return RedirectResponse(
        url="/admin/patients?msg=PatientDischargedSuccessfully", status_code=303
    )


@router.get("/medicines", response_class=HTMLResponse)
async def admin_medicines(request: Request, msg: str = ""):
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM medicines ORDER BY category, generic_name")
    medicines = [dict(row) for row in cursor.fetchall()]
    conn.close()

    return templates.TemplateResponse(
        request=request,
        name="admin/medicines.html",
        context={
            "user": {"username": "admin", "role": "admin"},
            "medicines": medicines,
            "message": msg,
        },
    )


@router.post("/medicines/restock")
async def restock_medicine(
    request: Request, medicine_id: int = Form(...), added_quantity: int = Form(...)
):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE medicines SET stock_quantity = stock_quantity + ? WHERE id = ?",
        (added_quantity, medicine_id),
    )
    cursor.execute(
        "SELECT generic_name, stock_quantity FROM medicines WHERE id = ?",
        (medicine_id,),
    )
    med = cursor.fetchone()
    conn.commit()

    log_audit_trail(
        "RESTOCK_MEDICINE",
        "MEDICINE",
        f"Restocked {added_quantity} units of {med['generic_name']}. New total: {med['stock_quantity']}",
        request,
    )
    conn.close()

    return RedirectResponse(
        url="/admin/medicines?msg=RestockedSuccessfully", status_code=303
    )


@router.post("/medicines/create")
async def create_medicine(
    request: Request,
    generic_name: str = Form(...),
    category: str = Form(...),
    dosage_form: str = Form(...),
    stock_quantity: int = Form(...),
    min_threshold: int = Form(...),
    unit: str = Form(...),
    batch_number: str = Form(...),
    expiry_date: str = Form(...),
):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM medicines")
    count = cursor.fetchone()[0] + 1
    code = f"MED-{category[:3].upper()}-{count:02d}"

    cursor.execute(
        """
        INSERT INTO medicines (medicine_code, generic_name, category, dosage_form, stock_quantity, min_threshold, unit, batch_number, expiry_date)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """,
        (
            code,
            generic_name,
            category,
            dosage_form,
            stock_quantity,
            min_threshold,
            unit,
            batch_number,
            expiry_date,
        ),
    )
    conn.commit()

    log_audit_trail(
        "CREATE_MEDICINE",
        "MEDICINE",
        f"Created medicine {code} ({generic_name})",
        request,
    )
    conn.close()

    return RedirectResponse(
        url="/admin/medicines?msg=MedicineCreatedSuccessfully", status_code=303
    )
