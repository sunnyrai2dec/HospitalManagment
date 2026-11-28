import os

from fastapi import APIRouter, Form, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.auth import (
    SESSION_COOKIE_NAME,
    SESSION_DURATION_SECONDS,
    create_session_token,
    get_current_user_from_request,
    log_audit_trail,
)
from app.database import get_db, verify_password

router = APIRouter()
templates = Jinja2Templates(
    directory=os.path.join(os.path.dirname(os.path.dirname(__file__)), "templates")
)


@router.get("/", response_class=HTMLResponse)
async def root_redirect(request: Request):
    user = get_current_user_from_request(request)
    if user:
        if user["role"] == "admin":
            return RedirectResponse(url="/admin", status_code=302)
        elif user["role"] in ["doctor", "nurse"]:
            return RedirectResponse(url="/doctor", status_code=302)
        elif user["role"] == "patient":
            return RedirectResponse(url="/patient", status_code=302)
    return RedirectResponse(url="/login", status_code=302)


@router.get("/login", response_class=HTMLResponse)
async def login_page(
    request: Request, redirect: str = "", error: str = "", portal: str = "patient"
):
    user = get_current_user_from_request(request)
    if user:
        if user["role"] == "admin":
            return RedirectResponse(url="/admin", status_code=302)
        elif user["role"] in ["doctor", "nurse"]:
            return RedirectResponse(url="/doctor", status_code=302)
        elif user["role"] == "patient":
            return RedirectResponse(url="/patient", status_code=302)

    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={"redirect_url": redirect, "error": error, "active_portal": portal},
    )


@router.post("/login")
async def handle_login(
    request: Request,
    response: Response,
    username: str = Form(...),
    password: str = Form(...),
    portal_type: str = Form("patient"),  # 'patient', 'doctor', 'admin'
    redirect_url: str = Form(""),
):
    username_clean = username.strip()
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT u.id, u.username, u.password_hash, u.role, u.staff_id, u.patient_id, u.is_active
        FROM users u
        WHERE LOWER(u.username) = LOWER(?)
    """,
        (username_clean,),
    )
    user = cursor.fetchone()
    conn.close()

    if (
        not user
        or not user["is_active"]
        or not verify_password(user["password_hash"], password)
    ):
        log_audit_trail(
            "LOGIN_FAILED",
            "AUTH",
            f"Failed login attempt for username: {username_clean}",
            request,
        )
        return templates.TemplateResponse(
            request=request,
            name="login.html",
            context={
                "error": "Invalid username/Patient Code or password. Please verify credentials.",
                "redirect_url": redirect_url,
                "active_portal": portal_type,
                "entered_username": username_clean,
            },
            status_code=400,
        )

    # Portal role validation for segregation of duties
    user_role = user["role"]
    if portal_type == "patient" and user_role != "patient":
        return templates.TemplateResponse(
            request=request,
            name="login.html",
            context={
                "error": f"Account '{username_clean}' is a {user_role.capitalize()} account. Please switch to the {user_role.capitalize()} Portal tab.",
                "redirect_url": redirect_url,
                "active_portal": "doctor"
                if user_role in ["doctor", "nurse"]
                else "admin",
            },
            status_code=400,
        )
    elif portal_type == "doctor" and user_role not in ["doctor", "nurse"]:
        return templates.TemplateResponse(
            request=request,
            name="login.html",
            context={
                "error": f"Account '{username_clean}' does not have clinical doctor/nurse privileges.",
                "redirect_url": redirect_url,
                "active_portal": portal_type,
            },
            status_code=400,
        )
    elif portal_type == "admin" and user_role != "admin":
        return templates.TemplateResponse(
            request=request,
            name="login.html",
            context={
                "error": "Administrative privileges required.",
                "redirect_url": redirect_url,
                "active_portal": portal_type,
            },
            status_code=400,
        )

    # Generate secure signed session token
    session_data = {
        "user_id": user["id"],
        "username": user["username"],
        "role": user_role,
        "staff_id": user["staff_id"],
        "patient_id": user["patient_id"],
    }
    token = create_session_token(session_data)

    log_audit_trail(
        "LOGIN_SUCCESS",
        "AUTH",
        f"User logged in successfully with role: {user_role}",
        request,
        session_data,
    )

    # Determine destination
    target_url = redirect_url
    if not target_url or not target_url.startswith("/"):
        if user_role == "admin":
            target_url = "/admin"
        elif user_role in ["doctor", "nurse"]:
            target_url = "/doctor"
        elif user_role == "patient":
            target_url = "/patient"
        else:
            target_url = "/"

    resp = RedirectResponse(url=target_url, status_code=303)
    resp.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=SESSION_DURATION_SECONDS,
        httponly=True,
        samesite="lax",
        secure=False,
    )
    return resp


@router.get("/logout")
async def logout(request: Request):
    user = get_current_user_from_request(request)
    if user:
        log_audit_trail(
            "LOGOUT", "AUTH", f"User {user['username']} logged out", request, user
        )
    resp = RedirectResponse(url="/login?info=LoggedOut", status_code=303)
    resp.delete_cookie(key=SESSION_COOKIE_NAME)
    return resp
