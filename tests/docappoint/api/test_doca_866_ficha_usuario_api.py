import os
import pytest
from dotenv import load_dotenv
from playwright.sync_api import APIRequestContext

load_dotenv()

# ==============================================================================
# CONFIGURACIÓN DE ENTORNO Y CONTRATOS (DOCA-866 — FICHA DE USUARIO / OWASP A01)
# ==============================================================================
BASE_URL = (
    os.getenv("DOCA_API_URL")
    or os.getenv("DOCA_BASE_URL")
    or "https://test-docappoint.techxmx.com"
).rstrip("/")

BYPASS_SECRET = os.getenv("VERCEL_DOCAPPOINT_BYPASS_SECRET")

ADMIN_JWT = os.getenv("STAGING_JWT_TOKEN_ADMIN")
DOCTOR_JWT = os.getenv("STAGING_JWT_TOKEN_MEDICO2_PAUL")
PATIENT_JWT = os.getenv("STAGING_JWT_TOKEN_PACIENTE")
LAB_JWT = os.getenv("STAGING_JWT_TOKEN_LAB")
ASISTENTE_JWT = os.getenv("STAGING_JWT_TOKEN_ASISTENTE")

DOCTOR_ID = os.getenv("DOCA_ID_DOCTOR")
PATIENT_ID = os.getenv("DOCA_ID_PACIENTE_B")
GUARDIAN_EMAIL = os.getenv("DOCA_PACIENTE_EMAIL")

EXPECTED_NOT_FOUND_404 = {
    "ok": False,
    "msg": "Usuario no encontrado",
}

NON_EXISTENT_UUID = "00000000-0000-4000-8000-000000000000"

SENSITIVE_PATIENT_KEYS = {
    "email",
    "phone",
    "telefono",
    "address",
    "domicilio",
    "bloodType",
    "tipoSangre",
    "weight",
    "peso",
    "height",
    "talla",
    "emergencyContact",
    "contactoEmergencia",
    "clabe",
    "bank",
    "banco",
    "rfc",
}


def _url(path: str) -> str:
    return f"{BASE_URL}{path}"


def _headers(token: str | None = None) -> dict[str, str]:
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if BYPASS_SECRET:
        headers["x-vercel-protection-bypass"] = BYPASS_SECRET
    return headers


def _get_first_kid_id(api_context: APIRequestContext) -> str | None:
    """Obtiene dinámicamente el ID del primer menor DocaKids del tutor si existe."""
    if not PATIENT_JWT or not GUARDIAN_EMAIL:
        return None
    resp = api_context.get(
        _url("/docakids/by-guardian"),
        headers=_headers(PATIENT_JWT),
        params={"email": GUARDIAN_EMAIL},
    )
    if resp.status != 200:
        return None
    kids = (resp.json() or {}).get("kids") or []
    return str(kids[0]["id"]) if kids else None


def _assert_not_found_no_leak(resp, target_id: str, case_label: str):
    """OWASP A01 / A04: Respuesta exacta 404 sin revelar existencia ni motivo."""
    assert resp.status == 404, (
        f"🚨 {case_label} Fallido (OWASP A01): Se esperaba HTTP 404 para '{target_id}', "
        f"llegó HTTP {resp.status} - {resp.text()}"
    )
    body = resp.json()
    assert body == EXPECTED_NOT_FOUND_404, (
        f"🚨 {case_label} Fallido (OWASP A04/A05): Cuerpo distinto al esperado {EXPECTED_NOT_FOUND_404}. "
        f"Llegó: {body}"
    )
    assert "code" not in body and "errorCode" not in body, (
        f"🚨 {case_label} Fallido: La respuesta 404 filtró código interno/motivo: {body}"
    )


