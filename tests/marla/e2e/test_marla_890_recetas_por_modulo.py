"""E2E coverage for Marla ticket 890.

The recipe CRUD cases create uniquely named courses and remove them afterward.
Seed-data cases skip unless their MARLA_890_* settings are present; credentials
are read from the local test environment and must not be committed. Seeded
scenarios use MARLA_890_COURSE_TITLE, COURSE_A_TITLE, COURSE_B_TITLE,
COURSE_A_PURCHASES, COURSE_B_PURCHASES, PROGRESS_COURSE_TITLE,
PREVIEW_COURSE_URL, COMPLETED_COURSE_URL, COMPLETED_RECIPE_MODULES, and
VALID_VIDEO_PATH, as applicable. AC14 checks that legacy module text remains
available without being treated as a downloadable document.
"""

import base64
import os
import re
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import pytest
import requests
from playwright.sync_api import Page, expect

from tests.marla.conftest import (
    API_URL,
    WEB_URL,
    apply_bypass_and_cors,
    headers_api,
)


PURCHASE_BADGE = re.compile(r"🔥\s*\d+\s*compras", re.IGNORECASE)
RECIPE_UPLOAD_BUTTON = re.compile(r"Subir PDF o JPG", re.IGNORECASE)
RECIPE_DOWNLOAD_BUTTON = re.compile(r"Descargar receta escrita", re.IGNORECASE)
BUYER_SETTINGS = ("MARLA_COMPRADOR_EMAIL", "MARLA_COMPRADOR_PASSWORD")
BUYER_B_SETTINGS = ("MARLA_COMPRADOR_B_EMAIL", "MARLA_COMPRADOR_B_PASSWORD")


def _required_setting(name: str) -> str:
    value = os.getenv(name)
    if not value:
        pytest.skip(f"Configura {name} en el entorno de pruebas de Marla.")
    return value


def _skip_if_missing_settings(*names: str):
    missing = [name for name in names if not os.getenv(name)]
    return pytest.mark.skipif(
        bool(missing),
        reason=f"Configura estas variables para ejecutar el caso: {', '.join(missing)}.",
    )


def _login(page: Page, email: str, password: str) -> None:
    print("[login] Iniciando sesión de prueba.")
    page.goto("/login", wait_until="domcontentloaded")
    page.locator('input[type="email"]').first.fill(email)
    page.locator('input[type="password"]').first.fill(password)
    page.get_by_role("button", name=re.compile("Iniciar|Entrar|Login", re.IGNORECASE)).first.click()
    page.wait_for_url(
        lambda url: "/login" not in url,
        wait_until="commit",
        timeout=15000,
    )
    print("[login] Sesión iniciada.")


@pytest.fixture
def isolated_context(browser):
    context = browser.new_context(base_url=WEB_URL, ignore_https_errors=True)
    apply_bypass_and_cors(context)
    yield context
    context.close()


@pytest.fixture
def public_page(isolated_context):
    page = isolated_context.new_page()
    yield page
    page.close()


@pytest.fixture
def buyer_page(isolated_context):
    email = os.getenv("MARLA_COMPRADOR_EMAIL")
    password = os.getenv("MARLA_COMPRADOR_PASSWORD")
    if not email or not password:
        pytest.skip("Configura MARLA_COMPRADOR_EMAIL y MARLA_COMPRADOR_PASSWORD.")
    page = isolated_context.new_page()
    _login(page, email, password)
    yield page
    page.close()


@pytest.fixture
def buyer_b_page(browser):
    email = os.getenv("MARLA_COMPRADOR_B_EMAIL")
    password = os.getenv("MARLA_COMPRADOR_B_PASSWORD")
    if not email or not password:
        pytest.skip(
            "Configura MARLA_COMPRADOR_B_EMAIL y MARLA_COMPRADOR_B_PASSWORD."
        )
    context = browser.new_context(base_url=WEB_URL, ignore_https_errors=True)
    apply_bypass_and_cors(context)
    page = context.new_page()
    _login(page, email, password)
    yield page
    context.close()


