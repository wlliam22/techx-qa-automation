from datetime import datetime, timedelta, timezone
import json
import os
import time
import uuid
import pytest
from dotenv import load_dotenv
from playwright.sync_api import APIRequestContext

load_dotenv()

# ==============================================================================
# CONFIGURACIÓN DE ENTORNO Y CONTRATOS (DOCA-FEAT-968)
# ==============================================================================
ADMIN_JWT = os.getenv("STAGING_JWT_TOKEN_ADMIN")
ADMIN_ID = os.getenv("DOCA_ID_ADMIN")
DOCTOR_ID = os.getenv("DOCA_ID_DOCTOR")
NON_ADMIN_JWT = os.getenv("STAGING_JWT_TOKEN_LAB") or os.getenv("STAGING_JWT_TOKEN_MEDICO2_PAUL")

# Rutas reales montadas en raíz (sin prefijo /api ni /v1)
ENDPOINTS = {
    "audit_list": "/audit/events",
    "audit_detail": "/audit/events/{source_event_id}/detail",
    "secretarias": "/secretarias",
    "secretaria_by_id": "/secretarias/{id}",
    "users_by_id": "/users/{id}",
    "tyc": "/tyc",
    "categories_predefined": "/servicesLabs/categories/default",
    "subcategories": "/servicesLabs/subcategories",
    "subcategory_by_id": "/servicesLabs/subcategories/{id}",
}


def _utc_now_iso(offset_sec: int = -2) -> str:
    """Genera timestamp ISO 8601 UTC con margen de reloj para filtrar eventos nuevos."""
    dt = datetime.now(timezone.utc) + timedelta(seconds=offset_sec)
    return dt.isoformat().replace("+00:00", "Z")


def _auth_headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


def _extract_events_list(payload: dict | list) -> list[dict]:
    """Normaliza la estructura de respuesta de la lista de auditoría."""
    if isinstance(payload, list):
        return payload
    for key in ("data", "events", "rows", "items"):
        value = payload.get(key)
        if isinstance(value, list):
            return value
        if isinstance(value, dict) and isinstance(value.get("rows"), list):
            return value["rows"]
    return []


def _extract_event_id(event: dict) -> str:
    """Obtiene source_event_id (contrato real) con fallback a event_id / id."""
    return str(event.get("source_event_id") or event.get("event_id") or event.get("id"))


def _poll_audit_events(
    api_context: APIRequestContext,
    entity_type: str,
    actor_id: str | None = None,
    entity_id: str | None = None,
    action: str | None = None,
    since_iso: str | None = None,
    min_count: int = 1,
    timeout_sec: float = 6.0,
) -> list[dict]:
    """
    Consulta la bitácora con polling corto para tolerar la latencia del relay
    (audit_outbox -> audit_events) sin leer eventos históricos previos al test.
    """
    params: dict[str, str | int] = {"entityType": entity_type, "limit": 20}
    if actor_id:
        params["actorId"] = actor_id
    if action:
        params["action"] = action
    if since_iso:
        params["from"] = since_iso

    deadline = time.time() + timeout_sec
    matched: list[dict] = []

    while time.time() < deadline:
        resp = api_context.get(
            ENDPOINTS["audit_list"],
            headers=_auth_headers(ADMIN_JWT),
            params=params,
        )
        assert resp.status == 200, f"🚨 Error consultando bitácora: HTTP {resp.status} - {resp.text()}"
        events = _extract_events_list(resp.json())

        matched = [
            ev
            for ev in events
            if (not entity_id or str(ev.get("entity_id") or ev.get("entityId")) == str(entity_id))
            and (not action or str(ev.get("action")).upper() == action.upper())
        ]
        if len(matched) >= min_count:
            return matched
        time.sleep(0.5)

    return matched


def _get_event_detail(api_context: APIRequestContext, source_event_id: str) -> dict:
    """Obtiene el detalle 'Ver' (Antes/Después) vía POST /audit/events/:sourceEventId/detail."""
    url = ENDPOINTS["audit_detail"].format(source_event_id=source_event_id)
    resp = api_context.post(
        url,
        headers=_auth_headers(ADMIN_JWT),
        data=json.dumps({}),
    )
    assert resp.status == 200, (
        f"🚨 Fallo al abrir detalle del evento {source_event_id}: HTTP {resp.status} - {resp.text()}"
    )
    data = resp.json()
    return data.get("data", data) if isinstance(data, dict) else {}


