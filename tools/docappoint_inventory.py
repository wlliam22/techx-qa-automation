from __future__ import annotations

import argparse
import json
import os
import re
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urljoin, urlsplit

from dotenv import load_dotenv
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

load_dotenv()

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = Path("docs/docappoint_spider/generated")
DEFAULT_PATHS = ["/login", "/terminos-y-condiciones", "/citas", "/laboratorios"]
MAX_JSON_BODY_BYTES = 2_000_000
MAX_ROLE_PAGES = 30
MAX_NAV_CONTROLS_PER_PAGE = 5
UUID_PATTERN = re.compile(
    r"(?i)\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b"
)
SCHEMA_KEY_PATTERN = re.compile(r"^[A-Za-z_$][A-Za-z0-9_$]{0,63}$")
EMAIL_PATTERN = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.IGNORECASE)
PHONE_PATTERN = re.compile(r"(?<!\w)\+?\d[\d ().-]{7,}\d(?!\w)")
BLOCKED_ROUTE_SEGMENTS = {
    "logout",
    "signout",
    "delete",
    "remove",
    "cancel",
    "checkout",
    "accept",
    "reject",
    "suspend",
    "activate",
}
UNSAFE_CONTROL_HINTS = {
    "agendar",
    "reservar",
    "solicitar",
    "crear",
    "agregar",
    "añadir",
    "asociar",
    "invitar",
    "aprobar",
    "asignar",
    "cancelar",
    "aceptar",
    "rechazar",
    "guardar",
    "eliminar",
    "suspender",
    "pagar",
    "confirmar",
    "nuevo",
    "nueva",
    "new",
    "editar",
    "modificar",
    "actualizar",
    "edit",
    "update",
    "enviar",
    "subir",
    "descargar",
    "book",
    "add",
    "invite",
    "assign",
    "pay",
    "delete",
    "cancel",
    "accept",
    "save",
    "submit",
    "upload",
    "remove",
    "reject",
    "checkout",
}
NAVIGATION_CONTROL_HINTS = {
    "menu",
    "menú",
    "navegación",
    "navigation",
    "inicio",
    "home",
    "dashboard",
    "agenda",
    "cita",
    "appointment",
    "laboratorio",
    "laboratory",
    "perfil",
    "profile",
    "paciente",
    "patient",
    "doctor",
    "médico",
    "medico",
    "asistente",
    "assistant",
    "servicio",
    "notification",
    "notificación",
    "documento",
    "estudio",
    "receta",
    "historial",
    "chat",
    "conversación",
    "usuario",
    "administración",
    "administracion",
    "auditoría",
    "auditoria",
    "configuración",
    "configuracion",
    "plan",
    "turno",
}
ROLE_CREDENTIALS = {
    "patient": ("DOCA_PACIENTE_EMAIL", "DOCA_PACIENTE_PASSWORD"),
    "doctor": ("DOCA_DOCTOR_EMAIL", "DOCA_DOCTOR_PASSWORD"),
    "admin": ("DOCA_ADMIN_EMAIL", "DOCA_ADMIN_PASSWORD"),
    "lab": ("DOCA_LAB_EMAIL", "DOCA_LAB_PASSWORD"),
    "assistant": ("DOCA_ASISTENTE_EMAIL", "DOCA_ASISTENTE_PASSWORD"),
}


def _host(url: str) -> str:
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError(f"Expected an HTTP(S) URL with a hostname: {url!r}")
    return parsed.hostname.lower()


def _is_staging_host(host: str) -> bool:
    return "staging" in host or host.startswith("test-") or host.startswith("test.")


def _is_identifier_segment(segment: str) -> bool:
    return (
        UUID_PATTERN.fullmatch(segment) is not None
        or segment.isdigit()
        or "@" in segment
    )


def normalize_path(path: str, redact_name_slugs: bool = False) -> str:
    raw_segments = path.split("/")
    segments = []
    for index, segment in enumerate(raw_segments):
        if UUID_PATTERN.fullmatch(segment):
            segments.append("{id}")
        elif segment.isdigit():
            segments.append("{id}")
        elif "@" in segment:
            segments.append("{redacted}")
        elif (
            redact_name_slugs
            and index + 1 < len(raw_segments)
            and _is_identifier_segment(raw_segments[index + 1])
            and "-" in segment
            and re.fullmatch(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)+", segment)
        ):
            segments.append("{slug}")
        else:
            segments.append(segment)
    return "/".join(segments) or "/"


