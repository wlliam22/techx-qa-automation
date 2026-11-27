import os
from typing import Generator
from dotenv import load_dotenv
import pytest
from playwright.sync_api import APIRequestContext, Browser, BrowserContext, Page, Playwright, Route

from utils.credentials import CredentialManager, UserRole

load_dotenv()

# ==============================================================================
# REGISTRO CENTRALIZADO DE PROYECTOS (Escalable a todos los repos de TechX)
# ==============================================================================
PROJECT_REGISTRY = {
    "docappoint": {
        "web_env": "DOCAPPOINT_WEB_URL",
        "web_default": "https://docappoint-git-staging-tech-x.vercel.app",
        "api_env": "DOCA_API_URL",
        "api_default": "https://test-docappoint.techxmx.com",
        "vercel_env": "VERCEL_DOCAPPOINT_BYPASS_SECRET",
    },
    "asudir": {
        "web_env": "ASUDIR_WEB_URL",
        "web_default": "https://asudir-front-git-staging-tech-x.vercel.app",
        "api_env": "ASUDIR_API_URL",
        "api_default": "",
        "vercel_env": "VERCEL_ASUDIR_BYPASS_SECRET",
    },
    "marla_diaz": {
        "web_env": "MARLA_WEB_URL",
        "web_default": "https://marla-diaz-videos-git-staging-tech-x.vercel.app",
        "api_env": "MARLA_API_URL",
        "api_default": "",
        "vercel_env": "VERCEL_MARLA_BYPASS_SECRET",
    },
}


@pytest.fixture(scope="session")
def project_key(request) -> str:
    """Identifica el proyecto en ejecución a partir de los argumentos/ruta de sesión."""
    args_str = " ".join(str(a) for a in getattr(request.config, "args", [])).lower()
    for key in PROJECT_REGISTRY:
        if key in args_str or key.replace("_", "-") in args_str:
            return key
    return "docappoint"


@pytest.fixture(scope="session")
def base_url(request, project_key: str) -> str:
    """Resuelve la URL base web según el proyecto auditado."""
    cli_url = request.config.getoption("base_url", default=None)
    if cli_url:
        return cli_url.rstrip("/")

    cfg = PROJECT_REGISTRY[project_key]
    env_url = os.getenv(cfg["web_env"]) or os.getenv("BASE_URL")
    return (env_url or cfg["web_default"]).rstrip("/")


@pytest.fixture(scope="session")
def api_base_url(project_key: str) -> str:
    """Resuelve la URL base de la API para pruebas Shift-Left / OWASP."""
    cfg = PROJECT_REGISTRY[project_key]
    return (os.getenv(cfg["api_env"]) or cfg["api_default"]).rstrip("/")


@pytest.fixture(scope="session")
def vercel_bypass_secret(project_key: str) -> str | None:
    """Obtiene el token de bypass de Vercel según el proyecto activo."""
    cfg = PROJECT_REGISTRY[project_key]
    return os.getenv(cfg["vercel_env"])


def _get_authenticated_context(
    browser: Browser,
    role: UserRole,
    base_url: str,
    project_key: str,
    bypass_secret: str | None = None,
) -> BrowserContext:
    """
    Genera el contexto autenticado con soporte de descargas (PDF) y bypass quirúrgico
    de Vercel sin contaminar cabeceras hacia APIs externas (evita bloqueos CORS).
    """
    cred = CredentialManager.get_credentials(role)

    # 1. Resolver archivo de estado de sesión (Shift-Left)
    state_path = None
    possible_paths = [
        cred.auth_state_path,
        f"auth/{project_key}_{role.value}.json",
        f"auth_{role.value}.json",
        "auth.json",
    ]
    for path in possible_paths:
        if path and os.path.exists(path):
            state_path = path
            break

    context_args = {
        "base_url": base_url,
        "accept_downloads": True,  # Habilita intercepción de PDFs
    }
    if state_path:
        context_args["storage_state"] = state_path

    context = browser.new_context(**context_args)

    # 2. Inyección quirúrgica de Vercel Bypass (solo hacia *.vercel.app)
    if bypass_secret:
        def vercel_route_handler(route: Route):
            headers = route.request.headers.copy()
            headers["x-vercel-protection-bypass"] = bypass_secret
            headers["x-vercel-set-bypass-cookie"] = "true"
            route.continue_(headers=headers)

        context.route("**/*vercel.app/**", vercel_route_handler)

    # 3. Fallback de login por UI desacoplado por proyecto
    if not state_path:
        if project_key == "docappoint":
            from pages.docappoint.login_page import LoginPage

            page = context.new_page()
            login_page = LoginPage(page)
            login_page.login_with_role(role, base_url, save_state=True)
            page.close()
        else:
            context.close()
            raise RuntimeError(
                f"🚨 No se encontró storage_state para '{project_key}' ({role.value}) "
                f"y no hay LoginPage configurado para este proyecto. "
                f"Crea 'auth/{project_key}_{role.value}.json' o define un conftest.py en tests/{project_key}/."
            )

    return context


# ==============================================================================
# FIXTURES DE UI (Navegador)
# ==============================================================================
@pytest.fixture(scope="function")
def patient_page(
    browser: Browser, base_url: str, project_key: str, vercel_bypass_secret: str | None
) -> Generator[Page, None, None]:
    """Página con sesión activa de Paciente."""
    context = _get_authenticated_context(
        browser, UserRole.PATIENT, base_url, project_key, bypass_secret=vercel_bypass_secret
    )
    page = context.new_page()
    yield page
    page.close()
    context.close()


@pytest.fixture(scope="function")
def doctor_page(
    browser: Browser, base_url: str, project_key: str, vercel_bypass_secret: str | None
) -> Generator[Page, None, None]:
    """Página con sesión activa de Doctor."""
    context = _get_authenticated_context(
        browser, UserRole.DOCTOR, base_url, project_key, bypass_secret=vercel_bypass_secret
    )
    page = context.new_page()
    yield page
    page.close()
    context.close()


@pytest.fixture(scope="function")
def admin_page(
    browser: Browser, base_url: str, project_key: str, vercel_bypass_secret: str | None
) -> Generator[Page, None, None]:
    """Página con sesión activa de Administrador / Superadmin."""
    admin_role = getattr(UserRole, "ADMIN", None)
    if admin_role is None:
        pytest.fail("🚨 Falta definir 'UserRole.ADMIN' en utils/credentials.py.")

    context = _get_authenticated_context(
        browser, admin_role, base_url, project_key, bypass_secret=vercel_bypass_secret
    )
    page = context.new_page()
    yield page
    page.close()
    context.close()


# ==============================================================================
# FIXTURE DE API (Vía Rápida / Shift-Left / OWASP)
# ==============================================================================
@pytest.fixture(scope="function")
def api_context(
    playwright: Playwright, api_base_url: str
) -> Generator[APIRequestContext, None, None]:
    """
    Contexto HTTP puro para pruebas de contrato, DTOs y fuzzing OWASP sin levantar navegador.
    Los headers de autorización (Bearer) se envían por request o se sobreescriben en el test.
    """
    if not api_base_url:
        pytest.skip("🚨 No hay URL de API configurada en .env para este proyecto.")

    ctx = playwright.request.new_context(
        base_url=api_base_url,
        extra_http_headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    yield ctx
    ctx.dispose()