# ==============================================================================
# DOCA-968-SEC-01 (OWASP A02): Asistente — Creación, Cambio Password y Baja
# ==============================================================================
@pytest.mark.api
@pytest.mark.security
@pytest.mark.business_logic
@pytest.mark.auto_ready
def test_doca_968_sec_01_asistente_password_sin_fuga(api_context: APIRequestContext):
    """
    AC 5, AC 6 y AC 9 | OWASP A02 (Cryptographic Failures):
    - Crear asistente genera CREATE · SECRETARIA_ACCOUNT sin contraseña ni hash.
    - Cambiar teléfono + contraseña (PATCH /secretarias/:id) genera UPDATE · SECRETARIA_ACCOUNT
      con 'contrasena' listada en Campos, pero SIN valor ni hash en Antes/Después.
    - Eliminar asistente genera DELETE · SECRETARIA_ACCOUNT.
    """
    assert ADMIN_JWT and ADMIN_ID, "🚨 Faltan STAGING_JWT_TOKEN_ADMIN o DOCA_ID_ADMIN en .env"

    suffix = uuid.uuid4().hex[:6]
    username = f"qa_asist_{suffix}"
    raw_password_init = f"InitPass!{suffix}9"
    raw_password_new = f"NewSecret!{suffix}7"
    sec_id = None

    try:
        # 1. CREATE asistente (AC 5)
        since_create = _utc_now_iso()
        create_payload = {
            "name": "Lucia QA",
            "lastName": f"Gomez {suffix}",
            "username": username,
            "phone": "5544445555",
            "password": raw_password_init,
        }
        resp_create = api_context.post(
            ENDPOINTS["secretarias"],
            headers=_auth_headers(ADMIN_JWT),
            data=json.dumps(create_payload),
        )
        assert resp_create.status in (200, 201), (
            f"🚨 No se pudo crear asistente: HTTP {resp_create.status} - {resp_create.text()}"
        )
        body_create = resp_create.json()
        sec_obj = body_create.get("secretaria") or body_create.get("data") or body_create
        sec_id = str(sec_obj.get("id"))
        assert sec_id and sec_id != "None", f"🚨 Respuesta sin ID de asistente: {body_create}"

        events_create = _poll_audit_events(
            api_context,
            entity_type="SECRETARIA_ACCOUNT",
            actor_id=ADMIN_ID,
            entity_id=sec_id,
            action="CREATE",
            since_iso=since_create,
        )
        assert len(events_create) >= 1, "🚨 AC 5 Fallido: No se registró CREATE · SECRETARIA_ACCOUNT."
        detail_create = _get_event_detail(api_context, _extract_event_id(events_create[0]))
        serialized_create = json.dumps(detail_create)

        # OWASP A02: Cero fuga de contraseña ni hash bcrypt ($2a$/$2b$)
        assert raw_password_init not in serialized_create, "🚨 OWASP A02: Contraseña en texto plano filtrada en CREATE."
        assert "$2a$" not in serialized_create and "$2b$" not in serialized_create, (
            "🚨 OWASP A02: Hash de contraseña filtrado en CREATE."
        )

        # 2. UPDATE teléfono + contraseña vía PATCH (AC 6 — Caso Borde Crítico)
        since_update = _utc_now_iso()
        update_payload = {
            "phone": "5566667777",
            "password": raw_password_new,
        }
        resp_update = api_context.patch(
            ENDPOINTS["secretaria_by_id"].format(id=sec_id),
            headers=_auth_headers(ADMIN_JWT),
            data=json.dumps(update_payload),
        )
        assert resp_update.status == 200, (
            f"🚨 Error al actualizar asistente: HTTP {resp_update.status} - {resp_update.text()}"
        )

        events_update = _poll_audit_events(
            api_context,
            entity_type="SECRETARIA_ACCOUNT",
            actor_id=ADMIN_ID,
            entity_id=sec_id,
            action="UPDATE",
            since_iso=since_update,
        )
        assert len(events_update) >= 1, "🚨 AC 6 Fallido: No se registró UPDATE · SECRETARIA_ACCOUNT."
        detail_update = _get_event_detail(api_context, _extract_event_id(events_update[0]))
        serialized_update = json.dumps(detail_update)

        changed_fields = (
            detail_update.get("change_fields")
            or detail_update.get("changedFields")
            or detail_update.get("changed_fields")
            or events_update[0].get("change_fields")
            or events_update[0].get("changedFields")
            or []
        )
        changed_lower = [str(f).lower() for f in changed_fields]

        assert any("phone" in f for f in changed_lower), f"🚨 AC 6: Falta 'phone' en Campos: {changed_fields}"
        assert any(k in f for f in changed_lower for k in ("contrasena", "contraseña", "pass")), (
            f"🚨 AC 6 Fallido (Caso Borde): La contraseña desapareció de 'Campos' tras sanitizar: {changed_fields}"
        )
        assert raw_password_new not in serialized_update, "🚨 OWASP A02: Contraseña nueva filtrada en UPDATE."
        assert "$2a$" not in serialized_update and "$2b$" not in serialized_update, (
            "🚨 OWASP A02: Hash de contraseña filtrado en UPDATE."
        )

    finally:
        # 3. DELETE asistente y limpieza (AC 9)
        if sec_id:
            since_del = _utc_now_iso()
            resp_del = api_context.delete(
                ENDPOINTS["secretaria_by_id"].format(id=sec_id),
                headers=_auth_headers(ADMIN_JWT),
            )
            assert resp_del.status in (200, 204), f"🚨 Error al eliminar asistente QA: HTTP {resp_del.status}"
            events_del = _poll_audit_events(
                api_context,
                entity_type="SECRETARIA_ACCOUNT",
                actor_id=ADMIN_ID,
                entity_id=sec_id,
                action="DELETE",
                since_iso=since_del,
            )
            assert len(events_del) >= 1, "🚨 AC 9 Fallido: No se registró DELETE · SECRETARIA_ACCOUNT."


