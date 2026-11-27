import os
from urllib.parse import urlsplit

import pytest
from dotenv import load_dotenv
from playwright.sync_api import sync_playwright

load_dotenv()

API_URL = os.getenv("DOCA_API_URL", "").rstrip("/")
STAGING_OPT_IN = "DOCA_831_STAGING_VERIFIED"
MUTATION_OPT_IN = "DOCA_831_ALLOW_MUTATIONS"
ROLE_TOKENS = {
    "medico": "STAGING_JWT_TOKEN_MEDICO_WILLIAM",
    "paul": "STAGING_JWT_TOKEN_MEDICO2_PAUL",
    "paciente": "STAGING_JWT_TOKEN_PACIENTE",
    "asistente": "STAGING_JWT_TOKEN_ASISTENTE",
    "admin": "STAGING_JWT_TOKEN_ADMIN",
}
ROLE_CREDENTIALS = {
    "medico": ("DOCA_DOCTOR_EMAIL", "DOCA_DOCTOR_PASSWORD"),
    "paciente": ("DOCA_PACIENTE_EMAIL", "DOCA_PACIENTE_PASSWORD"),
    "asistente": ("DOCA_ASISTENTE_EMAIL", "DOCA_ASISTENTE_PASSWORD"),
    "admin": ("DOCA_ADMIN_EMAIL", "DOCA_ADMIN_PASSWORD"),
}

ID_PACIENTE_A = os.getenv("DOCA_ID_PACIENTE_A")
ID_PACIENTE_B = os.getenv("DOCA_ID_PACIENTE_B")
ID_DOCTOR_WILLIAM = os.getenv("DOCA_ID_DOCTOR")
ID_TURNO_PENDIENTE = os.getenv("DOCA_ID_TURNO_PENDIENTE")
ID_TURNO_VENCIDO = os.getenv("DOCA_ID_TURNO_VENCIDO_10D")
ID_TURNO_ACEPTADO = os.getenv("DOCA_ID_TURNO_ACEPTADO_HOY")
ID_EXPEDIENTE = os.getenv("DOCA_ID_EXPEDIENTE")
ID_ESTUDIO = os.getenv("DOCA_ID_ESTUDIO")
ID_DOCUMENTO = os.getenv("DOCA_ID_DOCUMENTO")
ID_LAB_REAL = os.getenv("DOCA_ID_LAB_REAL")


def create_headers(token: str, platform: str = "web") -> dict[str, str]:
    return {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}",
        "X-Platform": platform,
    }


def _require_staging_opt_in() -> None:
    if os.getenv(STAGING_OPT_IN) != "true":
        pytest.skip(
            f"Set {STAGING_OPT_IN}=true only for an authorized staging run."
        )
    if not API_URL:
        pytest.fail("DOCA_API_URL is not configured.")

    hostname = (urlsplit(API_URL).hostname or "").lower()
    if "test" not in hostname and "staging" not in hostname:
        pytest.fail("DOCA-831 tests are restricted to a staging/test API host.")

def _skip_if_no_ids(*ids: str | None) -> None:
    if not all(ids):
        pytest.skip("A required synthetic fixture ID is not configured.")


def _assert_403_con_mensaje(response, mensaje_esperado: str, contexto: str = "") -> None:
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


def _assert_200(response, contexto: str = "") -> None:
    if response.status != 200:
        pytest.fail(
            f"{contexto}: expected HTTP 200, got HTTP {response.status}; "
            "response body omitted."
        )


@pytest.fixture(scope="module")
def api_contexts():
    _require_staging_opt_in()

    with sync_playwright() as playwright:
        unauthenticated = playwright.request.new_context(base_url=API_URL)
        tokens = {}
        for role, token_variable in ROLE_TOKENS.items():
            credential_variables = ROLE_CREDENTIALS.get(role)
            email = os.getenv(credential_variables[0]) if credential_variables else None
            password = os.getenv(credential_variables[1]) if credential_variables else None

            if email and password:
                response = unauthenticated.post(
                    "/login",
                    data={"identifier": email, "password": password},
                )
                if response.status not in {200, 201}:
                    unauthenticated.dispose()
                    pytest.fail(
                        f"Login for the {role} test account failed with "
                        f"HTTP {response.status}; response body omitted."
                    )
                try:
                    body = response.json()
                except ValueError:
                    unauthenticated.dispose()
                    pytest.fail(
                        f"Login for the {role} test account returned invalid JSON."
                    )
                nested_data = body.get("data") if isinstance(body, dict) else None
                token = body.get("token") if isinstance(body, dict) else None
                if not token and isinstance(nested_data, dict):
                    token = nested_data.get("token")
                if not isinstance(token, str) or not token:
                    unauthenticated.dispose()
                    pytest.fail(
                        f"Login for the {role} test account returned no token."
                    )
                tokens[role] = token
            else:
                token = os.getenv(token_variable)
                if not token:
                    unauthenticated.dispose()
                    pytest.fail(
                        f"Missing credentials or staging token for the {role} role."
                    )
                tokens[role] = token

        contexts = {
            role: playwright.request.new_context(
                base_url=API_URL,
                extra_http_headers=create_headers(token),
            )
            for role, token in tokens.items()
        }
        contexts["medico_mobile"] = playwright.request.new_context(
            base_url=API_URL,
            extra_http_headers=create_headers(tokens["medico"], platform="mobile"),
        )
        try:
            yield contexts
        finally:
            for context in contexts.values():
                context.dispose()
            unauthenticated.dispose()


@pytest.fixture
def allow_staging_mutations() -> None:
    _require_staging_opt_in()
    if os.getenv(MUTATION_OPT_IN) != "true":
        pytest.skip(
            f"Set {MUTATION_OPT_IN}=true only when all referenced records are "
            "disposable synthetic fixtures and a cleanup plan is ready."
        )
