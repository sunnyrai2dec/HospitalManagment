from fastapi import APIRouter

from app.database import get_db

router = APIRouter(prefix="/api")


@router.get("/stats")
async def get_overview_stats():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM beds WHERE status = 'Vacant'")
    vacant_beds = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM beds WHERE status = 'Occupied'")
    occupied_beds = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM patients WHERE discharge_date IS NULL")
    active_patients = cursor.fetchone()[0]

    cursor.execute(
        "SELECT COUNT(*) FROM patients WHERE discharge_date IS NULL AND is_icu = 1"
    )
    icu_patients = cursor.fetchone()[0]

    conn.close()
    return {
        "vacant_beds": vacant_beds,
        "occupied_beds": occupied_beds,
        "active_patients": active_patients,
        "icu_patients": icu_patients,
    }


@router.get("/beds/vacant")
async def get_vacant_beds():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT b.id, b.bed_number, b.bed_type, r.room_number, r.room_type, r.floor
        FROM beds b
        JOIN rooms r ON b.room_id = r.id
        WHERE b.status = 'Vacant'
        ORDER BY r.floor, r.room_number
    """)
    beds = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return {"vacant_beds": beds, "count": len(beds)}


@router.get("/patients/{patient_id}/recovery-history")
async def get_recovery_history(patient_id: int):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT recovery_score, heart_rate, systolic_bp, diastolic_bp,
               spo2_percent, temperature_c, respiratory_rate, status, recorded_at
        FROM recovery_status_logs
        WHERE patient_id = ?
        ORDER BY recorded_at ASC
    """,
        (patient_id,),
    )
    history = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return {"patient_id": patient_id, "history": history}


@router.get("/medicines/inventory")
async def get_medicines_inventory(low_stock_only: bool = False):
    conn = get_db()
    cursor = conn.cursor()
    if low_stock_only:
        cursor.execute(
            "SELECT * FROM medicines WHERE stock_quantity <= min_threshold ORDER BY stock_quantity ASC"
        )
    else:
        cursor.execute("SELECT * FROM medicines ORDER BY category, generic_name")
    meds = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return {"medicines": meds}
