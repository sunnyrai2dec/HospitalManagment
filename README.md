# MedSecure: High-Integrity Hospital Information System (HIS) & Clinical Care Management Portal

MedSecure is an asynchronous, HIPAA Safe Harbor de-identified Clinical Information and Hospital Management System built on **Python 3.12+**, **FastAPI (ASGI)**, **SQLite3 (ACID Relational Core)**, and **Tailwind CSS**.

The platform provides mathematically verifiable de-identification, role-based access control (RBAC), real-time vacant bed state-machine tracking, mechanical ventilation/ICU hemodynamic telemetry, per-room nurse scheduling, ICD-10 clinical diagnostic categorization, and pharmaceutical inventory control.

---

## ℹ️ About MedSecure

### Purpose & Vision
In inpatient care and critical care environments, traditional electronic health record systems often struggle with two competing demands: **protecting patient confidentiality** and **ensuring fast, deterministic clinical coordination across specialized medical teams**.

MedSecure solves this problem by combining an uncompromising **Zero-PII Privacy Model** with a high-performance clinical workflow engine:
- **Zero Exposure of Personal Data**: By removing all direct patient identifiers (names, SSNs, contact numbers, street addresses) and utilizing categorical bucketing, the system guarantees zero PII leakage under HIPAA Safe Harbor rules.
- **Holistic Relational Mapping**: Even without personal identifiers, every clinical event—from room and bed assignment to dedicated nurse shifts, doctor prescriptions, ICD-10 diagnostic entries, and vital sign logs—is seamlessly bound to an anonymous patient identity code (`PAT-YYYY-NNN`).
- **Real-Time Operational Awareness**: Gives hospital administrators, attending doctors, intensive care teams, and room nurses distinct, role-tailored views into bed capacity, ventilator workloads, pharmaceutical stock levels, and recovery trajectories.

### Core Value Propositions
- **🛡️ Privacy by Design**: 18 HIPAA Safe Harbor identifiers eliminated at the architectural level.
- **🛏️ Automated Bed State Transitions**: Dynamic Finite State Machine tracking `Vacant`, `Occupied`, `Sanitizing`, and `Reserved` statuses to eliminate bed assignment errors.
- **🫁 Dedicated Doctor for ICU Console**: Purpose-built telemetry dashboard tracking mechanical ventilation mode, arterial blood pressures, SpO2, and sensorium.
- **👩‍⚕️ Per-Room Nurse Scheduling**: Granular roster mapping dedicated nurses per hospital room and per shift (Day, Evening, Night).
- **💊 Closed-Loop Medication Administration**: Real-time stock decrementing linked with physician orders and nurse administration timestamps.
- **📈 Recovery Score & Progression**: Objective 0–100% recovery scoring paired with longitudinal vital sign trend tracking.

---

## 1. Technical Architecture & Component Topology

```mermaid
flowchart TD
    subgraph ClientLayer["Presentation Layer (Client Ingress)"]
        Browser["HTTP/1.1 & HTTP/2 User-Agent (Desktop/Mobile)"]
    end

    subgraph ASGILayer["ASGI Application & Gateway Layer (Uvicorn / Starlette)"]
        StaticRoute["/static (Starlette StaticFiles Handler)"]
        AuthMiddleware["Session Extraction Middleware (Cookie: hospital_session)"]
        RBACGuard["Role Dependency Injector (require_roles)"]
    end

    subgraph RouterLayer["Application Routing & Controller Subsystem"]
        AuthCtrl["auth_routes: /login, /logout"]
        AdminCtrl["admin_routes: /admin (Beds, Staff, Intake, Pharmacy)"]
        DoctorCtrl["doctor_routes: /doctor, /doctor/icu (Chart, ICU, Vitals)"]
        PatientCtrl["patient_routes: /patient (De-identified Portal)"]
        ApiCtrl["api_routes: /api (REST JSON Endpoints)"]
    end

    subgraph ServiceLayer["Domain Logic & Business Services"]
        BedFSM["Bed State Transition Engine (FSM)"]
        ICUService["ICU Hemodynamics & Ventilator Telemetry"]
        RosterService["Room-Shift Nurse Assignment Service"]
        PharmService["Pharmacy Stock & Administration Audit"]
        DiagService["ICD-10 Diagnostic Classification Engine"]
        RecoveryEngine["Recovery Progression & Vital Trends Calculator"]
    end

    subgraph StorageLayer["Persistence & Compliance Engine"]
        DBEngine[("SQLite3 Database Core (PRAGMA foreign_keys = ON)")]
        WAL["Write-Ahead Logging / Threadpool Offload"]
        AuditLogStore[("Security Audit Trail (Immutable)")]
    end

    Browser --> StaticRoute
    Browser --> AuthMiddleware
    AuthMiddleware --> RBACGuard
    RBACGuard --> RouterLayer

    RouterLayer --> ServiceLayer
    ServiceLayer --> DBEngine
    DBEngine --> WAL
    ServiceLayer --> AuditLogStore
```

