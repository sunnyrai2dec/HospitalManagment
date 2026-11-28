import uvicorn
import os
import sys

# Ensure current directory is in path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if __name__ == "__main__":
    print("=" * 70)
    print("  MEDSECURE - HOSPITAL MANAGEMENT & CLINICAL CARE PORTAL")
    print("  Zero PII Anonymized System - Python 3.12+ / FastAPI")
    print("=" * 70)
    print("  * Local Web Portal:  http://127.0.0.1:8000")
    print("  * Patient Portal:    http://127.0.0.1:8000/login (select Patient)")
    print("  * Doctor / ICU:      http://127.0.0.1:8000/login (select Doctor)")
    print("  * Admin Console:     http://127.0.0.1:8000/login (select Admin)")
    print("=" * 70)
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=False)
