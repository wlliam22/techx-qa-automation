import os
import pytest
from dotenv import load_dotenv
from playwright.sync_api import APIRequestContext

load_dotenv()

# ==============================================================================
# CONFIGURACIÓN DE ENTORNO Y CONTRATOS (DOCA-865 — PRIVACIDAD / OWASP A01)
# ==============================================================================
ADMIN_JWT = os.getenv("STAGING_JWT_TOKEN_ADMIN")
DOCTOR_JWT = os.getenv("STAGING_JWT_TOKEN_MEDICO2_PAUL")
PATIENT_JWT = os.getenv("STAGING_JWT_TOKEN_PACIENTE")
LAB_JWT = os.getenv("STAGING_JWT_TOKEN_LAB")
ASISTENTE_JWT = os.getenv("STAGING_JWT_TOKEN_ASISTENTE")

DOCTOR_ID = os.getenv("DOCA_ID_DOCTOR")
PATIENT_ID = os.getenv("DOCA_ID_PACIENTE_B")
GUARDIAN_EMAIL = os.getenv("DOCA_PACIENTE_EMAIL")

ENDPOINTS = {
    "turnos_ocupados": "/turnosOcupados",
    "docakids_by_guardian": "/docakids/by-guardian",
    "docakids_guardian": "/docakids/guardian/{user_id}",
}

ALLOWED_TURNO_KEYS = {
    "id",
    "date",
    "horaMedico",
    "doctorId",
    "consultorioId",
    "state",
    "type",
    "serviceDurationMinutes",
}

FORBIDDEN_TURNO_KEYS = {
    "horaPaciente",
    "startsAt",
    "serviceName",
    "serviceId",
    "servicePrice",
    "motivoCancelacion",
    "previousDate",
    "labId",
    "authorizationAudio",
    "ratingDismissed",
    "createdAt",
    "updatedAt",
}

EXPECTED_GUARDIAN_404 = {
    "ok": False,
    "msg": "No se encontró información de representante para este usuario.",
}


def _auth_headers(token: str | None = None) -> dict[str, str]:
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _extract_turnos_list(payload) -> list[dict]:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("turnos", "data", "turnosOcupados", "rows"):
            if isinstance(payload.get(key), list):
                return payload[key]
    return []


def _get_first_kid_id(api_context: APIRequestContext) -> str:
    """Obtiene dinámicamente el ID del primer menor DocaKids del tutor configurado."""
    assert PATIENT_JWT and GUARDIAN_EMAIL, "🚨 Faltan STAGING_JWT_TOKEN_PACIENTE o DOCA_PACIENTE_EMAIL en .env"
    resp = api_context.get(
        ENDPOINTS["docakids_by_guardian"],
        headers=_auth_headers(PATIENT_JWT),
        params={"email": GUARDIAN_EMAIL},
    )
    assert resp.status == 200, f"🚨 Error consultando menores del tutor: HTTP {resp.status} - {resp.text()}"
    body = resp.json()
    kids = body.get("kids") or []
    assert len(kids) >= 1, f"🚨 El tutor '{GUARDIAN_EMAIL}' no tiene menores DocaKids registrados en Staging."
    return str(kids[0]["id"])


