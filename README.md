# MedSecure Hospital & Clinical Management Portal

A secure, full-stack hospital clinical and administrative management portal built with **Python 3.12+**, **FastAPI**, **SQLite**, and **Tailwind CSS**.

---

## Key Core Features

### 1. Zero Personal Data (Strict De-Identification)
- Complies with HIPAA Safe Harbor de-identification principles.
- Patients are exclusively identified by random alphanumeric codes (e.g. `PAT-2026-101`).
- No names, phone numbers, home addresses, or national identity numbers (SSNs) are collected or stored.
- Demographics restricted to non-identifying ranges: Age Bracket (e.g., `46-60`), Biological Sex, and Blood Group.

### 2. Tight Relational Patient Data Mapping
- Everything links directly to the patient's record:
  - **Bed & Room Allocation** (ICU beds, Ventilator status, General Ward, Semi-Private, Isolation).
  - **Care Team Mapping** (Attending Doctor, ICU Doctor in-charge, and Dedicated Room Nurse).
  - **Diagnoses History** (ICD-10 classification, symptoms, severity, diagnostic workup).
  - **Medications & Prescriptions** (Generic name, dosage, frequency, route, special nurse instructions, administration timestamps).
  - **Recovery Progression & Hemodynamics** (Timeline of recovery scores 0-100%, Heart Rate, Blood Pressure, SpO2, Temperature, Respiratory Rate, Sensorium).

### 3. Vacant Bed Management
- Real-time bed occupancy grid across floors and room categories.
- Bed status transitions: `Vacant`, `Occupied`, `Sanitizing`, `Reserved`.
- Instant one-click bed assignment for incoming admissions and automatic sanitization flagging upon discharge.

### 4. Staff Directory & Scheduling
- Roles for Doctors, ICU Specialists, Specialized Nurses, and Operations Administrators.
- Shift assignments (Day, Evening, Night) and on-duty status tracking.

### 5. Dedicated Doctor for ICU Management
- Specialized ICU console monitoring high-acuity patients.
- Mechanical ventilation support tracking (Active Ventilator / Spontaneous Breathing).
- Live vital metrics (MAP/BP, HR, SpO2 %, Temp, Resp rate, Consciousness level).
- Real-time ICU vacant bed availability counters.

### 6. Per-Room Nurse Management
- Granular room nurse roster assigning dedicated nurses per room/ward per shift.
- Nurse-specific portal displays only patients residing in their assigned rooms.
- Nurse medicine administration verification with dose logging.

### 7. Multi-Portal Authentication & Authorization (RBAC)
- 3 distinct portals with role segregation:
  - **Patient Portal**: Read-only personal recovery gauge, assigned room & bed, care team, active prescriptions, diagnoses, and vital history.
  - **Doctor & Nurse / ICU Portal**: Clinical charting, diagnosis authoring, prescription writing, recovery score logging, and ICU round notes.
  - **Admin Section**: Bed census, staff registry, patient intake & discharge, pharmacy stock inventory, and security audit logs.
- Signed, tamper-proof HMAC-SHA256 session cookies with expiration and PBKDF2-HMAC-SHA256 password hashing.

---

## Default Sample Test Accounts

| Portal | Username | Password | Details |
|---|---|---|---|
| **Patient (ICU)** | `pat_101` | `Patient@101` | Patient `PAT-2026-101` (ICU Bed 101A, Critical ARDS, Ventilator) |
| **Patient (Ward)** | `pat_201` | `Patient@201` | Patient `PAT-2026-201` (Ward 201, Stable, Post-NSTEMI) |
| **Doctor (ICU Lead)** | `doc_icu01` | `Doctor@2026` | Dr. Intensivist-Alpha (Full ICU Control) |
| **Doctor (Ward)** | `doc_card01` | `Doctor@2026` | Dr. Cardiologist-Gamma |
| **Nurse (ICU)** | `nurse_icu01` | `Nurse@2026` | Nurse Specialist (Assigned to ICU-101) |
| **Nurse (Ward)** | `nurse_ward01` | `Nurse@2026` | Charge Nurse (Assigned to Ward-201) |
| **Administrator** | `admin` | `Admin@Hospital2026` | Full Operational Control & Intake |

---

## How to Run

1. Ensure dependencies are installed:
   ```bash
   pip install -r requirements.txt
   ```

2. Start the application:
   ```bash
   python run.py
   ```

3. Open your browser at:
   [http://127.0.0.1:8000](http://127.0.0.1:8000)
