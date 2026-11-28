# MedSecure Hospital & Clinical Management Portal

A secure, full-stack hospital clinical and administrative management web application built with **Python 3.12+**, **FastAPI**, **SQLite**, and **Tailwind CSS**.

---

## 📖 Project Overview

### What is MedSecure?
In modern healthcare facilities, managing hospital capacity, intensive care units (ICU), specialized nursing rosters, medicine schedules, and patient recovery often involves disjointed systems that risk patient privacy. 

**MedSecure** is an all-in-one clinical management portal engineered around two core principles:
1. **Total Patient Privacy (Zero Personal Data)**: Patients are managed without storing any personally identifiable information (PII). No real names, phone numbers, home addresses, or national identity numbers (SSNs) ever enter the system. Patients are identified exclusively by anonymous codes (such as `PAT-2026-101`), protected by HIPAA Safe Harbor de-identification standards.
2. **Unified Relational Data Mapping**: Every clinical activity—bed assignment, ICU doctor supervision, dedicated room nurse shift roster, ICD-10 diagnosis, medication administration, and vital signs monitoring—is interconnected directly to the patient's record.

The system provides **three segregated portals** tailored for **Inpatients**, **Doctors & Nurses (including ICU specialists)**, and **Hospital Administrators**, protected by cryptographic authentication and role-based access control (RBAC).

---

## 🏛️ Architecture Design

MedSecure uses a modular, layered architecture designed for speed, security, and clean separation of concerns.

### 1. High-Level System Architecture

```mermaid
flowchart TD
    subgraph Clients["Three Distinct User Portals"]
        PatClient["Patient Portal (pat_*)<br/>Read-only Recovery & Medications"]
        DocClient["Doctor & ICU Portal (doc_*)<br/>Clinical Charting & Ventilator Monitoring"]
        NrsClient["Room Nurse Console (nurse_*)<br/>Room Shifts & Dose Administrations"]
        AdmClient["Admin Command Center (admin)<br/>Beds, Staff, Intake & Pharmacy Stock"]
    end

    subgraph SecurityGateway["Authentication & Security Gateway"]
        AuthMiddleware["FastAPI Session Middleware"]
        HMACVerifier["HMAC-SHA256 Token Signature & Expiry Check"]
        RBAC["Role-Based Access Control (RBAC) Enforcer"]
    end

    subgraph CoreRouters["FastAPI Application Routers"]
        AuthRouter["/login, /logout (auth_routes)"]
        AdminRouter["/admin (admin_routes)"]
        DocRouter["/doctor, /doctor/icu (doctor_routes)"]
        PatRouter["/patient (patient_routes)"]
        ApiRouter["/api (api_routes)"]
    end

    subgraph DomainEngines["Clinical & Operational Engines"]
        BedEngine["Vacant Bed Management Matrix"]
        ICUEngine["ICU Doctor & Ventilator Vitals Engine"]
        NurseEngine["Per-Room Nurse Scheduling Engine"]
        PharmacyEngine["Medicine Stock & Dose Administration"]
        DiagnosisEngine["ICD-10 Clinical Diagnostics Engine"]
        RecoveryEngine["Recovery Progression & Score Engine (0-100%)"]
    end

    subgraph Persistence["Storage & Compliance"]
        DB[("SQLite Database (hospital.db)")]
        AuditStore[("Security Audit Trail Log")]
    end

    PatClient --> AuthMiddleware
    DocClient --> AuthMiddleware
    NrsClient --> AuthMiddleware
    AdmClient --> AuthMiddleware

    AuthMiddleware --> HMACVerifier --> RBAC
    RBAC --> CoreRouters

    AdminRouter --> BedEngine
    AdminRouter --> NurseEngine
    AdminRouter --> PharmacyEngine

    DocRouter --> ICUEngine
    DocRouter --> DiagnosisEngine
    DocRouter --> PharmacyEngine
    DocRouter --> RecoveryEngine

    PatRouter --> RecoveryEngine
    PatRouter --> PharmacyEngine
    PatRouter --> DiagnosisEngine

    DomainEngines --> DB
    SecurityGateway --> AuditStore
```

---

### 2. Relational Patient Data Mapping

