# MedSecure - Hospital & Clinical Management Portal

MedSecure is an enterprise-grade hospital clinical and operational management web application built with **Python 3.12+**, **FastAPI**, **SQLite**, and **Tailwind CSS**.

The software manages inpatient admissions, vacant beds, ICU critical care, per-room nurse rostering, pharmaceutical administration, ICD-10 clinical diagnoses, and patient recovery progression tracking with zero personal identifiable data (Zero-PII).

---

## 💻 Technology Stack

- **Backend Framework**: Python 3.12+ & FastAPI 0.115+
- **Database Engine**: SQLite 3 with strict foreign keys & indexing
- **Template & Rendering**: Jinja2 & Starlette
- **Frontend & UI**: Tailwind CSS, FontAwesome 6, Lucide Icons
- **Security & Cryptography**: PBKDF2-HMAC-SHA256 (100,000 iterations), HMAC-SHA256 session signatures, timing-safe equality checks
- **API Documentation**: Automated OpenAPI 3.0 / Swagger UI & ReDoc
- **Testing Framework**: Pytest 9.2+ & Custom Domain Test Suite

---

## 🏥 Software Modules

### 1. Patient Data Management (Strictly De-Identified)
- **Zero-PII Compliance**: No names, phone numbers, home addresses, personal emails, or national IDs (SSNs) are stored.
- **Anonymized Patient Codes**: Inpatients are uniquely identified by generated codes (e.g., `PAT-2026-101`).
- **Demographic Categorization**: Age brackets (`18-29`, `30-45`, `46-60`, `61-75`, `75+`), biological sex, and blood groups.
- **Relational Mapping**: Direct foreign-key links from each patient to their assigned bed, room, primary physician, ICU doctor, diagnoses, active prescriptions, and recovery logs.

### 2. Vacant Bed Management
- **Floor & Room Categorization**: ICU (Intensive Care), General Ward, Semi-Private, and Isolation units.
- **Dynamic Bed States**:
  - `Vacant`: Cleaned and ready for immediate patient allocation.
  - `Occupied`: Assigned to an active inpatient.
  - `Sanitizing`: Automatically flagged upon patient discharge awaiting terminal cleaning.
  - `Reserved`: Allocated for incoming scheduled admission.
- **Interactive Matrix**: Real-time filtering by status and room type with one-click patient allocation.

### 3. Staff & Physician Directory
- **Clinical Roles**: Attending Doctors, ICU Intensivists, Specialized Nurses, and Operations Administrators.
- **Roster Attributes**: Staff code (e.g. `DOC-ICU-01`, `NRS-ICU-01`), departmental specialty, shift schedule (Day, Evening, Night), and duty status (`On-Duty`, `On-Call`, `Off-Duty`).

### 4. Dedicated Doctor for ICU Management
- **High-Acuity Monitoring**: Focus console for patients in ICU rooms or critical states.
- **Mechanical Ventilation Tracker**: Live monitoring of ventilator-dependent vs. non-invasive oxygen therapy.
- **Hemodynamic Metrics**: Real-time tracking of Heart Rate (HR), Blood Pressure / MAP, Oxygen Saturation (SpO2 %), Temperature (°C), Respiratory Rate (RR), and sensorium/consciousness levels.
- **ICU Shift Round Notes**: Digital physician notes recorded during intensive care rounds.

### 5. Per-Room Nurse Management
- **Dedicated Room Rostering**: Matrix linking nurses to specific hospital rooms across Day, Evening, and Night shifts.
- **Filtered Patient Access**: Room nurses view and manage patients physically admitted to their assigned rooms.
- **Administration Logging**: Nurses record verified medication doses with timestamp and clinical observations.

### 6. Pharmacy & Medication Management
- **Stock Inventory**: Real-time inventory of pharmaceuticals with generic name, strength, dosage form, batch number, and expiry date.
- **Low Stock Alerts**: Automatic flagging when inventory falls below minimum thresholds.
- **Physician Prescriptions**: Order entry specifying dosage, frequency (e.g. `Every 8 Hours`, `BID`, `PRN`), route (`IV`, `Oral`, `Subcutaneous`, `Inhalation`), and special nurse instructions.
- **Automated Stock Decrementing**: Pharmacy inventory decrements upon order generation.

### 7. Clinical Diagnoses Management
- **Standardized Coding**: Categorization using ICD-10 diagnostic codes (e.g., `J80` for ARDS, `I21.4` for NSTEMI, `R65.21` for Septic Shock).
- **Clinical Stratification**: Severity levels (`Critical`, `Severe`, `Moderate`, `Mild`).
- **Diagnostic Workup**: Tracks symptoms summary, laboratory tests, imaging orders, and doctor notes.

### 8. Patient Recovery Progression Tracking
- **Recovery Score Metric**: Dynamic recovery percentage gauge (0% - 100%).
- **Acuity States**: `Critical`, `Intensive Monitoring`, `Guarded`, `Stable`, `Improving`, `Discharge Ready`, `Discharged`.
- **Chronological Vitals Timeline**: Timestamped progression log of vital signs showing patient trajectory over time.