# ==============================================================================
# DOCA-865-AC01 / AC02 / AC04 (OWASP A01): /turnosOcupados público y token vencido
# ==============================================================================
@pytest.mark.api
@pytest.mark.security
@pytest.mark.business_logic
@pytest.mark.auto_ready
def test_doca_865_ac01_ac02_ac04_turnos_ocupados_publico_y_token_invalido(api_context: APIRequestContext):
    """
    AC 1, AC 2 y AC 4:
    - Sin sesión (?doctorId=... y sin filtro): responde 200 solo con los 8 campos permitidos,
      sin userId ni columnas sensibles (horaPaciente, serviceName, servicePrice, motivoCancelacion).
    - Con token inválido/vencido: responde 200 sin userId, NUNCA 401 ni errorCode.
    """
    assert DOCTOR_ID, "🚨 Falta DOCA_ID_DOCTOR en .env"

    # 1. AC 1: Con ?doctorId y sin sesión
    resp_doc = api_context.get(
        ENDPOINTS["turnos_ocupados"],
        headers=_auth_headers(),
        params={"doctorId": DOCTOR_ID},
    )
    assert resp_doc.status == 200, f"🚨 AC 1 Fallido: HTTP {resp_doc.status} - {resp_doc.text()}"
    turnos_doc = _extract_turnos_list(resp_doc.json())
    assert len(turnos_doc) >= 1, (
        f"🚨 AC 1: El médico {DOCTOR_ID} no tiene citas ocupadas en Staging. Crea una cita activa primero."
    )

    for turno in turnos_doc:
        keys = set(turno.keys())
        extra_keys = keys - ALLOWED_TURNO_KEYS
        assert not extra_keys, (
            f"🚨 AC 1 Fallido (OWASP A01): /turnosOcupados sin sesión expuso campos no permitidos: {extra_keys}"
        )
        assert "userId" not in keys, "🚨 AC 1 Fallido: userId expuesto sin sesión."
        assert not (keys & FORBIDDEN_TURNO_KEYS), f"🚨 AC 1 Fallido: Campos prohibidos presentes: {keys & FORBIDDEN_TURNO_KEYS}"

    # 2. AC 2: Sin filtro (?doctorId omitido) y sin sesión
    resp_all = api_context.get(ENDPOINTS["turnos_ocupados"], headers=_auth_headers())
    assert resp_all.status == 200, f"🚨 AC 2 Fallido: HTTP {resp_all.status} - {resp_all.text()}"
    turnos_all = _extract_turnos_list(resp_all.json())
    assert len(turnos_all) >= len(turnos_doc), "🚨 AC 2: La llamada sin filtro devolvió menos citas que con doctorId."

    for turno in turnos_all[:25]:
        extra_keys = set(turno.keys()) - ALLOWED_TURNO_KEYS
        assert not extra_keys, f"🚨 AC 2 Fallido: Llamada sin filtro expuso campos extra: {extra_keys}"

    # 3. AC 4: Token inválido / vencido -> debe responder 200 como sin sesión, NUNCA 401 ni errorCode
    fake_expired_jwt = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpZCI6ImV4cGlyZWQiLCJleHAiOjF9.invalid_signature"
    resp_inv = api_context.get(
        ENDPOINTS["turnos_ocupados"],
        headers=_auth_headers(fake_expired_jwt),
        params={"doctorId": DOCTOR_ID},
    )
    assert resp_inv.status == 200, (
        f"🚨 AC 4 Fallido (Bloqueante App): Token inválido devolvió HTTP {resp_inv.status} en vez de 200."
    )
    body_inv = resp_inv.json()
    assert not (isinstance(body_inv, dict) and "errorCode" in body_inv), (
        f"🚨 AC 4 Fallido: La respuesta incluyó errorCode: {body_inv}"
    )
    for turno in _extract_turnos_list(body_inv):
        assert "userId" not in turno, "🚨 AC 4 Fallido: Token inválido recibió userId."


# ==============================================================================
# DOCA-865-AC03 (OWASP A01): userId solo en las citas del paciente en sesión
# ==============================================================================
@pytest.mark.api
@pytest.mark.security
@pytest.mark.business_logic
@pytest.mark.auto_ready
def test_doca_865_ac03_turnos_ocupados_userid_solo_dueno(api_context: APIRequestContext):
    """
    AC 3 (Regla 3):
    - Con sesión del paciente dueño de la cita: solo sus citas incluyen userId == PATIENT_ID.
    - Con sesión de terceros (Admin, Laboratorio, Asistente): ninguna cita incluye userId.
    """
    assert PATIENT_JWT and PATIENT_ID and DOCTOR_ID, (
        "🚨 Faltan STAGING_JWT_TOKEN_PACIENTE, DOCA_ID_PACIENTE_B o DOCA_ID_DOCTOR en .env"
    )

    # 1. Paciente dueño de la cita
    resp_owner = api_context.get(
        ENDPOINTS["turnos_ocupados"],
        headers=_auth_headers(PATIENT_JWT),
        params={"doctorId": DOCTOR_ID},
    )
    assert resp_owner.status == 200, f"🚨 AC 3 Fallido: HTTP {resp_owner.status} - {resp_owner.text()}"
    turnos_owner = _extract_turnos_list(resp_owner.json())

    own_matches = [t for t in turnos_owner if t.get("userId") == PATIENT_ID]
    foreign_leaks = [t for t in turnos_owner if "userId" in t and t.get("userId") != PATIENT_ID]

    assert not foreign_leaks, f"🚨 AC 3 Fallido (OWASP A01): Se filtró userId de otro paciente: {foreign_leaks}"
    assert len(own_matches) >= 1, (
        f"🚨 AC 3 Fallido: Ninguna cita del médico {DOCTOR_ID} trajo userId={PATIENT_ID} para el paciente dueño."
    )
    for t in own_matches:
        extra_keys = set(t.keys()) - (ALLOWED_TURNO_KEYS | {"userId"})
        assert not extra_keys, f"🚨 AC 3 Fallido: Cita propia expuso campos extra: {extra_keys}"

    # 2. Terceros (Admin, Lab, Asistente) -> CERO userId
    for role_label, token in [("Admin", ADMIN_JWT), ("Lab", LAB_JWT), ("Asistente", ASISTENTE_JWT)]:
        if not token:
            continue
        resp_other = api_context.get(
            ENDPOINTS["turnos_ocupados"],
            headers=_auth_headers(token),
            params={"doctorId": DOCTOR_ID},
        )
        assert resp_other.status == 200, f"🚨 AC 3 ({role_label}): HTTP {resp_other.status}"
        leaked = [t for t in _extract_turnos_list(resp_other.json()) if "userId" in t]
        assert not leaked, f"🚨 AC 3 Fallido (OWASP A01): El rol '{role_label}' recibió userId en /turnosOcupados."