def _create_course(
    page: Page,
    title: str,
    module_titles: list[str],
    *,
    free: bool,
) -> str:
    print(f"[setup] Creando curso temporal: {title}")
    page.goto("/admin/courses/new", wait_until="domcontentloaded")
    expect(page.locator("#title")).to_be_visible()
    page.locator("#title").fill(title)
    page.locator("#description").fill("Curso temporal para criterios de aceptación de Marla 890.")
    page.locator("#price").fill("100")
    page.locator("#priceUsd").fill("5")
    if free:
        page.get_by_role("checkbox", name="Acceso Gratuito (acceso sin compra)").check()
    page.get_by_role("button", name="Crear y continuar").click()
    page.wait_for_url(re.compile(r"/admin/courses/[^/]+$"), timeout=20000)

    for index, module_title in enumerate(module_titles):
        page.get_by_placeholder("Título del módulo *").fill(module_title)
        page.get_by_role("button", name="Agregar módulo").click()
        expect(page.get_by_role("button", name="Eliminar módulo")).to_have_count(index + 1)

    publish_button = page.get_by_role("button", name="Publicar curso")
    if publish_button.count():
        publish_button.click()
        publish_confirm = page.get_by_role("dialog").get_by_role(
            "button", name=re.compile("Publicar", re.IGNORECASE)
        )
        if publish_confirm.count():
            publish_confirm.click()

    course_id = page.url.rstrip("/").rsplit("/", 1)[-1]
    print(f"[setup] Curso temporal listo: {course_id}")
    return course_id


def _delete_course(course_id: str, admin_token: str, title: str) -> None:
    print(f"[cleanup] Eliminando curso temporal por API: {title}")
    response = requests.delete(
        f"{API_URL}/api/courses/{course_id}",
        headers=headers_api(admin_token),
        timeout=30,
    )
    response.raise_for_status()
    print(f"[cleanup] Curso eliminado; HTTP {response.status_code}.")


@pytest.fixture
def module_course(admin_page, admin_token):
    suffix = uuid.uuid4().hex[:8]
    title = f"QA-890-Recetas-{suffix}"
    modules = [f"Bizcocho-{suffix}", f"Betun-{suffix}", f"Decoracion-{suffix}"]
    course_id = _create_course(admin_page, title, modules, free=True)
    yield {"id": course_id, "title": title, "modules": modules, "free": True}
    _delete_course(course_id, admin_token, title)


@pytest.fixture
def paid_module_course(admin_page, admin_token):
    suffix = uuid.uuid4().hex[:8]
    title = f"QA-890-Privado-{suffix}"
    modules = [f"Privado-{suffix}"]
    course_id = _create_course(admin_page, title, modules, free=False)
    yield {"id": course_id, "title": title, "modules": modules, "free": False}
    _delete_course(course_id, admin_token, title)


def _course_url(course_id: str) -> str:
    return f"{WEB_URL.rstrip('/')}/curso/{course_id}"


def _write_pdf(path: Path, marker: bytes = b"Recipe") -> Path:
    stream = b"BT /F1 12 Tf 10 10 Td (" + marker + b") Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 100 30] "
        b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n"
        + stream
        + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    content = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, body in enumerate(objects, start=1):
        offsets.append(len(content))
        content.extend(f"{number} 0 obj\n".encode("ascii"))
        content.extend(body)
        content.extend(b"\nendobj\n")

    xref_offset = len(content)
    content.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    content.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        content.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    content.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n".encode("ascii")
    )
    path.write_bytes(content)
    return path


def _write_jpg(path: Path) -> Path:
    image = base64.b64decode(
        "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////"
        "2wBDAf//////////////////////////////////////////////////////////////////////////////////////"
        "wAARCAABAAEDASIAAhEBAxEB/8QAFQABAQAAAAAAAAAAAAAAAAAAAAb/xAAUEAEAAAAAAAAAAAAAAAAAAAAA/"
        "8QAFAEBAAAAAAAAAAAAAAAAAAAAA//EABQRAQAAAAAAAAAAAAAAAAAAAAD/2gAMAwEAAhEDEQA/AN//2Q=="
    )
    path.write_bytes(image)
    return path


