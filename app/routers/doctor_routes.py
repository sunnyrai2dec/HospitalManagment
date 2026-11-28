import os
from datetime import datetime

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.auth import get_current_user_from_request, log_audit_trail, require_roles
from app.database import get_db

router = APIRouter(
    prefix="/doctor", dependencies=[Depends(require_roles(["doctor", "nurse"]))]
)
templates = Jinja2Templates(
    directory=os.path.join(os.path.dirname(os.path.dirname(__file__)), "templates")
)


@router.get("", response_class=HTMLResponse)
async def doctor_dashboard(request: Request, msg: str = ""):
    user = get_current_user_from_request(request)
    conn = get_db()
    cursor = conn.cursor()

    is_nurse = user["role"] == "nurse"

    if is_nurse:
        cursor.execute(
            """
            SELECT p.*, r.room_number, r.room_type, b.bed_number,
                   doc.display_title as primary_doc_name,
                   icu_doc.display_title as icu_doc_name
            FROM patients p
            JOIN rooms r ON p.assigned_room_id = r.id
            JOIN beds b ON p.assigned_bed_id = b.id
            LEFT JOIN room_nurse_assignments rna ON rna.room_id = r.id AND rna.nurse_id = ? AND rna.status = 'Active'
            LEFT JOIN staff doc ON p.primary_doctor_id = doc.id
            LEFT JOIN staff icu_doc ON p.icu_doctor_id = icu_doc.id
            WHERE p.discharge_date IS NULL
            ORDER BY p.is_icu DESC, p.recovery_score ASC
        """,
            (user["staff_id"],),
        )
    else:
        cursor.execute("""
            SELECT p.*, r.room_number, r.room_type, b.bed_number,
                   doc.display_title as primary_doc_name,
                   icu_doc.display_title as icu_doc_name
            FROM patients p
            LEFT JOIN rooms r ON p.assigned_room_id = r.id
            LEFT JOIN beds b ON p.assigned_bed_id = b.id
            LEFT JOIN staff doc ON p.primary_doctor_id = doc.id
            LEFT JOIN staff icu_doc ON p.icu_doctor_id = icu_doc.id
            WHERE p.discharge_date IS NULL
            ORDER BY p.is_icu DESC, p.recovery_score ASC
        """)
    patients = [dict(row) for row in cursor.fetchall()]

    critical_count = sum(
        1
        for p in patients
        if p["current_recovery_status"] in ["Critical", "Intensive Monitoring"]
    )
    icu_count = sum(1 for p in patients if p["is_icu"] == 1)

    assigned_rooms = []
    if is_nurse:
        cursor.execute(
            """
            SELECT r.room_number, r.room_type, r.floor, rna.shift, rna.notes
            FROM room_nurse_assignments rna
            JOIN rooms r ON rna.room_id = r.id
            WHERE rna.nurse_id = ? AND rna.status = 'Active'
        """,
            (user["staff_id"],),
        )
        assigned_rooms = [dict(row) for row in cursor.fetchall()]

    conn.close()

    return templates.TemplateResponse(
        request=request,
        name="doctor/dashboard.html",
        context={
            "user": user,
            "patients": patients,
            "critical_count": critical_count,
            "icu_count": icu_count,
            "is_nurse": is_nurse,
            "assigned_rooms": assigned_rooms,
            "message": msg,
        },
    )