In MedSecure, the **Patient Record** acts as the central relational hub. Nothing exists in isolation:

```mermaid
flowchart LR
    Patient["De-Identified Patient<br/>(PAT-2026-101)<br/>Age Group &bull; Sex &bull; Blood Group"]

    Bed["Bed & Room Allocation<br/>&bull; Room Number (Floor)<br/>&bull; Bed Type (ICU/Ward)<br/>&bull; Status (Occupied)"]
    CareTeam["Assigned Care Team<br/>&bull; Primary Attending Doctor<br/>&bull; Dedicated ICU Specialist<br/>&bull; On-Duty Room Nurse"]
    Diagnoses["Clinical Diagnoses<br/>&bull; ICD-10 Classification<br/>&bull; Symptoms & Severity<br/>&bull; Diagnostic Workup"]
    Prescriptions["Prescriptions<br/>&bull; Generic Medicine<br/>&bull; Dosage & Timing<br/>&bull; Route & Special Notes"]
    AdminLogs["Dose Administrations<br/>&bull; Nurse Verification<br/>&bull; Timestamped Log<br/>&bull; Patient Tolerability"]
    Vitals["Recovery History<br/>&bull; Recovery Score (0-100%)<br/>&bull; HR, BP, SpO2, Temp, RR<br/>&bull; Consciousness Level"]

    Patient --> Bed
    Patient --> CareTeam
    Patient --> Diagnoses
    Patient --> Prescriptions
    Prescriptions --> AdminLogs
    Patient --> Vitals
```

---

### 3. Authentication & Session Journey

```mermaid
sequenceDiagram
    autonumber
    actor User as Doctor / Nurse / Patient / Admin
    participant Gateway as FastAPI Router
    participant Auth as Auth Security Module
    participant DB as SQLite DB
    participant Audit as Audit Logger

    User->>Gateway: POST /login (username, password, portal_type)
    Gateway->>DB: Query user by lowercase username
    DB-->>Gateway: Return hashed password & user role
    Gateway->>Auth: verify_password(stored_hash, plain_password)
    alt Password Valid & Role Matches Portal Tab
        Auth-->>Gateway: OK
        Gateway->>Auth: create_session_token(user_id, role, staff_id/patient_id)
        Auth-->>Gateway: Cryptographic HMAC-SHA256 Token
        Gateway->>Audit: Log LOGIN_SUCCESS with timestamp & IP
        Gateway-->>User: Set-Cookie: hospital_session (HttpOnly, SameSite=Lax, 24h Expiry)
        Gateway-->>User: HTTP 303 Redirect to permitted dashboard
    else Invalid Credentials or Role Mismatch
        Gateway->>Audit: Log LOGIN_FAILED with username & IP
        Gateway-->>User: HTTP 400 Bad Request + Clarification notice
    end
```

---

## ⚙️ How This Project Works (In Plain English)

Here is a step-by-step walkthrough of how hospital operations, clinical teams, and patients interact with MedSecure in a real hospital workflow:

### Step 1: Patient Admission & Anonymous Intake
1. An administrator opens the **Admin Console** at `/admin/patients`.
2. To preserve privacy, the admin enters only non-identifying demographics: **Age Bracket** (e.g. `46-60`), **Biological Sex** (`Male`), and **Blood Group** (`O+`).
3. The admin selects an available **Vacant Bed** (e.g. `BED-ICU-101A` in `Room ICU-101`) and assigns an **Attending Doctor**.
4. Upon clicking "Admit Patient", the system automatically:
   - Generates an anonymous **Patient Code** (e.g. `PAT-2026-101`).
   - Marks the chosen bed as **Occupied** in real-time.
   - Generates secure patient portal login credentials (username: `pat_101`, password: `Patient@101`).
   - Creates a baseline vitals log and an admission observation record.

---

### Step 2: Per-Room Nurse Scheduling & Rostering
1. Hospital floors are divided into rooms. An administrator visits `/admin/room-nurses`.
2. The administrator assigns a specialized nurse to a specific room for a designated shift:
   - Example: Nurse `NRS-ICU-01` is assigned to `Room ICU-101` for the **Day Shift (08:00 - 16:00)**.