def _open_course_editor(page: Page, course: dict) -> None:
    page.goto("/admin/courses", wait_until="domcontentloaded")
    row = page.get_by_role("row", name=re.compile(re.escape(course["title"])))
    expect(row).to_be_visible(timeout=15000)
    row.get_by_role("button", name="Editar y gestionar contenido").click()
    expect(page.get_by_role("heading", name="Datos del curso")).to_be_visible()


def _select_recipe_file(
    page: Page,
    module_index: int,
    path: Path,
    course: dict,
    *,
    validate_response: bool = True,
    expect_saved_message: bool = True,
) -> None:
    if not page.url.rstrip("/").endswith(f"/admin/courses/{course['id']}"):
        _open_course_editor(page, course)

    print(f"[recipe] Subiendo {path.name} al módulo {module_index + 1}.")
    file_input = page.locator('input[type="file"][accept*=".pdf"]').nth(module_index)
    if validate_response:
        with page.expect_response(
            lambda response: response.url.startswith(API_URL)
            and response.request.method in ("POST", "PUT", "PATCH")
            and "/api/chapters/" in urlsplit(response.url).path
            and urlsplit(response.url).path.endswith("/recipe")
        ) as response_info:
            file_input.set_input_files(str(path))
        response = response_info.value
        path_only = urlsplit(response.url).path
        print(
            f"[recipe] API {response.request.method} {path_only} "
            f"respondió HTTP {response.status}."
        )
        assert response.ok, (
            f"La API rechazó la receta: {response.request.method} "
            f"{path_only} -> HTTP {response.status}."
        )
    else:
        file_input.set_input_files(str(path))

    if expect_saved_message:
        expect(page.get_by_text("Receta escrita guardada", exact=True)).to_be_visible(
            timeout=30000
        )
    if validate_response:
        _open_course_editor(page, course)


def _download_recipe(page: Page, index: int, destination: Path) -> tuple[str, bytes]:
    print(f"[recipe] Descargando receta #{index + 1}.")
    with page.expect_download() as download_info:
        page.get_by_role("button", name=RECIPE_DOWNLOAD_BUTTON).nth(index).click()
    download = download_info.value
    output = destination / download.suggested_filename
    download.save_as(output)
    print(f"[recipe] Descarga recibida: {download.suggested_filename}.")
    return download.suggested_filename, output.read_bytes()


def _recipe_file_urls(value, in_recipe_field: bool = False) -> list[str]:
    found = []
    if isinstance(value, dict):
        for key, child in value.items():
            key_lower = key.lower()
            recipe_field = in_recipe_field or "recipe" in key_lower or "receta" in key_lower
            if recipe_field and isinstance(child, str) and child.startswith(("http://", "https://", "/")):
                found.append(child)
            found.extend(_recipe_file_urls(child, recipe_field))
    elif isinstance(value, list):
        for child in value:
            found.extend(_recipe_file_urls(child, in_recipe_field))
    return found


@pytest.mark.e2e
@_skip_if_missing_settings("MARLA_890_COURSE_TITLE")
def test_marla_890_ac01_tienda_sin_etiqueta_compras(public_page):
    title = _required_setting("MARLA_890_COURSE_TITLE")
    public_page.goto("/tienda", wait_until="domcontentloaded")
    card = public_page.get_by_role("link", name=re.compile(re.escape(title), re.IGNORECASE))
    expect(card).to_be_visible(timeout=15000)
    expect(card).not_to_contain_text(PURCHASE_BADGE)
    expect(card).to_contain_text(title)


@pytest.mark.e2e
@_skip_if_missing_settings(
    "MARLA_890_BESTSELLER_A_TITLE",
    "MARLA_890_BESTSELLER_B_TITLE",
)
def test_marla_890_ac02_mas_vendidos_sin_etiqueta_y_orden(public_page):
    course_a = _required_setting("MARLA_890_BESTSELLER_A_TITLE")
    course_b = _required_setting("MARLA_890_BESTSELLER_B_TITLE")
    public_page.goto("/", wait_until="domcontentloaded")
    heading = public_page.get_by_role("heading", name="Los Más Vendidos", exact=True)
    expect(heading).to_be_visible(timeout=15000)

    links = public_page.get_by_role("link")
    for course_title in (course_a, course_b):
        expect(
            links.filter(has_text=course_title).first
        ).to_be_visible(timeout=15000)
    link_texts = [text for text in links.all_inner_texts()]
    positions = [
        next(index for index, text in enumerate(link_texts) if name in text)
        for name in (course_a, course_b)
    ]
    assert positions[0] < positions[1], "El orden de Los Más Vendidos debe seguir las compras."
    expect(public_page.locator("body")).not_to_contain_text(PURCHASE_BADGE)