---

## 2. Technical Stack Specification

| Component | Technology | Version | Purpose / Architectural Role |
|---|---|---|---|
| **Runtime Environment** | CPython | 3.12.10+ | Asynchronous event loop, union typing (`X \| None`), pattern matching |
| **Web / ASGI Framework** | FastAPI / Starlette | 0.115+ / 1.10+ | ASGI interface, dependency injection system, OpenAPI schema generation |
| **HTTP Server Engine** | Uvicorn | 0.30+ | Non-blocking asynchronous event loop, concurrent request processing |
| **Relational Database** | SQLite3 | 3.45+ | ACID transaction compliance, Foreign Key enforcement, local persistence |
| **Template Engine** | Jinja2 | 3.1.6+ | Server-side template compilation, HTML context sanitization |
| **Style Framework** | Tailwind CSS | 3.4+ (CDN) | Responsive medical interface styling, semantic acuity badges |
| **Static Code Analyzer** | Ruff | 0.17+ | PEP 8 linter, import sorting, Python 3.12 syntax verification |
| **Test Engine** | Pytest | 9.2+ | Domain validation, security assertions, state transition testing |

---

## 3. Database Schema & Relational Entity Model

The relational architecture ensures referential integrity via SQLite foreign key constraints:

```mermaid
erDiagram
    STAFF ||--o{ ROOM_NURSE_ASSIGNMENTS : "assigned to room"
    ROOMS ||--o{ ROOM_NURSE_ASSIGNMENTS : "scheduled shift"
    ROOMS ||--o{ BEDS : "contains"
    BEDS ||--o| PATIENTS : "allocates"
    STAFF ||--o{ PATIENTS : "primary attending"
    STAFF ||--o{ PATIENTS : "icu incharge"
    PATIENTS ||--o{ DIAGNOSES : "clinical diagnoses"
    STAFF ||--o{ DIAGNOSES : "diagnosed by"
    MEDICINES ||--o{ PRESCRIPTIONS : "catalog item"
    PATIENTS ||--o{ PRESCRIPTIONS : "ordered for"
    STAFF ||--o{ PRESCRIPTIONS : "prescribed by"
    PRESCRIPTIONS ||--o{ MEDICINE_ADMINISTRATIONS : "administered"
    STAFF ||--o{ MEDICINE_ADMINISTRATIONS : "administered by nurse"
    PATIENTS ||--o{ RECOVERY_STATUS_LOGS : "historical telemetry"
    USERS ||--o| STAFF : "staff login link"
    USERS ||--o| PATIENTS : "patient login link"

    PATIENTS {
        int id PK
        string patient_code UK "De-identified: PAT-YYYY-NNN"
        string age_group "18-29, 30-45, 46-60, 61-75, 75+"
        string biological_sex "Male, Female, Other"
        string blood_group "O+, A+, B+, AB+, etc."
        timestamp admission_date
        timestamp discharge_date
        string admission_type
        int primary_doctor_id FK
        int icu_doctor_id FK
        int assigned_room_id FK
        int assigned_bed_id FK
        string current_recovery_status
        int recovery_score "0 - 100"
        int is_icu "0 or 1"
        int ventilator_support "0 or 1"
    }

    BEDS {
        int id PK
        string bed_number UK
        int room_id FK
        string bed_type
        string status "Vacant, Occupied, Sanitizing, Reserved"
        int current_patient_id
        timestamp last_sanitized
    }

    ROOM_NURSE_ASSIGNMENTS {
        int id PK
        int room_id FK
        int nurse_id FK
        string shift "Day, Evening, Night"
        date assigned_date
        string status "Active, Reassigned"
        string notes
    }

    PRESCRIPTIONS {
        int id PK
        int patient_id FK
        int doctor_id FK
        int medicine_id FK
        string dosage
        string frequency
        string route
        date start_date
        date end_date
        string status "Active, Completed, Discontinued"
    }

    RECOVERY_STATUS_LOGS {
        int id PK
        int patient_id FK
        int recorded_by_staff_id FK
        string status
        int recovery_score "0 - 100"
        int heart_rate "bpm"
        int systolic_bp "mmHg"
        int diastolic_bp "mmHg"
        int spo2_percent "%"
        real temperature_c "Celsius"
        int respiratory_rate "/min"
        string consciousness_level
        timestamp recorded_at
    }
```