def safe_url(url: str, redact_name_slugs: bool = False) -> str:
    parsed = urlsplit(url)
    query_keys = sorted({key for key, _ in parse_qsl(parsed.query, keep_blank_values=True)})
    query = "&".join(f"{key}=<redacted>" for key in query_keys)
    suffix = f"?{query}" if query else ""
    return (
        f"{(parsed.hostname or '').lower()}"
        f"{normalize_path(parsed.path, redact_name_slugs)}{suffix}"
    )


def sanitize_dom_attribute(value: str | None) -> str | None:
    if value is None:
        return None
    value = EMAIL_PATTERN.sub("<redacted>", value)
    value = UUID_PATTERN.sub("{id}", value)
    return PHONE_PATTERN.sub("<redacted>", value)


def is_safe_navigation_control(
    label: str,
    role: str | None,
    control_type: str | None,
    in_form: bool,
) -> bool:
    normalized_label = label.strip().lower()
    if not normalized_label or in_form or control_type == "submit":
        return False
    if any(hint in normalized_label for hint in UNSAFE_CONTROL_HINTS):
        return False
    if role == "tab":
        return True
    return any(hint in normalized_label for hint in NAVIGATION_CONTROL_HINTS)


def role_capture_status(route_timeouts: int, control_timeouts: int) -> str:
    return "partial" if route_timeouts or control_timeouts else "captured"


def validate_path(path: str) -> str:
    parsed = urlsplit(path)
    if (
        not path.startswith("/")
        or path.startswith("//")
        or parsed.scheme
        or parsed.netloc
        or parsed.query
        or parsed.fragment
        or ".." in parsed.path.split("/")
    ):
        raise ValueError(f"Only explicit same-origin paths are allowed: {path!r}")
    return parsed.path


def json_shape(value: object) -> dict:
    if isinstance(value, dict):
        properties: dict[str, list[dict]] = {}
        for key, child in sorted(value.items(), key=lambda item: str(item[0])):
            safe_key = str(key)
            if not SCHEMA_KEY_PATTERN.fullmatch(safe_key) or UUID_PATTERN.fullmatch(safe_key):
                safe_key = "{redacted_key}"
            properties.setdefault(safe_key, []).append(json_shape(child))
        return {
            "type": "object",
            "properties": {
                key: _merge_shapes(shapes)
                for key, shapes in sorted(properties.items())
            },
        }
    if isinstance(value, list):
        item_shapes = [json_shape(item) for item in value]
        if not item_shapes:
            items = {}
        else:
            items = _merge_shapes(item_shapes)
        return {"type": "array", "items": items}
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "boolean"}
    if isinstance(value, int):
        return {"type": "integer"}
    if isinstance(value, float):
        return {"type": "number"}
    return {"type": "string"}


def _merge_shapes(shapes: list[dict]) -> dict:
    unique = {json.dumps(shape, sort_keys=True): shape for shape in shapes}
    values = [unique[key] for key in sorted(unique)]
    types = {shape.get("type") for shape in values}
    if types == {"object"}:
        properties: dict[str, list[dict]] = {}
        for shape in values:
            for key, child in shape.get("properties", {}).items():
                properties.setdefault(key, []).append(child)
        return {
            "type": "object",
            "properties": {
                key: _merge_shapes(children)
                for key, children in sorted(properties.items())
            },
        }
    if types == {"array"}:
        return {
            "type": "array",
            "items": _merge_shapes(
                [shape.get("items", {}) for shape in values]
            ),
        }
    if len(values) == 1 or len(types) == 1:
        return values[0]
    return {"oneOf": values}


def _append_unique(target: list, value: object) -> None:
    serialized = json.dumps(value, sort_keys=True)
    if all(json.dumps(item, sort_keys=True) != serialized for item in target):
        target.append(value)


