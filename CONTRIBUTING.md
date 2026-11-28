# Coding Standards & Contribution Guidelines

## 1. Coding Standards

- **Language Standard**: Python 3.12+
- **Style Guide**: Strict adherence to **PEP 8**.
- **Static Analysis & Formatting**: Enforced via **Ruff**:
  ```powershell
  # Format code
  ruff format app/ tests/

  # Check code quality and style rules
  ruff check app/ tests/
  ```
- **Type Annotations**: Modern Python 3.12 union types (e.g., `str | None` instead of `Optional[str]`, `dict[str, Any]` instead of `typing.Dict`).
- **Naming Conventions**:
  - Variables & functions: `snake_case` (e.g. `get_vacant_beds()`, `patient_code`)
  - Classes: `PascalCase` (e.g. `FastAPI`, `Jinja2Templates`)
  - Constants: `UPPER_SNAKE_CASE` (e.g. `SESSION_COOKIE_NAME`, `DB_PATH`)

---

## 2. Version Control Discipline

- **Branching Strategy**:
  - `main`: Production-ready release branch.
  - `feature/<name>`: New feature branches.
  - `fix/<name>`: Bug fix branches.
- **Commit Format**: Conventional Commits standard:
  - `feat: add per-room nurse allocation modal`
  - `fix: correct Starlette 1.10.0 TemplateResponse signature`
  - `test: add direct domain integration test suite`
  - `docs: update system architecture and security guides`

---

## 3. Testing Requirements

- Every new router endpoint must include automated test coverage.
- To execute the test suite:
  ```powershell
  python tests/test_hospital_direct.py
  ```
- Target code coverage is **>= 85%**.