---

## 🔐 Security Architecture

- **Role-Based Access Control (RBAC)**: Enforced via FastAPI dependencies on every endpoint. Unauthorized role access triggers immediate redirection or HTTP 403 Forbidden.
- **Three Distinct Portals**:
  - `Patient Portal` (`/patient`): Read-only view of own de-identified recovery gauge, assigned care team, room/bed location, active prescriptions, and diagnoses.
  - `Doctor & Nurse / ICU Portal` (`/doctor`, `/doctor/icu`): Clinical charting, ICU vitals monitoring, diagnosis entry, prescription ordering, and dose logging.
  - `Admin Portal` (`/admin`): Operational command, bed matrix control, staff rostering, patient admission/discharge, and pharmacy management.
- **Session Protection**: Signed HMAC-SHA256 tokens stored in `HttpOnly`, `SameSite=Lax` cookies with 24-hour expiration.
- **Password Security**: Passwords hashed with PBKDF2-HMAC-SHA256 (100,000 rounds) and individual 16-byte random salts.
- **Audit Logging**: Immutable audit trail in `audit_logs` capturing user, action, resource, timestamp, and IP address.

---

## 🔑 Default Pre-Configured Accounts

The login interface at `/login` provides one-click autofill for testing each role:

| Portal Role | Username | Password | Purpose & Access Level |
|---|---|---|---|
| **Patient (ICU)** | `pat_101` | `Patient@101` | Inpatient `PAT-2026-101` (ICU Bed 101A, Critical ARDS, Ventilator) |
| **Patient (Ward)** | `pat_201` | `Patient@201` | Inpatient `PAT-2026-201` (Ward 201, Stable, Post-NSTEMI) |
| **Doctor (ICU Lead)** | `doc_icu01` | `Doctor@2026` | Dr. Intensivist-Alpha (Full ICU Console & Clinical Charting) |
| **Doctor (Ward)** | `doc_card01` | `Doctor@2026` | Dr. Cardiologist-Gamma (Ward Inpatient Care) |
| **Nurse (ICU)** | `nurse_icu01` | `Nurse@2026` | Nurse Specialist (Assigned to Room ICU-101) |
| **Nurse (Ward)** | `nurse_ward01` | `Nurse@2026` | Charge Nurse (Assigned to Ward-201) |
| **Administrator** | `admin` | `Admin@Hospital2026` | Operations Command (Beds, Staff, Intake, Pharmacy) |

---

## 📁 Project Directory Structure

```text
├── app/
│   ├── database.py             # SQLite database connection, schema & seed generator
│   ├── auth.py                 # PBKDF2 hashing, HMAC session tokens & RBAC middleware
│   ├── main.py                 # FastAPI application, static mounting & error handlers
│   ├── routers/
│   │   ├── auth_routes.py      # Login & logout handlers with portal validation
│   │   ├── admin_routes.py     # Admin dashboard, bed matrix, staff, intake & pharmacy
│   │   ├── doctor_routes.py    # Doctor dashboard, ICU console & patient clinical chart
│   │   ├── patient_routes.py   # Inpatient personal health portal
│   │   └── api_routes.py       # REST API endpoints for stats, vacant beds & inventory
│   └── templates/              # Jinja2 HTML templates styled with Tailwind CSS
│       ├── base.html           # Master navigation & status badge styles
│       ├── login.html          # Tabbed portal authentication page
│       ├── admin/              # Admin console templates (beds, staff, intake, etc.)
│       ├── doctor/             # Clinical chart, ICU console & dashboard templates
│       ├── patient/            # Inpatient health summary template
│       └── components/         # 404 and reusable UI components
├── tests/
│   ├── test_hospital.py        # Pytest test suite (10 automated tests, 1s runtime)
│   └── test_hospital_direct.py # Standalone direct domain test runner
├── requirements.txt            # Python dependencies
├── run.py                      # Application launcher script
└── README.md                   # Software documentation
```

---

## 🚀 Setup & Execution

### Prerequisites
- Python 3.12 or higher installed on your operating system.

### 1. Installation
Install project dependencies:
```powershell
pip install -r requirements.txt
```

### 2. Launch the Application
Run the launcher script:
```powershell
python run.py
```

### 3. Accessing the System
Once running, open your web browser to:
- **Application Portal**: [http://127.0.0.1:8000](http://127.0.0.1:8000)
- **Interactive Swagger API Docs**: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- **Alternative ReDoc API Docs**: [http://127.0.0.1:8000/redoc](http://127.0.0.1:8000/redoc)

### 4. Running Automated Tests
Run the test suite:
```powershell
# Run with Pytest
python -m pytest tests/test_hospital.py -v

# Run Standalone Domain Suite
python tests/test_hospital_direct.py
```
