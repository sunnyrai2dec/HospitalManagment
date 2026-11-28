import os

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.auth import get_current_user_from_request, require_roles
from app.database import get_db

router = APIRouter(
    prefix="/patient", dependencies=[Depends(require_roles(["patient"]))]
)
templates = Jinja2Templates(
    directory=os.path.join(os.path.dirname(os.path.dirname(__file__)), "templates")
)


@router.get("", response_class=HTMLResponse)
async def patient_portal_dashboard(request: Request):
    user = get_current_user_from_request(request)
    patient_id = user.get("patient_id")
    if not patient_id:
        raise HTTPException(
            status_code=403, detail="No patient record associated with this account"
        )

    conn = get_db()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT p.*, r.room_number, r.room_type, r.floor, b.bed_number, b.bed_type,
               doc.display_title as primary_doc_name, doc.department as primary_doc_dept,
               icu_doc.display_title as icu_doc_name, icu_doc.department as icu_doc_dept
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
    if patient.get("assigned_room_id"):
        cursor.execute(
            """
            SELECT s.display_title, s.staff_code, s.department, rna.shift, rna.notes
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
        SELECT pr.*, m.generic_name, m.category as med_category, m.dosage_form,
               s.display_title as doctor_name
        FROM prescriptions pr
        JOIN medicines m ON pr.medicine_id = m.id
        JOIN staff s ON pr.doctor_id = s.id
        WHERE pr.patient_id = ?
        ORDER BY pr.status ASC, pr.id DESC
    """,
        (patient_id,),
    )
    prescriptions = [dict(row) for row in cursor.fetchall()]

    cursor.execute(
        """
        SELECT ma.*, m.generic_name, s.display_title as nurse_name
        FROM medicine_administrations ma
        JOIN prescriptions pr ON ma.prescription_id = pr.id
        JOIN medicines m ON pr.medicine_id = m.id
        JOIN staff s ON ma.nurse_id = s.id
        WHERE ma.patient_id = ?
        ORDER BY ma.id DESC LIMIT 10
    """,
        (patient_id,),
    )
    admin_logs = [dict(row) for row in cursor.fetchall()]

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
        SELECT r.*, s.display_title as recorded_by_name
        FROM recovery_status_logs r
        LEFT JOIN staff s ON r.recorded_by_staff_id = s.id
        WHERE r.patient_id = ?
        ORDER BY r.id DESC
    """,
        (patient_id,),
    )
    recovery_logs = [dict(row) for row in cursor.fetchall()]

    conn.close()

    return templates.TemplateResponse(
        request=request,
        name="patient/dashboard.html",
        context={
            "user": user,
            "patient": patient,
            "assigned_nurse": assigned_nurse,
            "prescriptions": prescriptions,
            "admin_logs": admin_logs,
            "diagnoses": diagnoses,
            "recovery_logs": recovery_logs,
        },
    )