# ==============================================================================
# DOCA-865-AC07 / AC08 / AC09 (OWASP A01): /docakids/by-guardian
# ==============================================================================
@pytest.mark.api
@pytest.mark.security
@pytest.mark.business_logic
@pytest.mark.auto_ready
def test_doca_865_ac07_ac08_ac09_docakids_by_guardian(api_context: APIRequestContext):
    """
    AC 7, AC 8 y AC 9 (Reglas 5 y 7):
    - Sin sesión: se rechaza (400 Token inexistente / 401), sin exponer menores.
    - Tutor con su sesión (minúsculas y mayúsculas mixtas): 200 { ok: true, kids: [...] }.
    - Terceros (Médico, Lab, Admin): 200 { ok: true, kids: [] } sin 401 ni errorCode.
    """
    assert PATIENT_JWT and GUARDIAN_EMAIL, "🚨 Faltan STAGING_JWT_TOKEN_PACIENTE o DOCA_PACIENTE_EMAIL en .env"

    # 1. AC 7: Sin sesión -> rechazado
    resp_no_auth = api_context.get(
        ENDPOINTS["docakids_by_guardian"],
        headers=_auth_headers(),
        params={"email": GUARDIAN_EMAIL},
    )
    assert resp_no_auth.status in (400, 401), (
        f"🚨 AC 7 Fallido (OWASP A01): /docakids/by-guardian respondió HTTP {resp_no_auth.status} sin sesión."
    )
    assert "kids" not in resp_no_auth.text().lower(), "🚨 AC 7 Fallido: Se filtraron menores sin sesión."

    # 2. Validación sin parámetro email -> 400
    resp_no_email = api_context.get(
        ENDPOINTS["docakids_by_guardian"],
        headers=_auth_headers(PATIENT_JWT),
    )
    assert resp_no_email.status == 400, f"🚨 Validación email requerido falló: HTTP {resp_no_email.status}"

    # 3. AC 8: Tutor con email exacto y case-insensitive
    mixed_email = GUARDIAN_EMAIL.upper()
    for test_email in (GUARDIAN_EMAIL.lower(), mixed_email):
        resp_tutor = api_context.get(
            ENDPOINTS["docakids_by_guardian"],
            headers=_auth_headers(PATIENT_JWT),
            params={"email": test_email},
        )
        assert resp_tutor.status == 200, f"🚨 AC 8 Fallido ({test_email}): HTTP {resp_tutor.status} - {resp_tutor.text()}"
        body = resp_tutor.json()
        assert body.get("ok") is True and len(body.get("kids") or []) >= 1, (
            f"🚨 AC 8 Fallido ({test_email}): No devolvió los menores del tutor: {body}"
        )
        kid = body["kids"][0]
        for field in ("id", "name", "lastName", "age"):
            assert field in kid, f"🚨 AC 8: Falta el campo '{field}' en el menor: {kid}"

    # 4. AC 9: Terceros -> exactamente { ok: true, kids: [] }, sin 401 ni errorCode
    for role_label, token in [("Médico", DOCTOR_JWT), ("Lab", LAB_JWT), ("Admin", ADMIN_JWT)]:
        if not token:
            continue
        resp_third = api_context.get(
            ENDPOINTS["docakids_by_guardian"],
            headers=_auth_headers(token),
            params={"email": GUARDIAN_EMAIL},
        )
        assert resp_third.status == 200, (
            f"🚨 AC 9 Fallido ({role_label}): Respondió HTTP {resp_third.status} en vez de 200 lista vacía."
        )
        body_third = resp_third.json()
        assert body_third == {"ok": True, "kids": []}, (
            f"🚨 AC 9 Fallido ({role_label}): Se esperaba {{'ok': True, 'kids': []}}, llegó {body_third}"
        )
        assert "errorCode" not in body_third, f"🚨 AC 9 Fallido ({role_label}): Incluyó errorCode."