@pytest.mark.e2e
@_skip_if_missing_settings(
    "MARLA_890_COURSE_A_TITLE",
    "MARLA_890_COURSE_B_TITLE",
    "MARLA_890_COURSE_A_PURCHASES",
    "MARLA_890_COURSE_B_PURCHASES",
)
def test_marla_890_ac03_admin_conserva_columna_compras(admin_page):
    course_a = _required_setting("MARLA_890_COURSE_A_TITLE")
    course_b = _required_setting("MARLA_890_COURSE_B_TITLE")
    admin_page.goto("/admin/courses", wait_until="domcontentloaded")
    rows = admin_page.get_by_role("row")
    row_a = rows.filter(
        has=admin_page.get_by_role("cell", name=course_a, exact=True)
    ).filter(has_text="Publicado")
    row_b = rows.filter(
        has=admin_page.get_by_role("cell", name=course_b, exact=True)
    )
    expect(row_a).to_be_visible(timeout=15000)
    expect(row_b).to_be_visible(timeout=15000)
    headers = admin_page.get_by_role("columnheader").all_inner_texts()
    purchase_column = next(
        (
            index
            for index, header in enumerate(headers)
            if header.strip().casefold() == "compras"
        ),
        None,
    )
    assert purchase_column is not None, (
        f"No se encontró la columna Compras; columnas: {headers}"
    )
    expect(row_a.get_by_role("cell").nth(purchase_column)).to_have_text(
        _required_setting("MARLA_890_COURSE_A_PURCHASES")
    )
    expect(row_b.get_by_role("cell").nth(purchase_column)).to_have_text(
        _required_setting("MARLA_890_COURSE_B_PURCHASES")
    )


@pytest.mark.e2e
@_skip_if_missing_settings("MARLA_890_PROGRESS_COURSE_TITLE", *BUYER_SETTINGS)
def test_marla_890_ac04_mis_cursos_conserva_progreso(buyer_page):
    course_title = _required_setting("MARLA_890_PROGRESS_COURSE_TITLE")
    progress = os.getenv("MARLA_890_PROGRESS_LABEL", "40% completado")
    buyer_page.goto("/mis-cursos", wait_until="domcontentloaded")
    card = buyer_page.get_by_role("link", name=re.compile(re.escape(course_title)))
    expect(card).to_be_visible(timeout=15000)
    expect(card).to_contain_text(progress)
    expect(card).not_to_contain_text(PURCHASE_BADGE)


@pytest.mark.e2e
@_skip_if_missing_settings(*BUYER_SETTINGS)
def test_marla_890_ac05_receta_solo_en_modulo_asignado(
    admin_page, buyer_page, module_course, tmp_path
):
    recipe = _write_pdf(tmp_path / "betun.pdf", b"Betun recipe")
    _select_recipe_file(admin_page, 1, recipe, module_course)

    buyer_page.goto(_course_url(module_course["id"]), wait_until="domcontentloaded")
    buttons = buyer_page.get_by_role("button", name=RECIPE_DOWNLOAD_BUTTON)
    expect(buttons).to_have_count(1)
    filename, content = _download_recipe(buyer_page, 0, tmp_path)
    assert "betun" in filename.lower()
    assert content == recipe.read_bytes()


