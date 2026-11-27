import os

import pytest
from dotenv import load_dotenv

load_dotenv()

pytestmark = pytest.mark.priority_high

ID_PACIENTE_A = os.getenv("DOCA_ID_PACIENTE_A")
ID_PACIENTE_B = os.getenv("DOCA_ID_PACIENTE_B")
ID_DOCTOR_WILLIAM = os.getenv("DOCA_ID_DOCTOR")
ID_TURNO_PENDIENTE = os.getenv("DOCA_ID_TURNO_PENDIENTE")
ID_TURNO_VENCIDO = os.getenv("DOCA_ID_TURNO_VENCIDO_10D")
ID_TURNO_ACEPTADO = os.getenv("DOCA_ID_TURNO_ACEPTADO_HOY")
ID_PACIENTE_SIN_ACCESO = os.getenv("DOCA_ID_PACIENTE_SIN_ACCESO")
ID_EXPEDIENTE = os.getenv("DOCA_ID_EXPEDIENTE")
ID_EXPEDIENTE_VENCIDO = os.getenv("DOCA_ID_EXPEDIENTE_VENCIDO")
ID_ESTUDIO_VENCIDO = os.getenv("DOCA_ID_ESTUDIO_VENCIDO")
ID_LAB_REAL = os.getenv("DOCA_ID_LAB_REAL")


# ==============================================================================
# HELPERS
# ==============================================================================
def _skip_if_no_ids(*ids):
    if not all(ids):
        pytest.skip("A required synthetic fixture ID is not configured.")


def _assert_403_con_mensaje(response, mensaje_esperado, contexto=""):
    if response.status != 403:
        pytest.fail(
            f"{contexto}: expected HTTP 403, got HTTP {response.status}; "
            "response body omitted."
        )
    try:
        body = response.json()
    except ValueError:
        pytest.fail(f"{contexto}: expected a JSON 403 response; body omitted.")
    if not isinstance(body, dict):
        pytest.fail(f"{contexto}: expected a JSON object; body omitted.")
    message = body.get("message") or body.get("msg")
    if not isinstance(message, str) or mensaje_esperado not in message:
        pytest.fail(f"{contexto}: the 403 message did not match the expected category.")


def _assert_200(response, contexto=""):
    if response.status != 200:
        pytest.fail(
            f"{contexto}: expected HTTP 200, got HTTP {response.status}; "
            "response body omitted."
        )


def _assert_preregistro_403(response, mensaje_esperado, contexto=""):
    if response.status != 403:
        pytest.fail(
            f"{contexto}: expected HTTP 403, got HTTP {response.status}; "
            "response body omitted."
        )
    try:
        body = response.json()
    except ValueError:
        pytest.fail(f"{contexto}: expected a JSON 403 response; body omitted.")
    if not isinstance(body, dict):
        pytest.fail(f"{contexto}: expected a JSON object; body omitted.")
    message = body.get("msg")
    if not isinstance(message, str) or mensaje_esperado not in message:
        pytest.fail(f"{contexto}: the required msg field did not match the expected category.")


# ==============================================================================
# TESTS - CONTROL DE ACCESO CLÍNICO
# ==============================================================================
def test_bug_ac3_autor_con_cita_vencida_no_ve_estudios(api_contexts):
    """AC 3: El autor con cita vencida (10 días) debe recibir mensaje de privacidad."""
    _skip_if_no_ids(ID_ESTUDIO_VENCIDO)
    api = api_contexts["medico"]
    response = api.get(f"/analisis/{ID_ESTUDIO_VENCIDO}")
    _assert_403_con_mensaje(response, "Acceso revocado por privacidad", contexto="AC 3 - Autor con cita vencida NO debe ver estudios")


def test_bug_ac3_autor_con_cita_vencida_no_corrige_expediente(
    api_contexts, allow_staging_mutations
):
    """AC 3: El autor con cita vencida NO debe corregir expediente."""
    _skip_if_no_ids(ID_EXPEDIENTE_VENCIDO)
    api = api_contexts["medico"]
    response = api.put(
        f"/updateExpediente/{ID_EXPEDIENTE_VENCIDO}",
        data={"diagnostico": "Test de bug vencido"},
    )
    _assert_403_con_mensaje(response, "Acceso revocado por privacidad", contexto="AC 3 - Autor con cita vencida NO debe corregir expediente")