class DocappointInventory:
    def __init__(self, allowed_hosts: set[str]):
        self.allowed_hosts = allowed_hosts
        self.endpoints: dict[tuple[str, str, str], dict] = {}
        self.pages: list[dict] = []
        self.blocked_requests: list[dict] = []
        self.current_role = "anonymous"

    def _record_for(self, request) -> dict | None:
        parsed = urlsplit(request.url)
        host = (parsed.hostname or "").lower()
        if (
            host not in self.allowed_hosts
            or request.resource_type not in {"xhr", "fetch"}
            or request.method.upper() == "OPTIONS"
        ):
            return None

        method = request.method.upper()
        path = normalize_path(parsed.path)
        key = (host, method, path)
        if key not in self.endpoints:
            self.endpoints[key] = {
                "host": host,
                "method": method,
                "path": path,
                "request_schemas": [],
                "response_schemas": {},
                "response_statuses": [],
                "omitted_request_schemas": 0,
                "omitted_response_schemas": 0,
                "observed_roles": [],
            }
        record = self.endpoints[key]
        _append_unique(record["observed_roles"], self.current_role)
        return record

    def record_blocked_request(self, request) -> None:
        parsed = urlsplit(request.url)
        host = (parsed.hostname or "").lower()
        if host not in self.allowed_hosts:
            return
        record = self._record_for(request)
        if record is not None:
            record["blocked_before_send"] = True
        blocked = {
            "role": self.current_role,
            "method": request.method.upper(),
            "url": safe_url(request.url, redact_name_slugs=True),
        }
        _append_unique(self.blocked_requests, blocked)

    def record_request(self, request) -> None:
        record = self._record_for(request)
        if record is None or not request.post_data:
            return
        content_length = request.headers.get("content-length")
        if (
            content_length
            and content_length.isdigit()
            and int(content_length) > MAX_JSON_BODY_BYTES
        ):
            record["omitted_request_schemas"] += 1
            return
        try:
            payload = json.loads(request.post_data)
        except json.JSONDecodeError:
            record["omitted_request_schemas"] += 1
            return
        _append_unique(record["request_schemas"], json_shape(payload))

    def record_response(self, response) -> None:
        record = self._record_for(response.request)
        if record is None:
            return
        _append_unique(record["response_statuses"], response.status)
        content_type = response.headers.get("content-type", "").lower()
        if "json" not in content_type:
            record["omitted_response_schemas"] += 1
            return
        content_length = response.headers.get("content-length")
        if (
            content_length
            and content_length.isdigit()
            and int(content_length) > MAX_JSON_BODY_BYTES
        ):
            record["omitted_response_schemas"] += 1
            return
        try:
            payload = response.json()
        except (PlaywrightError, json.JSONDecodeError):
            record["omitted_response_schemas"] += 1
            return
        status_schemas = record["response_schemas"].setdefault(
            str(response.status), []
        )
        _append_unique(status_schemas, json_shape(payload))

    def attach(self, page) -> None:
        page.on("request", self.record_request)
        page.on("response", self.record_response)

    def capture_page(
        self,
        page,
        requested_path: str,
        response_status: int | None,
        interaction: str = "initial",
    ) -> None:
        structure = page.locator("body").evaluate(
            """body => {
                const selector = 'h1,h2,h3,button,input,textarea,select,form,a[href],[role]';
                const elements = Array.from(body.querySelectorAll(selector));
                return {
                    total: elements.length,
                    elements: elements.slice(0, 300).map(element => ({
                        tag: element.tagName.toLowerCase(),
                        role: element.getAttribute('role'),
                        type: element.getAttribute('type'),
                        name: element.getAttribute('name'),
                        placeholder: element.getAttribute('placeholder'),
                        testId: element.getAttribute('data-testid'),
                        href: element.tagName === 'A' ? element.getAttribute('href') : null,
                        method: element.tagName === 'FORM' ? element.getAttribute('method') : null
                    }))
                };
            }"""
        )
        elements = []
        seen = set()
        for element in structure["elements"]:
            for attribute in ("name", "placeholder", "testId"):
                element[attribute] = sanitize_dom_attribute(element[attribute])
            href = element.pop("href")
            if href:
                absolute_href = urljoin(page.url, href)
                link_host = (urlsplit(absolute_href).hostname or "").lower()
                element["href"] = (
                    safe_url(absolute_href, redact_name_slugs=True)
                    if link_host in self.allowed_hosts
                    else "<external-link>"
                )
            signature = json.dumps(element, sort_keys=True)
            if signature not in seen:
                seen.add(signature)
                elements.append(element)

        self.pages.append(
            {
                "role": self.current_role,
                "requested_path": normalize_path(
                    requested_path,
                    redact_name_slugs=True,
                ),
                "interaction": interaction,
                "url": safe_url(page.url, redact_name_slugs=True),
                "http_status": response_status,
                "dom_element_count": structure["total"],
                "dom_truncated": structure["total"] > 300,
                "dom_structure": elements,
            }
        )


