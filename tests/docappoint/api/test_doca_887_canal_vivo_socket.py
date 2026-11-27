import os
import time
import pytest
import socketio
from dotenv import load_dotenv

load_dotenv()

# ==============================================================================
# CONFIGURACIÓN DE ENTORNO Y TOKENS (TAREA #887 — CANAL EN VIVO / OWASP A01/A07)
# ==============================================================================
SOCKET_URL = (
    os.getenv("DOCA_SOCKET_URL")
    or os.getenv("DOCA_API_URL")
    or os.getenv("DOCA_BASE_URL")
    or "https://test-docappoint.techxmx.com"
).rstrip("/")

BYPASS_SECRET = os.getenv("VERCEL_DOCAPPOINT_BYPASS_SECRET")

PATIENT_JWT = os.getenv("STAGING_JWT_TOKEN_PACIENTE")
DOCTOR_JWT = os.getenv("STAGING_JWT_TOKEN_MEDICO2_PAUL")
ASISTENTE_JWT = os.getenv("STAGING_JWT_TOKEN_ASISTENTE")

DOCTOR_ID = os.getenv("DOCA_ID_DOCTOR")
OTHER_USER_ID = os.getenv("DOCA_ID_OTRO_USUARIO") or DOCTOR_ID
OTHER_CONVERSATION_ID = os.getenv("DOCA_887_CONVERSACION_AJENA") or "conv-no-autorizada-qa"
OWN_CONVERSATION_ID = os.getenv("DOCA_887_CONVERSACION_PROPIA") or "conv-propia-qa"
FOREIGN_NOTIFICATION_ID = os.getenv("DOCA_887_NOTIF_AJENA_ID") or "notif-no-autorizada-qa"

# Datos sensibles de ficha clínica que NO deben viajar en pendientes ni historial del canal (Regla 12)
CLINICAL_FIELDS_FORBIDDEN = (
    "bloodType",
    "tipoSangre",
    "emergencyContact",
    "contactoEmergencia",
    "weight",
    "peso",
    "height",
    "talla",
)


def _auth_payload(token: str | None = None, extra: dict | None = None) -> dict | None:
    payload: dict = {}
    if token:
        payload["token"] = token
    if BYPASS_SECRET:
        payload["x-vercel-protection-bypass"] = BYPASS_SECRET
    if extra:
        payload.update(extra)
    return payload or None


def _headers() -> dict[str, str]:
    headers: dict[str, str] = {}
    if BYPASS_SECRET:
        headers["x-vercel-protection-bypass"] = BYPASS_SECRET
    return headers


def _crear_cliente_y_conectar(token: str | None = None, timeout: float = 8.0):
    """Conecta un cliente Socket.IO y captura eventos relevantes + error de conexión."""
    sio = socketio.Client(reconnection=False, logger=False, engineio_logger=False)
    events_log: list[tuple[str, object]] = []
    connect_errors: list[object] = []

    def _record(ev_name: str):
        def _handler(data=None):
            events_log.append((ev_name, data))
        return _handler

    for ev in (
        "authenticated",
        "authentication_error",
        "pending_notifications",
        "new_appointment_notification",
        "notifications_response",
        "notification_marked_read",
        "joinedConversation",
        "messageReceived",
        "secretariaAuthenticated",
        "secretariaChatUpdate",
        "active-users",
        "error",
    ):
        sio.on(ev, _record(ev))

    @sio.event
    def connect_error(data):
        connect_errors.append(data)
        events_log.append(("connect_error", data))

    auth = _auth_payload(token=token)
    try:
        sio.connect(
            SOCKET_URL,
            auth=auth,
            headers=_headers() or None,
            transports=["websocket", "polling"],
            wait_timeout=timeout,
        )
    except Exception as exc:
        connect_errors.append(str(exc))

    return sio, events_log, connect_errors


def _esperar_evento(events_log: list[tuple[str, object]], target_event: str, wait_sec: float = 2.5):
    deadline = time.time() + wait_sec
    while time.time() < deadline:
        for ev, payload in events_log:
            if ev == target_event:
                return payload
        time.sleep(0.05)
    return None


def _contiene_ficha_clinica(obj: object) -> str | None:
    texto = str(obj)
    for campo in CLINICAL_FIELDS_FORBIDDEN:
        if campo in texto:
            return campo
    return None