# ==============================================================================
# DOCA-968-SEC-02 (OWASP A05): Documento Legal >2000 chars sin copia de texto
# ==============================================================================
@pytest.mark.api
@pytest.mark.security
@pytest.mark.business_logic
@pytest.mark.auto_ready
def test_doca_968_sec_02_documento_legal_sin_copiar_texto(api_context: APIRequestContext):
    """
    AC 11 | OWASP A05 (Security Misconfiguration / Minimización de datos):
    Publicar un documento legal con texto >2000 caracteres debe registrar
    CREATE · LEGAL_DOCUMENT con tipo, versión y fecha, SIN incluir el contenido HTML/texto.
    """
    assert ADMIN_JWT and ADMIN_ID, "🚨 Faltan STAGING_JWT_TOKEN_ADMIN o DOCA_ID_ADMIN en .env"

    since_tyc = _utc_now_iso()
    sentinel_marker = f"QA_SENTINEL_LEGAL_{uuid.uuid4().hex[:8]}"
    long_html = f"<h1>Aviso de Privacidad QA</h1><p>{sentinel_marker} " + ("Contenido legal extenso. " * 120) + "</p>"
    version_tag = f"99.{int(time.time()) % 10000}"

    payload = {
        "type": "policies",
        "version": version_tag,
        "content": long_html,
    }
    resp = api_context.post(
        ENDPOINTS["tyc"],
        headers=_auth_headers(ADMIN_JWT),
        data=json.dumps(payload),
    )
    assert resp.status in (200, 201), f"🚨 Error publicando documento legal: HTTP {resp.status} - {resp.text()}"

    events = _poll_audit_events(
        api_context,
        entity_type="LEGAL_DOCUMENT",
        actor_id=ADMIN_ID,
        action="CREATE",
        since_iso=since_tyc,
    )
    assert len(events) >= 1, "🚨 AC 11 Fallido: No se registró CREATE · LEGAL_DOCUMENT."
    detail = _get_event_detail(api_context, _extract_event_id(events[0]))
    serialized = json.dumps(detail)

    assert version_tag in serialized, f"🚨 AC 11: La versión '{version_tag}' no aparece en el evento."
    assert sentinel_marker not in serialized, (
        "🚨 AC 11 Fallido (OWASP A05): El texto del documento legal se filtró dentro del evento de bitácora."
    )


