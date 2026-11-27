import os
import time
from datetime import datetime, timezone
import pytest
import requests
from dotenv import load_dotenv

load_dotenv()

# ==============================================================================
# CONFIGURACIÓN DE ENTORNO Y TOKENS (TAREA #975 — BITÁCORA LECTURAS Y PREREGISTRO)
# ==============================================================================
API_URL = (
    os.getenv("DOCA_API_URL")
    or os.getenv("DOCA_BASE_URL")
    or "https://test-docappoint.techxmx.com"
).rstrip("/")

BYPASS_SECRET = os.getenv("VERCEL_DOCAPPOINT_BYPASS_SECRET")

ADMIN_JWT = os.getenv("STAGING_JWT_TOKEN_ADMIN")
DOCTOR_JWT = os.getenv("STAGING_JWT_TOKEN_MEDICO2_PAUL")
PATIENT_JWT = os.getenv("STAGING_JWT_TOKEN_PACIENTE")
LAB_JWT = os.getenv("STAGING_JWT_TOKEN_LAB")

SEED_PATIENT_ID = (
    os.getenv("DOCA_975_PATIENT_ID")
    or os.getenv("DOCA_ID_PACIENTE_B")
    or os.getenv("DOCA_ID_PACIENTE_A")
)
SEED_DOCTOR_ID = os.getenv("DOCA_975_DOCTOR_ID") or os.getenv("DOCA_ID_DOCTOR")
SEED_EXPEDIENTE_ID = os.getenv("DOCA_975_EXPEDIENTE_ID") or os.getenv("DOCA_ID_EXPEDIENTE")
SEED_RECETA_ID = os.getenv("DOCA_975_RECETA_ID")
SEED_ANALISIS_ID = os.getenv("DOCA_975_ANALISIS_ID") or os.getenv("DOCA_ID_ESTUDIO")
SEED_CITA_ID = os.getenv("DOCA_975_CITA_ID")
SEED_PREREGISTRO_ID = os.getenv("DOCA_975_PREREGISTRO_ID")