def build_openapi(endpoints: list[dict], servers: list[str]) -> dict:
    paths: dict[str, dict] = {}
    for endpoint in endpoints:
        if not endpoint["response_statuses"]:
            continue
        operation = {
            "summary": "Observed during an explicitly requested browser navigation",
            "description": "Partial observation only; not a complete or authoritative API contract.",
            "x-observed-host": endpoint["host"],
            "x-observed-roles": endpoint.get("observed_roles", []),
            "responses": {
                str(status): {"description": "Observed response"}
                for status in sorted(endpoint["response_statuses"])
            },
        }
        if endpoint["request_schemas"]:
            schemas = endpoint["request_schemas"]
            schema = schemas[0] if len(schemas) == 1 else {"oneOf": schemas}
            operation["requestBody"] = {
                "content": {"application/json": {"schema": schema}}
            }
        for status, schemas in endpoint["response_schemas"].items():
            if status not in operation["responses"]:
                continue
            schema = schemas[0] if len(schemas) == 1 else {"oneOf": schemas}
            operation["responses"][status]["content"] = {
                "application/json": {"schema": schema}
            }
        paths.setdefault(endpoint["path"], {})[endpoint["method"].lower()] = operation

    return {
        "openapi": "3.1.0",
        "info": {
            "title": "Docappoint observed API inventory",
            "version": "0.1.0",
            "description": "Sanitized, partial observations; verify against the backend contract.",
        },
        "servers": [{"url": server} for server in sorted(set(servers))],
        "paths": paths,
    }


def build_markdown(
    pages: list[dict],
    endpoints: list[dict],
    roles: list[dict],
    blocked_requests: list[dict],
) -> str:
    lines = [
        "# Docappoint: inventario observado",
        "",
        "> Captura estructural y pasiva. No guarda texto de página, valores de formularios,",
        "> cabeceras, credenciales ni valores de payload. Solo envía el login al capturar roles;",
        "> no envía formularios de negocio y bloquea otros métodos de escritura.",
        "",
        "## Resultado por rol",
        "",
    ]
    for role in roles:
        detail = f"{len(role['visited_routes'])} rutas visitadas"
        if role.get("reason"):
            detail = role["reason"]
        elif role.get("failed_routes"):
            detail += f"; {len(role['failed_routes'])} navegación(es) con timeout"
        if role.get("navigation_controls_clicked"):
            detail += f"; {role['navigation_controls_clicked']} controles de navegación explorados"
        if role.get("navigation_control_timeouts"):
            detail += f"; {role['navigation_control_timeouts']} timeout(s) de control"
        if role.get("route_limit_reached"):
            detail += " (límite de rutas alcanzado)"
        lines.append(f"- **{role['role']}**: {role['status']} - {detail}")
    lines.extend(
        [
            "",
            f"Solicitudes no-lectura bloqueadas antes de enviarse: {len(blocked_requests)}.",
            "",
            "## Rutas visitadas",
            "",
        ]
    )
    for page in pages:
        interaction = (
            f"; {page['interaction']}"
            if page.get("interaction", "initial") != "initial"
            else ""
        )
        status = (
            f"HTTP {page['http_status']}"
            if page["http_status"] is not None
            else "estado de UI"
        )
        lines.append(
            f"- **{page.get('role', 'anonymous')}** `{page['requested_path']}` "
            f"-> `{page['url']}` "
            f"({status}; {page['dom_element_count']} elementos DOM{interaction})"
        )
    lines.extend(["", "## Endpoints con respuesta observada", ""])
    for endpoint in sorted(
        endpoints, key=lambda item: (item["host"], item["path"], item["method"])
    ):
        if not endpoint["response_statuses"]:
            continue
        statuses = ", ".join(str(status) for status in sorted(endpoint["response_statuses"]))
        roles = ", ".join(endpoint.get("observed_roles", []))
        lines.append(
            f"- `{endpoint['method']} https://{endpoint['host']}{endpoint['path']}` "
            f"(respuestas: {statuses or 'sin respuesta observada'}; roles: {roles or 'no indicado'})"
        )
    lines.extend(["", "## Solicitudes bloqueadas antes del envío", ""])
    if blocked_requests:
        for request in blocked_requests:
            lines.append(
                f"- **{request['role']}** `{request['method']} {request['url']}`"
            )
    else:
        lines.append("- Ninguna.")
    lines.extend(
        [
            "",
            "Las estructuras JSON están en `openapi.observed.json`; solo contienen nombres",
            "de campos y tipos observados, no valores reales.",
            "",
        ]
    )
    return "\n".join(lines)


