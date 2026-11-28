import hashlib
import os
import secrets
import sqlite3
from datetime import datetime, timedelta

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hospital.db")


def get_db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def hash_password(password: str) -> str:
    """Secure password hashing with PBKDF2-HMAC-SHA256 and unique salt"""
    salt = secrets.token_hex(16)
    key = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), 100000
    ).hex()
    return f"{salt}${key}"


def verify_password(stored_hash: str, password: str) -> bool:
    try:
        salt, key = stored_hash.split("$")
        new_key = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt.encode("utf-8"), 100000
        ).hex()
        return secrets.compare_digest(key, new_key)
    except (ValueError, KeyError, TypeError):
        return False


def init_db():
    conn = get_db()
    cursor = conn.cursor()

    cursor.executescript("""
    -- Staff Directory (No personal PII: uses professional titles & internal codes)
    CREATE TABLE IF NOT EXISTS staff (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        staff_code TEXT UNIQUE NOT NULL,
        display_title TEXT NOT NULL,
        role TEXT NOT NULL, -- 'admin', 'doctor', 'nurse'
        department TEXT NOT NULL, -- 'ICU', 'Cardiology', 'Pulmonology', 'General Medicine', 'Neurology'
        is_icu_specialist INTEGER DEFAULT 0,
        shift TEXT NOT NULL, -- 'Day (08:00 - 16:00)', 'Evening (16:00 - 00:00)', 'Night (00:00 - 08:00)'
        status TEXT DEFAULT 'On-Duty', -- 'On-Duty', 'Off-Duty', 'On-Call', 'Leave'
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    -- Rooms (ICU, General Ward, Isolation, Semi-Private)
    CREATE TABLE IF NOT EXISTS rooms (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        room_number TEXT UNIQUE NOT NULL,
        room_type TEXT NOT NULL, -- 'ICU', 'General Ward', 'Semi-Private', 'Isolation'
        floor INTEGER NOT NULL,
        total_beds INTEGER NOT NULL,
        status TEXT DEFAULT 'Operational' -- 'Operational', 'Sanitizing', 'Maintenance'
    );

    -- Beds
    CREATE TABLE IF NOT EXISTS beds (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        bed_number TEXT UNIQUE NOT NULL,
        room_id INTEGER NOT NULL REFERENCES rooms(id) ON DELETE CASCADE,
        bed_type TEXT NOT NULL, -- 'ICU Bed with Ventilator', 'ICU High Dependency', 'Standard Hospital Bed', 'Isolation Bed'
        status TEXT NOT NULL DEFAULT 'Vacant', -- 'Vacant', 'Occupied', 'Sanitizing', 'Reserved'
        current_patient_id INTEGER,
        last_sanitized TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    -- Per-Room Nurse Assignment
    CREATE TABLE IF NOT EXISTS room_nurse_assignments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        room_id INTEGER NOT NULL REFERENCES rooms(id) ON DELETE CASCADE,
        nurse_id INTEGER NOT NULL REFERENCES staff(id) ON DELETE CASCADE,
        shift TEXT NOT NULL, -- 'Day', 'Evening', 'Night'
        assigned_date DATE NOT NULL,
        status TEXT DEFAULT 'Active',
        notes TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    -- Patients (De-Identified: NO Real Names, NO Phone, NO Address, NO National IDs)
    CREATE TABLE IF NOT EXISTS patients (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_code TEXT UNIQUE NOT NULL, -- e.g. PAT-2026-101
        age_group TEXT NOT NULL, -- '18-29', '30-45', '46-60', '61-75', '75+'
        biological_sex TEXT NOT NULL, -- 'Male', 'Female', 'Other'
        blood_group TEXT NOT NULL, -- 'O+', 'A+', 'B+', 'AB+', etc.
        admission_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        discharge_date TIMESTAMP,
        admission_type TEXT NOT NULL, -- 'Emergency - ICU', 'Urgent Inpatient', 'Planned Inpatient'
        primary_doctor_id INTEGER REFERENCES staff(id),
        icu_doctor_id INTEGER REFERENCES staff(id),
        assigned_room_id INTEGER REFERENCES rooms(id),
        assigned_bed_id INTEGER REFERENCES beds(id),
        current_recovery_status TEXT NOT NULL DEFAULT 'Guarded', -- 'Critical', 'Intensive Monitoring', 'Guarded', 'Stable', 'Improving', 'Discharge Ready', 'Discharged'
        recovery_score INTEGER DEFAULT 45, -- 0 - 100%
        is_icu INTEGER DEFAULT 0,
        ventilator_support INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    -- Add Foreign Key to Bed table
    -- SQLite handles circular references nicely when current_patient_id references patients(id)

    -- Diagnoses (ICD Classification, Clinical Findings, Tests)
    CREATE TABLE IF NOT EXISTS diagnoses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_id INTEGER NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
        doctor_id INTEGER NOT NULL REFERENCES staff(id),
        diagnosis_title TEXT NOT NULL,
        icd_code TEXT NOT NULL,
        category TEXT NOT NULL,
        severity TEXT NOT NULL, -- 'Critical', 'Severe', 'Moderate', 'Mild'
        symptoms_summary TEXT NOT NULL,
        diagnostic_tests TEXT,
        clinical_notes TEXT,
        diagnosis_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    -- Medicines Inventory
    CREATE TABLE IF NOT EXISTS medicines (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        medicine_code TEXT UNIQUE NOT NULL,
        generic_name TEXT NOT NULL,
        category TEXT NOT NULL, -- 'Antibiotic', 'Vasopressor', 'Anticoagulant', 'Analgesic', 'Bronchodilator'
        dosage_form TEXT NOT NULL, -- 'IV Infusion', 'Injection', 'Oral Tablet', 'Inhalation'
        stock_quantity INTEGER NOT NULL DEFAULT 100,
        min_threshold INTEGER NOT NULL DEFAULT 20,
        unit TEXT NOT NULL, -- 'vials', 'tablets', 'ampoules'
        batch_number TEXT NOT NULL,
        expiry_date DATE NOT NULL
    );

    -- Prescriptions for Patients
    CREATE TABLE IF NOT EXISTS prescriptions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_id INTEGER NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
        doctor_id INTEGER NOT NULL REFERENCES staff(id),
        medicine_id INTEGER NOT NULL REFERENCES medicines(id),
        dosage TEXT NOT NULL,
        frequency TEXT NOT NULL, -- 'Every 8 Hours', 'Continuous Infusion', 'Twice Daily (BID)', 'Once Daily'
        route TEXT NOT NULL, -- 'IV', 'Oral', 'Subcutaneous', 'Inhalation'
        start_date DATE NOT NULL,
        end_date DATE,
        status TEXT DEFAULT 'Active', -- 'Active', 'Completed', 'Discontinued'
        special_instructions TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    -- Medicine Administration Logs (Per-room nurse administration to patient)
    CREATE TABLE IF NOT EXISTS medicine_administrations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        prescription_id INTEGER NOT NULL REFERENCES prescriptions(id) ON DELETE CASCADE,
        patient_id INTEGER NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
        nurse_id INTEGER NOT NULL REFERENCES staff(id),
        dose_given TEXT NOT NULL,
        administered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        status TEXT NOT NULL DEFAULT 'Administered', -- 'Administered', 'Delayed', 'Missed', 'Refused'
        notes TEXT
    );

    -- Recovery Status & Vitals Progression Logs
    CREATE TABLE IF NOT EXISTS recovery_status_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_id INTEGER NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
        recorded_by_staff_id INTEGER REFERENCES staff(id),
        status TEXT NOT NULL, -- 'Critical', 'Intensive Monitoring', 'Guarded', 'Stable', 'Improving', 'Discharge Ready', 'Discharged'
        recovery_score INTEGER NOT NULL, -- 0 - 100%
        heart_rate INTEGER, -- bpm
        systolic_bp INTEGER, -- mmHg
        diastolic_bp INTEGER, -- mmHg
        spo2_percent INTEGER, -- %
        temperature_c REAL, -- °C
        respiratory_rate INTEGER, -- /min
        consciousness_level TEXT, -- 'Alert', 'Voice Responsive', 'Pain Responsive', 'Unresponsive / Sedated'
        clinical_summary TEXT,
        recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    -- User Credentials & Roles
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL, -- 'admin', 'doctor', 'patient', 'nurse'
        staff_id INTEGER REFERENCES staff(id) ON DELETE SET NULL,
        patient_id INTEGER REFERENCES patients(id) ON DELETE SET NULL,
        is_active INTEGER DEFAULT 1,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );

    -- Security Audit Logs
    CREATE TABLE IF NOT EXISTS audit_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
        username TEXT,
        action TEXT NOT NULL,
        resource TEXT,
        details TEXT,
        ip_address TEXT,
        timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    conn.commit()
    seed_initial_data(conn)
    conn.close()


def seed_initial_data(conn):
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM staff")
    if cursor.fetchone()[0] > 0:
        return  # Already seeded

    today = datetime.now().date().isoformat()

    # 1. Staff Members (Clean professional de-identified titles)
    staff_data = [
        # Admin
        (
            "ADM-01",
            "Administrator Operations",
            "admin",
            "Administration",
            0,
            "Day (08:00 - 16:00)",
            "On-Duty",
        ),
        # ICU Doctors
        (
            "DOC-ICU-01",
            "Dr. Intensivist-Alpha (ICU Lead)",
            "doctor",
            "ICU",
            1,
            "Day (08:00 - 16:00)",
            "On-Duty",
        ),
        (
            "DOC-ICU-02",
            "Dr. CriticalCare-Beta (ICU Night)",
            "doctor",
            "ICU",
            1,
            "Night (00:00 - 08:00)",
            "On-Call",
        ),
        # Ward Doctors
        (
            "DOC-CARD-01",
            "Dr. Cardiologist-Gamma",
            "doctor",
            "Cardiology",
            0,
            "Day (08:00 - 16:00)",
            "On-Duty",
        ),
        (
            "DOC-PULM-01",
            "Dr. Pulmonologist-Delta",
            "doctor",
            "Pulmonology",
            0,
            "Evening (16:00 - 00:00)",
            "On-Duty",
        ),
        # Nurses
        (
            "NRS-ICU-01",
            "Nurse Specialist-ICU-01",
            "nurse",
            "ICU",
            1,
            "Day (08:00 - 16:00)",
            "On-Duty",
        ),
        (
            "NRS-ICU-02",
            "Nurse Specialist-ICU-02",
            "nurse",
            "ICU",
            1,
            "Night (00:00 - 08:00)",
            "On-Duty",
        ),
        (
            "NRS-WARD-01",
            "Charge Nurse-Ward-01",
            "nurse",
            "General Medicine",
            0,
            "Day (08:00 - 16:00)",
            "On-Duty",
        ),
        (
            "NRS-WARD-02",
            "Staff Nurse-Ward-02",
            "nurse",
            "General Medicine",
            0,
            "Evening (16:00 - 00:00)",
            "On-Duty",
        ),
    ]
    cursor.executemany(
        """
        INSERT INTO staff (staff_code, display_title, role, department, is_icu_specialist, shift, status)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """,
        staff_data,
    )

    # 2. Rooms
    rooms_data = [
        ("ICU-101", "ICU", 1, 2, "Operational"),
        ("ICU-102", "ICU", 1, 2, "Operational"),
        ("WARD-201", "General Ward", 2, 4, "Operational"),
        ("WARD-202", "General Ward", 2, 4, "Operational"),
        ("SEMI-301", "Semi-Private", 3, 2, "Operational"),
        ("ISO-401", "Isolation", 4, 1, "Operational"),
    ]
    cursor.executemany(
        """
        INSERT INTO rooms (room_number, room_type, floor, total_beds, status)
        VALUES (?, ?, ?, ?, ?)
    """,
        rooms_data,
    )

    # 3. Beds (Mixture of Occupied, Vacant, Sanitizing, Reserved)
    # ICU-101 (id 1)
    # ICU-102 (id 2)
    # WARD-201 (id 3)
    # WARD-202 (id 4)
    # SEMI-301 (id 5)
    # ISO-401 (id 6)
    beds_data = [
        # ICU Beds
        ("BED-ICU-101A", 1, "ICU Bed with Ventilator", "Occupied"),
        ("BED-ICU-101B", 1, "ICU High Dependency", "Occupied"),
        ("BED-ICU-102A", 2, "ICU Bed with Ventilator", "Vacant"),
        ("BED-ICU-102B", 2, "ICU High Dependency", "Vacant"),
        # General Ward 201 Beds
        ("BED-W201-1", 3, "Standard Hospital Bed", "Occupied"),
        ("BED-W201-2", 3, "Standard Hospital Bed", "Occupied"),
        ("BED-W201-3", 3, "Standard Hospital Bed", "Vacant"),
        ("BED-W201-4", 3, "Standard Hospital Bed", "Sanitizing"),
        # General Ward 202 Beds
        ("BED-W202-1", 4, "Standard Hospital Bed", "Vacant"),
        ("BED-W202-2", 4, "Standard Hospital Bed", "Vacant"),
        ("BED-W202-3", 4, "Standard Hospital Bed", "Vacant"),
        ("BED-W202-4", 4, "Standard Hospital Bed", "Reserved"),
        # Semi-Private
        ("BED-SP301-1", 5, "Standard Hospital Bed", "Vacant"),
        ("BED-SP301-2", 5, "Standard Hospital Bed", "Vacant"),
        # Isolation
        ("BED-ISO-401A", 6, "Isolation Bed", "Vacant"),
    ]
    cursor.executemany(
        """
        INSERT INTO beds (bed_number, room_id, bed_type, status)
        VALUES (?, ?, ?, ?)
    """,
        beds_data,
    )

    # 4. Medicines Catalog
    meds_data = [
        (
            "MED-ABX-01",
            "Meropenem 1g IV",
            "Antibiotic",
            "IV Infusion",
            85,
            20,
            "vials",
            "BAT-2026-M1",
            "2027-12-31",
        ),
        (
            "MED-VAS-01",
            "Norepinephrine 4mg/4mL",
            "Vasopressor",
            "IV Infusion",
            42,
            15,
            "ampoules",
            "BAT-2026-N2",
            "2027-08-31",
        ),
        (
            "MED-ANT-01",
            "Enoxaparin 40mg/0.4mL",
            "Anticoagulant",
            "Injection",
            110,
            25,
            "syringes",
            "BAT-2026-E3",
            "2028-01-15",
        ),
        (
            "MED-ABX-02",
            "Ceftriaxone 1g",
            "Antibiotic",
            "IV Infusion",
            14,
            25,
            "vials",
            "BAT-2026-C4",
            "2027-10-30",
        ),  # Low stock!
        (
            "MED-BRO-01",
            "Salbutamol 2.5mg Respules",
            "Bronchodilator",
            "Inhalation",
            150,
            30,
            "respules",
            "BAT-2026-S5",
            "2028-05-20",
        ),
        (
            "MED-CAR-01",
            "Atorvastatin 40mg",
            "Cardiovascular",
            "Oral Tablet",
            320,
            50,
            "tablets",
            "BAT-2026-A6",
            "2028-11-30",
        ),
        (
            "MED-DIU-01",
            "Furosemide 20mg/2mL",
            "Diuretic",
            "Injection",
            95,
            20,
            "ampoules",
            "BAT-2026-F7",
            "2027-09-15",
        ),
        (
            "MED-ANA-01",
            "Paracetamol 1g IV Infusion",
            "Analgesic",
            "IV Infusion",
            180,
            40,
            "bottles",
            "BAT-2026-P8",
            "2028-03-31",
        ),
    ]
    cursor.executemany(
        """
        INSERT INTO medicines (medicine_code, generic_name, category, dosage_form, stock_quantity, min_threshold, unit, batch_number, expiry_date)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """,
        meds_data,
    )

    # 5. Room-Nurse Assignments (Per-Room Nurse Management)
    nurse_room_data = [
        (
            1,
            6,
            "Day",
            today,
            "Active",
            "Assigned to ICU-101 (2 Ventilator / High Dependency beds)",
        ),  # NRS-ICU-01 -> Room ICU-101
        (
            1,
            7,
            "Night",
            today,
            "Active",
            "Night round monitoring for ICU-101",
        ),  # NRS-ICU-02 -> Room ICU-101
        (2, 6, "Day", today, "Active", "Covering vacant ICU-102 preparation"),
        (
            3,
            8,
            "Day",
            today,
            "Active",
            "Assigned to Ward-201 day shift",
        ),  # NRS-WARD-01 -> Room WARD-201
        (
            3,
            9,
            "Evening",
            today,
            "Active",
            "Assigned to Ward-201 evening medications",
        ),  # NRS-WARD-02 -> Room WARD-201
    ]
    cursor.executemany(
        """
        INSERT INTO room_nurse_assignments (room_id, nurse_id, shift, assigned_date, status, notes)
        VALUES (?, ?, ?, ?, ?, ?)
    """,
        nurse_room_data,
    )

    # 6. Patients (Strictly de-identified: Age Group, Sex, Blood Group, Patient Code only)
    # Patient 1: In ICU-101, Bed 1 (BED-ICU-101A), Doctor DOC-ICU-01, Critical ARDS on Ventilator
    # Patient 2: In ICU-101, Bed 2 (BED-ICU-101B), Doctor DOC-ICU-01, Guarded Septic Shock
    # Patient 3: In WARD-201, Bed 5 (BED-W201-1), Doctor DOC-CARD-01, Stable Post-NSTEMI
    # Patient 4: In WARD-201, Bed 6 (BED-W201-2), Doctor DOC-PULM-01, Improving Pneumonia (Discharge Ready)
    patient_data = [
        (
            "PAT-2026-101",
            "46-60",
            "Male",
            "O+",
            "Emergency - ICU",
            2,
            2,
            1,
            1,
            "Critical",
            35,
            1,
            1,
        ),
        (
            "PAT-2026-102",
            "61-75",
            "Female",
            "A+",
            "Emergency - ICU",
            2,
            2,
            1,
            2,
            "Intensive Monitoring",
            55,
            1,
            0,
        ),
        (
            "PAT-2026-201",
            "30-45",
            "Male",
            "B+",
            "Urgent Inpatient",
            4,
            None,
            3,
            5,
            "Stable",
            75,
            0,
            0,
        ),
        (
            "PAT-2026-202",
            "18-29",
            "Female",
            "AB-",
            "Planned Inpatient",
            5,
            None,
            3,
            6,
            "Discharge Ready",
            92,
            0,
            0,
        ),
    ]
    cursor.executemany(
        """
        INSERT INTO patients (patient_code, age_group, biological_sex, blood_group, admission_type,
                              primary_doctor_id, icu_doctor_id, assigned_room_id, assigned_bed_id,
                              current_recovery_status, recovery_score, is_icu, ventilator_support)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """,
        patient_data,
    )

    # Update beds with current patient IDs
    cursor.execute("UPDATE beds SET current_patient_id = 1 WHERE id = 1")
    cursor.execute("UPDATE beds SET current_patient_id = 2 WHERE id = 2")
    cursor.execute("UPDATE beds SET current_patient_id = 3 WHERE id = 5")
    cursor.execute("UPDATE beds SET current_patient_id = 4 WHERE id = 6")

    # 7. Diagnoses (Clinical mapping to patients)
    diagnoses_data = [
        (
            1,
            2,
            "Acute Respiratory Distress Syndrome (ARDS) - Severe",
            "J80",
            "Pulmonology",
            "Critical",
            "Severe hypoxemia, bilateral alveolar infiltrates, tachypnea",
            "Arterial Blood Gas (PaO2/FiO2 ratio 110), High Resolution Chest CT",
            "Intubated on mechanical ventilation with lung protective strategy (6 mL/kg). Prone positioning initiated.",
        ),
        (
            2,
            2,
            "Septic Shock secondary to Urosepsis",
            "R65.21",
            "Critical Care / Infectious Disease",
            "Severe",
            "Persistent hypotension refractory to fluid bolus, elevated serum lactate 3.8 mmol/L, oliguria",
            "Blood Cultures x2, Lactate serial monitoring, Bedside Echocardiogram",
            "Central venous catheter placed. Central venous oxygen saturation monitored. Vasopressor therapy active.",
        ),
        (
            3,
            4,
            "Non-ST Elevation Myocardial Infarction (NSTEMI) - Post-Stabilization",
            "I21.4",
            "Cardiology",
            "Moderate",
            "Substernal chest pressure on exertion, dynamic T-wave inversions",
            "High-sensitivity Troponin-I trending downward, 12-lead ECG, 2D Transthoracic Echo (EF 52%)",
            "Patient hemodynamically stable. Dual antiplatelet and high-intensity statin therapy continued.",
        ),
        (
            4,
            5,
            "Community-Acquired Lobar Pneumonia - Resolution Phase",
            "J18.9",
            "Pulmonology",
            "Mild",
            "Resolving productive cough, afebrile for 48 hours, normal breath sounds with mild basal crepitations",
            "Repeat Chest Radiograph shows 80% radiological clearance, CRP 8 mg/L (normalized)",
            "Completing oral antibiotic switch. Ambulation tolerated without oxygen desaturation.",
        ),
    ]
    cursor.executemany(
        """
        INSERT INTO diagnoses (patient_id, doctor_id, diagnosis_title, icd_code, category, severity, symptoms_summary, diagnostic_tests, clinical_notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """,
        diagnoses_data,
    )

    # 8. Prescriptions
    prescriptions_data = [
        # Patient 1 (ICU)
        (
            1,
            2,
            1,
            "1g IV in 100mL Normal Saline",
            "Every 8 Hours",
            "IV",
            today,
            None,
            "Active",
            "Infuse over 3 hours extended infusion",
        ),
        (
            1,
            2,
            2,
            "0.08 mcg/kg/min",
            "Continuous Infusion",
            "IV",
            today,
            None,
            "Active",
            "Titrate to maintain Mean Arterial Pressure (MAP) >= 65 mmHg",
        ),
        (
            1,
            2,
            3,
            "40mg (0.4 mL)",
            "Once Daily",
            "Subcutaneous",
            today,
            None,
            "Active",
            "DVT prophylaxis. Monitor anti-Xa if renal impairment occurs",
        ),
        # Patient 2 (ICU)
        (
            2,
            2,
            1,
            "1g IV",
            "Every 8 Hours",
            "IV",
            today,
            None,
            "Active",
            "Renal adjustment checked",
        ),
        (
            2,
            2,
            2,
            "0.05 mcg/kg/min",
            "Continuous Infusion",
            "IV",
            today,
            None,
            "Active",
            "Weaning protocol as blood pressure stabilizes",
        ),
        # Patient 3 (Ward)
        (
            3,
            4,
            3,
            "40mg",
            "Once Daily",
            "Subcutaneous",
            today,
            None,
            "Active",
            "Inpatient anticoagulation",
        ),
        (
            3,
            4,
            6,
            "40mg",
            "Once Daily (Night)",
            "Oral",
            today,
            None,
            "Active",
            "Lipid-lowering cardioprotective regimen",
        ),
        # Patient 4 (Ward)
        (
            4,
            5,
            5,
            "2.5mg in 2.5mL",
            "Every 6 Hours PRN",
            "Inhalation",
            today,
            None,
            "Active",
            "PRN for wheezing or respiratory effort",
        ),
        (
            4,
            5,
            8,
            "1g IV",
            "Every 8 Hours PRN",
            "IV Infusion",
            today,
            None,
            "Active",
            "For pain score >= 4 or temperature >= 38.0 C",
        ),
    ]
    cursor.executemany(
        """
        INSERT INTO prescriptions (patient_id, doctor_id, medicine_id, dosage, frequency, route, start_date, end_date, status, special_instructions)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """,
        prescriptions_data,
    )

    # 9. Medicine Administration Logs (Nurses administering to patients per room)
    admin_logs = [
        (
            1,
            1,
            6,
            "1g IV Infusion",
            "Administered",
            "Completed 3hr extended infusion smoothly, vitals stable",
        ),
        (
            2,
            1,
            6,
            "0.08 mcg/kg/min titrated",
            "Administered",
            "MAP maintained between 66 - 70 mmHg",
        ),
        (
            3,
            1,
            6,
            "40mg SC",
            "Administered",
            "Administered into right abdominal wall. No hematoma.",
        ),
        (
            6,
            3,
            8,
            "40mg SC",
            "Administered",
            "Dose given with morning medication round",
        ),
        (
            7,
            3,
            8,
            "40mg Oral",
            "Administered",
            "Patient took oral tablet without nausea",
        ),
    ]
    cursor.executemany(
        """
        INSERT INTO medicine_administrations (prescription_id, patient_id, nurse_id, dose_given, status, notes)
        VALUES (?, ?, ?, ?, ?, ?)
    """,
        admin_logs,
    )

    # 10. Recovery Status & Vitals Progression Logs (Timeline)
    past_2h = (datetime.now() - timedelta(hours=2)).strftime("%Y-%m-%d %H:%M:%S")
    past_6h = (datetime.now() - timedelta(hours=6)).strftime("%Y-%m-%d %H:%M:%S")
    past_12h = (datetime.now() - timedelta(hours=12)).strftime("%Y-%m-%d %H:%M:%S")
    past_24h = (datetime.now() - timedelta(hours=24)).strftime("%Y-%m-%d %H:%M:%S")

    recovery_logs = [
        # Patient 1 (Critical -> Intensive Monitoring)
        (
            1,
            2,
            "Critical",
            25,
            118,
            88,
            52,
            88,
            38.4,
            28,
            "Unresponsive / Sedated",
            "Admission baseline: Severe hypoxemia, emergency intubation",
            past_24h,
        ),
        (
            1,
            2,
            "Critical",
            30,
            105,
            92,
            56,
            91,
            38.1,
            24,
            "Unresponsive / Sedated",
            "Prone positioning completed, PaO2 improving slightly",
            past_12h,
        ),
        (
            1,
            2,
            "Intensive Monitoring",
            35,
            94,
            98,
            62,
            93,
            37.6,
            20,
            "Unresponsive / Sedated",
            "Current: Ventilator pressures stabilized, vasopressor down-titrated",
            past_2h,
        ),
        # Patient 2 (Critical -> Intensive Monitoring)
        (
            2,
            2,
            "Critical",
            35,
            112,
            84,
            48,
            93,
            38.9,
            22,
            "Voice Responsive",
            "Initial presentation with severe septic hypotension",
            past_24h,
        ),
        (
            2,
            2,
            "Intensive Monitoring",
            55,
            88,
            108,
            68,
            96,
            37.3,
            18,
            "Alert",
            "Lactate cleared to 1.6 mmol/L, urine output normalized to 0.8 mL/kg/h",
            past_2h,
        ),
        # Patient 3 (Guarded -> Stable)
        (
            3,
            4,
            "Guarded",
            60,
            86,
            138,
            88,
            96,
            36.8,
            16,
            "Alert",
            "Post-coronary care unit transfer to general cardiology ward",
            past_24h,
        ),
        (
            3,
            4,
            "Stable",
            75,
            72,
            122,
            78,
            98,
            36.7,
            14,
            "Alert",
            "Chest pain free for 36 hours. Ambulation tolerated well",
            past_6h,
        ),
        # Patient 4 (Stable -> Discharge Ready)
        (
            4,
            5,
            "Stable",
            80,
            78,
            118,
            74,
            97,
            36.6,
            16,
            "Alert",
            "Completing parenteral course, transition to room air successful",
            past_24h,
        ),
        (
            4,
            5,
            "Discharge Ready",
            92,
            70,
            116,
            72,
            99,
            36.5,
            14,
            "Alert",
            "Lungs clear to auscultation, independent ADLs, discharge criteria met",
            past_2h,
        ),
    ]
    cursor.executemany(
        """
        INSERT INTO recovery_status_logs (patient_id, recorded_by_staff_id, status, recovery_score, heart_rate,
                                          systolic_bp, diastolic_bp, spo2_percent, temperature_c, respiratory_rate,
                                          consciousness_level, clinical_summary, recorded_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """,
        recovery_logs,
    )

    # 11. User Accounts (Admin, Doctors, Nurses, Patients)
    # Passwords hashed with PBKDF2-HMAC-SHA256
    users_data = [
        # Admin: admin / Admin@Hospital2026
        ("admin", hash_password("Admin@Hospital2026"), "admin", 1, None),
        # ICU Doctor: doc_icu01 / Doctor@2026
        ("doc_icu01", hash_password("Doctor@2026"), "doctor", 2, None),
        # Ward Doctor: doc_card01 / Doctor@2026
        ("doc_card01", hash_password("Doctor@2026"), "doctor", 4, None),
        # Nurse ICU: nurse_icu01 / Nurse@2026
        ("nurse_icu01", hash_password("Nurse@2026"), "nurse", 6, None),
        # Nurse Ward: nurse_ward01 / Nurse@2026
        ("nurse_ward01", hash_password("Nurse@2026"), "nurse", 8, None),
        # Patient 1: pat_101 / Patient@101
        ("pat_101", hash_password("Patient@101"), "patient", None, 1),
        # Patient 2: pat_102 / Patient@102
        ("pat_102", hash_password("Patient@102"), "patient", None, 2),
        # Patient 3: pat_201 / Patient@201
        ("pat_201", hash_password("Patient@201"), "patient", None, 3),
        # Patient 4: pat_202 / Patient@202
        ("pat_202", hash_password("Patient@202"), "patient", None, 4),
    ]
    cursor.executemany(
        """
        INSERT INTO users (username, password_hash, role, staff_id, patient_id)
        VALUES (?, ?, ?, ?, ?)
    """,
        users_data,
    )

    # 12. Initial Audit Log
    cursor.execute("""
        INSERT INTO audit_logs (username, action, resource, details, ip_address)
        VALUES ('system', 'SYSTEM_INITIALIZATION', 'HOSPITAL_DATABASE', 'Hospital Management Database initialized with anonymized baseline data', '127.0.0.1')
    """)

    conn.commit()


if __name__ == "__main__":
    init_db()
    print("Database initialized successfully at:", DB_PATH)