# ==============================================================================
# DOCA-866-AC01 / AC02 / AC22 (OWASP A01 / A04): Sin sesión, token inválido y sin vínculo
# ==============================================================================
@pytest.mark.api
@pytest.mark.security
@pytest.mark.business_logic
def test_doca_866_ac01_ac02_ac22_sin_sesion_y_sin_relacion_404(api_context: APIRequestContext):
    """
    AC 1, AC 2 y AC 22:
    - Sin token o con token vencido/inválido al pedir ficha de paciente: 404 exacto (nunca 401).
    - UUID inexistente: mismo 404 exacto carácter por carácter (anti-enumeración).
    - Tercero sin relación (Laboratorio sin vínculo pidiendo ficha de paciente): 404 exacto.
    """
    assert PATIENT_ID, "🚨 Falta DOCA_ID_PACIENTE_B en .env"

    # 1. AC 22: Sin sesión
    resp_no_auth = api_context.get(_url(f"/user/{PATIENT_ID}"), headers=_headers())
    _assert_not_found_no_leak(resp_no_auth, PATIENT_ID, "AC 22 (Sin sesión)")

    # 2. AC 22: Token vencido / inválido -> debe responder 404, nunca 401
    fake_expired_jwt = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpZCI6ImV4cGlyZWQiLCJleHAiOjF9.invalid_signature"
    resp_expired = api_context.get(_url(f"/user/{PATIENT_ID}"), headers=_headers(fake_expired_jwt))
    _assert_not_found_no_leak(resp_expired, PATIENT_ID, "AC 22 (Token vencido)")

    # 3. AC 2: UUID inexistente -> 404 idéntico
    resp_missing = api_context.get(_url(f"/user/{NON_EXISTENT_UUID}"), headers=_headers())
    _assert_not_found_no_leak(resp_missing, NON_EXISTENT_UUID, "AC 2 (UUID inexistente)")
    assert resp_missing.json() == resp_no_auth.json()

    # 4. AC 1 / AC 7 (Lab sin vínculo): Si tenemos LAB_JWT y PATIENT_ID no vinculado -> 404
    if LAB_JWT:
        resp_lab = api_context.get(_url(f"/user/{PATIENT_ID}"), headers=_headers(LAB_JWT))
        # Nota: si LAB_JWT tiene orden/cita con PATIENT_ID respondería 200; si no tiene vínculo debe dar 404
        assert resp_lab.status in (200, 404), f"🚨 Respuesta inesperada Lab -> Paciente: HTTP {resp_lab.status}"
        if resp_lab.status == 404:
            _assert_not_found_no_leak(resp_lab, PATIENT_ID, "AC 1/7 (Lab sin vínculo)")


# ==============================================================================
# DOCA-866-AC03 / AC09 / AC12 / AC13 (OWASP A01): Relaciones válidas vs. Asistente
# ==============================================================================
@pytest.mark.api
@pytest.mark.security
@pytest.mark.business_logic
def test_doca_866_ac03_ac09_ac12_ac13_relaciones_y_asistente(api_context: APIRequestContext):
    """
    AC 3, AC 9, AC 12 y AC 13:
    - Propia cuenta (Paciente) y Admin: 200 con ficha completa.
    - Médico con cita válida (aceptada/finalizada dentro de 7 días): 200 con ficha completa.
    - Asistente (incluso si su médico tiene cita válida con el paciente): 404 exacto (Regla 6).
    """
    assert PATIENT_JWT and PATIENT_ID, "🚨 Faltan STAGING_JWT_TOKEN_PACIENTE o DOCA_ID_PACIENTE_B en .env"

    # 1. AC 13: Propia cuenta del paciente -> 200
    resp_self = api_context.get(_url(f"/user/{PATIENT_ID}"), headers=_headers(PATIENT_JWT))
    assert resp_self.status == 200, (
        f"🚨 AC 13 Fallido: Paciente no pudo ver su propia ficha: HTTP {resp_self.status} - {resp_self.text()}"
    )

    # 2. AC 12: Administrador -> 200
    if ADMIN_JWT:
        resp_admin = api_context.get(_url(f"/user/{PATIENT_ID}"), headers=_headers(ADMIN_JWT))
        assert resp_admin.status == 200, (
            f"🚨 AC 12 Fallido: Admin no pudo ver la ficha del paciente: HTTP {resp_admin.status} - {resp_admin.text()}"
        )

    # 3. AC 3: Médico con cita válida (requiere cita aceptada/finalizada <= 7 días en Staging)
    if DOCTOR_JWT:
        resp_doc = api_context.get(_url(f"/user/{PATIENT_ID}"), headers=_headers(DOCTOR_JWT))
        assert resp_doc.status in (200, 404), (
            f"🚨 AC 3 Fallido: Respuesta inesperada Médico -> Paciente: HTTP {resp_doc.status} - {resp_doc.text()}"
        )
        if resp_doc.status == 404:
            _assert_not_found_no_leak(resp_doc, PATIENT_ID, "AC 3/4 (Médico sin acceso vigente)")

    # 4. AC 9 (OWASP A01): Asistente NUNCA recibe ficha completa del paciente (debe dar 404)
    if ASISTENTE_JWT:
        resp_asist = api_context.get(_url(f"/user/{PATIENT_ID}"), headers=_headers(ASISTENTE_JWT))
        _assert_not_found_no_leak(resp_asist, PATIENT_ID, "AC 9 (Asistente -> Ficha Paciente)")