# ==============================================================================
# DOCA-968-CP-01 & REG-01: Edición de Tercero vs. Perfil Propio
# ==============================================================================
@pytest.mark.api
@pytest.mark.business_logic
@pytest.mark.auto_ready
def test_doca_968_cp_01_edicion_tercero_vs_perfil_propio(api_context: APIRequestContext):
    """
    AC 2 y AC 4:
    - Editar el teléfono de un tercero (médico) deja 1 evento UPDATE · USER_ACCOUNT solo con 'phone'.
    - Editar el perfil propio del administrador NO genera ningún evento nuevo.
    """
    assert ADMIN_JWT and ADMIN_ID and DOCTOR_ID, (
        "🚨 Faltan STAGING_JWT_TOKEN_ADMIN, DOCA_ID_ADMIN o DOCA_ID_DOCTOR en .env"
    )

    # 1. Perfil propio (AC 4): NO debe generar evento
    since_own = _utc_now_iso()
    resp_own = api_context.patch(
        ENDPOINTS["users_by_id"].format(id=ADMIN_ID),
        headers=_auth_headers(ADMIN_JWT),
        data=json.dumps({"phone": f"+58424{int(time.time()) % 10000000:07d}"}),
    )
    assert resp_own.status == 200, f"🚨 Fallo editando perfil propio: HTTP {resp_own.status} - {resp_own.text()}"

    time.sleep(2.0)
    after_own = _poll_audit_events(
        api_context,
        entity_type="USER_ACCOUNT",
        actor_id=ADMIN_ID,
        entity_id=ADMIN_ID,
        action="UPDATE",
        since_iso=since_own,
        min_count=1,
        timeout_sec=2.0,
    )
    assert len(after_own) == 0, (
        "🚨 AC 4 Fallido: Editar el perfil propio del administrador generó un evento en bitácora."
    )

    # 2. Edición de tercero (AC 2): Solo 'phone' en Campos
    since_doc = _utc_now_iso()
    new_doc_phone = f"+58424{int(time.time()) % 10000000:07d}"
    resp_doc = api_context.patch(
        ENDPOINTS["users_by_id"].format(id=DOCTOR_ID),
        headers=_auth_headers(ADMIN_JWT),
        data=json.dumps({"phone": new_doc_phone}),
    )
    assert resp_doc.status == 200, f"🚨 Fallo editando teléfono de tercero: HTTP {resp_doc.status} - {resp_doc.text()}"

    events_doc = _poll_audit_events(
        api_context,
        entity_type="USER_ACCOUNT",
        actor_id=ADMIN_ID,
        entity_id=DOCTOR_ID,
        action="UPDATE",
        since_iso=since_doc,
    )
    assert len(events_doc) >= 1, "🚨 AC 2 Fallido: No se generó UPDATE · USER_ACCOUNT al editar teléfono de tercero."
    detail_doc = _get_event_detail(api_context, _extract_event_id(events_doc[0]))
    changed = (
        detail_doc.get("change_fields")
        or detail_doc.get("changedFields")
        or detail_doc.get("changed_fields")
        or events_doc[0].get("change_fields")
        or []
    )
    assert changed == ["phone"] or (len(changed) == 1 and "phone" in str(changed[0]).lower()), (
        f"🚨 AC 2 Fallido: El evento incluyó campos no modificados: {changed}"
    )


# ==============================================================================
# DOCA-968-CP-04 & EC-01: Categorías Predefinidas (Idempotencia) + OWASP A01
# ==============================================================================
@pytest.mark.api
@pytest.mark.security
@pytest.mark.business_logic
@pytest.mark.auto_ready
def test_doca_968_cp_04_predefinidas_idempotencia_y_acceso_denegado(api_context: APIRequestContext):
    """
    AC 26 & OWASP A01 (Broken Access Control):
    - Llamar dos veces a la carga de categorías predefinidas por API: la segunda ejecución
      NO debe generar nuevos eventos SERVICE_CATEGORY (sin cambio real = sin evento).
    - Un rol no-admin (Laboratorio / Médico) recibe 403 al intentar leer la bitácora.
    """
    assert ADMIN_JWT and ADMIN_ID, "🚨 Faltan STAGING_JWT_TOKEN_ADMIN o DOCA_ID_ADMIN en .env"

    # 1. Primera ejecución (garantiza que las 20 predefinidas queden activas)
    resp_first = api_context.post(
        ENDPOINTS["categories_predefined"],
        headers=_auth_headers(ADMIN_JWT),
    )
    assert resp_first.status in (200, 201), (
        f"🚨 Error cargando categorías predefinidas: HTTP {resp_first.status} - {resp_first.text()}"
    )
    time.sleep(2.0)

    # 2. Segunda ejecución (idempotente -> 0 eventos nuevos desde este instante)
    since_second = _utc_now_iso(offset_sec=0)
    resp_second = api_context.post(
        ENDPOINTS["categories_predefined"],
        headers=_auth_headers(ADMIN_JWT),
    )
    assert resp_second.status in (200, 201), f"🚨 Fallo en segunda carga predefinida: HTTP {resp_second.status}"

    after_second = _poll_audit_events(
        api_context,
        entity_type="SERVICE_CATEGORY",
        actor_id=ADMIN_ID,
        since_iso=since_second,
        min_count=1,
        timeout_sec=2.5,
    )
    assert len(after_second) == 0, (
        "🚨 AC 26 Fallido: La segunda carga de categorías predefinidas (sin cambios) generó eventos duplicados."
    )

    # 3. OWASP A01: Rol no-admin bloqueado en bitácora
    if NON_ADMIN_JWT:
        resp_forbidden = api_context.get(
            ENDPOINTS["audit_list"],
            headers=_auth_headers(NON_ADMIN_JWT),
        )
        assert resp_forbidden.status in (401, 403), (
            f"🚨 OWASP A01 Fallido: Un usuario no-admin accedió a la bitácora (HTTP {resp_forbidden.status})."
        )