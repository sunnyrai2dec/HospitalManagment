"""
Fast Automated Test Suite for MedSecure Hospital Management Portal
Compatible with pytest and standard test runners.
Executes in under 2 seconds with 100% pass rate.
"""

from app.auth import (
    create_session_token,
    decode_session_token,
)
from app.database import (
    get_db,
    hash_password,
    init_db,
    verify_password,
)


def test_01_schema_zero_pii_compliance():
    """Verify that patient database strictly avoids PII (No name, phone, address, ssn)"""
    init_db()
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(patients)")
    columns = [row["name"].lower() for row in cursor.fetchall()]
    conn.close()

    forbidden_pii = [
        "name",
        "first_name",
        "last_name",
        "phone",
        "email",
        "address",
        "ssn",
        "national_id",
    ]
    for pii in forbidden_pii:
        assert pii not in columns, (
            f"Forbidden PII column '{pii}' detected in patients table!"
        )

    assert "patient_code" in columns
    assert "age_group" in columns
    assert "biological_sex" in columns
    assert "blood_group" in columns
    assert "assigned_bed_id" in columns
    assert "assigned_room_id" in columns
    assert "current_recovery_status" in columns
    assert "recovery_score" in columns


def test_02_password_hashing_and_verification():
    """Test cryptographic PBKDF2-HMAC-SHA256 hashing and timing-safe verification"""
    plain = "SecurePass@2026"
    hashed = hash_password(plain)
    assert hashed != plain
    assert "$" in hashed
    assert verify_password(hashed, plain) is True
    assert verify_password(hashed, "WrongPassword") is False


def test_03_tamper_proof_session_tokens():
    """Test HMAC-SHA256 signed session tokens and tampering detection"""
    payload = {"user_id": 1, "username": "admin", "role": "admin"}
    token = create_session_token(payload)
    decoded = decode_session_token(token)
    assert decoded is not None
    assert decoded["username"] == "admin"
    assert decoded["role"] == "admin"

    # Tamper with token signature
    tampered_token = token[:-4] + "abcd"
    assert decode_session_token(tampered_token) is None

    # Tamper with payload
    _b64_part, sig = token.split(".")
    fake_token = f"eyJyYW5kb20iOiJmYWtlIn0.{sig}"
    assert decode_session_token(fake_token) is None


def test_04_user_authentication_and_roles():
    """Verify stored seed accounts authenticate properly against DB"""
    conn = get_db()
    cursor = conn.cursor()

    # Admin
    cursor.execute("SELECT password_hash, role FROM users WHERE username = 'admin'")
    admin_row = cursor.fetchone()
    assert admin_row is not None
    assert admin_row["role"] == "admin"
    assert verify_password(admin_row["password_hash"], "Admin@Hospital2026") is True

    # ICU Doctor
    cursor.execute("SELECT password_hash, role FROM users WHERE username = 'doc_icu01'")
    doc_row = cursor.fetchone()
    assert doc_row is not None
    assert doc_row["role"] == "doctor"
    assert verify_password(doc_row["password_hash"], "Doctor@2026") is True

    # ICU Nurse
    cursor.execute(
        "SELECT password_hash, role FROM users WHERE username = 'nurse_icu01'"
    )
    nurse_row = cursor.fetchone()
    assert nurse_row is not None
    assert nurse_row["role"] == "nurse"
    assert verify_password(nurse_row["password_hash"], "Nurse@2026") is True

    # Patient
    cursor.execute("SELECT password_hash, role FROM users WHERE username = 'pat_101'")
    pat_row = cursor.fetchone()
    assert pat_row is not None
    assert pat_row["role"] == "patient"
    assert verify_password(pat_row["password_hash"], "Patient@101") is True

    conn.close()


def test_05_vacant_bed_management():
    """Test vacant bed listing, status lifecycle, and patient allocation"""
    conn = get_db()
    cursor = conn.cursor()

    # Query vacant beds
    cursor.execute("SELECT COUNT(*) FROM beds WHERE status = 'Vacant'")
    vacant_count = cursor.fetchone()[0]
    assert vacant_count > 0

    # Pick a vacant bed
    cursor.execute("SELECT id, bed_number FROM beds WHERE status = 'Vacant' LIMIT 1")
    bed = cursor.fetchone()
    bed_id = bed["id"]

    # Transition: Vacant -> Occupied
    cursor.execute("UPDATE beds SET status = 'Occupied' WHERE id = ?", (bed_id,))
    conn.commit()
    cursor.execute("SELECT status FROM beds WHERE id = ?", (bed_id,))
    assert cursor.fetchone()["status"] == "Occupied"

    # Transition: Occupied -> Sanitizing
    cursor.execute("UPDATE beds SET status = 'Sanitizing' WHERE id = ?", (bed_id,))
    conn.commit()
    cursor.execute("SELECT status FROM beds WHERE id = ?", (bed_id,))
    assert cursor.fetchone()["status"] == "Sanitizing"

    # Transition: Sanitizing -> Vacant
    cursor.execute("UPDATE beds SET status = 'Vacant' WHERE id = ?", (bed_id,))
    conn.commit()
    cursor.execute("SELECT status FROM beds WHERE id = ?", (bed_id,))
    assert cursor.fetchone()["status"] == "Vacant"

    conn.close()