def safe_crawl_path(url: str, web_host: str) -> str | None:
    parsed = urlsplit(url)
    if (parsed.hostname or "").lower() != web_host:
        return None
    try:
        path = validate_path(parsed.path or "/")
    except ValueError:
        return None
    segments = [segment.lower() for segment in path.split("/") if segment]
    if any(segment in BLOCKED_ROUTE_SEGMENTS for segment in segments):
        return None
    if path.lower().endswith((".pdf", ".png", ".jpg", ".jpeg", ".zip", ".csv", ".xlsx")):
        return None
    if path.rstrip("/").lower() == "/login":
        return None
    return path


def _discover_links(page, web_host: str) -> list[str]:
    hrefs = page.locator("a[href]").evaluate_all(
        "(links) => links.map(link => link.href)"
    )
    paths = []
    for href in hrefs:
        path = safe_crawl_path(href, web_host)
        if path and path not in paths:
            paths.append(path)
    return paths


def _find_navigation_controls(page) -> list[tuple[int, str, str]]:
    controls = page.locator("button, [role='tab']")
    candidates = []
    metadata_items = controls.evaluate_all(
        """elements => elements.slice(0, 100).map((element, index) => ({
            index,
            label: (element.getAttribute('aria-label')
                || element.getAttribute('title')
                || element.innerText
                || '').trim(),
            role: element.getAttribute('role'),
            type: element.getAttribute('type'),
            inForm: element.closest('form') !== null,
            visible: element.getClientRects().length > 0,
            disabled: element.disabled === true,
            expanded: element.getAttribute('aria-expanded')
        }))"""
    )
    for metadata in metadata_items:
        if (
            not metadata["visible"]
            or metadata["disabled"]
            or metadata["expanded"] == "true"
            or not is_safe_navigation_control(
                metadata["label"],
                metadata["role"],
                metadata["type"],
                metadata["inForm"],
            )
        ):
            continue
        kind = "tab" if metadata["role"] == "tab" else "navigation_button"
        candidates.append((metadata["index"], kind, metadata["label"].lower()))
    return candidates