@router.get("/icu", response_class=HTMLResponse)
async def icu_doctor_management(request: Request, msg: str = ""):
    user = get_current_user_from_request(request)
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT p.*, r.room_number, b.bed_number, b.bed_type,
               doc.display_title as doctor_name,
               icu_doc.display_title as icu_doctor_name,
               v.heart_rate, v.systolic_bp, v.diastolic_bp, v.spo2_percent,
               v.temperature_c, v.respiratory_rate, v.consciousness_level,
               v.clinical_summary as latest_vitals_summary, v.recorded_at as vitals_timestamp
        FROM patients p
        JOIN rooms r ON p.assigned_room_id = r.id
        JOIN beds b ON p.assigned_bed_id = b.id
        LEFT JOIN staff doc ON p.primary_doctor_id = doc.id
        LEFT JOIN staff icu_doc ON p.icu_doctor_id = icu_doc.id
        LEFT JOIN (
            SELECT r1.*
            FROM recovery_status_logs r1
            INNER JOIN (
                SELECT patient_id, MAX(id) as max_id
                FROM recovery_status_logs
                GROUP BY patient_id
            ) r2 ON r1.id = r2.max_id
        ) v ON p.id = v.patient_id
        WHERE p.discharge_date IS NULL AND (p.is_icu = 1 OR r.room_type = 'ICU')
        ORDER BY p.recovery_score ASC, p.id ASC
    """)
    icu_patients = [dict(row) for row in cursor.fetchall()]

    cursor.execute("""
        SELECT b.id, b.bed_number, b.bed_type, r.room_number
        FROM beds b
        JOIN rooms r ON b.room_id = r.id
        WHERE r.room_type = 'ICU' AND b.status = 'Vacant'
    """)
    vacant_icu_beds = [dict(row) for row in cursor.fetchall()]

    conn.close()

    return templates.TemplateResponse(
        request=request,
        name="doctor/icu.html",
        context={
            "user": user,
            "icu_patients": icu_patients,
            "vacant_icu_beds": vacant_icu_beds,
            "message": msg,
        },
    )


@router.get("/patient/{patient_id}", response_class=HTMLResponse)
async def doctor_patient_detail(request: Request, patient_id: int, msg: str = ""):
    user = get_current_user_from_request(request)
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT p.*, r.room_number, r.room_type, r.floor, b.bed_number, b.bed_type,
               doc.display_title as primary_doc_name,
               icu_doc.display_title as icu_doc_name
        FROM patients p
        LEFT JOIN rooms r ON p.assigned_room_id = r.id
        LEFT JOIN beds b ON p.assigned_bed_id = b.id
        LEFT JOIN staff doc ON p.primary_doctor_id = doc.id
        LEFT JOIN staff icu_doc ON p.icu_doctor_id = icu_doc.id
        WHERE p.id = ?
    """,
        (patient_id,),
    )
    patient = cursor.fetchone()
    if not patient:
        conn.close()
        raise HTTPException(status_code=404, detail="Patient record not found")
    patient = dict(patient)

    assigned_nurse = None
    if patient["assigned_room_id"]:
        cursor.execute(
            """
            SELECT s.display_title, s.staff_code, rna.shift, rna.notes
            FROM room_nurse_assignments rna
            JOIN staff s ON rna.nurse_id = s.id
            WHERE rna.room_id = ? AND rna.status = 'Active'
            ORDER BY rna.id DESC LIMIT 1
        """,
            (patient["assigned_room_id"],),
        )
        nurse_row = cursor.fetchone()
        if nurse_row:
            assigned_nurse = dict(nurse_row)

    cursor.execute(
        """
        SELECT d.*, s.display_title as doctor_name
        FROM diagnoses d
        JOIN staff s ON d.doctor_id = s.id
        WHERE d.patient_id = ?
        ORDER BY d.id DESC
    """,
        (patient_id,),
    )
    diagnoses = [dict(row) for row in cursor.fetchall()]

    cursor.execute(
        """
        SELECT pr.*, m.generic_name, m.category as med_category, m.dosage_form,
               s.display_title as doctor_name
        FROM prescriptions pr
        JOIN medicines m ON pr.medicine_id = m.id
        JOIN staff s ON pr.doctor_id = s.id
        WHERE pr.patient_id = ?
        ORDER BY pr.id DESC
    """,
        (patient_id,),
    )
    prescriptions = [dict(row) for row in cursor.fetchall()]

    cursor.execute(
        """
        SELECT ma.*, m.generic_name, pr.dosage, s.display_title as nurse_name
        FROM medicine_administrations ma
        JOIN prescriptions pr ON ma.prescription_id = pr.id
        JOIN medicines m ON pr.medicine_id = m.id
        JOIN staff s ON ma.nurse_id = s.id
        WHERE ma.patient_id = ?
        ORDER BY ma.id DESC LIMIT 15
    """,
        (patient_id,),
    )
    admin_logs = [dict(row) for row in cursor.fetchall()]

    cursor.execute(
        """
        SELECT r.*, s.display_title as recorded_by_name
        FROM recovery_status_logs r
        LEFT JOIN staff s ON r.recorded_by_staff_id = s.id
        WHERE r.patient_id = ?
        ORDER BY r.id DESC
    """,
        (patient_id,),
    )
    recovery_logs = [dict(row) for row in cursor.fetchall()]

    cursor.execute(
        "SELECT id, generic_name, category, dosage_form, stock_quantity, unit FROM medicines WHERE stock_quantity > 0 ORDER BY generic_name"
    )
    medicines = [dict(row) for row in cursor.fetchall()]

    conn.close()

    return templates.TemplateResponse(
        request=request,
        name="doctor/patient_detail.html",
        context={
            "user": user,
            "patient": patient,
            "assigned_nurse": assigned_nurse,
            "diagnoses": diagnoses,
            "prescriptions": prescriptions,
            "admin_logs": admin_logs,
            "recovery_logs": recovery_logs,
            "medicines": medicines,
            "message": msg,
        },
    )