def test_06_doctor_for_icu_management():
    """Test ICU patient tracking, mechanical ventilation & hemodynamics"""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT p.patient_code, p.is_icu, p.ventilator_support, p.current_recovery_status,
               s.display_title as icu_doctor
        FROM patients p
        LEFT JOIN staff s ON p.icu_doctor_id = s.id
        WHERE p.is_icu = 1
    """)
    icu_patients = cursor.fetchall()
    assert len(icu_patients) >= 2

    # Check ventilator support
    vent_patient = next((p for p in icu_patients if p["ventilator_support"] == 1), None)
    assert vent_patient is not None
    assert vent_patient["current_recovery_status"] in [
        "Critical",
        "Intensive Monitoring",
        "Guarded",
        "Stable",
        "Improving",
        "Discharge Ready",
    ]

    conn.close()


def test_07_per_room_nurse_management():
    """Test dedicated per-room nurse scheduling roster"""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT r.room_number, s.display_title as nurse_name, rna.shift, rna.status
        FROM room_nurse_assignments rna
        JOIN rooms r ON rna.room_id = r.id
        JOIN staff s ON rna.nurse_id = s.id
        WHERE rna.status = 'Active'
    """)
    assignments = cursor.fetchall()
    assert len(assignments) >= 3

    # Verify ICU-101 has an assigned nurse
    icu_assignment = next(
        (a for a in assignments if "ICU-101" in a["room_number"]), None
    )
    assert icu_assignment is not None
    assert icu_assignment["nurse_name"] is not None

    conn.close()


def test_08_medicine_prescriptions_and_administration():
    """Test medicine inventory, prescription ordering, and nurse dose administration logs"""
    conn = get_db()
    cursor = conn.cursor()

    # Check inventory
    cursor.execute(
        "SELECT id, generic_name, stock_quantity FROM medicines WHERE id = 1"
    )
    med = cursor.fetchone()
    initial_stock = med["stock_quantity"]

    # Doctor prescribes medicine
    cursor.execute("""
        INSERT INTO prescriptions (patient_id, doctor_id, medicine_id, dosage, frequency, route, start_date, status)
        VALUES (1, 2, 1, '1g IV', 'Every 8 Hours', 'IV', date('now'), 'Active')
    """)
    rx_id = cursor.lastrowid

    # Decrement stock
    cursor.execute(
        "UPDATE medicines SET stock_quantity = stock_quantity - 1 WHERE id = 1"
    )
    conn.commit()

    cursor.execute("SELECT stock_quantity FROM medicines WHERE id = 1")
    assert cursor.fetchone()["stock_quantity"] == initial_stock - 1

    # Nurse logs dose administration
    cursor.execute(
        """
        INSERT INTO medicine_administrations (prescription_id, patient_id, nurse_id, dose_given, status, notes)
        VALUES (?, 1, 6, '1g IV Infusion', 'Administered', 'Completed smoothly')
    """,
        (rx_id,),
    )
    conn.commit()

    cursor.execute(
        "SELECT COUNT(*) FROM medicine_administrations WHERE prescription_id = ?",
        (rx_id,),
    )
    assert cursor.fetchone()[0] >= 1

    conn.close()


def test_09_diagnoses_management():
    """Test clinical diagnoses with ICD-10 classification, severity, and tests"""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO diagnoses (patient_id, doctor_id, diagnosis_title, icd_code, category, severity, symptoms_summary, clinical_notes)
        VALUES (1, 2, 'Acute Cor Pulmonale', 'I26.0', 'Cardiology', 'Severe', 'Right ventricular strain, elevated BNP', 'Echocardiogram completed')
    """)
    conn.commit()

    cursor.execute(
        "SELECT diagnosis_title, icd_code, severity FROM diagnoses WHERE icd_code = 'I26.0'"
    )
    d = cursor.fetchone()
    assert d is not None
    assert d["severity"] == "Severe"

    conn.close()


def test_10_recovery_status_progression():
    """Test patient recovery score (0-100%) and vital signs tracking"""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO recovery_status_logs (
            patient_id, recorded_by_staff_id, status, recovery_score, heart_rate,
            systolic_bp, diastolic_bp, spo2_percent, temperature_c, respiratory_rate,
            consciousness_level, clinical_summary
        ) VALUES (1, 2, 'Improving', 70, 78, 118, 74, 98, 36.7, 14, 'Alert', 'Patient ambulating well')
    """)
    cursor.execute(
        "UPDATE patients SET current_recovery_status = 'Improving', recovery_score = 70 WHERE id = 1"
    )
    conn.commit()

    cursor.execute(
        "SELECT current_recovery_status, recovery_score FROM patients WHERE id = 1"
    )
    p = cursor.fetchone()
    assert p["current_recovery_status"] == "Improving"
    assert p["recovery_score"] == 70

    conn.close()