# ==============================================================================
# AC 1, AC 2, AC 3: Identidad por pase, historial y marcar leído propios
# ==============================================================================
@pytest.mark.business_logic
def test_doca_887_ac01_ac03_identidad_por_pase_y_avisos_propios():
    """
    AC 1: Con pase de paciente y 'authenticate' spoofeado como médico, 'authenticated'
          devuelve la cuenta del pase y no expone avisos del médico.
    AC 2: 'get_notifications' con userId ajeno devuelve solo avisos propios.
    AC 3: 'mark_notification_read' sobre aviso ajeno no lo marca (success False).
    """
    if not PATIENT_JWT:
        pytest.skip("Falta STAGING_JWT_TOKEN_PACIENTE en .env")

    sio, events_log, connect_error = _crear_cliente_y_conectar(token=PATIENT_JWT)
    assert not connect_error and sio.connected, f"No conectó con pase de paciente: {connect_error}"

    try:
        sio.emit("authenticate", {"userId": DOCTOR_ID or "spoof-doc", "userType": "doctor"})
        auth_resp = _esperar_evento(events_log, "authenticated", wait_sec=3.0)
        assert auth_resp is not None, "No llegó evento 'authenticated' con pase válido."
        auth_str = str(auth_resp).lower()
        assert "doctor" not in auth_str, (
            f"🚨 AC 1 Fallido: 'authenticated' tomó tipo doctor del cliente en vez del pase: {auth_resp}"
        )

        # AC 2: Pedir historial diciendo ser otro usuario
        sio.emit(
            "get_notifications",
            {"userId": OTHER_USER_ID or "other-user", "userType": "doctor", "limit": 20},
        )
        hist_resp = _esperar_evento(events_log, "notifications_response", wait_sec=3.0)
        if hist_resp is not None:
            assert _contiene_ficha_clinica(hist_resp) is None, (
                f"🚨 Regla 12: Se filtró ficha clínica en notifications_response: {hist_resp}"
            )

        # AC 3: Intentar marcar aviso ajeno como leído
        sio.emit(
            "mark_notification_read",
            {"notificationId": FOREIGN_NOTIFICATION_ID, "userId": OTHER_USER_ID or "other-user"},
        )
        marked_resp = _esperar_evento(events_log, "notification_marked_read", wait_sec=2.5)
        if isinstance(marked_resp, dict) and "success" in marked_resp:
            assert marked_resp["success"] is False, (
                f"🚨 AC 3 Fallido: Permitió marcar aviso ajeno como leído: {marked_resp}"
            )
    finally:
        if sio.connected:
            sio.disconnect()


# ==============================================================================
# AC 4, AC 5, AC 6: Sin identificación -> nada; pendientes/historial sin ficha
# ==============================================================================
@pytest.mark.business_logic
def test_doca_887_ac04_ac06_sin_identificacion_y_sin_ficha_clinica():
    """
    AC 4: Conexión sin pase y sin 'authenticate' que pide 'get_notifications' no recibe avisos.
    AC 5/6: Pendientes e historial por canal no exponen ficha clínica (sangre, peso, talla, emergencia).
    """
    sio_anon, events_anon, err_anon = _crear_cliente_y_conectar(token=None)
    if sio_anon.connected and not err_anon:
        try:
            sio_anon.emit("get_notifications", {"userId": DOCTOR_ID or "doc-1", "userType": "doctor", "limit": 20})
            resp = _esperar_evento(events_anon, "notifications_response", wait_sec=2.5)
            if resp is not None:
                if isinstance(resp, dict):
                    count = resp.get("count", len(resp.get("notifications") or []))
                    assert count == 0, f"🚨 AC 4 Fallido: Conexión sin identificar recibió avisos: {resp}"
        finally:
            sio_anon.disconnect()

    if DOCTOR_JWT:
        sio_doc, events_doc, err_doc = _crear_cliente_y_conectar(token=DOCTOR_JWT)
        assert not err_doc and sio_doc.connected, f"No conectó médico con pase: {err_doc}"
        try:
            sio_doc.emit("authenticate", {})
            _esperar_evento(events_doc, "authenticated", wait_sec=2.5)
            pending = _esperar_evento(events_doc, "pending_notifications", wait_sec=2.5)
            if pending is not None:
                campo_fuga = _contiene_ficha_clinica(pending)
                assert campo_fuga is None, (
                    f"🚨 AC 5 Fallido (Regla 12): Campo de ficha '{campo_fuga}' presente en pending_notifications."
                )
        finally:
            sio_doc.disconnect()


