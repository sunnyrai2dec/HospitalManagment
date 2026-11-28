# MedSecure Hospital Portal - System Architecture

## 1. High-Level System Architecture

```mermaid
flowchart TD
    subgraph Clients["Portals & User Roles"]
        PatClient["Patient Portal (pat_*)"]
        DocClient["Doctor & ICU Portal (doc_*)"]
        NrsClient["Room Nurse Console (nurse_*)"]
        AdmClient["Admin Console (admin)"]
    end

    subgraph SecurityGateway["Authentication & Authorization Gateway"]
        AuthMiddleware["FastAPI Session Middleware"]
        HMACVerifier["HMAC-SHA256 Signature & Expiration"]
        RBAC["Role-Based Access Control (RBAC)"]
    end

    subgraph CoreRouters["FastAPI Application Core"]
        AuthRouter["/login, /logout (auth_routes)"]
        AdminRouter["/admin (admin_routes)"]
        DocRouter["/doctor, /doctor/icu (doctor_routes)"]
        PatRouter["/patient (patient_routes)"]
        ApiRouter["/api (api_routes)"]
    end

    subgraph DomainModules["Clinical & Operational Modules"]
        BedMgmt["Vacant Bed Management Matrix"]
        ICUMgmt["ICU Doctor & Vitals Engine"]
        NurseMgmt["Per-Room Nurse Scheduling"]
        PharmacyMgmt["Medicine Stock & Administration"]
        DiagnosisMgmt["ICD-10 Clinical Diagnostics"]
        RecoveryMgmt["Recovery Progression & Score"]
    end

    subgraph Persistence["Storage & Database (Zero-PII)"]
        DB[("SQLite Database (hospital.db)")]
        AuditStore[("Audit Trail Log")]
    end

    PatClient --> AuthMiddleware
    DocClient --> AuthMiddleware
    NrsClient --> AuthMiddleware
    AdmClient --> AuthMiddleware

    AuthMiddleware --> HMACVerifier --> RBAC
    RBAC --> CoreRouters

    AdminRouter --> BedMgmt
    AdminRouter --> NurseMgmt
    AdminRouter --> PharmacyMgmt

    DocRouter --> ICUMgmt
    DocRouter --> DiagnosisMgmt
    DocRouter --> PharmacyMgmt
    DocRouter --> RecoveryMgmt

    PatRouter --> RecoveryMgmt
    PatRouter --> PharmacyMgmt
    PatRouter --> DiagnosisMgmt

    DomainModules --> DB
    SecurityGateway --> AuditStore
```

---

## 2. Clinical Data Flow & Patient Mapping

```mermaid
flowchart LR
    Patient["De-Identified Patient<br/>(PAT-2026-XXX)"]

    Bed["Bed Allocation<br/>(Room, Bed Type, Floor)"]
    CareTeam["Care Team<br/>(Attending Doctor, ICU Doctor, Room Nurse)"]
    Diagnoses["Diagnoses<br/>(ICD-10 Codes, Symptoms, Tests)"]
    Prescriptions["Prescriptions<br/>(Medicine, Dosage, Frequency)"]
    AdminLogs["Administration Logs<br/>(Nurse Dose Log, Remarks)"]
    Vitals["Recovery History<br/>(Vitals, Sensorium, Score %)"]

    Patient --> Bed
    Patient --> CareTeam
    Patient --> Diagnoses
    Patient --> Prescriptions
    Prescriptions --> AdminLogs
    Patient --> Vitals
```

---

## 3. Authentication & Session Verification Flow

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
    Gateway->>Auth: verify_password(hash, plain)
    alt Password Valid & Role Matches Portal
        Auth-->>Gateway: OK
        Gateway->>Auth: create_session_token(user_id, role, staff_id/patient_id)
        Auth-->>Gateway: Signed HMAC-SHA256 Token
        Gateway->>Audit: log_audit_trail('LOGIN_SUCCESS')
        Gateway-->>User: Set-Cookie: hospital_session (HttpOnly, SameSite=Lax)
    else Invalid Password or Role Mismatch
        Gateway->>Audit: log_audit_trail('LOGIN_FAILED')
        Gateway-->>User: HTTP 400 + Rejection Notice
    end
```