3. When that nurse logs in, their dashboard automatically filters to show only patients residing in their assigned rooms.

---

### Step 3: Clinical Care & ICD-10 Diagnoses
1. The attending physician logs into the **Doctor Portal** at `/doctor`.
2. The doctor selects patient `PAT-2026-101` to open their full clinical chart.
3. The doctor clicks **"Add Diagnosis"** and records:
   - Diagnosis Title: *Acute Respiratory Distress Syndrome (ARDS)*
   - ICD-10 Code: `J80`
   - Clinical Category: *Pulmonology*
   - Acuity: *Critical*
   - Symptoms, diagnostic workup tests (e.g., Arterial Blood Gas, Chest CT), and clinical notes.
4. The diagnosis appears immediately in the patient's medical record.

---

### Step 4: Doctor for ICU Management (Critical Care)
1. ICU physicians access the specialized console at `/doctor/icu`.
2. The console displays a live matrix of all high-acuity patients:
   - **Mechanical Ventilation Status**: Flagged as *Active Ventilator* or *Spontaneous Breathing*.
   - **Hemodynamic Vitals**: Heart Rate (bpm), Arterial Blood Pressure (mmHg), Oxygen Saturation (SpO2 %), Temperature (°C), Respiratory Rate, and Sensorium/Consciousness Level (Alert, Voice Responsive, Pain Responsive, Sedated).
   - **Real-Time ICU Bed Counters**: Shows remaining vacant ICU beds with ventilator capability.
3. ICU intensivists can record round notes and adjust clinical target ranges directly from this view.

---

### Step 5: Pharmacy Inventory & Medication Administration
1. In the patient's chart, the doctor clicks **"Prescribe Medicine"**.
2. The doctor selects a medication from pharmacy stock (e.g. *Meropenem 1g IV*), enters the dosage, frequency (*Every 8 Hours*), route (*IV*), and special instructions for the nursing team.
3. The system automatically decrements pharmacy inventory by 1 and alerts if stock dips below the safety threshold.
4. When the scheduled dose is due, the assigned room nurse visits the patient, administers the medication, and clicks **"Log Dose Administered"** in the chart.
5. The dose is permanently logged with the nurse's badge and timestamp.

---

### Step 6: Patient Recovery Progression Tracking
1. During daily rounds, the clinical team assesses patient progress and clicks **"Update Recovery & Vitals"**.
2. The physician enters new vitals and updates the **Recovery Score** (0% to 100%) and acuity state (`Critical` &rarr; `Intensive Monitoring` &rarr; `Guarded` &rarr; `Stable` &rarr; `Improving` &rarr; `Discharge Ready`).
3. The system logs this in the historical recovery timeline, allowing clinicians to review vital signs trends over time.

---

### Step 7: Patient Discharge & Terminal Bed Sanitization
1. When a patient reaches `Discharge Ready` (e.g. recovery score > 90%), the administrator clicks **"Discharge"**.
2. The patient's status transitions to `Discharged`.
3. The patient's assigned bed is **automatically marked as `Sanitizing`** (amber warning).
4. Maintenance and cleaning staff sanitize the bed. Once complete, the bed status is toggled to **`Vacant`** (emerald green), making it available for the next admission.

---

### Step 8: The Inpatient's Perspective (Patient Portal)
1. Patients receive a card with their Patient Code and access PIN upon admission.
2. Logging in at `/patient` displays an intuitive, jargon-free health summary:
   - **Recovery Progress Gauge**: A visual progress bar showing their recovery score percentage and status.
   - **Care Team Directory**: Names and titles of their Attending Doctor, ICU Specialist, and the Dedicated Nurse currently on-duty in their room.
   - **Hospital Location**: Their assigned room number, floor, and bed identifier.
   - **Medication Schedule**: Clear schedule of what medicines they are taking, why, and confirmation of recent doses given.
   - **Diagnosis Overview**: Clear summary of clinical findings and progress.

---

## 🔐 Security & Access Control (RBAC)

### 1. Password Protection
Passwords are never saved in plaintext. They are hashed using **PBKDF2-HMAC-SHA256** with **100,000 iterations** and a cryptographically secure 16-byte random salt generated via Python's `secrets` module.