def _click_navigation_controls(
    page,
    inventory: DocappointInventory,
    requested_path: str,
    web_host: str,
    seen_control_labels: set[str],
) -> tuple[list[str], int, int]:
    discovered_paths: list[str] = []
    clicked = 0
    timeouts = 0
    attempted: set[tuple[str, str]] = set()
    controls = page.locator("button, [role='tab']")

    while clicked + timeouts < MAX_NAV_CONTROLS_PER_PAGE:
        candidate = next(
            (
                item
                for item in _find_navigation_controls(page)
                if (item[1], item[2]) not in attempted
                and item[2] not in seen_control_labels
            ),
            None,
        )
        if candidate is None:
            break
        index, kind, label = candidate
        attempted.add((kind, label))
        seen_control_labels.add(label)
        try:
            controls.nth(index).click(timeout=5_000)
        except PlaywrightTimeoutError:
            timeouts += 1
            continue

        clicked += 1
        network_idle = True
        try:
            page.wait_for_load_state("networkidle", timeout=3_000)
        except PlaywrightTimeoutError:
            network_idle = False
        if (urlsplit(page.url).hostname or "").lower() != web_host:
            raise RuntimeError(
                "A navigation control left the configured staging web host; capture stopped."
            )

        inventory.capture_page(
            page,
            requested_path,
            None,
            interaction=f"{kind}_{clicked}",
        )
        inventory.pages[-1]["network_idle"] = network_idle
        current_path = safe_crawl_path(page.url, web_host)
        if current_path and current_path not in discovered_paths:
            discovered_paths.append(current_path)
        for path in _discover_links(page, web_host):
            if path not in discovered_paths:
                discovered_paths.append(path)

    return discovered_paths, clicked, timeouts


def _install_request_guard(
    context,
    inventory: DocappointInventory,
    web_host: str,
    api_host: str,
    use_vercel_bypass: bool,
    bypass_secret: str | None,
) -> None:
    def guard_request(route) -> None:
        request = route.request
        parsed = urlsplit(request.url)
        request_host = (parsed.hostname or "").lower()
        method = request.method.upper()
        is_login = (
            method == "POST"
            and request_host in {web_host, api_host}
            and parsed.path.rstrip("/") == "/login"
        )
        if method not in {"GET", "HEAD", "OPTIONS"} and not is_login:
            inventory.record_blocked_request(request)
            route.abort()
            return

        headers = request.headers.copy()
        if use_vercel_bypass and request_host == web_host and bypass_secret:
            headers["x-vercel-protection-bypass"] = bypass_secret
            headers["x-vercel-set-bypass-cookie"] = "true"
            route.continue_(headers=headers)
            return
        route.continue_()

    context.route("**/*", guard_request)


def _login_role(page, role: str, web_url: str, api_host: str) -> str | None:
    email_name, password_name = ROLE_CREDENTIALS[role]
    email = os.getenv(email_name)
    password = os.getenv(password_name)
    if not email or not password:
        return "credentials_missing"

    try:
        page.goto(
            urljoin(f"{web_url}/", "login"),
            wait_until="domcontentloaded",
            timeout=30_000,
        )
        identifier = page.locator(
            'input[name="identifier"], input[type="email"], input[type="text"]'
        ).first
        password_input = page.locator('input[name="password"], input[type="password"]').first
        submit = page.locator('button[type="submit"]').first
        identifier.fill(email)
        password_input.fill(password)
    except PlaywrightTimeoutError:
        return "login_form_timeout"

    def is_login_response(response) -> bool:
        parsed = urlsplit(response.url)
        return (
            response.request.method.upper() == "POST"
            and (parsed.hostname or "").lower() in {api_host, _host(web_url)}
            and parsed.path.rstrip("/") == "/login"
        )

    try:
        with page.expect_response(is_login_response, timeout=30_000) as response_info:
            submit.click()
    except PlaywrightTimeoutError:
        return "login_response_timeout"

    response = response_info.value
    if response.status not in {200, 201}:
        return f"login_http_{response.status}"

    try:
        page.wait_for_url(
            lambda current_url: urlsplit(current_url).path.rstrip("/").lower() != "/login",
            timeout=15_000,
        )
    except PlaywrightTimeoutError:
        return "login_did_not_redirect"
    return None


def _navigate_and_capture(
    page,
    inventory: DocappointInventory,
    path: str,
    web_url: str,
    web_host: str,
    allowed_hosts: set[str],
) -> list[str]:
    response = page.goto(
        urljoin(f"{web_url}/", path.lstrip("/")),
        wait_until="domcontentloaded",
        timeout=15_000,
    )
    final_host = (urlsplit(page.url).hostname or "").lower()
    if final_host != web_host or final_host not in allowed_hosts:
        raise RuntimeError(
            "Navigation left the configured staging web host; capture stopped."
        )
    network_idle = True
    try:
        page.wait_for_load_state("networkidle", timeout=5_000)
    except PlaywrightTimeoutError:
        network_idle = False
    inventory.capture_page(page, path, response.status if response else None)
    inventory.pages[-1]["network_idle"] = network_idle
    return _discover_links(page, web_host)