def test_bug_ac5_reglas_iguales_en_app(api_contexts):
    """AC 5: Las reglas deben ser iguales para web y app."""
    _skip_if_no_ids(ID_ESTUDIO_VENCIDO)
    api = api_contexts["medico_mobile"]
    response = api.get(f"/analisis/{ID_ESTUDIO_VENCIDO}")
    _assert_403_con_mensaje(response, "Acceso revocado por privacidad", contexto="AC 5 - Reglas iguales en app")


# ==============================================================================
# TESTS - FICHA MÍNIMA (Bug de datos de salud expuestos)
# ==============================================================================

def test_bug_ac21_detalle_cita_pendiente_ficha_minima(api_contexts):
    """AC 21: Detalle de cita pendiente DEBE traer solo ficha mínima (sin datos de salud)."""
    _skip_if_no_ids(ID_TURNO_PENDIENTE)
    api = api_contexts["medico"]
    response = api.get(f"/turno/{ID_TURNO_PENDIENTE}")
    
    _assert_200(response, contexto="AC 21 - Detalle de cita pendiente")
    
    data = response.json()
    nested_data = data.get("data")
    paciente = data.get("paciente")
    if not isinstance(paciente, dict) and isinstance(nested_data, dict):
        paciente = nested_data.get("paciente")
    if not isinstance(paciente, dict):
        pytest.fail("AC 21: patient object was missing; response body omitted.")

    campos_minimos = {
        "id",
        "name",
        "lastName",
        "email",
        "phone",
        "userType",
        "isDocaKids",
        "profile_picture_url",
    }
    campos_recibidos = set(paciente)
    if campos_recibidos != campos_minimos:
        faltantes = sorted(campos_minimos - campos_recibidos)
        adicionales = sorted(campos_recibidos - campos_minimos)
        pytest.fail(
            "AC 21: the patient payload did not match the exact minimum profile. "
            f"Missing keys: {faltantes}; unexpected keys: {adicionales}. "
            "Field values omitted."
        )


def test_bug_ac22_detalle_cita_aceptada_ficha_completa(api_contexts):
    """AC 22: Detalle de cita aceptada vigente DEBE traer ficha completa (regresión)."""
    _skip_if_no_ids(ID_TURNO_ACEPTADO)
    api = api_contexts["medico"]
    response = api.get(f"/turno/{ID_TURNO_ACEPTADO}")
    
    _assert_200(response, contexto="AC 22 - Detalle de cita aceptada")
    
    data = response.json()
    nested_data = data.get("data")
    paciente = data.get("paciente")
    if not isinstance(paciente, dict) and isinstance(nested_data, dict):
        paciente = nested_data.get("paciente")
    if not isinstance(paciente, dict):
        pytest.fail("AC 22: patient object was missing; response body omitted.")

    campos_esperados = {"age", "gender", "bloodType", "weight", "height"}
    campos_faltantes = sorted(campos_esperados - set(paciente))
    if campos_faltantes:
        pytest.fail(
            "AC 22: the full patient profile was incomplete. "
            f"Missing keys: {campos_faltantes}; field values omitted."
        )


# ==============================================================================
# TESTS - PRE-REGISTRO (Requieren datos de prueba)
# ==============================================================================

def test_bug_ac6_preregistro_sin_cita_pendiente(api_contexts):
    """AC 6: El médico NO debe leer pre-registro de cita pendiente."""
    _skip_if_no_ids(ID_TURNO_PENDIENTE, ID_PACIENTE_A)
    api = api_contexts["medico"]
    response = api.get(
        f"/getPreregistros?citaId={ID_TURNO_PENDIENTE}&pacienteId={ID_PACIENTE_A}"
    )
    
    # Si la respuesta es 200 con lista vacía, el pre-registro no existe en la BD
    if response.status == 200:
        data = response.json()
        preregistros = data.get("preregistros", [])
        if not preregistros:
            pytest.skip(
                "The pending-appointment fixture has no pre-registration; "
                "the access rule cannot be validated."
            )
    
    _assert_preregistro_403(
        response, "Acceso denegado", contexto="AC 6 - Pre-registro cita pendiente"
    )