# ==============================================================================
# DOCA-866-AC08 (OWASP A01): Tutor DocaKids con vínculo confirmado
# ==============================================================================
@pytest.mark.api
@pytest.mark.security
@pytest.mark.business_logic
def test_doca_866_ac08_tutor_docakids_ficha_menor(api_context: APIRequestContext):
    """
    AC 8 (Regla 5):
    - Tutor con vínculo confirmado pide la ficha de su menor DocaKids -> 200.
    - Sin sesión pide la ficha del menor -> 404 exacto.
    """
    kid_id = _get_first_kid_id(api_context)
    if not kid_id:
        pytest.skip("Sin menor DocaKids asociado en Staging para validar AC 8.")

    # Sin sesión -> 404
    resp_anon = api_context.get(_url(f"/user/{kid_id}"), headers=_headers())
    _assert_not_found_no_leak(resp_anon, kid_id, "AC 8 (Menor sin sesión)")

    # Tutor -> 200
    resp_tutor = api_context.get(_url(f"/user/{kid_id}"), headers=_headers(PATIENT_JWT))
    assert resp_tutor.status == 200, (
        f"🚨 AC 8 Fallido: Tutor no recibió la ficha de su menor '{kid_id}': HTTP {resp_tutor.status} - {resp_tutor.text()}"
    )


# ==============================================================================
# DOCA-866-AC20 (OWASP A05): Identificadores no-UUID / Respaldos de la App -> 400
# ==============================================================================
@pytest.mark.api
@pytest.mark.security
@pytest.mark.business_logic
def test_doca_866_ac20_identificadores_no_uuid_responden_400(api_context: APIRequestContext):
    """
    AC 20 (Regla 9):
    - Rutas de respaldo usadas por la app (/user/abc, /user/me, /user/check-phone)
      deben responder 400 'Ha habido un error' (NUNCA 401, 403 ni 404).
    """
    tokens = [t for t in [DOCTOR_JWT, PATIENT_JWT] if t]
    assert tokens, "🚨 Faltan tokens de médico o paciente en .env"

    for slug in ("abc", "me", "check-phone"):
        for token in tokens:
            resp = api_context.get(_url(f"/user/{slug}"), headers=_headers(token))
            assert resp.status == 400, (
                f"🚨 AC 20 Fallido (Bloqueante App): GET /user/{slug} devolvió HTTP {resp.status} "
                f"en vez de 400: {resp.text()}"
            )
            assert "Ha habido un error" in resp.text(), (
                f"🚨 AC 20 Fallido: Mensaje inesperado en GET /user/{slug}: {resp.text()}"
            )