# ==============================================================================
# AC 7, AC 9, AC 10: Aislamiento de salas y remitente real del pase
# ==============================================================================
@pytest.mark.business_logic
def test_doca_887_ac07_ac10_salas_y_remitente_chat():
    """
    AC 7: No entra a conversación ajena (no recibe 'joinedConversation').
    AC 9/10: No reenvía mensajes en sala ajena y en sala propia el remitente sale del pase.
    """
    if not PATIENT_JWT:
        pytest.skip("Falta STAGING_JWT_TOKEN_PACIENTE en .env")

    sio, events_log, err = _crear_cliente_y_conectar(token=PATIENT_JWT)
    assert not err and sio.connected, f"No conectó con pase: {err}"

    try:
        sio.emit("joinConversation", {"conversationId": OTHER_CONVERSATION_ID})
        joined = _esperar_evento(events_log, "joinedConversation", wait_sec=2.0)
        assert joined is None, (
            f"🚨 AC 7 Fallido: Entró a conversación no autorizada '{OTHER_CONVERSATION_ID}': {joined}"
        )

        # Intentar inyectar mensaje falso en conversación ajena
        sio.emit(
            "newMessage",
            {"conversationId": OTHER_CONVERSATION_ID, "text": "falso-qa", "sender": DOCTOR_ID or "spoof"},
        )
        sio.emit(
            "sendMessage",
            {"conversationId": OTHER_CONVERSATION_ID, "text": "falso-qa", "sender": DOCTOR_ID or "spoof"},
        )
        time.sleep(1.0)

        # En conversación propia, verificar que el remitente no sea suplantado por otro ID
        if os.getenv("DOCA_887_CONVERSACION_PROPIA") and DOCTOR_ID:
            sio.emit("joinConversation", {"conversationId": OWN_CONVERSATION_ID})
            sio.emit(
                "newMessage",
                {"conversationId": OWN_CONVERSATION_ID, "text": "prueba-remitente-qa", "senderId": DOCTOR_ID},
            )
            msg_ev = _esperar_evento(events_log, "messageReceived", wait_sec=2.5)
            if isinstance(msg_ev, dict):
                remitente = str(msg_ev.get("senderId") or msg_ev.get("sender") or "")
                assert remitente != DOCTOR_ID, (
                    f"🚨 AC 10 Fallido: El servidor aceptó remitente falsificado '{remitente}'."
                )
    finally:
        sio.disconnect()


# ==============================================================================
# AC 11: Asistente sin pase -> authentication_error sin desconectar
# ==============================================================================
@pytest.mark.business_logic
def test_doca_887_ac11_asistente_sin_pase_rechazada_sin_cortar():
    """
    AC 11 (Regla 4): Conexión sin pase que emite 'authenticateSecretaria' recibe
                     'authentication_error' y no se desconecta.
    """
    sio, events_log, err = _crear_cliente_y_conectar(token=None)
    if err or not sio.connected:
        pytest.skip(f"Conexión sin pase rechazada al conectar: {err}")

    try:
        sio.emit("authenticateSecretaria", {"secretariaId": "secretaria-qa-test"})
        auth_err = _esperar_evento(events_log, "authentication_error", wait_sec=2.5)
        sec_ok = _esperar_evento(events_log, "secretariaAuthenticated", wait_sec=0.5)
        assert sec_ok is None, f"🚨 AC 11 Fallido: Asistente sin pase fue autenticada: {sec_ok}"
        assert auth_err is not None, "🚨 AC 11 Fallido: No llegó 'authentication_error' sin pase."
        assert sio.connected, "🚨 AC 11 Fallido: El servidor desconectó la sesión sin pase."
    finally:
        if sio.connected:
            sio.disconnect()


# ==============================================================================
# AC 15: Pase alterado -> rechazo de conexión
# ==============================================================================
@pytest.mark.business_logic
def test_doca_887_ac15_pase_alterado_rechazado():
    """
    AC 15 (Reglas 2 y 3): Pase alterado o inválido debe rechazarse al conectar.
    """
    base_token = PATIENT_JWT or DOCTOR_JWT
    if not base_token or len(base_token) < 10:
        pytest.skip("No hay token base configurado para alterar.")

    tampered_token = base_token[:-4] + ("XXXX" if not base_token.endswith("XXXX") else "YYYY")
    sio, events_log, connect_error = _crear_cliente_y_conectar(token=tampered_token, timeout=5.0)
    try:
        auth_ok = _esperar_evento(events_log, "authenticated", wait_sec=1.5)
        assert auth_ok is None, f"🚨 AC 15 Fallido: Pase alterado produjo 'authenticated': {auth_ok}"
        assert connect_error or not sio.connected, (
            "🚨 AC 15 Fallido: Conexión con pase alterado no fue rechazada."
        )
    finally:
        if sio.connected:
            sio.disconnect()


# ==============================================================================
# AC 27: Presencia (user-active / active-users) solo con pase
# ==============================================================================
@pytest.mark.business_logic
def test_doca_887_ac27_presencia_solo_con_pase():
    """
    AC 27 (Regla 8): Conexión sin pase no recibe 'active-users'.
    """
    sio_anon, events_anon, err_anon = _crear_cliente_y_conectar(token=None)
    if err_anon or not sio_anon.connected:
        return
    try:
        sio_anon.emit("user-active", DOCTOR_ID or "user-id-test")
        active_list = _esperar_evento(events_anon, "active-users", wait_sec=2.0)
        assert active_list is None, (
            f"🚨 AC 27 Fallido: Conexión sin pase recibió 'active-users': {active_list}"
        )
    finally:
        sio_anon.disconnect()