@pytest.mark.e2e
@_skip_if_missing_settings(*BUYER_SETTINGS)
def test_marla_890_ac06_cada_modulo_descarga_su_receta(
    admin_page, buyer_page, module_course, tmp_path
):
    recipes = [
        _write_pdf(tmp_path / "bizcocho.pdf", b"Bizcocho recipe"),
        _write_pdf(tmp_path / "betun.pdf", b"Betun recipe"),
        _write_jpg(tmp_path / "decoracion.jpg"),
    ]
    for index, recipe in enumerate(recipes):
        _select_recipe_file(admin_page, index, recipe, module_course)

    buyer_page.goto(_course_url(module_course["id"]), wait_until="domcontentloaded")
    buttons = buyer_page.get_by_role("button", name=RECIPE_DOWNLOAD_BUTTON)
    expect(buttons).to_have_count(3)
    downloads = [
        _download_recipe(buyer_page, index, tmp_path)
        for index in range(3)
    ]
    assert [content for _, content in downloads] == [path.read_bytes() for path in recipes]


@pytest.mark.e2e
@_skip_if_missing_settings(*BUYER_SETTINGS)
def test_marla_890_ac07_reemplazar_receta_de_modulo(
    admin_page, buyer_page, module_course, tmp_path
):
    old_recipe = _write_pdf(tmp_path / "betun.pdf", b"Old recipe")
    new_recipe = _write_pdf(tmp_path / "betun-v2.pdf", b"New recipe")
    _select_recipe_file(admin_page, 1, old_recipe, module_course)
    expect(admin_page.get_by_role("button", name="Ver documento")).to_have_count(1)
    expect(admin_page.get_by_role("button", name="Reemplazar documento")).to_have_count(1)

    _select_recipe_file(
        admin_page,
        1,
        new_recipe,
        module_course,
        expect_saved_message=False,
    )

    buyer_page.goto(_course_url(module_course["id"]), wait_until="domcontentloaded")
    _, downloaded = _download_recipe(buyer_page, 0, tmp_path)
    assert downloaded == new_recipe.read_bytes()


@pytest.mark.e2e
@_skip_if_missing_settings(*BUYER_SETTINGS)
def test_marla_890_ac08_eliminar_receta_con_confirmacion(
    admin_page, buyer_page, module_course, tmp_path
):
    _select_recipe_file(admin_page, 1, _write_pdf(tmp_path / "betun.pdf"), module_course)
    expect(admin_page.get_by_role("button", name="Eliminar documento")).to_have_count(1)

    delete_confirmation = admin_page.get_by_text("Eliminar receta escrita", exact=True)
    delete_requests = []
    admin_page.on(
        "request",
        lambda request: delete_requests.append(request.url)
        if request.method == "DELETE"
        and urlsplit(request.url).path.endswith("/recipe")
        else None,
    )
    admin_page.get_by_role("button", name="Eliminar documento").click()
    expect(delete_confirmation).to_be_visible()
    expect(
        admin_page.get_by_text(
            re.compile(r"¿Eliminar la receta escrita del módulo")
        )
    ).to_be_visible()
    admin_page.get_by_role("button", name="Cancelar", exact=True).click()
    expect(delete_confirmation).to_have_count(0)
    expect(admin_page.get_by_role("button", name="Reemplazar documento")).to_have_count(1)
    assert not delete_requests, "Cancelar la confirmación no debe eliminar la receta."

    with admin_page.expect_response(
        lambda response: response.url.startswith(API_URL)
        and response.request.method == "DELETE"
        and urlsplit(response.url).path.endswith("/recipe")
    ) as response_info:
        admin_page.get_by_role("button", name="Eliminar documento").click()
        expect(delete_confirmation).to_be_visible()
        admin_page.get_by_role("button", name="Eliminar", exact=True).click()
    response = response_info.value
    assert response.ok, f"Eliminar receta devolvió HTTP {response.status}."
    print(
        "[recipe] API DELETE "
        f"{urlsplit(response.url).path} respondió HTTP {response.status}."
    )
    expect(admin_page.get_by_role("button", name="Reemplazar documento")).to_have_count(0)

    buyer_page.goto(_course_url(module_course["id"]), wait_until="domcontentloaded")
    expect(buyer_page.get_by_role("button", name=RECIPE_DOWNLOAD_BUTTON)).to_have_count(0)