---

## 4. Finite State Machines (FSM)

### A. Hospital Bed State Machine

```mermaid
stateDiagram-v2
    [*] --> Vacant : Facility Init / Registration
    Vacant --> Occupied : Patient Admission / Bed Allocation
    Occupied --> Sanitizing : Patient Discharge / Transfer
    Sanitizing --> Vacant : Terminal Disinfection & Cleaning Verified
    Vacant --> Reserved : Advance Clinical Booking
    Reserved --> Occupied : Patient Ingress Complete
    Reserved --> Vacant : Booking Canceled / Expired
```

### B. Patient Acuity & Recovery Trajectory FSM

```mermaid
stateDiagram-v2
    [*] --> Critical : Emergency ICU Ingress (Shock / ARDS)
    [*] --> Guarded : Standard Ward Inpatient Admission
    Critical --> Intensive_Monitoring : Hemodynamic Stabilization (Vasopressor Titrated)
    Intensive_Monitoring --> Guarded : Extubation / Ventilator Weaning Complete
    Guarded --> Stable : Normalizing Vitals / Ambulation Initiated
    Stable --> Improving : Parenteral-to-Oral Medication Switch
    Improving --> Discharge_Ready : Normal Lungs, Afebrile 48h, Score >= 90%
    Discharge_Ready --> Discharged : Formal Discharge (Bed Released to Sanitizing)
    Discharged --> [*]
```

---

## 5. Security & Cryptographic Specifications

### A. HIPAA Safe Harbor De-Identification (§164.514(b)(2))
MedSecure implements systematic elimination of all 18 HIPAA Safe Harbor identifiers:
1. **Names**: Excluded. Synthetic random alphanumeric tokens assigned (`PAT-2026-101`).
2. **Geographic subdivisions**: Excluded. No addresses, cities, zip codes, or coordinates.
3. **Dates**: Individual dates of birth excluded; aggregated into statistical non-identifying brackets: `18-29`, `30-45`, `46-60`, `61-75`, `75+`.
4. **Contact Details**: Telephone, fax, and personal email addresses are not captured in the schema.
5. **Government Identifiers**: Social Security Numbers (SSN), Medical Record Numbers (MRN), national insurance IDs, and driver's license numbers are prohibited.

### B. Cryptographic Storage & Session Serialization
- **Key Derivation Function (KDF)**: `hashlib.pbkdf2_hmac` using `SHA-256`, `100,000` iterations, and `16 bytes` of cryptographically random salt generated via `secrets.token_hex(16)`.
- **Timing-Attack Resistance**: Verification utilizes `secrets.compare_digest` / `hmac.compare_digest` to ensure constant-time string comparison, mitigating side-channel timing attacks.
- **Session Token Serialization**:
  ```text
  Token = Base64URL(JSON_Payload) + "." + HMAC_SHA256(SecretKey, Base64URL(JSON_Payload))
  ```
