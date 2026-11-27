import os
from datetime import datetime, timezone
import pytest
from dotenv import load_dotenv
from playwright.sync_api import APIRequestContext

load_dotenv()

# ==============================================================================
# CONFIGURACIÓN DE CANARIOS (DOCA-859 — LOGS SIN PII / CLAVES / JSON ROTO)
# ==============================================================================
BASE_URL = (
    os.getenv("DOCA_API_URL")
    or os.getenv("DOCA_BASE_URL")
    or "https://test-docappoint.techxmx.com"
).rstrip("/")

CANARY_EMAIL = "canario859@test.com"
CANARY_PHONE = "+526620000859"
CANARY_PHONE_DIGITS = "526620000859"
CANARY_PASS = "CANARIO859_PASS!"
CANARY_RESET_TOKEN = "TOKEN_CANARIO859_RESET_999"
CANARY_KID_TOKEN = "TOKEN_CANARIO859_KIDS_999"
CANARY_RATING_TOKEN = "TOKEN_CANARIO859_RATING_999"

ALL_CANARIES = [
    CANARY_EMAIL,
    "canario859%40test.com",
    CANARY_PHONE,
    "%2B526620000859",
    CANARY_PHONE_DIGITS,
    CANARY_PASS,
    CANARY_RESET_TOKEN,
    CANARY_KID_TOKEN,
    CANARY_RATING_TOKEN,
]


def _url(path: str) -> str:
    return f"{BASE_URL}{path}"


@pytest.mark.api
@pytest.mark.security
@pytest.mark.auto_ready
def test_doca_859_disparar_canarios_logs_y_rutas(api_context: APIRequestContext):
    """
    Dispara peticiones controladas con valores canario contra Staging para validar
    en los logs del contenedor (y con DevOps/Joel):
    - AC 3: GET /users/check-email y GET /users/check-phone sin query string en logs.
    - AC 14: POST /users con JSON mal formado + password en claro -> 400 y sin body en logs.
    - AC 7 / AC 10: POST /reset-password/<token> con token inválido -> enmascarado con ***.
    - AC 11: PATCH /docakids/verify-guardian/<token> -> enmascarado con ***.
    - AC 7: GET y POST /rating-link/<token> -> enmascarado con ***.
    """
    start_utc = datetime.now(timezone.utc).isoformat()
    start_local = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S")
    print(f"\n🕒 Inicio canarios DOCA-859 | Local: {start_local} | UTC: {start_utc}")

    # 1. AC 3: Verificación de correo y teléfono (query params no deben quedar en morgan)
    resp_email = api_context.get(
        _url("/users/check-email"),
        params={"email": CANARY_EMAIL},
    )
    assert resp_email.status in (200, 400, 404, 429), (
        f"🚨 check-email inesperado: HTTP {resp_email.status} - {resp_email.text()}"
    )

    resp_phone = api_context.get(
        _url("/users/check-phone"),
        params={"phone": CANARY_PHONE},
    )
    assert resp_phone.status in (200, 400, 404, 429), (
        f"🚨 check-phone inesperado: HTTP {resp_phone.status} - {resp_phone.text()}"
    )

    # 2. AC 14: JSON mal formado en POST /users con contraseña en texto plano
    malformed_json = f'{{"email":"{CANARY_EMAIL}","password":"{CANARY_PASS}"'
    resp_bad_json = api_context.post(
        _url("/users"),
        data=malformed_json,
        headers={"Content-Type": "application/json"},
    )
    assert resp_bad_json.status == 400, (
        f"🚨 AC 14 Fallido: JSON mal formado devolvió HTTP {resp_bad_json.status} en vez de 400: {resp_bad_json.text()}"
    )
    assert CANARY_PASS not in resp_bad_json.text(), (
        "🚨 AC 14 Fallido: La respuesta 400 devolvió la contraseña canario."
    )

    # 3. AC 7 / AC 10: Clave de recuperación en POST /reset-password/:token (incluso con error)
    resp_reset = api_context.post(
        _url(f"/reset-password/{CANARY_RESET_TOKEN}"),
        data={"password": CANARY_PASS},
    )
    assert resp_reset.status in (400, 404, 429, 500), (
        f"🚨 AC 7/10 reset-password inesperado: HTTP {resp_reset.status} - {resp_reset.text()}"
    )
    assert CANARY_RESET_TOKEN not in resp_reset.text(), (
        "🚨 AC 7/10: El token canario apareció en la respuesta HTTP."
    )

    # 4. AC 11: Clave de verificación DocaKids en PATCH /docakids/verify-guardian/:token
    resp_kids = api_context.patch(_url(f"/docakids/verify-guardian/{CANARY_KID_TOKEN}"))
    assert resp_kids.status in (400, 404, 429, 500), (
        f"🚨 AC 11 verify-guardian inesperado: HTTP {resp_kids.status} - {resp_kids.text()}"
    )
    if resp_kids.status == 500:
        print(
            f"⚠️ Nota QA: PATCH /docakids/verify-guardian devolvió HTTP 500 ante token inválido: {resp_kids.text()}"
        )

    # 5. AC 7: Clave de calificación en GET y POST /rating-link/:token
    resp_rating_get = api_context.get(_url(f"/rating-link/{CANARY_RATING_TOKEN}"))
    assert resp_rating_get.status in (400, 404, 429, 500), (
        f"🚨 AC 7 rating-link GET inesperado: HTTP {resp_rating_get.status} - {resp_rating_get.text()}"
    )

    resp_rating_post = api_context.post(
        _url(f"/rating-link/{CANARY_RATING_TOKEN}"),
        data={"rating": 5, "comment": "Canario 859"},
    )
    assert resp_rating_post.status in (400, 404, 429, 500), (
        f"🚨 AC 7 rating-link POST inesperado: HTTP {resp_rating_post.status} - {resp_rating_post.text()}"
    )

    print("🔎 Buscar en logs del contenedor backend que NINGUNO de estos valores aparezca:")
    for item in ALL_CANARIES:
        print(f"   - {item}")
    print("✅ Confirmar en logs: /users/check-email, /users/check-phone, /reset-password/***, /docakids/verify-guardian/***, /rating-link/***")