@router.post("/patient/{patient_id}/diagnosis")
async def add_diagnosis(
    request: Request,
    patient_id: int,
    diagnosis_title: str = Form(...),
    icd_code: str = Form(...),
    category: str = Form(...),
    severity: str = Form(...),
    symptoms_summary: str = Form(...),
    diagnostic_tests: str = Form(""),
    clinical_notes: str = Form(""),
):
    user = get_current_user_from_request(request)
    conn = get_db()
    cursor = conn.cursor()

    doctor_id = user["staff_id"] if user.get("staff_id") else 2

    cursor.execute(
        """
        INSERT INTO diagnoses (patient_id, doctor_id, diagnosis_title, icd_code, category, severity, symptoms_summary, diagnostic_tests, clinical_notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """,
        (
            patient_id,
            doctor_id,
            diagnosis_title,
            icd_code,
            category,
            severity,
            symptoms_summary,
            diagnostic_tests,
            clinical_notes,
        ),
    )

    conn.commit()
    log_audit_trail(
        "ADD_DIAGNOSIS",
        "DIAGNOSES",
        f"Added diagnosis {icd_code} - {diagnosis_title} to Patient ID {patient_id}",
        request,
        user,
    )
    conn.close()

    return RedirectResponse(
        url=f"/doctor/patient/{patient_id}?msg=DiagnosisAddedSuccessfully",
        status_code=303,
    )


@router.post("/patient/{patient_id}/prescribe")
async def add_prescription(
    request: Request,
    patient_id: int,
    medicine_id: int = Form(...),
    dosage: str = Form(...),
    frequency: str = Form(...),
    route: str = Form(...),
    special_instructions: str = Form(""),
):
    user = get_current_user_from_request(request)
    conn = get_db()
    cursor = conn.cursor()

    doctor_id = user["staff_id"] if user.get("staff_id") else 2
    today_str = datetime.now().date().isoformat()

    cursor.execute(
        """
        INSERT INTO prescriptions (patient_id, doctor_id, medicine_id, dosage, frequency, route, start_date, status, special_instructions)
        VALUES (?, ?, ?, ?, ?, ?, ?, 'Active', ?)
    """,
        (
            patient_id,
            doctor_id,
            medicine_id,
            dosage,
            frequency,
            route,
            today_str,
            special_instructions,
        ),
    )

    cursor.execute(
        "UPDATE medicines SET stock_quantity = MAX(0, stock_quantity - 1) WHERE id = ?",
        (medicine_id,),
    )

    conn.commit()
    log_audit_trail(
        "PRESCRIBE_MEDICINE",
        "PRESCRIPTIONS",
        f"Prescribed Medicine ID {medicine_id} for Patient ID {patient_id}",
        request,
        user,
    )
    conn.close()

    return RedirectResponse(
        url=f"/doctor/patient/{patient_id}?msg=PrescriptionCreatedSuccessfully",
        status_code=303,
    )