def _capture_role(
    browser,
    inventory: DocappointInventory,
    role: str,
    web_url: str,
    web_host: str,
    api_host: str,
    allowed_hosts: set[str],
    use_vercel_bypass: bool,
    bypass_secret: str | None,
    click_navigation: bool,
) -> dict:
    inventory.current_role = role
    context = browser.new_context(ignore_https_errors=True)
    _install_request_guard(
        context,
        inventory,
        web_host,
        api_host,
        use_vercel_bypass,
        bypass_secret,
    )
    page = context.new_page()
    inventory.attach(page)
    result = {
        "role": role,
        "status": "failed",
        "visited_routes": [],
        "failed_routes": [],
        "reason": None,
        "navigation_controls_clicked": 0,
        "navigation_control_timeouts": 0,
    }
    seen_control_labels: set[str] = set()
    try:
        login_error = _login_role(page, role, web_url, api_host)
        if login_error:
            result["reason"] = login_error
            return result

        landing_path = urlsplit(page.url).path or "/"
        queue = deque([landing_path])
        visited: set[str] = set()
        while queue and len(visited) < MAX_ROLE_PAGES:
            path = queue.popleft()
            path_key = normalize_path(path, redact_name_slugs=True)
            if path_key in visited:
                continue
            visited.add(path_key)
            try:
                discovered = _navigate_and_capture(
                    page,
                    inventory,
                    path,
                    web_url,
                    web_host,
                    allowed_hosts,
                )
            except PlaywrightTimeoutError:
                result["failed_routes"].append(
                    normalize_path(path, redact_name_slugs=True)
                )
                continue
            result["visited_routes"].append(path_key)
            if click_navigation:
                navigation_paths, clicked, control_timeouts = _click_navigation_controls(
                    page,
                    inventory,
                    path,
                    web_host,
                    seen_control_labels,
                )
                result["navigation_controls_clicked"] += clicked
                result["navigation_control_timeouts"] += control_timeouts
                for candidate in navigation_paths:
                    candidate_key = normalize_path(
                        candidate,
                        redact_name_slugs=True,
                    )
                    queued_keys = {
                        normalize_path(queued, redact_name_slugs=True)
                        for queued in queue
                    }
                    if candidate_key not in visited and candidate_key not in queued_keys:
                        queue.append(candidate)
            for candidate in discovered:
                candidate_key = normalize_path(candidate, redact_name_slugs=True)
                queued_keys = {
                    normalize_path(queued, redact_name_slugs=True)
                    for queued in queue
                }
                if candidate_key not in visited and candidate_key not in queued_keys:
                    queue.append(candidate)

        result["status"] = role_capture_status(
            len(result["failed_routes"]),
            result["navigation_control_timeouts"],
        )
        result["route_limit_reached"] = bool(queue)
        return result
    finally:
        context.close()
        inventory.current_role = "anonymous"


