import os
import pytest
from dotenv import load_dotenv
from playwright.sync_api import Page, expect

load_dotenv()

EXPECTED_NEW_ENTITIES = [
    "SECRETARIA_ACCOUNT",
    "LEGAL_DOCUMENT",
    "LICENSE",
    "SETTLEMENT_BATCH",
    "ADVANCE_PAYMENT",
    "CONSULTORIO",
    "CONSULTORIO_REQUEST",
    "SPECIALTY",
    "HOSPITAL",
    "SERVICE_CATEGORY",
    "SERVICE_SUBCATEGORY",
]


def _select_mui_option(page: Page, combobox, option_value: str) -> None:
    """Abre un combobox MUI y selecciona por data-value o texto visible."""
    combobox.click()
    listbox = page.locator('ul[role="listbox"]').first
    listbox.wait_for(state="visible", timeout=10000)

    by_value = listbox.locator(f'li[role="option"][data-value="{option_value}"]').first
    if by_value.count() > 0:
        by_value.click()
    else:
        listbox.locator('li[role="option"]', has_text=option_value).first.click()


@pytest.mark.e2e
@pytest.mark.business_logic
@pytest.mark.auto_ready
def test_doca_968_ui_01_filtro_entidades_y_export_csv(admin_page: Page, tmp_path):
    """
    AC 29 (DOCA-968-UI-01):
    - El filtro «Entidad» en Admin -> Auditoria ofrece los 11 tipos nuevos.
    - Filtrar por LICENSE y SERVICE_CATEGORY dispara GET /audit/events (200) y filtra la tabla.
    - Exportar CSV descarga un archivo no vacío coherente con el filtro activo.
    """
    admin_id = os.getenv("DOCA_ID_ADMIN") or os.getenv("DOCA_ADMIN_ID", "")

    admin_page.goto("/admin/audit?section=auditoria", wait_until="domcontentloaded")

    # Fallback: si el panel abrió en "Verificación de Documentos", entrar a la pestaña "Auditoria"
    audit_heading = admin_page.get_by_text("Auditoria de eventos", exact=True)
    if not audit_heading.is_visible():
        admin_page.get_by_text("Auditoria", exact=True).wait_for(state="visible", timeout=15000)
        admin_page.get_by_text("Auditoria", exact=True).click()
    audit_heading.wait_for(state="visible", timeout=15000)

    # 1. Validar que el combobox «Entidad» ofrece las 11 entidades nuevas
    entity_select = admin_page.get_by_role("combobox", name="Entidad")
    entity_select.wait_for(state="visible", timeout=10000)
    entity_select.click()

    listbox = admin_page.locator('ul[role="listbox"]').first
    listbox.wait_for(state="visible", timeout=10000)

    options_info = listbox.locator('li[role="option"]').evaluate_all(
        "els => els.map(el => ({ value: el.getAttribute('data-value') || '', text: (el.innerText || '').trim() }))"
    )
    admin_page.keyboard.press("Escape")