def _headers(token: str | None) -> dict[str, str]:
    headers: dict[str, str] = {"Accept": "application/json, text/plain, */*"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if BYPASS_SECRET:
        headers["x-vercel-protection-bypass"] = BYPASS_SECRET
    return headers


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _extraer_lista(payload: object) -> list[dict]:
    if isinstance(payload, list):
        return [x for x in payload if isinstance(x, dict)]
    if isinstance(payload, dict):
        for key in (
            "events",
            "items",
            "data",
            "rows",
            "expedientes",
            "recetas",
            "prescriptions",
            "analisis",
            "analyses",
            "resources",
            "documents",
            "ordenes",
            "orders",
            "citas",
            "appointments",
            "preregistros",
            "notifications",
        ):
            val = payload.get(key)
            if isinstance(val, list):
                return [x for x in val if isinstance(x, dict)]
        if isinstance(payload.get("data"), dict):
            return _extraer_lista(payload["data"])
    return []


def _extraer_id(item: dict, keys: tuple[str, ...]) -> str | None:
    for k in keys:
        val = item.get(k)
        if val is not None and str(val).strip():
            return str(val).strip()
    return None


def _buscar_cita_accesible(
    doctor_jwt: str | None,
    patient_id: str | None,
    candidato: str | None,
) -> str | None:
    """Devuelve un citaId donde DOCTOR_JWT obtenga 200 en /preregistro-contexto/:citaId."""
    if not doctor_jwt:
        return None

    candidatos: list[str] = []
    if candidato:
        candidatos.append(candidato)

    if SEED_DOCTOR_ID:
        try:
            r = requests.get(
                f"{API_URL}/turnosOcupados",
                headers=_headers(doctor_jwt),
                params={"doctorId": SEED_DOCTOR_ID},
                timeout=15,
            )
            if r.status_code == 200:
                for item in _extraer_lista(r.json()):
                    item_patient = _extraer_id(item, ("userId", "pacienteId", "patientId"))
                    cid = _extraer_id(item, ("id", "citaId", "turnoId"))
                    if cid and (not patient_id or not item_patient or item_patient == patient_id):
                        if cid not in candidatos:
                            candidatos.append(cid)
        except Exception:
            pass

    for cid in candidatos:
        try:
            r = requests.get(
                f"{API_URL}/preregistro-contexto/{cid}",
                headers=_headers(doctor_jwt),
                timeout=15,
            )
            if r.status_code == 200:
                return cid
        except Exception:
            pass

    return None


def _descubrir_contexto_fresco() -> dict[str, str | None]:
    """Consulta en vivo la API de Staging para capturar IDs frescos en cada corrida."""
    ctx: dict[str, str | None] = {
        "patient_id": SEED_PATIENT_ID,
        "doctor_id": SEED_DOCTOR_ID,
        "expediente_id": SEED_EXPEDIENTE_ID,
        "receta_id": SEED_RECETA_ID,
        "analisis_id": SEED_ANALISIS_ID,
        "resource_id": None,
        "cita_id": None,
        "preregistro_id": SEED_PREREGISTRO_ID,
    }

    if PATIENT_JWT:
        params_exp = {"pacienteId": ctx["patient_id"]} if ctx["patient_id"] else {}
        r = requests.get(
            f"{API_URL}/getExpedienteByPatientId",
            headers=_headers(PATIENT_JWT),
            params=params_exp,
            timeout=20,
        )
        if r.status_code == 200:
            items = _extraer_lista(r.json())
            if items:
                first = items[0]
                ctx["expediente_id"] = (
                    _extraer_id(first, ("id", "id_expediente", "expedienteId"))
                    or ctx["expediente_id"]
                )
                ctx["patient_id"] = (
                    _extraer_id(first, ("pacienteId", "patientId", "userId"))
                    or ctx["patient_id"]
                )

    if PATIENT_JWT:
        params_rec = {"pacienteId": ctx["patient_id"]} if ctx["patient_id"] else {}
        r = requests.get(
            f"{API_URL}/recetas",
            headers=_headers(PATIENT_JWT),
            params=params_rec,
            timeout=20,
        )
        if r.status_code == 200:
            items = _extraer_lista(r.json())
            if items:
                ctx["receta_id"] = (
                    _extraer_id(items[0], ("id", "receta_id", "recetaId"))
                    or ctx["receta_id"]
                )

    if DOCTOR_JWT and ctx["expediente_id"]:
        r = requests.get(
            f"{API_URL}/getAnalisisByExpedienteId",
            headers=_headers(DOCTOR_JWT),
            params={
                "id_expediente": ctx["expediente_id"],
                "expedienteId": ctx["expediente_id"],
            },
            timeout=20,
        )
        if r.status_code == 200:
            items = _extraer_lista(r.json())
            if items:
                ctx["analisis_id"] = (
                    _extraer_id(items[0], ("id", "id_analisis", "analisisId"))
                    or ctx["analisis_id"]
                )

    if PATIENT_JWT and ctx["patient_id"] and not ctx["analisis_id"]:
        r = requests.get(
            f"{API_URL}/pacientes/{ctx['patient_id']}/ordenes-lab",
            headers=_headers(PATIENT_JWT),
            timeout=20,
        )
        if r.status_code == 200:
            items = _extraer_lista(r.json())
            if items:
                ctx["analisis_id"] = (
                    _extraer_id(items[0], ("id_analisis", "analisisId", "id"))
                    or ctx["analisis_id"]
                )

    if (DOCTOR_JWT or PATIENT_JWT) and ctx["analisis_id"]:
        jwt_res = DOCTOR_JWT or PATIENT_JWT
        r = requests.get(
            f"{API_URL}/v2/analisis/{ctx['analisis_id']}/resources",
            headers=_headers(jwt_res),
            timeout=20,
        )
        if r.status_code == 200:
            items = _extraer_lista(r.json())
            if items:
                ctx["resource_id"] = _extraer_id(items[0], ("id", "resourceId"))

    ctx["cita_id"] = _buscar_cita_accesible(DOCTOR_JWT, ctx["patient_id"], SEED_CITA_ID)

    if (DOCTOR_JWT or ADMIN_JWT) and (ctx["patient_id"] or ctx["cita_id"]):
        params_pre = {"pacienteId": ctx["patient_id"]} if ctx["patient_id"] else {"citaId": ctx["cita_id"]}
        for tok in (DOCTOR_JWT, ADMIN_JWT):
            if not tok:
                continue
            r = requests.get(
                f"{API_URL}/getPreregistros",
                headers=_headers(tok),
                params=params_pre,
                timeout=20,
            )
            if r.status_code == 200:
                items = _extraer_lista(r.json())
                if items:
                    first_pre = items[0]
                    ctx["preregistro_id"] = (
                        _extraer_id(first_pre, ("id", "preregistroId"))
                        or ctx["preregistro_id"]
                    )
                    ctx["patient_id"] = (
                        _extraer_id(first_pre, ("pacienteId", "patientId"))
                        or ctx["patient_id"]
                    )
                break

    return ctx


@pytest.fixture(scope="module")
def fresh_ctx() -> dict[str, str | None]:
    ctx = _descubrir_contexto_fresco()
    print(f"\n🔎 [975] Contexto fresco capturado: {ctx}")
    return ctx


def _consultar_audit_events(
    since_iso: str,
    patient_id: str | None = None,
    action: str | None = None,
    entity_type: str | None = None,
    wait_relay_sec: float = 10.0,
) -> list[dict]:
    """Espera el ciclo del relay de audit_outbox (~5s) y consulta GET /audit/events."""
    if not ADMIN_JWT:
        pytest.skip("Falta STAGING_JWT_TOKEN_ADMIN en .env para consultar /audit/events")

    time.sleep(wait_relay_sec)
    params: dict[str, str | int] = {"page": 1, "limit": 100, "from": since_iso}
    if patient_id:
        params["patientId"] = patient_id
    if action:
        params["action"] = action
    if entity_type:
        params["entityType"] = entity_type

    resp = requests.get(
        f"{API_URL}/audit/events",
        headers=_headers(ADMIN_JWT),
        params=params,
        timeout=30,
    )
    assert resp.status_code == 200, (
        f"Error consultando GET /audit/events: HTTP {resp.status_code} - {resp.text[:300]}"
    )
    return _extraer_lista(resp.json())


# ==============================================================================
# LECTURAS CLAVE (MUESTRA DE LAS 19 RUTAS + SONDA GENERAL DE AUDITORÍA)
# ==============================================================================
@pytest.mark.business_logic
def test_doca_975_read_historia_clinica(fresh_ctx):
    patient_id = fresh_ctx["patient_id"]
    if not DOCTOR_JWT or not patient_id:
        pytest.skip("Falta STAGING_JWT_TOKEN_MEDICO2_PAUL o patient_id")

    since = _utc_now_iso()
    resp = requests.get(
        f"{API_URL}/historia-clinica",
        headers=_headers(DOCTOR_JWT),
        params={"pacienteId": patient_id},
        timeout=30,
    )
    assert resp.status_code == 200, f"GET /historia-clinica -> HTTP {resp.status_code}"

    events = _consultar_audit_events(since_iso=since, patient_id=patient_id, action="READ")
    print(f"\n📋 [975] Eventos READ tras /historia-clinica: {events}")
    assert any(
        str(ev.get("entityType", ev.get("entity_type", ""))).upper() == "HISTORIA_CLINICA"
        for ev in events
    ), f"No se registró READ · HISTORIA_CLINICA. Eventos: {events}"


@pytest.mark.business_logic
def test_doca_975_read_expediente_y_recetas(fresh_ctx):
    patient_id = fresh_ctx["patient_id"]
    expediente_id = fresh_ctx["expediente_id"]
    receta_id = fresh_ctx["receta_id"]
    if not PATIENT_JWT or not patient_id:
        pytest.skip("Falta STAGING_JWT_TOKEN_PACIENTE o patient_id")

    since = _utc_now_iso()
    r_exp = requests.get(
        f"{API_URL}/getExpedienteByPatientId",
        headers=_headers(PATIENT_JWT),
        params={"pacienteId": patient_id},
        timeout=30,
    )
    assert r_exp.status_code == 200, f"GET /getExpedienteByPatientId -> HTTP {r_exp.status_code}"

    if expediente_id:
        r_one = requests.get(
            f"{API_URL}/getExpedienteByExpedienteId/{expediente_id}",
            headers=_headers(PATIENT_JWT),
            timeout=30,
        )
        assert r_one.status_code == 200, (
            f"GET /getExpedienteByExpedienteId/{expediente_id} -> HTTP {r_one.status_code}"
        )

    r_rec = requests.get(
        f"{API_URL}/recetas",
        headers=_headers(PATIENT_JWT),
        params={"pacienteId": patient_id},
        timeout=30,
    )
    assert r_rec.status_code == 200, f"GET /recetas -> HTTP {r_rec.status_code}"

    if receta_id:
        r_rec_one = requests.get(
            f"{API_URL}/recetas/{receta_id}",
            headers=_headers(PATIENT_JWT),
            timeout=30,
        )
        assert r_rec_one.status_code == 200, f"GET /recetas/{receta_id} -> HTTP {r_rec_one.status_code}"

    events = _consultar_audit_events(since_iso=since, patient_id=patient_id, action="READ")
    print(f"\n📋 [975] Eventos READ tras expedientes/recetas: {events}")
    assert len(events) >= 1, "No se registraron eventos READ tras consultar expedientes/recetas"


@pytest.mark.business_logic
def test_doca_975_read_analisis_ordenes_y_documentos(fresh_ctx):
    patient_id = fresh_ctx["patient_id"]
    analisis_id = fresh_ctx["analisis_id"]
    if not PATIENT_JWT or not patient_id:
        pytest.skip("Falta STAGING_JWT_TOKEN_PACIENTE o patient_id")

    since = _utc_now_iso()
    r_ord = requests.get(
        f"{API_URL}/pacientes/{patient_id}/ordenes-lab",
        headers=_headers(PATIENT_JWT),
        timeout=30,
    )
    assert r_ord.status_code == 200, (
        f"GET /pacientes/{patient_id}/ordenes-lab -> HTTP {r_ord.status_code}"
    )

    r_docs = requests.get(
        f"{API_URL}/patient-documents",
        headers=_headers(PATIENT_JWT),
        params={"patientId": patient_id},
        timeout=30,
    )
    if r_docs.status_code in (400, 403) and DOCTOR_JWT:
        r_docs = requests.get(
            f"{API_URL}/patient-documents",
            headers=_headers(DOCTOR_JWT),
            params={"patientId": patient_id},
            timeout=30,
        )
    assert r_docs.status_code == 200, (
        f"GET /patient-documents -> HTTP {r_docs.status_code} ({r_docs.text[:200]})"
    )

    if analisis_id:
        r_an = requests.get(
            f"{API_URL}/analisis/{analisis_id}",
            headers=_headers(PATIENT_JWT),
            timeout=30,
        )
        assert r_an.status_code == 200, f"GET /analisis/{analisis_id} -> HTTP {r_an.status_code}"

    events = _consultar_audit_events(since_iso=since, patient_id=patient_id, action="READ")
    print(f"\n📋 [975] Eventos READ tras órdenes/documentos/análisis: {events}")
    assert len(events) >= 1, "No se registraron eventos READ tras consultar órdenes/documentos/análisis"


@pytest.mark.business_logic
def test_doca_975_read_preregistro_contexto_y_listado(fresh_ctx):
    cita_id = fresh_ctx["cita_id"]
    patient_id = fresh_ctx["patient_id"]
    if not DOCTOR_JWT or not cita_id:
        pytest.skip("No se encontró citaId accesible para DOCTOR_JWT")

    since = _utc_now_iso()
    r_ctx = requests.get(
        f"{API_URL}/preregistro-contexto/{cita_id}",
        headers=_headers(DOCTOR_JWT),
        timeout=30,
    )
    assert r_ctx.status_code == 200, f"GET /preregistro-contexto/{cita_id} -> HTTP {r_ctx.status_code}"

    params_list = {"pacienteId": patient_id} if patient_id else {"citaId": cita_id}
    r_list = requests.get(
        f"{API_URL}/getPreregistros",
        headers=_headers(DOCTOR_JWT),
        params=params_list,
        timeout=30,
    )
    if r_list.status_code == 403 and ADMIN_JWT:
        r_list = requests.get(
            f"{API_URL}/getPreregistros",
            headers=_headers(ADMIN_JWT),
            params=params_list,
            timeout=30,
        )

    if r_list.status_code == 403:
        pytest.skip(
            f"GET /getPreregistros devolvió 403 en este contexto/rol ({r_list.text[:160]})"
        )

    assert r_list.status_code == 200, (
        f"GET /getPreregistros -> HTTP {r_list.status_code} ({r_list.text[:200]})"
    )

    events = _consultar_audit_events(since_iso=since, patient_id=None, action="READ")
    print(f"\n📋 [975] Eventos READ tras preregistro-contexto/getPreregistros: {events}")
    assert any(cita_id in str(ev) for ev in events), (
        f"No apareció READ para cita {cita_id} ni eventos nuevos en getPreregistros. Eventos: {events}"
    )


# ==============================================================================
# ESCRITURAS DE PRE-REGISTRO (CREATE / UPDATE -> PREREGISTRO)
# ==============================================================================
@pytest.mark.business_logic
def test_doca_975_write_preregistro_create_y_update(fresh_ctx):
    cita_id = fresh_ctx["cita_id"]
    patient_id = fresh_ctx["patient_id"]
    if not cita_id or not patient_id:
        pytest.skip("Falta cita_id o patient_id para probar CREATE/UPDATE de pre-registro")

    since = _utc_now_iso()
    payload_create = {
        "citaId": cita_id,
        "pacienteId": patient_id,
        "motivoConsulta": "Control QA #975",
        "sintomas": "Chequeo preventivo",
    }
    r_create = requests.post(
        f"{API_URL}/createPreregistro",
        headers=_headers(PATIENT_JWT or DOCTOR_JWT),
        json=payload_create,
        timeout=30,
    )

    pre_id = fresh_ctx["preregistro_id"]
    if r_create.status_code in (200, 201):
        data = r_create.json()
        pre_id = (
            _extraer_id(data, ("id", "preregistroId"))
            or _extraer_id(
                data.get("data", {}) if isinstance(data, dict) else {},
                ("id", "preregistroId"),
            )
            or pre_id
        )

    if pre_id:
        r_upd = requests.put(
            f"{API_URL}/updatePreregistro/{pre_id}",
            headers=_headers(DOCTOR_JWT or PATIENT_JWT),
            json={"motivoConsulta": "Control QA #975 actualizado"},
            timeout=30,
        )
        assert r_upd.status_code in (200, 204), (
            f"PUT /updatePreregistro/{pre_id} -> HTTP {r_upd.status_code} ({r_upd.text[:200]})"
        )
    elif r_create.status_code not in (200, 201):
        pytest.skip(
            f"No se pudo crear ni editar pre-registro en este estado (POST={r_create.status_code}, pre_id={pre_id})"
        )

    events = _consultar_audit_events(since_iso=since, patient_id=None, action=None)
    print(f"\n📋 [975] Eventos de auditoría tras CREATE/UPDATE pre-registro: {events}")
    assert len(events) >= 1, "No se registraron eventos de auditoría tras alta/edición de pre-registro"


# ==============================================================================
# EXCLUSIONES: SIN DATOS ENTREGADOS / RECURSO INEXISTENTE -> NO DEBE DEJAR READ
# ==============================================================================
@pytest.mark.business_logic
def test_doca_975_sin_datos_no_deja_read(fresh_ctx):
    patient_id = fresh_ctx["patient_id"]
    if not PATIENT_JWT or not patient_id:
        pytest.skip("Falta STAGING_JWT_TOKEN_PACIENTE o patient_id")

    since = _utc_now_iso()
    resp = requests.get(
        f"{API_URL}/getExpedienteByExpedienteId/exp-inexistente-975-qa",
        headers=_headers(PATIENT_JWT),
        timeout=30,
    )
    assert resp.status_code in (400, 403, 404, 500), (
        f"Código inesperado ante recurso inexistente: HTTP {resp.status_code}"
    )

    reads = _consultar_audit_events(
        since_iso=since,
        patient_id=patient_id,
        action="READ",
        entity_type="EXPEDIENTE",
    )
    assert not any("exp-inexistente-975-qa" in str(ev) for ev in reads), (
        f"Se generó READ en respuesta sin datos entregados: {reads}"
    )