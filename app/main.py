import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.database import init_db
from app.routers import (
    admin_routes,
    api_routes,
    auth_routes,
    doctor_routes,
    patient_routes,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure database tables and initial seed data exist
    init_db()
    yield


app = FastAPI(
    title="Secure Hospital & Clinical Management Portal",
    description="HIPAA de-identified patient data, vacant bed management, staff & ICU doctor management, per-room nurse scheduling, medicine administration, and recovery tracking.",
    version="2.0.0",
    lifespan=lifespan,
)

# Static files
static_dir = os.path.join(os.path.dirname(__file__), "static")
if not os.path.exists(static_dir):
    os.makedirs(static_dir, exist_ok=True)
app.mount("/static", StaticFiles(directory=static_dir), name="static")

# Templates
templates_dir = os.path.join(os.path.dirname(__file__), "templates")
templates = Jinja2Templates(directory=templates_dir)

# Include routers
app.include_router(auth_routes.router)
app.include_router(admin_routes.router)
app.include_router(doctor_routes.router)
app.include_router(patient_routes.router)
app.include_router(api_routes.router)


# Custom Error Handlers
@app.exception_handler(404)
async def custom_404_handler(request: Request, exc):
    return templates.TemplateResponse(
        request=request, name="components/404.html", context={}, status_code=404
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=True)