@router.post("/patient/{patient_id}/recovery")
async def update_recovery_vitals(
    request: Request,
    patient_id: int,
    status: str = Form(...),
    recovery_score: int = Form(...),
    heart_rate: int = Form(...),
    systolic_bp: int = Form(...),
    diastolic_bp: int = Form(...),
    spo2_percent: int = Form(...),
    temperature_c: float = Form(...),
    respiratory_rate: int = Form(...),
    consciousness_level: str = Form(...),
    ventilator_support: int = Form(0),
    clinical_summary: str = Form(""),
):
    user = get_current_user_from_request(request)
    conn = get_db()
    cursor = conn.cursor()

    staff_id = user.get("staff_id")

    cursor.execute(
        """
        INSERT INTO recovery_status_logs (
            patient_id, recorded_by_staff_id, status, recovery_score, heart_rate,
            systolic_bp, diastolic_bp, spo2_percent, temperature_c, respiratory_rate,
            consciousness_level, clinical_summary
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """,
        (
            patient_id,
            staff_id,
            status,
            recovery_score,
            heart_rate,
            systolic_bp,
            diastolic_bp,
            spo2_percent,
            temperature_c,
            respiratory_rate,
            consciousness_level,
            clinical_summary,
        ),
    )

    is_icu_flag = (
        1
        if status in ["Critical", "Intensive Monitoring"] or ventilator_support == 1
        else 0
    )
    cursor.execute(
        """
        UPDATE patients
        SET current_recovery_status = ?, recovery_score = ?, ventilator_support = ?, is_icu = ?
        WHERE id = ?
    """,
        (status, recovery_score, ventilator_support, is_icu_flag, patient_id),
    )

    conn.commit()
    log_audit_trail(
        "UPDATE_RECOVERY",
        "RECOVERY",
        f"Updated recovery status to {status} ({recovery_score}%) for Patient ID {patient_id}",
        request,
        user,
    )
    conn.close()

    return RedirectResponse(
        url=f"/doctor/patient/{patient_id}?msg=RecoveryStatusUpdatedSuccessfully",
        status_code=303,
    )


@router.post("/patient/{patient_id}/administer-medicine")
async def administer_medicine(
    request: Request,
    patient_id: int,
    prescription_id: int = Form(...),
    dose_given: str = Form(...),
    status: str = Form("Administered"),
    notes: str = Form(""),
):
    user = get_current_user_from_request(request)
    conn = get_db()
    cursor = conn.cursor()

    nurse_id = user.get("staff_id") if user.get("staff_id") else 6

    cursor.execute(
        """
        INSERT INTO medicine_administrations (prescription_id, patient_id, nurse_id, dose_given, status, notes)
        VALUES (?, ?, ?, ?, ?, ?)
    """,
        (prescription_id, patient_id, nurse_id, dose_given, status, notes),
    )

    conn.commit()
    log_audit_trail(
        "ADMINISTER_MEDICINE",
        "MEDICINES",
        f"Logged dose for prescription {prescription_id} on Patient {patient_id}",
        request,
        user,
    )
    conn.close()

    return RedirectResponse(
        url=f"/doctor/patient/{patient_id}?msg=MedicineDoseAdministered",
        status_code=303,
    )