### 2. Tamper-Proof Sessions
Sessions use signed HMAC-SHA256 tokens stored in secure cookies:
- **`HttpOnly`**: JavaScript cannot read the cookie, eliminating token theft via XSS.
- **`SameSite=Lax`**: Protects against cross-site request forgery (CSRF).
- **24-Hour Expiration**: Tokens expire automatically after 86,400 seconds.

### 3. Role Permissions Matrix

| Resource / Action | Patient | Doctor | Nurse | Admin |
|---|:---:|:---:|:---:|:---:|
| View Personal Recovery & Schedule (`/patient`) | ✅ | ❌ | ❌ | ❌ |
| View Clinical Care Dashboard (`/doctor`) | ❌ | ✅ | ✅ | ❌ |
| Doctor for ICU Management Console (`/doctor/icu`) | ❌ | ✅ | ❌ | ❌ |
| Author Clinical Diagnoses (`/doctor/patient/*/diagnosis`) | ❌ | ✅ | ❌ | ❌ |
| Prescribe Medications (`/doctor/patient/*/prescribe`) | ❌ | ✅ | ❌ | ❌ |
| Log Nurse Dose Administration (`/doctor/patient/*/administer`) | ❌ | ✅ | ✅ | ❌ |
| Bed Matrix & Allocation (`/admin/beds`) | ❌ | ❌ | ❌ | ✅ |
| Staff Directory & Rostering (`/admin/staff`) | ❌ | ❌ | ❌ | ✅ |
| Per-Room Nurse Assignments (`/admin/room-nurses`) | ❌ | ❌ | ❌ | ✅ |
| Patient Intake & Discharge (`/admin/patients`) | ❌ | ❌ | ❌ | ✅ |
| Pharmacy Inventory Control (`/admin/medicines`) | ❌ | ❌ | ❌ | ✅ |

---

## 🔑 Default Pre-Configured Test Accounts

The login interface at `/login` includes **one-click autofill buttons** to immediately test each role:

| Portal Role | Username | Password | Role Details |
|---|---|---|---|
| **Patient (ICU)** | `pat_101` | `Patient@101` | Patient `PAT-2026-101` (ICU Bed 101A, Critical ARDS, Ventilator) |
| **Patient (Ward)** | `pat_201` | `Patient@201` | Patient `PAT-2026-201` (Ward 201, Stable, Post-NSTEMI) |
| **Doctor (ICU Lead)** | `doc_icu01` | `Doctor@2026` | Dr. Intensivist-Alpha (Full ICU Control & Round Notes) |
| **Doctor (Ward)** | `doc_card01` | `Doctor@2026` | Dr. Cardiologist-Gamma (Cardiology Ward Attending) |
| **Nurse (ICU)** | `nurse_icu01` | `Nurse@2026` | Nurse Specialist (Assigned to Room ICU-101) |
| **Nurse (Ward)** | `nurse_ward01` | `Nurse@2026` | Charge Nurse (Assigned to Room Ward-201) |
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
│   ├── test_hospital.py        # Pytest test suite (10 automated tests, 1.00s runtime)
│   └── test_hospital_direct.py # Standalone direct domain test runner (9 domain modules)
├── requirements.txt            # Python dependencies
├── run.py                      # Application launcher script
└── README.md                   # Complete software documentation
```

---

## 🚀 Setup & Execution Guide

### 1. Requirements
- Python 3.12 or higher.

### 2. Installation
Install the required packages:
```powershell
pip install -r requirements.txt
```

### 3. Start the Portal
Launch the application server:
```powershell
python run.py
```

### 4. Access the Portals in Your Browser
- **Hospital Web Portal**: [http://127.0.0.1:8000](http://127.0.0.1:8000)
- **Interactive OpenAPI / Swagger Documentation**: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- **Alternative ReDoc API Documentation**: [http://127.0.0.1:8000/redoc](http://127.0.0.1:8000/redoc)

### 5. Running Automated Tests
Run the test suite:
```powershell
# Run with Pytest (10 tests in 1.00s)
python -m pytest tests/test_hospital.py -v

# Run Standalone Domain Suite
python tests/test_hospital_direct.py
```