def test_bug_ac7_preregistro_cita_vencida(api_contexts):
    """AC 7: El médico NO debe leer pre-registro de cita vencida."""
    _skip_if_no_ids(ID_TURNO_VENCIDO, ID_PACIENTE_A)
    api = api_contexts["medico"]
    response = api.get(
        f"/getPreregistros?citaId={ID_TURNO_VENCIDO}&pacienteId={ID_PACIENTE_A}"
    )
    
    if response.status == 200:
        data = response.json()
        preregistros = data.get("preregistros", [])
        if not preregistros:
            pytest.skip(
                "The expired-appointment fixture has no pre-registration; "
                "the access rule cannot be validated."
            )
    
    _assert_preregistro_403(
        response,
        "Acceso revocado por privacidad",
        contexto="AC 7 - Pre-registro cita vencida",
    )


# ==============================================================================
# TESTS - CONSULTA ATRAZADA (Requiere payload completo)
# ==============================================================================

def test_bug_ac12_consulta_atrasada_no_se_guarda(
    api_contexts, allow_staging_mutations
):
    """AC 12: Guardar consulta de cita atrasada (>7 días) debe fallar con mensaje de privacidad."""
    _skip_if_no_ids(ID_TURNO_VENCIDO)
    api = api_contexts["medico"]
    
    # CORRECCIÓN: enviar payload completo con los campos requeridos
    payload = {
        "turnoId": ID_TURNO_VENCIDO,
        "id_expediente": ID_EXPEDIENTE or "test-exp",
        "motivoConsulta": "Test de bug",
        "diagnostico": "Test",
        "tipoSangre": "O+",
    }
    response = api.post("/createExpediente", data=payload)
    _assert_403_con_mensaje(response, "Acceso revocado por privacidad", contexto="AC 12 - Consulta atrasada")


# ==============================================================================
# TESTS - PEDIDO SUELTO (Requiere labId real)
# ==============================================================================

def test_bug_ac18_pedido_suelto_sin_cita(api_contexts, allow_staging_mutations):
    """AC 18: Crear pedido de análisis sin cita válida debe fallar con 403."""
    _skip_if_no_ids(ID_PACIENTE_SIN_ACCESO, ID_LAB_REAL)
    api = api_contexts["medico"]
    response = api.post(
        "/labtests",
        data={"labId": ID_LAB_REAL, "userId": ID_PACIENTE_SIN_ACCESO},
    )
    _assert_403_con_mensaje(response, "Acceso denegado", contexto="AC 18 - Pedido suelto sin cita")


# ==============================================================================
# TESTS - REGRESIÓN (Deben pasar como hoy)
# ==============================================================================

def test_regresion_ac4_historia_clinica_vigente(
    api_contexts, allow_staging_mutations
):
    """AC 4: Editar historia clínica con acceso vigente debe funcionar."""
    _skip_if_no_ids(ID_PACIENTE_A)
    api = api_contexts["medico"]
    response = api.put(f"/historia-clinica/{ID_PACIENTE_A}", data={"alergias": "Test regresión"})
    _assert_200(response, contexto="AC 4 - Historia clínica con acceso vigente")


def test_regresion_ac27_agenda_accesible(api_contexts):
    """AC 27: La agenda del médico debe ser accesible."""
    _skip_if_no_ids(ID_DOCTOR_WILLIAM)
    api = api_contexts["medico"]
    response = api.post("/doctor-turnos", data={"doctorId": ID_DOCTOR_WILLIAM})
    _assert_200(response, contexto="AC 27 - Agenda del médico")


def test_regresion_ac25_admin_ficha_completa(api_contexts):
    """AC 25: Admin debe recibir ficha completa en detalle de cita."""
    _skip_if_no_ids(ID_TURNO_ACEPTADO)
    api = api_contexts["admin"]
    response = api.get(f"/turno/{ID_TURNO_ACEPTADO}")
    _assert_200(response, contexto="AC 25 - Admin ficha completa")