def run_inventory(
    paths: list[str],
    output_dir: Path,
    use_vercel_bypass: bool,
    roles: list[str] | None = None,
    click_navigation: bool = False,
) -> tuple[Path, Path, Path]:
    roles = list(dict.fromkeys(roles or []))
    unknown_roles = set(roles) - set(ROLE_CREDENTIALS)
    if unknown_roles:
        raise ValueError(f"Unknown role(s): {', '.join(sorted(unknown_roles))}")

    web_url = os.getenv(
        "DOCAPPOINT_WEB_URL",
        "https://docappoint-git-staging-tech-x.vercel.app",
    ).rstrip("/")
    api_url = os.getenv("DOCA_API_URL", "https://test-docappoint.techxmx.com").rstrip("/")
    web_host = _host(web_url)
    api_host = _host(api_url)
    allowed_hosts = {web_host, api_host}
    if not all(_is_staging_host(host) for host in allowed_hosts):
        raise ValueError(
            "Inventory capture is restricted to staging/test hosts; check DOCAPPOINT_WEB_URL and DOCA_API_URL."
        )
    safe_paths = [validate_path(path) for path in paths]
    bypass_secret = os.getenv("VERCEL_DOCAPPOINT_BYPASS_SECRET")
    if use_vercel_bypass and not bypass_secret:
        raise ValueError(
            "--use-vercel-bypass was selected but VERCEL_DOCAPPOINT_BYPASS_SECRET is not configured."
        )
    if use_vercel_bypass and not web_host.endswith(".vercel.app"):
        raise ValueError(
            "--use-vercel-bypass is restricted to DOCAPPOINT_WEB_URL hosts ending in .vercel.app."
        )

    inventory = DocappointInventory(allowed_hosts)
    output_dir = output_dir if output_dir.is_absolute() else REPOSITORY_ROOT / output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            context = browser.new_context(ignore_https_errors=True)
            _install_request_guard(
                context,
                inventory,
                web_host,
                api_host,
                use_vercel_bypass,
                bypass_secret,
            )
            page = context.new_page()
            inventory.attach(page)
            try:
                for path in safe_paths:
                    _navigate_and_capture(
                        page,
                        inventory,
                        path,
                        web_url,
                        web_host,
                        allowed_hosts,
                    )
            finally:
                context.close()

            role_results = []
            for role in roles or []:
                result = _capture_role(
                    browser,
                    inventory,
                    role,
                    web_url,
                    web_host,
                    api_host,
                    allowed_hosts,
                    use_vercel_bypass,
                    bypass_secret,
                    click_navigation,
                )
                role_results.append(result)
        finally:
            browser.close()

    endpoint_records = list(inventory.endpoints.values())
    inventory_document = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "capture_mode": (
            "role-login-and-safe-navigation-control-exploration"
            if roles and click_navigation
            else "role-login-and-read-only-route-navigation"
            if roles
            else "explicit-navigation-no-form-submission"
        ),
        "hosts": sorted(allowed_hosts),
        "pages": inventory.pages,
        "endpoints": endpoint_records,
        "roles": role_results,
        "blocked_requests": inventory.blocked_requests,
    }
    servers = [
        f"{urlsplit(url).scheme}://{urlsplit(url).netloc}"
        for url in (web_url, api_url)
    ]
    files = (
        output_dir / "docappoint_inventory.json",
        output_dir / "openapi.observed.json",
        output_dir / "docappoint_inventory.md",
    )
    files[0].write_text(
        json.dumps(inventory_document, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    files[1].write_text(
        json.dumps(
            build_openapi(endpoint_records, servers),
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    files[2].write_text(
        build_markdown(
            inventory.pages,
            endpoint_records,
            role_results,
            inventory.blocked_requests,
        ),
        encoding="utf-8",
    )
    return files


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Capture a sanitized Docappoint staging inventory."
    )
    parser.add_argument(
        "--confirm-authorized-staging",
        action="store_true",
        required=True,
        help="Confirm that the configured staging environment is authorized for capture.",
    )
    parser.add_argument(
        "--path",
        action="append",
        help="Explicit same-origin route to visit; may be supplied more than once.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Output directory for sanitized documentation.",
    )
    parser.add_argument(
        "--use-vercel-bypass",
        action="store_true",
        help="Use the local Vercel bypass secret for configured staging hosts.",
    )
    parser.add_argument(
        "--role",
        action="append",
        choices=sorted(ROLE_CREDENTIALS),
        help=(
            "Authenticate with a configured dummy role account and crawl same-origin "
            "links in read-only mode; may be supplied more than once."
        ),
    )
    parser.add_argument(
        "--click-navigation",
        action="store_true",
        help=(
            "Click a small allowlist of navigation-like buttons and tabs; form and "
            "business-action controls are never clicked."
        ),
    )
    args = parser.parse_args()
    paths = args.path or DEFAULT_PATHS
    files = run_inventory(
        paths,
        args.output,
        args.use_vercel_bypass,
        args.role,
        args.click_navigation,
    )
    print(f"Captured {len(paths)} explicit route(s) and wrote sanitized inventory:")
    for path in files:
        print(path)


if __name__ == "__main__":
    main()