@pytest.mark.e2e
def test_marla_890_ac09_formato_y_tamano_rechazados(
    admin_page, module_course, tmp_path
):
    assert module_course["id"] in admin_page.url
    invalid_type = tmp_path / "foto.png"
    invalid_type.write_bytes(b"\x89PNG\r\n\x1a\n")
    _select_recipe_file(
        admin_page,
        0,
        invalid_type,
        module_course,
        validate_response=False,
        expect_saved_message=False,
    )
    expect(
        admin_page.get_by_role("alert").filter(has_text="archivo PDF o JPG/JPEG").first
    ).to_be_visible()
    expect(admin_page.locator('input[type="file"][accept*=".pdf"]').nth(0)).to_be_attached()

    oversized = tmp_path / "grande.pdf"
    with oversized.open("wb") as file:
        file.seek(12 * 1024 * 1024 - 1)
        file.write(b"\0")
    _select_recipe_file(
        admin_page,
        0,
        oversized,
        module_course,
        validate_response=False,
        expect_saved_message=False,
    )
    expect(
        admin_page.get_by_role("alert").filter(has_text="supera el límite de 10 MB").first
    ).to_be_visible()
    expect(admin_page.locator('input[type="file"][accept*=".pdf"]').nth(0)).to_be_attached()


@pytest.mark.e2e
def test_marla_890_ac10_archivo_renombrado_rechazado(
    admin_page, module_course, tmp_path
):
    assert module_course["id"] in admin_page.url
    fake_pdf = tmp_path / "receta.pdf"
    fake_pdf.write_bytes(b"This is not a PDF or JPG.")
    _select_recipe_file(
        admin_page,
        0,
        fake_pdf,
        module_course,
        validate_response=False,
        expect_saved_message=False,
    )
    expect(
        admin_page.get_by_text(
            "La receta escrita debe ser un PDF o JPG/JPEG válido.", exact=True
        )
    ).to_be_visible(timeout=30000)


@pytest.mark.e2e
@_skip_if_missing_settings("MARLA_890_PREVIEW_COURSE_URL")
def test_marla_890_ac11_vista_previa_no_da_acceso_a_receta(public_page):
    course_url = _required_setting("MARLA_890_PREVIEW_COURSE_URL")
    public_page.goto(course_url, wait_until="domcontentloaded")
    video = public_page.locator("video").first
    expect(video).to_be_visible(timeout=15000)
    public_page.wait_for_function(
        "(element) => element.readyState >= 2",
        arg=video.element_handle(),
        timeout=15000,
    )
    expect(public_page.get_by_role("button", name=RECIPE_DOWNLOAD_BUTTON)).to_have_count(0)


@pytest.mark.e2e
def test_marla_890_ac12_curso_gratis_pide_sesion_para_descargar(
    public_page, admin_page, module_course, tmp_path
):
    recipe = _write_pdf(tmp_path / "gratis.pdf", b"Free course recipe")
    _select_recipe_file(admin_page, 0, recipe, module_course)
    public_page.goto(_course_url(module_course["id"]), wait_until="domcontentloaded")
    button = public_page.get_by_role("button", name=RECIPE_DOWNLOAD_BUTTON)
    expect(button).to_be_visible()
    button.click()
    public_page.wait_for_url(re.compile(r"/login"), timeout=15000)


@pytest.mark.e2e
def test_marla_890_ac13_formularios_de_curso_sin_receta(
    admin_page, module_course
):
    admin_page.goto("/admin/courses/new", wait_until="domcontentloaded")
    expect(admin_page.get_by_text("Receta escrita", exact=False)).to_have_count(0)

    admin_page.goto("/admin/courses", wait_until="domcontentloaded")
    course_row = admin_page.get_by_role(
        "row", name=re.compile(re.escape(module_course["title"]))
    )
    expect(course_row).to_be_visible()
    course_row.get_by_role(
        "button", name="Editar y gestionar contenido"
    ).click()
    expect(admin_page.get_by_role("heading", name="Datos del curso")).to_be_visible()
    expect(admin_page.get_by_text("Receta escrita (opcional)", exact=True)).to_have_count(0)
    expect(admin_page.get_by_role("button", name="Guardar datos")).to_be_visible()
    expect(admin_page.get_by_placeholder("Título del módulo *").first).to_be_visible()


