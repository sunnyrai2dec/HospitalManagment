# Security & Data Privacy Guidelines

MedSecure Hospital Management Portal is engineered to meet strict medical confidentiality, de-identification, and role-based access control guidelines.

---

## 1. Zero Personal Identifiable Information (Zero PII)

To eliminate exposure of confidential personal data and comply with **HIPAA Safe Harbor** de-identification principles (§164.514(b)(2)):

- **No Real Names**: Inpatients are referenced strictly by generated anonymous alphanumeric codes (e.g. `PAT-2026-101`).
- **No Direct Identifiers**: No phone numbers, home addresses, personal email addresses, national identity numbers, social security numbers (SSN), or dates of birth are collected or stored in the database.
- **Aggregated Demographics**: Demographics are restricted to non-identifying categories:
  - Age Bracket (e.g., `18-29`, `30-45`, `46-60`, `61-75`, `75+`)
  - Biological Sex (`Male`, `Female`, `Other`)
  - Blood Group (`O+`, `A+`, `B+`, `AB+`, `O-`, etc.)
- **Professional Aliases for Staff**: Clinical staff are identified by professional titles and role identifiers (e.g. `Dr. Intensivist-Alpha (DOC-ICU-01)`, `Nurse Specialist-01 (NRS-ICU-01)`).

---

## 2. Authentication & Cryptographic Standards

### Password Hashing
- Passwords are never stored in plaintext.
- Stored using **PBKDF2-HMAC-SHA256** with **100,000 iterations** and a unique cryptographically generated 16-byte random salt per user.
- Verification uses timing-attack resistant `secrets.compare_digest`.

### Session Management
- **Token Signing**: Session cookies are signed with an HMAC-SHA256 signature using a configurable secret key (`HOSPITAL_SECRET_KEY`).
- **Tamper Protection**: Any modification to the payload or signature immediately invalidates the token.
- **Expiration Control**: Session tokens carry an explicit UNIX timestamp expiration (24 hours).
- **Cookie Security Flags**:
  - `HttpOnly`: Prevents client-side JavaScript access / XSS token exfiltration.
  - `SameSite=Lax`: Mitigates Cross-Site Request Forgery (CSRF).

---

## 3. Role-Based Access Control (RBAC) Matrix

| Endpoint Route | Patient | Doctor | Nurse | Admin |
|---|:---:|:---:|:---:|:---:|
| `/patient` (Personal Health Portal) | **ALLOW** | Denied | Denied | Denied |
| `/doctor` (Clinical Care Dashboard) | Denied | **ALLOW** | **ALLOW** | Denied |
| `/doctor/icu` (Doctor for ICU Console) | Denied | **ALLOW** | Denied | Denied |
| `/doctor/patient/{id}/*` (Clinical Chart) | Denied | **ALLOW** | **ALLOW** | Denied |
| `/admin/*` (Beds, Staff, Intake, Pharmacy) | Denied | Denied | Denied | **ALLOW** |
| `/api/*` (Internal JSON Endpoints) | Denied | **ALLOW** | **ALLOW** | **ALLOW** |

---

## 4. Security Audit Trail

All critical security, administrative, and clinical actions are logged into the immutable `audit_logs` table:
- `LOGIN_SUCCESS` and `LOGIN_FAILED`
- `UPDATE_BED_STATUS` and `ALLOCATE_BED`
- `INTAKE_PATIENT` and `DISCHARGE_PATIENT`
- `ADD_DIAGNOSIS`
- `PRESCRIBE_MEDICINE` and `ADMINISTER_MEDICINE`
- `UPDATE_RECOVERY`
- Records include User ID, Username, Timestamp, Action, Target Resource, Details, and Client IP.
