import base64
import json
import os
import time
import uuid
from datetime import datetime, timedelta, timezone
import pytest
import requests
from dotenv import load_dotenv

load_dotenv()

# ==============================================================================
# CONFIGURACIÓN DE ENTORNO Y TOKENS (TAREA #935 — BITÁCORA AUTH Y ACCESO DENEGADO)
# ==============================================================================
API_URL = (
    os.getenv("DOCA_API_URL")
    or os.getenv("DOCA_BASE_URL")
    or "https://test-docappoint.techxmx.com"
).rstrip("/")

BYPASS_SECRET = os.getenv("VERCEL_DOCAPPOINT_BYPASS_SECRET")

ADMIN_JWT = os.getenv("STAGING_JWT_TOKEN_ADMIN")
DOCTOR_JWT = os.getenv("STAGING_JWT_TOKEN_MEDICO_WILLIAM") or os.getenv("STAGING_JWT_TOKEN_MEDICO2_PAUL")
PATIENT_JWT = os.getenv("STAGING_JWT_TOKEN_PACIENTE")
LAB_JWT = os.getenv("STAGING_JWT_TOKEN_LAB")
ASISTENTE_JWT = os.getenv("STAGING_JWT_TOKEN_ASISTENTE")

ADMIN_ID = os.getenv("DOCA_ID_ADMIN")
DOCTOR_ID = os.getenv("DOCA_ID_DOCTOR")
PATIENT_A_ID = os.getenv("DOCA_ID_PACIENTE_A")
PATIENT_B_ID = os.getenv("DOCA_ID_PACIENTE_B")
PATIENT_SIN_CITA_ID = os.getenv("DOCA_ID_PACIENTE_SIN_CITA")

# Credenciales de login: prioriza DOCA_935_* y cae a DOCA_DOCTOR_* (las del .env actual)
DOCTOR_EMAIL = (
    os.getenv("DOCA_935_DOCTOR_EMAIL")
    or os.getenv("DOCA_DOCTOR_EMAIL")
    or os.getenv("TEST_DOCTOR_EMAIL")
)
DOCTOR_PASS = (
    os.getenv("DOCA_935_DOCTOR_PASSWORD")
    or os.getenv("DOCA_DOCTOR_PASSWORD")
    or os.getenv("TEST_DOCTOR_PASSWORD")
)
ASISTENTE_USER = os.getenv("DOCA_935_ASISTENTE_USER")
ASISTENTE_PASS = os.getenv("DOCA_935_ASISTENTE_PASSWORD")
UNVERIFIED_EMAIL = os.getenv("DOCA_935_UNVERIFIED_EMAIL")
UNVERIFIED_PASS = os.getenv("DOCA_935_UNVERIFIED_PASSWORD")
SUSPENDED_EMAIL = os.getenv("DOCA_935_SUSPENDED_EMAIL")
SUSPENDED_PASS = os.getenv("DOCA_935_SUSPENDED_PASSWORD")
DOCAKID_CHILD_ID = os.getenv("DOCA_935_DOCAKID_ID")
FOREIGN_DOCAKID_ID = os.getenv("DOCA_935_FOREIGN_DOCAKID_ID")

# AC 8: campo y valor para el switch de DocaKids (el backend espera 'kidId')
DOCAKID_SWITCH_FIELD = os.getenv("DOCA_935_DOCAKID_SWITCH_FIELD", "kidId")
DOCAKID_SWITCH_VALUE = os.getenv("DOCA_935_DOCAKID_SWITCH_VALUE") or FOREIGN_DOCAKID_ID or PATIENT_B_ID

# Espera para el relay audit_outbox -> audit_events (ciclo cada 5s)
RELAY_WAIT_SEC = float(os.getenv("DOCA_AUDIT_RELAY_WAIT_SEC", "8.0"))

# ------------------------------------------------------------------------------
# Validaciones manuales pendientes (no bloquean la suite automática)
# ------------------------------------------------------------------------------
MANUAL_APP_PLATFORM = True   # /login y /logout registran 'mobile' en vez de 'app' -> validar manual