@pytest.mark.e2e
@_skip_if_missing_settings(
    "MARLA_890_MIGRATION_COURSE_ID",
    "MARLA_890_MIGRATION_COURSE_TITLE",
)
def test_marla_890_ac14_conserva_texto_legacy_sin_descarga(admin_page):
    course_id = _required_setting("MARLA_890_MIGRATION_COURSE_ID")
    course_title = _required_setting("MARLA_890_MIGRATION_COURSE_TITLE")
    admin_page.goto(f"/admin/courses/{course_id}", wait_until="domcontentloaded")
    expect(admin_page.get_by_role("heading", name=course_title)).to_be_visible(
        timeout=15000
    )
    module_titles = admin_page.locator('input[placeholder="Título del módulo"]')
    expect(module_titles.first).to_have_value(re.compile(r".+"))
    module_descriptions = admin_page.locator("textarea").evaluate_all(
        "(items) => items.slice(1).map(item => item.value.trim())"
    )
    assert any(module_descriptions), (
        "El curso legacy no conserva texto descriptivo en sus módulos."
    )
    for button_name in ("Ver documento", "Reemplazar documento", "Eliminar documento"):
        expect(admin_page.get_by_role("button", name=button_name)).to_have_count(0)


@pytest.mark.e2e
@_skip_if_missing_settings(
    "MARLA_890_COMPLETED_COURSE_URL",
    "MARLA_890_COMPLETED_RECIPE_MODULES",
    *BUYER_SETTINGS,
    *BUYER_B_SETTINGS,
)
def test_marla_890_ac15_felicitacion_con_recetas_por_modulo(
    buyer_page, buyer_b_page
):
    course_url = _required_setting("MARLA_890_COMPLETED_COURSE_URL")
    expected_labels = [
        label.strip()
        for label in _required_setting("MARLA_890_COMPLETED_RECIPE_MODULES").split(",")
        if label.strip()
    ]
    completion_message = "¡Felicitaciones por completar el curso!"
    buyer_page.goto(course_url, wait_until="domcontentloaded")
    expect(
        buyer_page.get_by_text(completion_message, exact=False)
    ).to_be_visible()
    buttons = buyer_page.get_by_role("button", name=RECIPE_DOWNLOAD_BUTTON)
    expect(buttons).to_have_count(len(expected_labels))
    for label in expected_labels:
        expect(
            buyer_page.get_by_role("button", name=re.compile(re.escape(label)))
        ).to_be_visible()

    buyer_b_page.goto(course_url, wait_until="domcontentloaded")
    expect(
        buyer_b_page.get_by_text(completion_message, exact=False)
    ).to_have_count(0)


@pytest.mark.e2e
@_skip_if_missing_settings(*BUYER_SETTINGS)
def test_marla_890_ac16_receta_sigue_al_reordenar_modulo(
    admin_page, buyer_page, module_course, tmp_path
):
    recipe = _write_pdf(tmp_path / "betun.pdf", b"Recipe follows module")
    _select_recipe_file(admin_page, 1, recipe, module_course)
    module_titles = admin_page.locator('input[placeholder="Título del módulo"]')
    admin_page.get_by_role("button", name="Subir", exact=True).nth(1).click()
    expect(module_titles.nth(0)).to_have_value(
        module_course["modules"][1]
    )
    expect(admin_page.get_by_role("button", name="Reemplazar documento")).to_have_count(1)

    buyer_page.goto(_course_url(module_course["id"]), wait_until="domcontentloaded")
    _, downloaded = _download_recipe(buyer_page, 0, tmp_path)
    assert downloaded == recipe.read_bytes()


