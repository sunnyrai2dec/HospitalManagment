import pytest
from starlette.testclient import TestClient

from app.auth import SESSION_COOKIE_NAME, create_session_token, decode_session_token
from app.database import get_db, hash_password, init_db, verify_password
from app.main import app


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    init_db()


@pytest.fixture
def client():
    return TestClient(app)


def test_no_personal_data_in_schema():
    """Verify that patient database strictly avoids PII (No name, phone, address, ssn)"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("PRAGMA table_info(patients)")
    columns = [row[1].lower() for row in cursor.fetchall()]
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

    # Must contain anonymized identifier and non-identifying demographics
    assert "patient_code" in columns
    assert "age_group" in columns
    assert "biological_sex" in columns
    assert "blood_group" in columns


def test_password_hashing_and_verification():
    """Test cryptographic PBKDF2-HMAC-SHA256 hashing and timing-safe verification"""
    plain = "SecurePass@2026"
    hashed = hash_password(plain)
    assert hashed != plain
    assert "$" in hashed
    assert verify_password(hashed, plain) is True
    assert verify_password(hashed, "WrongPassword") is False


def test_tamper_proof_session_tokens():
    """Test that session tokens cannot be tampered with"""
    payload = {"user_id": 1, "username": "admin", "role": "admin"}
    token = create_session_token(payload)
    decoded = decode_session_token(token)
    assert decoded is not None
    assert decoded["username"] == "admin"

    # Tamper with signature
    tampered_token = token[:-4] + "abcd"
    assert decode_session_token(tampered_token) is None


def test_login_and_role_segregation(client):
    """Test role validation prevents cross-portal unauthorized access"""
    # 1. Admin login on admin portal works
    resp = client.post(
        "/login",
        data={
            "username": "admin",
            "password": "Admin@Hospital2026",
            "portal_type": "admin",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert resp.headers["location"] == "/admin"
    assert SESSION_COOKIE_NAME in resp.cookies

    # 2. Patient attempting to login on admin portal fails
    resp = client.post(
        "/login",
        data={"username": "pat_101", "password": "Patient@101", "portal_type": "admin"},
    )
    assert resp.status_code == 400
    assert "Administrative privileges required" in resp.text

    # 3. Patient login on patient portal works
    resp = client.post(
        "/login",
        data={
            "username": "pat_101",
            "password": "Patient@101",
            "portal_type": "patient",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert resp.headers["location"] == "/patient"


def test_vacant_bed_management(client):
    """Test vacant bed listing, allocation and status modification"""
    # Login as admin
    token = create_session_token({"user_id": 1, "username": "admin", "role": "admin"})
    client.cookies.set(SESSION_COOKIE_NAME, token)

    # Fetch vacant beds via API
    resp = client.get("/api/beds/vacant")
    assert resp.status_code == 200
    data = resp.json()
    assert "vacant_beds" in data
    assert data["count"] > 0

    # Check Admin beds page
    resp = client.get("/admin/beds")
    assert resp.status_code == 200
    assert "Hospital Bed Inventory" in resp.text


def test_doctor_icu_management(client):
    """Test dedicated Doctor for ICU Management Portal"""
    token = create_session_token(
        {"user_id": 2, "username": "doc_icu01", "role": "doctor", "staff_id": 2}
    )
    client.cookies.set(SESSION_COOKIE_NAME, token)

    resp = client.get("/doctor/icu")
    assert resp.status_code == 200
    assert "Intensive Care Unit (ICU) Doctor Management" in resp.text
    assert "Mechanical Ventilation" in resp.text
    assert "PAT-2026-101" in resp.text


def test_per_room_nurse_management(client):
    """Test that dedicated nurses are assigned per room"""
    token = create_session_token({"user_id": 1, "username": "admin", "role": "admin"})
    client.cookies.set(SESSION_COOKIE_NAME, token)

    resp = client.get("/admin/room-nurses")
    assert resp.status_code == 200
    assert "Per-Room Nurse Assignment" in resp.text
    assert "ICU-101" in resp.text


def test_patient_portal_view(client):
    """Test Patient Portal displays de-identified data and mapped clinical team"""
    token = create_session_token(
        {"user_id": 6, "username": "pat_101", "role": "patient", "patient_id": 1}
    )
    client.cookies.set(SESSION_COOKIE_NAME, token)

    resp = client.get("/patient")
    assert resp.status_code == 200
    assert "PAT-2026-101" in resp.text
    assert "Prescribed Medicine Schedule" in resp.text
    assert "Medical Diagnoses" in resp.text
    assert "Recovery Progression" in resp.text


def test_clinical_actions_workflow(client):
    """Test prescribing medicine, logging administration, and recording vitals"""
    token = create_session_token(
        {"user_id": 2, "username": "doc_icu01", "role": "doctor", "staff_id": 2}
    )
    client.cookies.set(SESSION_COOKIE_NAME, token)

    # 1. Add Diagnosis
    resp = client.post(
        "/doctor/patient/1/diagnosis",
        data={
            "diagnosis_title": "Ventilator-Associated Pneumonia Surveillance",
            "icd_code": "J95.851",
            "category": "Pulmonology",
            "severity": "Moderate",
            "symptoms_summary": "Low-grade temperature variation, endotracheal aspirate surveillance",
            "diagnostic_tests": "Endotracheal Culture, Serial Procalcitonin",
            "clinical_notes": "Surveillance initiated as per ICU bundle",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303

    # 2. Prescribe Medicine
    resp = client.post(
        "/doctor/patient/1/prescribe",
        data={
            "medicine_id": 1,  # Meropenem
            "dosage": "1g IV",
            "frequency": "Every 8 Hours",
            "route": "IV",
            "special_instructions": "Administer over 3 hours",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303

    # 3. Update Recovery & Vitals
    resp = client.post(
        "/doctor/patient/1/recovery",
        data={
            "status": "Intensive Monitoring",
            "recovery_score": 45,
            "heart_rate": 88,
            "systolic_bp": 115,
            "diastolic_bp": 72,
            "spo2_percent": 96,
            "temperature_c": 37.1,
            "respiratory_rate": 18,
            "consciousness_level": "Voice Responsive",
            "ventilator_support": 1,
            "clinical_summary": "Gas exchange improving on lung-protective ventilation",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303

    # Verify updated values in patient record
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT current_recovery_status, recovery_score FROM patients WHERE id = 1"
    )
    row = cursor.fetchone()
    conn.close()
    assert row["current_recovery_status"] == "Intensive Monitoring"
    assert row["recovery_score"] == 45