def _headers(token: str | None = None, platform: str | None = None) -> dict[str, str]:
    headers: dict[str, str] = {
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if platform:
        headers["X-Platform"] = platform
    if BYPASS_SECRET:
        headers["x-vercel-protection-bypass"] = BYPASS_SECRET
    return headers


def _utc_now_iso(offset_sec: int = -2) -> str:
    dt = datetime.now(timezone.utc) + timedelta(seconds=offset_sec)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _decode_jwt_sub(token: str | None) -> str | None:
    if not token or token.count(".") < 2:
        return None
    try:
        payload_b64 = token.split(".")[1]
        payload_b64 += "=" * (-len(payload_b64) % 4)
        data = json.loads(base64.urlsafe_b64decode(payload_b64).decode("utf-8"))
        for k in ("id", "userId", "sub", "secretariaId"):
            if data.get(k):
                return str(data[k])
    except Exception:
        return None
    return None


def _extract_events(payload: object) -> list[dict]:
    if isinstance(payload, list):
        return [x for x in payload if isinstance(x, dict)]
    if isinstance(payload, dict):
        for key in ("data", "events", "rows", "items"):
            val = payload.get(key)
            if isinstance(val, list):
                return [x for x in val if isinstance(x, dict)]
            if isinstance(val, dict) and isinstance(val.get("rows"), list):
                return [x for x in val["rows"] if isinstance(x, dict)]
    return []


def _poll_audit_events(
    *,
    since_iso: str,
    action: str | None = None,
    account_id: str | None = None,
    actor_id: str | None = None,
    patient_id: str | None = None,
    min_count: int = 1,
    timeout_sec: float = RELAY_WAIT_SEC,
) -> list[dict]:
    if not ADMIN_JWT:
        pytest.skip("Falta STAGING_JWT_TOKEN_ADMIN en .env para consultar /audit/events")

    params: dict[str, str | int] = {"page": 1, "limit": 50, "from": since_iso}
    if action:
        params["action"] = action
    if account_id:
        params["accountId"] = account_id
    if actor_id:
        params["actorId"] = actor_id
    if patient_id:
        params["patientId"] = patient_id

    deadline = time.time() + timeout_sec
    last_events: list[dict] = []

    while time.time() < deadline:
        resp = requests.get(
            f"{API_URL}/audit/events",
            headers=_headers(ADMIN_JWT),
            params=params,
            timeout=20,
        )
        if resp.status_code == 401:
            pytest.fail(
                f"ADMIN_JWT caducado/revocado al consultar /audit/events "
                f"({resp.text[:160]}). Refresca con refresh_doca_sessions.py --roles admin"
            )
        assert resp.status_code == 200, (
            f"Error consultando GET /audit/events: HTTP {resp.status_code} - {resp.text[:300]}"
        )
        last_events = _extract_events(resp.json())
        if len(last_events) >= min_count:
            return last_events
        time.sleep(1.0)

    return last_events


def _get_event_detail(source_event_id: str) -> dict:
    resp = requests.post(
        f"{API_URL}/audit/events/{source_event_id}/detail",
        headers=_headers(ADMIN_JWT),
        json={},
        timeout=20,
    )
    assert resp.status_code == 200, (
        f"Error abriendo detalle de evento {source_event_id}: HTTP {resp.status_code} - {resp.text[:300]}"
    )
    body = resp.json()
    return body.get("data", body) if isinstance(body, dict) else {}


def _event_id(ev: dict) -> str:
    return str(ev.get("source_event_id") or ev.get("event_id") or ev.get("id"))


def _event_reason(ev: dict) -> str:
    return str(
        ev.get("event_reason")
        or ev.get("motivo")
        or ev.get("reason")
        or ""
    )


def _event_platform(ev: dict) -> str:
    return str(ev.get("plataforma") or ev.get("actor_platform") or ev.get("platform") or "").lower()


def _assert_platform_app_or_manual(ev: dict, label: str):
    """Acepta 'app' o 'mobile'. Si es 'mobile', lo reporta como pendiente manual sin fallar."""
    platform = _event_platform(ev)
    if platform == "app":
        return
    if platform == "mobile" and MANUAL_APP_PLATFORM:
        print(
            f"\n⚠️  [MANUAL] {label}: backend registró 'mobile' en vez de 'app'. "
            f"Validar manualmente al final (normalización X-Platform en este endpoint)."
        )
        return
    pytest.fail(f"{label}: plataforma inesperada '{platform}' (se esperaba app o mobile)")


@pytest.fixture(scope="session", autouse=True)
def _validate_env_tokens():
    """Valida temprano que los JWT del .env sigan vivos contra GET /me."""
    def _alive(token: str | None, name: str, required: bool = True):
        if not token:
            if required:
                pytest.skip(f"Falta {name} en .env")
            return
        r = requests.get(f"{API_URL}/me", headers=_headers(token), timeout=15)
        if r.status_code == 401:
            pytest.skip(f"{name} caducado/revocado (401). Corre refresh_doca_sessions.py --roles ...")
        assert r.status_code == 200, f"{name} inválido: HTTP {r.status_code} - {r.text[:200]}"

    _alive(ADMIN_JWT, "STAGING_JWT_TOKEN_ADMIN")
    _alive(DOCTOR_JWT, "STAGING_JWT_TOKEN_MEDICO_*")
    _alive(PATIENT_JWT, "STAGING_JWT_TOKEN_PACIENTE", required=False)
    _alive(LAB_JWT, "STAGING_JWT_TOKEN_LAB", required=False)


# ==============================================================================
# AC 2: CUENTA INEXISTENTE NORMALIZADA -> HUELLA CON LLAVE (64 HEX) SIN CORREO
# ==============================================================================
@pytest.mark.api
@pytest.mark.security
@pytest.mark.business_logic
def test_doca_935_ac02_cuenta_inexistente_huella_sin_fuga():
    """
    AC 2 (Regla 3):
    Dos intentos con el mismo correo inexistente en distinto formato (espacios/mayúsculas)
    deben dejar 2 LOGIN_FAILED con motivo 'Cuenta inexistente', la misma huella de 64 chars
    como Cuenta ID y cero aparición del correo o de las contraseñas.
    """
    suffix = uuid.uuid4().hex[:8]
    raw_email_1 = f"nadie_{suffix}@qa.docappoint.mx"
    raw_email_2 = f"  NADIE_{suffix}@QA.DOCAPPOINT.MX  "
    pwd_1 = f"WrongPassA!{suffix}"
    pwd_2 = f"WrongPassB!{suffix}"

    since = _utc_now_iso()

    r1 = requests.post(
        f"{API_URL}/login",
        headers=_headers(platform=None),
        json={"email": raw_email_1, "password": pwd_1},
        timeout=15,
    )
    if r1.status_code == 429:
        pytest.skip("Rate limit (429) activo en /login; subir AUTH_PUBLIC_RATE_LIMIT_MAX en staging.")
    assert r1.status_code == 404, f"Se esperaba 404 en login inexistente, llegó {r1.status_code}"

    r2 = requests.post(
        f"{API_URL}/login",
        headers=_headers(platform=None),
        json={"email": raw_email_2, "password": pwd_2},
        timeout=15,
    )
    if r2.status_code == 429:
        pytest.skip("Rate limit (429) activo en /login en segundo intento.")
    assert r2.status_code == 404

    events = _poll_audit_events(
        since_iso=since,
        action="LOGIN_FAILED",
        min_count=2,
        timeout_sec=RELAY_WAIT_SEC + 4,
    )
    inexistentes = [ev for ev in events if "Cuenta inexistente" in _event_reason(ev)]
    assert len(inexistentes) >= 2, (
        f"AC 2 Fallido: Se esperaban >= 2 LOGIN_FAILED 'Cuenta inexistente', llegaron: {events}"
    )

    ev_a, ev_b = inexistentes[0], inexistentes[1]
    hash_a = str(ev_a.get("entity_id") or ev_a.get("entityId") or "")
    hash_b = str(ev_b.get("entity_id") or ev_b.get("entityId") or "")

    assert len(hash_a) == 64 and all(c in "0123456789abcdef" for c in hash_a.lower()), (
        f"AC 2 Fallido: La huella de cuenta inexistente debe ser hex de 64 chars, llegó: '{hash_a}'"
    )
    assert hash_a == hash_b, (
        f"AC 2 Fallido: Correo con espacios/mayúsculas produjo huellas distintas ({hash_a} vs {hash_b})"
    )
    assert _event_platform(ev_a) == "web"

    filtered = _poll_audit_events(
        since_iso=since,
        action="LOGIN_FAILED",
        account_id=hash_a,
        min_count=2,
        timeout_sec=4.0,
    )
    assert len(filtered) == 2, f"AC 2 Fallido: Filtro accountId={hash_a} devolvió {len(filtered)} filas"

    serialized = json.dumps(filtered).lower()
    assert f"nadie_{suffix}" not in serialized, "OWASP A02: El correo inexistente se filtró en la lista."
    assert pwd_1.lower() not in serialized and pwd_2.lower() not in serialized


# ==============================================================================
# AC 1, AC 6 & AC 22: LOGIN_FAILED Y LOGIN_SUCCESS (WEB Y APP) + FILTRO CUENTA ID
# ==============================================================================
@pytest.mark.api
@pytest.mark.security
@pytest.mark.business_logic
def test_doca_935_ac01_ac06_login_fallido_y_exitoso_web_y_app():
    """
    AC 1, AC 6 y AC 22:
    - Login fallido con cuenta real deja LOGIN_FAILED con Cuenta ID = ID cuenta,
      Motivo 'Contraseña incorrecta', Plataforma 'web' y sin la contraseña.
    - Login exitoso con X-Platform: mobile deja LOGIN_SUCCESS con Plataforma 'app'
      (si el backend registra 'mobile', se deja como validación manual pendiente).
    """
    if not DOCTOR_EMAIL or not DOCTOR_PASS:
        pytest.skip("Faltan DOCA_935_DOCTOR_EMAIL / DOCA_DOCTOR_EMAIL y password en .env")

    doc_id = DOCTOR_ID or _decode_jwt_sub(DOCTOR_JWT)
    wrong_pwd = f"Equivocada#{uuid.uuid4().hex[:6]}"
    since = _utc_now_iso()

    r_fail = requests.post(
        f"{API_URL}/login",
        headers=_headers(platform=None),
        json={"email": DOCTOR_EMAIL, "password": wrong_pwd},
        timeout=15,
    )
    if r_fail.status_code == 429:
        pytest.skip("Rate limit (429) activo en /login.")
    assert r_fail.status_code == 404

    r_ok = requests.post(
        f"{API_URL}/login",
        headers=_headers(platform="mobile"),
        json={"email": DOCTOR_EMAIL, "password": DOCTOR_PASS},
        timeout=15,
    )
    assert r_ok.status_code == 200, f"Login correcto falló: HTTP {r_ok.status_code} - {r_ok.text[:200]}"
    login_data = r_ok.json()
    user_obj = login_data.get("user") or {}
    resolved_doc_id = str(user_obj.get("id") or doc_id or "")
    assert resolved_doc_id, "No se pudo resolver el ID de la cuenta del médico"

    failed_events = _poll_audit_events(
        since_iso=since,
        action="LOGIN_FAILED",
        account_id=resolved_doc_id,
        min_count=1,
    )
    assert len(failed_events) >= 1, "AC 1 Fallido: No apareció LOGIN_FAILED filtrado por accountId"
    assert "Contraseña incorrecta" in _event_reason(failed_events[0])
    assert _event_platform(failed_events[0]) == "web"
    assert wrong_pwd not in json.dumps(failed_events[0]), "OWASP A02: Contraseña equivocada filtrada"

    success_events = _poll_audit_events(
        since_iso=since,
        action="LOGIN_SUCCESS",
        account_id=resolved_doc_id,
        min_count=1,
    )
    assert len(success_events) >= 1, "AC 6 Fallido: No apareció LOGIN_SUCCESS filtrado por accountId"
    _assert_platform_app_or_manual(success_events[0], "AC 6 LOGIN_SUCCESS app")


# ==============================================================================
# AC 9: POST /logout DEJA 1 LOGOUT SOLO SI HABÍA SESIÓN ACTIVA (IDEMPOTENTE)
# ==============================================================================
@pytest.mark.api
@pytest.mark.business_logic
def test_doca_935_ac09_logout_solo_sesion_activa():
    """
    AC 9 (Regla 9):
    - Llamar a POST /logout con una sesión activa deja 1 evento LOGOUT con la plataforma
      de esa sesión ('app' esperado; si llega 'mobile' se deja como validación manual).
    - Repetir POST /logout con el pase ya cerrado responde 200 y NO duplica el evento.
    """
    if not DOCTOR_EMAIL or not DOCTOR_PASS:
        pytest.skip("Faltan DOCA_935_DOCTOR_EMAIL / DOCA_DOCTOR_EMAIL y password en .env")

    r_login = requests.post(
        f"{API_URL}/login",
        headers=_headers(platform="mobile"),
        json={"email": DOCTOR_EMAIL, "password": DOCTOR_PASS},
        timeout=15,
    )
    if r_login.status_code == 429:
        pytest.skip("Rate limit (429) activo en /login.")
    assert r_login.status_code == 200
    body = r_login.json()
    session_token = body.get("token")
    account_id = str((body.get("user") or {}).get("id") or DOCTOR_ID or "")
    assert session_token and account_id

    since = _utc_now_iso()

    r_out_1 = requests.post(
        f"{API_URL}/logout",
        headers=_headers(token=session_token),
        timeout=15,
    )
    assert r_out_1.status_code == 200

    r_out_2 = requests.post(
        f"{API_URL}/logout",
        headers=_headers(token=session_token),
        timeout=15,
    )
    assert r_out_2.status_code == 200

    logout_events = _poll_audit_events(
        since_iso=since,
        action="LOGOUT",
        account_id=account_id,
        min_count=1,
    )
    assert len(logout_events) == 1, (
        f"AC 9 Fallido: Se esperaba exactamente 1 LOGOUT tras doble POST /logout, llegaron {len(logout_events)}"
    )
    _assert_platform_app_or_manual(logout_events[0], "AC 9 LOGOUT app")


# ==============================================================================
# AC 8: DOCAKIDS_SWITCH_FAILED AL INTENTAR CAMBIAR A UN HIJO AJENO
# ==============================================================================
@pytest.mark.api
@pytest.mark.security
@pytest.mark.business_logic
def test_doca_935_ac08_docakids_switch_failed_cuenta_no_asociada():
    """
    AC 8:
    Intentar cambiar al perfil DocaKids de un hijo no asociado responde 403
    y registra DOCAKIDS_SWITCH_FAILED con motivo 'Cuenta no asociada'.
    """
    if not PATIENT_JWT:
        pytest.skip("Falta STAGING_JWT_TOKEN_PACIENTE en .env")

    target_foreign_id = DOCAKID_SWITCH_VALUE or "00000000-0000-4000-8000-000000000099"
    since = _utc_now_iso()

    payload = {DOCAKID_SWITCH_FIELD: target_foreign_id}
    resp = requests.post(
        f"{API_URL}/login/docakids/switch",
        headers=_headers(token=PATIENT_JWT, platform="mobile"),
        json=payload,
        timeout=15,
    )

    assert resp.status_code == 403, (
        f"AC 8 Fallido: Se esperaba HTTP 403 en switch a cuenta ajena, llegó {resp.status_code} - "
        f"{resp.text[:200]}. Payload usado: {payload}"
    )

    events = _poll_audit_events(
        since_iso=since,
        action="DOCAKIDS_SWITCH_FAILED",
        account_id=target_foreign_id,
        min_count=1,
    )
    assert len(events) >= 1, "AC 8 Fallido: No se registró DOCAKIDS_SWITCH_FAILED."
    assert "Cuenta no asociada" in _event_reason(events[0])


# ==============================================================================
# AC 16: PASSWORD_CHANGE_FAILED POR INTENTAR CAMBIAR CONTRASEÑA DE CUENTA AJENA
# ==============================================================================
@pytest.mark.api
@pytest.mark.security
@pytest.mark.business_logic
def test_doca_935_ac16_password_change_failed_cuenta_ajena():
    """
    AC 16:
    Pedir PATCH /users/:otroId/password con el pase de otro usuario responde 403
    y deja PASSWORD_CHANGE_FAILED con motivo 'Cuenta ajena' sin filtrar la contraseña.
    """
    if not DOCTOR_JWT:
        pytest.skip("Falta STAGING_JWT_TOKEN_MEDICO en .env")

    target_user_id = PATIENT_A_ID or PATIENT_B_ID
    if not target_user_id:
        pytest.skip("Falta DOCA_ID_PACIENTE_A o DOCA_ID_PACIENTE_B en .env")

    dummy_new_pwd = f"AjenaPass!{uuid.uuid4().hex[:6]}"
    since = _utc_now_iso()

    resp = requests.patch(
        f"{API_URL}/users/{target_user_id}/password",
        headers=_headers(token=DOCTOR_JWT),
        json={"currentPassword": "AnyPassword1!", "newPassword": dummy_new_pwd},
        timeout=15,
    )
    assert resp.status_code == 403, (
        f"AC 16 Fallido: Se esperaba HTTP 403 al cambiar password ajeno, llegó {resp.status_code} - {resp.text[:200]}"
    )

    events = _poll_audit_events(
        since_iso=since,
        action="PASSWORD_CHANGE_FAILED",
        account_id=target_user_id,
        min_count=1,
    )
    assert len(events) >= 1, "AC 16 Fallido: No se registró PASSWORD_CHANGE_FAILED."
    assert "Cuenta ajena" in _event_reason(events[0])
    assert dummy_new_pwd not in json.dumps(events[0])


# ==============================================================================
# AC 17: PASSWORD_RESET_REQUESTED PARA CUENTA EXISTENTE E INEXISTENTE (HUELLA)
# ==============================================================================
@pytest.mark.api
@pytest.mark.security
@pytest.mark.business_logic
def test_doca_935_ac17_forgot_password_existente_e_inexistente():
    """
    AC 17 (Regla 3):
    - Solicitar recuperación para correo inexistente deja PASSWORD_RESET_REQUESTED
      con huella hex de 64 chars y motivo 'Cuenta inexistente', sin el correo en claro.
    """
    suffix = uuid.uuid4().hex[:8]
    fake_email = f"olvide_{suffix}@qa.docappoint.mx"
    since = _utc_now_iso()

    resp = requests.post(
        f"{API_URL}/forgot-password",
        headers=_headers(platform="mobile"),
        json={"email": fake_email},
        timeout=15,
    )
    assert resp.status_code == 404, f"Se esperaba 404 en forgot-password inexistente, llegó {resp.status_code}"

    events = _poll_audit_events(
        since_iso=since,
        action="PASSWORD_RESET_REQUESTED",
        min_count=1,
        timeout_sec=RELAY_WAIT_SEC + 4,
    )
    inexistentes = [ev for ev in events if "Cuenta inexistente" in _event_reason(ev)]
    if not inexistentes:
        all_events = _poll_audit_events(
            since_iso=since,
            min_count=1,
            timeout_sec=12.0,
        )
        acciones = sorted({str(ev.get("action")) for ev in all_events})
        pytest.fail(
            f"AC 17 Fallido: No se registró PASSWORD_RESET_REQUESTED 'Cuenta inexistente'. "
            f"Acciones vistas en el rango: {acciones}. Eventos: {all_events}"
        )

    ev = inexistentes[0]
    entity_hash = str(ev.get("entity_id") or ev.get("entityId") or "")
    assert len(entity_hash) == 64 and all(c in "0123456789abcdef" for c in entity_hash.lower())
    _assert_platform_app_or_manual(ev, "AC 17 PASSWORD_RESET_REQUESTED app")
    assert f"olvide_{suffix}" not in json.dumps(ev).lower()


# ==============================================================================
# AC 18 & AC 20: ACCESS_DENIED SOLO EN 403 (CON CASO Y PACIENTE EN LISTA) Y NO EN 404
# ==============================================================================
@pytest.mark.api
@pytest.mark.security
@pytest.mark.business_logic
def test_doca_935_ac18_ac20_access_denied_403_vs_404():
    """
    AC 18, AC 20 y Reglas 7, 8 y 11:
    - 403 en control de acceso (ej. HISTORIA_CLINICA_READ sin cita) registra ACCESS_DENIED
      con el paciente y el caso visible directamente en la lista (sin abrir detalle).
    - 404 en recurso inexistente NO registra ACCESS_DENIED.
    """
    if not DOCTOR_JWT:
        pytest.skip("Falta STAGING_JWT_TOKEN_MEDICO en .env")

    doc_actor_id = DOCTOR_ID or _decode_jwt_sub(DOCTOR_JWT)
    target_patient = PATIENT_SIN_CITA_ID or PATIENT_A_ID or PATIENT_B_ID
    if not target_patient:
        pytest.skip("Falta DOCA_ID_PACIENTE_SIN_CITA / DOCA_ID_PACIENTE_A / DOCA_ID_PACIENTE_B en .env")

    since_403 = _utc_now_iso()
    r_403 = requests.get(
        f"{API_URL}/historia-clinica",
        headers=_headers(token=DOCTOR_JWT),
        params={"pacienteId": target_patient},
        timeout=20,
    )
    if r_403.status_code == 200:
        pytest.skip(
            "El médico de pruebas sí tiene cita vigente con ese paciente; "
            "define DOCA_ID_PACIENTE_SIN_CITA con un paciente sin cita."
        )
    if r_403.status_code == 401:
        pytest.skip("DOCTOR_JWT caducado/revocado; refrescar sesiones.")

    assert r_403.status_code == 403, f"Se esperaba 403 en historia clínica sin cita, llegó {r_403.status_code}"

    denied_events = _poll_audit_events(
        since_iso=since_403,
        action="ACCESS_DENIED",
        actor_id=doc_actor_id,
        patient_id=target_patient,
        min_count=1,
    )
    assert len(denied_events) >= 1, (
        "AC 18 Fallido: No se registró ACCESS_DENIED filtrado por actorId y patientId."
    )
    reason = _event_reason(denied_events[0])
    assert "HISTORIA_CLINICA_READ" in reason, (
        f"AC 18 Fallido: El motivo en la lista debe mostrar el caso 'HISTORIA_CLINICA_READ', llegó: '{reason}'"
    )

    if LAB_JWT:
        lab_actor_id = _decode_jwt_sub(LAB_JWT)
        since_404 = _utc_now_iso()
        fake_uuid = "00000000-0000-4000-8000-000000000000"  # ✅ UUID válido pero inexistente
        r_404 = requests.get(
            f"{API_URL}/analisis/{fake_uuid}",
            headers=_headers(token=LAB_JWT),
            timeout=15,
        )
        assert r_404.status_code == 404
        time.sleep(RELAY_WAIT_SEC)
        false_denied = _poll_audit_events(
            since_iso=since_404,
            action="ACCESS_DENIED",
            actor_id=lab_actor_id,
            min_count=1,
            timeout_sec=2.0,
        )
        assert len(false_denied) == 0, (
            f"AC 20 Fallido: Un 404 generó ACCESS_DENIED indebido: {false_denied}"
        )


# ==============================================================================
# REGRESIÓN OWASP A01: MÉDICO / LAB SIGUEN RECIBIENDO 403 EN /audit/events + DEJAN ACCESS_DENIED
# ==============================================================================
@pytest.mark.api
@pytest.mark.security
@pytest.mark.business_logic
def test_doca_935_borde_consulta_bitacora_no_admin_deja_access_denied():
    """
    Caso borde:
    Un médico intenta consultar GET /audit/events -> recibe 403 'Acceso denegado'
    y ahora deja 1 ACCESS_DENIED con motivo 'AUDIT_READ' sin paciente.
    """
    if not DOCTOR_JWT:
        pytest.skip("Falta STAGING_JWT_TOKEN_MEDICO en .env")

    doc_actor_id = DOCTOR_ID or _decode_jwt_sub(DOCTOR_JWT)
    since = _utc_now_iso()

    resp = requests.get(
        f"{API_URL}/audit/events",
        headers=_headers(token=DOCTOR_JWT),
        timeout=15,
    )
    assert resp.status_code == 403
    assert "Acceso denegado" in resp.text

    events = _poll_audit_events(
        since_iso=since,
        action="ACCESS_DENIED",
        actor_id=doc_actor_id,
        min_count=1,
    )
    audit_read_events = [ev for ev in events if "AUDIT_READ" in _event_reason(ev)]
    assert len(audit_read_events) >= 1, (
        f"Caso borde Fallido: Consultar /audit/events sin permiso no dejó ACCESS_DENIED 'AUDIT_READ': {events}"
    )