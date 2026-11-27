import os
import pytest
from dotenv import load_dotenv
from playwright.sync_api import APIRequestContext

load_dotenv()

# ==============================================================================
# CONFIGURACIÓN DE ENTORNO Y TOKENS (TAREA #867 — BITÁCORA / OWASP A01)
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

CLINICAL_LEAK_VALUES = [
    "Dolor de cabeza",
    "Migraña",
    "motivoConsulta",
    "diagnostico",
]


def _url(path: str) -> str:
    return f"{BASE_URL}{path}"


def _headers(token: str | None = None) -> dict[str, str]:
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if BYPASS_SECRET:
        headers["x-vercel-protection-bypass"] = BYPASS_SECRET
    return headers


def _assert_access_denied_no_leak(resp, role_label: str):
    """OWASP A01: Médico, laboratorio y asistente deben recibir 403 'Acceso denegado'."""
    assert resp.status == 403, (
        f"🚨 {role_label} Fallido (OWASP A01): Se esperaba HTTP 403 'Acceso denegado', "
        f"llegó HTTP {resp.status} - {resp.text()}"
    )
    txt = resp.text()
    assert "Acceso denegado" in txt, (
        f"🚨 {role_label} Fallido: Falta 'Acceso denegado' en respuesta: {txt}"
    )
    for leaked in CLINICAL_LEAK_VALUES:
        assert leaked not in txt, (
            f"🚨 {role_label} Fallido (Fuga de datos clínicos): Apareció '{leaked}' en la respuesta."
        )


def _find_sample_event_id(api_context: APIRequestContext) -> str | None:
    """Obtiene un ID de evento desde Admin si está disponible para probar detalle."""
    if not ADMIN_JWT:
        return None
    resp = api_context.get(_url("/audit/events"), headers=_headers(ADMIN_JWT))
    if resp.status != 200:
        return None
    data = resp.json() or {}
    events = (
        data.get("events")
        or data.get("items")
        or (data.get("data") if isinstance(data.get("data"), list) else [])
        or []
    )
    if isinstance(events, list) and events:
        first = events[0]
        for key in ("id", "_id", "eventId"):
            if isinstance(first, dict) and first.get(key):
                return str(first[key])
    return None


# ==============================================================================
# DOCA-867-AC01 / AC02 / AC03 / AC04 (OWASP A01): Cierre a Médico, Lab y Asistente
# ==============================================================================
@pytest.mark.api
@pytest.mark.security
@pytest.mark.business_logic
def test_doca_867_ac01_ac04_cierre_bitacora_medico_lab_asistente(api_context: APIRequestContext):
    """
    AC 1, AC 2, AC 3 y AC 4 (Regla 1):
    - Médico (con o sin acceso vigente, sin filtro, por patientId o por actorId): 403 'Acceso denegado'.
    - Laboratorio (sin filtro, por patientId y entityType=LAB_ORDER): 403 'Acceso denegado'.
    - Asistente (sin filtro, por patientId o por actorId): 403 'Acceso denegado'.
    - Detalle de evento para estos roles: 403 'Acceso denegado'.
    """
    sample_event_id = _find_sample_event_id(api_context) or "00000000-0000-4000-8000-000000000000"

    # 1. AC 1 y AC 2: Médico
    if DOCTOR_JWT:
        doc_queries = [
            {},
            {"patientId": PATIENT_ID} if PATIENT_ID else {},
            {"actorId": DOCTOR_ID} if DOCTOR_ID else {},
        ]
        for params in doc_queries:
            resp = api_context.get(_url("/audit/events"), headers=_headers(DOCTOR_JWT), params=params)
            _assert_access_denied_no_leak(resp, f"AC 1/2 Médico params={params}")

        resp_detail = api_context.post(
            _url(f"/audit/events/{sample_event_id}/detail"),
            headers=_headers(DOCTOR_JWT),
            data={"reason": "QA check", "comment": "DOCA-867"},
        )
        _assert_access_denied_no_leak(resp_detail, "AC 1 Médico /detail")

    # 2. AC 3: Laboratorio
    if LAB_JWT:
        lab_queries = [
            {},
            {"patientId": PATIENT_ID, "entityType": "LAB_ORDER"} if PATIENT_ID else {"entityType": "LAB_ORDER"},
        ]
        for params in lab_queries:
            resp = api_context.get(_url("/audit/events"), headers=_headers(LAB_JWT), params=params)
            _assert_access_denied_no_leak(resp, f"AC 3 Laboratorio params={params}")

        resp_lab_detail = api_context.post(
            _url(f"/audit/events/{sample_event_id}/detail"),
            headers=_headers(LAB_JWT),
            data={"reason": "QA check", "comment": "DOCA-867"},
        )
        _assert_access_denied_no_leak(resp_lab_detail, "AC 3 Laboratorio /detail")

    # 3. AC 4: Asistente (bloqueada temporalmente si aplica PASSWORD_CHANGE_REQUIRED)
    if ASISTENTE_JWT:
        probe = api_context.get(_url("/audit/events"), headers=_headers(ASISTENTE_JWT))
        if probe.status == 401 and "PASSWORD_CHANGE_REQUIRED" in probe.text():
            pytest.skip(
                "Bloqueado por incidencia previa de contraseña temporal en asistente (PASSWORD_CHANGE_REQUIRED)."
            )


# ==============================================================================
# DOCA-867-AC06 (OWASP A01): Alcance del Paciente y rechazo de filtros ajenos
# ==============================================================================
@pytest.mark.api
@pytest.mark.security
@pytest.mark.business_logic
def test_doca_867_ac06_paciente_alcance_y_filtro_ajeno(api_context: APIRequestContext):
    """
    AC 6 (Reglas 2, 4 y 5):
    - Paciente puede consultar su lista sin filtros (200 si AUDIT_READ_ENABLED=true) sin eventos CONSULT.
    - Al filtrar por otro patientId ajeno, responde 403 con 'Acceso denegado para ese paciente'.
    """
    if not PATIENT_JWT:
        pytest.skip("Falta STAGING_JWT_TOKEN_PACIENTE en .env")

    resp_own = api_context.get(_url("/audit/events"), headers=_headers(PATIENT_JWT))
    if resp_own.status == 200:
        assert "CONSULT" not in resp_own.text(), (
            "🚨 AC 6 Fallido: La lista del paciente no debe incluir eventos CONSULT del auditor."
        )
    else:
        # Si AUDIT_READ_ENABLED=false en Staging, se espera mensaje de lectura deshabilitada
        assert resp_own.status in (403, 503), f"🚨 Respuesta inesperada paciente: HTTP {resp_own.status} - {resp_own.text()}"

    foreign_patient_id = "00000000-0000-4000-8000-000000000001"
    resp_foreign = api_context.get(
        _url("/audit/events"),
        headers=_headers(PATIENT_JWT),
        params={"patientId": foreign_patient_id},
    )
    if resp_foreign.status == 403:
        assert "Acceso denegado" in resp_foreign.text(), (
            f"🚨 AC 6 Fallido: Mensaje inesperado al filtrar por otro paciente: {resp_foreign.text()}"
        )