# Changelog

All notable changes to the MedSecure Hospital Management Portal are documented here.

## [2.0.0] - 2026-11-28

### Added
- **Zero-PII Patient Data Model**: Compliant with HIPAA Safe Harbor de-identification principles (anonymous patient codes, age categories, biological sex, blood group; no names or contact numbers).
- **Vacant Bed Management**: Real-time matrix tracking `Vacant`, `Occupied`, `Sanitizing`, and `Reserved` bed statuses across ICU, General Ward, Semi-Private, and Isolation units.
- **Doctor for ICU Management Console**: Dedicated high-acuity dashboard displaying mechanical ventilator status, SpO2, MAP/BP, Heart Rate, Respiratory Rate, and consciousness levels.
- **Per-Room Nurse Management Roster**: Dedicated assignment of specialized nurses to specific hospital rooms across Day, Evening, and Night shifts.
- **Pharmacy & Medicine Management**: Inventory tracking with minimum threshold alerts, doctor prescription orders, and nurse administration verification logs.
- **Clinical Diagnoses Management**: Classification of diagnoses with ICD-10 coding, clinical severity, diagnostic tests performed, and physician notes.
- **Patient Recovery Progression**: Recovery score percentage tracking (0-100%) and chronological vital signs timeline.
- **Three Segregated Portals**:
  - Patient Portal (read-only de-identified recovery tracker, care team, prescriptions, and diagnoses).
  - Doctor & Nurse / ICU Portal (clinical charting, ICU monitoring, prescription writing, and recovery logging).
  - Administration Console (bed census, staff registry, patient intake & discharge, pharmacy stock).
- **Authentication & Security Engine**:
  - PBKDF2-HMAC-SHA256 password hashing with 100,000 iterations and unique random salts.
  - HMAC-SHA256 tamper-proof session token signing with 24-hour expiration.
  - Role-Based Access Control (RBAC) middleware.
  - Security audit logging for all critical operations.
- **Automated Test Suite**: 9 core domain tests covering database schema, cryptography, RBAC, bed state transitions, ICU monitoring, nurse rosters, pharmacy stock, diagnoses, and vitals progression.
- **Documentation**: Comprehensive [README.md](README.md), [ARCHITECTURE.md](ARCHITECTURE.md), [SECURITY.md](SECURITY.md), and [CONTRIBUTING.md](CONTRIBUTING.md).