@pytest.mark.e2e
@_skip_if_missing_settings(*BUYER_SETTINGS)
def test_marla_890_ac17_eliminar_modulo_no_afecta_otras_recetas(
    admin_page, buyer_page, module_course, tmp_path
):
    recipes = [
        _write_pdf(tmp_path / "bizcocho.pdf", b"Bizcocho remains"),
        _write_pdf(tmp_path / "betun.pdf", b"Betun deleted"),
        _write_pdf(tmp_path / "decoracion.pdf", b"Decoracion remains"),
    ]
    for index, recipe in enumerate(recipes):
        _select_recipe_file(
            admin_page, index, recipe, module_course, expect_saved_message=False
        )
        expect(admin_page.get_by_role("button", name="Reemplazar documento")).to_have_count(
            index + 1
        )

    admin_page.get_by_role("button", name="Eliminar módulo").nth(1).click()
    delete_confirmation = admin_page.get_by_role("button", name="Eliminar", exact=True).last
    expect(delete_confirmation).to_be_visible()
    delete_confirmation.click()
    expect(admin_page.get_by_role("button", name="Eliminar módulo")).to_have_count(2)

    buyer_page.goto(_course_url(module_course["id"]), wait_until="domcontentloaded")
    buttons = buyer_page.get_by_role("button", name=RECIPE_DOWNLOAD_BUTTON)
    expect(buttons).to_have_count(2)
    downloads = [
        _download_recipe(buyer_page, index, tmp_path)[1]
        for index in range(2)
    ]
    assert downloads == [recipes[0].read_bytes(), recipes[2].read_bytes()]


@pytest.mark.e2e
@_skip_if_missing_settings("MARLA_890_VALID_VIDEO_PATH")
def test_marla_890_ac18_edicion_de_modulo_conserva_receta_y_video(
    admin_page, module_course, tmp_path
):
    video_path = _required_setting("MARLA_890_VALID_VIDEO_PATH")
    assert module_course["id"] in admin_page.url
    recipe = _write_pdf(tmp_path / "bizcocho.pdf")
    _select_recipe_file(admin_page, 0, recipe, module_course)

    title = admin_page.locator('input[placeholder="Título del módulo"]').first
    new_title = f"Bizcocho de vainilla-{uuid.uuid4().hex[:5]}"
    title.fill(new_title)
    title.press("Tab")
    admin_page.reload()
    expect(title).to_have_value(new_title)

    admin_page.get_by_role("textbox", name="Título del nuevo video").first.fill("Horneado QA")
    admin_page.locator('input[type="file"][accept*="video"]').first.set_input_files(video_path)
    admin_page.get_by_role("button", name="Agregar video").first.click()
    expect(admin_page.get_by_text("Horneado QA", exact=True)).to_be_visible(timeout=60000)
    expect(admin_page.get_by_role("button", name="Reemplazar documento")).to_have_count(1)


@pytest.mark.e2e
@_skip_if_missing_settings(*BUYER_SETTINGS)
def test_marla_890_ac19_detalle_y_descarga_no_exponen_receta(
    admin_page, buyer_page, public_page, module_course, tmp_path
):
    recipe = _write_pdf(tmp_path / "privada.pdf", b"Private recipe")
    _select_recipe_file(admin_page, 0, recipe, module_course)
    buyer_page.goto(_course_url(module_course["id"]), wait_until="domcontentloaded")
    recipe_requests = []
    buyer_page.on(
        "request",
        lambda request: recipe_requests.append((request.method, request.url)),
    )
    with buyer_page.expect_download() as download_info:
        buyer_page.get_by_role("button", name=RECIPE_DOWNLOAD_BUTTON).click()
    assert download_info.value.url.startswith("blob:")
    protected_requests = [
        url
        for method, url in recipe_requests
        if method == "GET" and url.startswith(API_URL) and "/api/" in url
    ]
    assert protected_requests, "No se capturó la descarga protegida de receta por API."
    recipe_url = protected_requests[-1]

    responses = []
    public_page.on("response", lambda response: responses.append(response))
    public_page.goto(_course_url(module_course["id"]), wait_until="domcontentloaded")
    expect(public_page.get_by_role("button", name=RECIPE_DOWNLOAD_BUTTON)).to_have_count(0)

    leaked_urls = []
    for response in responses:
        if "application/json" in response.headers.get("content-type", ""):
            leaked_urls.extend(_recipe_file_urls(response.json()))
    assert leaked_urls == [], f"El detalle del curso expuso URLs de recetas: {leaked_urls}"

    response = requests.get(
        recipe_url,
        headers=headers_api(),
        timeout=20,
    )
    assert response.status_code in (401, 403)
    error_message = response.json().get("message", "")
    assert "token" in error_message.lower()