- **Cookie Security Directives**:
  - `HttpOnly`: Strictly prevents Document Object Model (DOM) JavaScript reflection, neutralizing Cross-Site Scripting (XSS) token exfiltration.
  - `SameSite=Lax`: Restricts top-level cross-origin request transmission, neutralizing Cross-Site Request Forgery (CSRF).
  - `Max-Age=86400`: Deterministic session expiration after 24 hours.

---

## 6. REST API Reference

Automated interactive documentation is served at `/docs` (Swagger OpenAPI 3.0) and `/redoc`.

| Method | Endpoint | Ingress Role | Description | Response Schema |
|---|---|---|---|---|
| `GET` | `/api/stats` | Any Auth | Global operational counts | `{vacant_beds: int, occupied_beds: int, active_patients: int, icu_patients: int}` |
| `GET` | `/api/beds/vacant` | Any Auth | List all currently available beds | `{vacant_beds: List[Bed], count: int}` |
| `GET` | `/api/patients/{id}/recovery-history` | Clinical | Longitudinal vital signs telemetry | `{patient_id: int, history: List[VitalsLog]}` |
| `GET` | `/api/medicines/inventory` | Clinical | Pharmacy catalog with stock counts | `{medicines: List[Medicine]}` |
| `POST` | `/admin/beds/status` | `admin` | Update bed state machine status | `HTTP 303 Redirect` |
| `POST` | `/admin/beds/allocate` | `admin` | Assign unassigned inpatient to bed | `HTTP 303 Redirect` |
| `POST` | `/admin/room-nurses/assign` | `admin` | Bind nurse to room for shift | `HTTP 303 Redirect` |
| `POST` | `/admin/patients/intake` | `admin` | Admit patient & generate credentials | `HTTP 303 Redirect` |
| `POST` | `/admin/patients/discharge` | `admin` | Discharge patient & flag bed Sanitizing | `HTTP 303 Redirect` |
| `POST` | `/doctor/patient/{id}/diagnosis` | `doctor` | Record diagnosis with ICD-10 code | `HTTP 303 Redirect` |
| `POST` | `/doctor/patient/{id}/prescribe` | `doctor` | Order prescription & decrement stock | `HTTP 303 Redirect` |
| `POST` | `/doctor/patient/{id}/recovery` | `doctor`, `nurse` | Record vital signs & recovery score | `HTTP 303 Redirect` |
| `POST` | `/doctor/patient/{id}/administer-medicine` | `nurse` | Log confirmed dose administration | `HTTP 303 Redirect` |

---

## 7. Verification & Automated Test Suite

MedSecure includes a 10-point automated test suite running against an active database session.

### Execution Command
```powershell
python -m pytest tests/test_hospital.py -v
```

### Benchmark Output
```text
tests/test_hospital.py::test_01_schema_zero_pii_compliance PASSED        [ 10%]
tests/test_hospital.py::test_02_password_hashing_and_verification PASSED [ 20%]
tests/test_hospital.py::test_03_tamper_proof_session_tokens PASSED       [ 30%]
tests/test_hospital.py::test_04_user_authentication_and_roles PASSED     [ 40%]
tests/test_hospital.py::test_05_vacant_bed_management PASSED             [ 50%]
tests/test_hospital.py::test_06_doctor_for_icu_management PASSED         [ 60%]
tests/test_hospital.py::test_07_per_room_nurse_management PASSED         [ 70%]
tests/test_hospital.py::test_08_medicine_prescriptions_and_administration PASSED [ 80%]
tests/test_hospital.py::test_09_diagnoses_management PASSED              [ 90%]
tests/test_hospital.py::test_10_recovery_status_progression PASSED       [100%]

============================= 10 passed in 1.00s ==============================
```

---

## 8. Setup & Execution

### 1. Requirements
- Python 3.12.0 or higher.
- `pip` package manager.

### 2. Dependency Installation
```powershell
pip install -r requirements.txt
```

### 3. Application Startup
```powershell
python run.py
```
- Ingress Portal: `http://127.0.0.1:8000`
- Swagger UI Documentation: `http://127.0.0.1:8000/docs`
- ReDoc Documentation: `http://127.0.0.1:8000/redoc`

---

## 9. License

This project is licensed under the [MIT License](LICENSE) - see the LICENSE file for details. Copyright (c) 2026 sunnyrai2dec.