# ==============================================================================
# DOCA-865-AC12 / AC14 / AC17 (OWASP A01): /docakids/guardian/:id
# ==============================================================================
@pytest.mark.api
@pytest.mark.security
@pytest.mark.business_logic
@pytest.mark.auto_ready
def test_doca_865_ac12_ac14_ac17_docakids_guardian_por_id(api_context: APIRequestContext):
    """
    AC 12, AC 14 y AC 17 (Reglas 6 y 7):
    - Sin sesión: se rechaza (400 Token inexistente / 401), sin datos del tutor.
    - Tutor y Administrador: 200 con datos del representante.
    - Sin relación (Laboratorio) e ID inexistente: 404 idéntico sin 401 ni errorCode.
    """
    kid_id = _get_first_kid_id(api_context)
    url_kid = ENDPOINTS["docakids_guardian"].format(user_id=kid_id)

    # 1. AC 12: Sin sesión -> rechazado
    resp_no_auth = api_context.get(url_kid, headers=_auth_headers())
    assert resp_no_auth.status in (400, 401), (
        f"🚨 AC 12 Fallido (OWASP A01): /docakids/guardian/:id respondió HTTP {resp_no_auth.status} sin sesión."
    )
    assert GUARDIAN_EMAIL.lower() not in resp_no_auth.text().lower(), (
        "🚨 AC 12 Fallido: Se filtró el correo del tutor sin sesión."
    )

    # 2. AC 14: Tutor y Admin -> 200 con datos del tutor
    for role_label, token in [("Tutor", PATIENT_JWT), ("Admin", ADMIN_JWT)]:
        if not token:
            continue
        resp_ok = api_context.get(url_kid, headers=_auth_headers(token))
        assert resp_ok.status == 200, f"🚨 AC 14 Fallido ({role_label}): HTTP {resp_ok.status} - {resp_ok.text()}"
        body_ok = resp_ok.json()
        serialized = str(body_ok).lower()
        assert GUARDIAN_EMAIL.lower() in serialized, (
            f"🚨 AC 14 ({role_label}): La respuesta no contiene el correo del tutor: {body_ok}"
        )

    # 3. AC 17: Laboratorio (nunca autorizado) vs. ID inexistente -> 404 idéntico, sin 401 ni errorCode
    if LAB_JWT:
        resp_lab = api_context.get(url_kid, headers=_auth_headers(LAB_JWT))
        assert resp_lab.status == 404, (
            f"🚨 AC 17 Fallido (OWASP A01): Laboratorio recibió HTTP {resp_lab.status} en vez de 404: {resp_lab.text()}"
        )
        body_lab = resp_lab.json()
        assert body_lab == EXPECTED_GUARDIAN_404, (
            f"🚨 AC 17 Fallido (Lab): Cuerpo distinto al esperado. Recibido: {body_lab}"
        )
        assert "errorCode" not in body_lab, "🚨 AC 17 Fallido (Lab): Incluyó errorCode."

        # Comparar contra ID inexistente (anti-enumeración)
        fake_id = "00000000-0000-4000-8000-000000000000"
        resp_missing = api_context.get(
            ENDPOINTS["docakids_guardian"].format(user_id=fake_id),
            headers=_auth_headers(LAB_JWT),
        )
        assert resp_missing.status == 404 and resp_missing.json() == body_lab, (
            f"🚨 AC 17 Fallido (Enumeración): El 404 de ID inexistente ({resp_missing.json()}) difiere del de sin relación ({body_lab})."
        )