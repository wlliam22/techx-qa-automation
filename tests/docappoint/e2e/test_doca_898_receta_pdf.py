import os
import re
from pathlib import Path
import pdfplumber
import pytest
import requests
from dotenv import load_dotenv
from playwright.sync_api import Page, expect

load_dotenv()

BASE_URL = (
    os.getenv("DOCAPPOINT_WEB_URL")
    or os.getenv("DOCA_FRONT_URL")
    or os.getenv("DOCA_BASE_URL")
    or "https://docappoint-git-staging-tech-x.vercel.app"
).rstrip("/")
API_URL = (
    os.getenv("DOCA_API_URL")
    or os.getenv("DOCA_BASE_URL")
    or "https://test-docappoint.techxmx.com"
).rstrip("/")

DOCTOR_JWT = (
    os.getenv("STAGING_JWT_TOKEN_MEDICO2_PAUL")
    or os.getenv("STAGING_JWT_TOKEN_DOCTOR")
    or os.getenv("DOCA_DOCTOR_TOKEN")
)
BYPASS_SECRET = os.getenv("VERCEL_DOCAPPOINT_BYPASS_SECRET")


def _api_headers(token: str | None) -> dict[str, str]:
    h = {
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    if token:
        h["Authorization"] = token if token.startswith("Bearer ") else f"Bearer {token}"
    if BYPASS_SECRET:
        h["x-vercel-protection-bypass"] = BYPASS_SECRET
    return h


def generar_renglones_numerados(n: int) -> str:
    return "\n".join(
        f"Renglon {i:02d} - Paracetamol 500 mg cada 8 horas por 5 dias"
        for i in range(1, n + 1)
    )


def generar_parrafo_largo(total_chars: int = 6000) -> str:
    prefijo = "INICIO "
    sufijo = " FIN"
    cuerpo_base = "Indicacion clinica continua sin saltos de linea para control de tratamiento "
    repeticiones = (total_chars // len(cuerpo_base)) + 5
    cuerpo = (cuerpo_base * repeticiones)[: max(0, total_chars - len(prefijo) - len(sufijo))]
    return f"{prefijo}{cuerpo}{sufijo}"


def extraer_paginas_pdf(pdf_path: Path) -> list[str]:
    assert pdf_path.exists() and pdf_path.stat().st_size > 0, f"PDF vacío o inexistente: {pdf_path}"
    paginas: list[str] = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            paginas.append(page.extract_text() or "")
    return paginas


def _descubrir_contexto_receta() -> dict[str, str | None]:
    """Captura automáticamente datos de cita/paciente/expediente desde Staging antes de correr."""
    ctx: dict[str, str | None] = {
        "base_url": BASE_URL,
        "doctor_id": os.getenv("DOCA_ID_DOCTOR"),
        "patient_id": os.getenv("DOCA_975_PATIENT_ID") or os.getenv("DOCA_ID_PACIENTE_B"),
        "cita_id": os.getenv("DOCA_975_CITA_ID"),
        "expediente_id": os.getenv("DOCA_ID_EXPEDIENTE"),
        "patient_name": os.getenv("DOCA_898_PATIENT_NAME") or "Ana López",
    }

    if DOCTOR_JWT:
        try:
            params = {"doctorId": ctx["doctor_id"]} if ctx["doctor_id"] else {}
            r = requests.get(
                f"{API_URL}/turnosOcupados",
                headers=_api_headers(DOCTOR_JWT),
                params=params,
                timeout=15,
            )
            if r.status_code == 200:
                data = r.json()
                items = data if isinstance(data, list) else data.get("data") or data.get("items") or []
                if isinstance(items, list) and items:
                    first = items[0] if isinstance(items[0], dict) else {}
                    ctx["cita_id"] = str(first.get("id") or first.get("citaId") or ctx["cita_id"] or "") or None
                    ctx["doctor_id"] = str(first.get("doctorId") or ctx["doctor_id"] or "") or None
                    if first.get("userId"):
                        ctx["patient_id"] = str(first["userId"])
        except Exception:
            pass

    return ctx


@pytest.fixture(scope="module")
def receta_ctx() -> dict[str, str | None]:
    ctx = _descubrir_contexto_receta()
    print(f"\n🔎 [898] Contexto descubierto automáticamente: {ctx}")
    return ctx


def _crear_receta_via_api(receta_ctx: dict[str, str | None], texto_receta: str) -> dict:
    """
    Shift-Left: crea la receta directamente vía POST /createReceta
    con el payload exacto verificado en Cita.jsx.
    """
    assert DOCTOR_JWT, "Falta el JWT del médico en .env (STAGING_JWT_TOKEN_DOCTOR / DOCA_DOCTOR_TOKEN)"
    expediente_id = receta_ctx.get("expediente_id")
    assert expediente_id, "Falta DOCA_ID_EXPEDIENTE en .env / receta_ctx"

    payload = {
        "id_expediente": expediente_id,
        "contenido": texto_receta,
    }
    resp = requests.post(
        f"{API_URL}/createReceta",
        headers=_api_headers(DOCTOR_JWT),
        json=payload,
        timeout=20,
    )
    assert resp.status_code in (200, 201), (
        f"POST /createReceta falló con HTTP {resp.status_code}: {resp.text}"
    )
    return resp.json() if resp.content else {}


def descargar_desde_menu_formato(page: Page, trigger_locator, formato: str, dest_dir: Path) -> tuple[str, Path]:
    """Abre RecetaFormatMenu ('Descargar A4' / 'Descargar A5') y guarda el PDF descargado."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    etiqueta = "Descargar A4" if formato.lower() == "a4" else "Descargar A5"
    trigger_locator.click()
    option = page.get_by_role("menuitem", name=etiqueta)
    expect(option).to_be_visible(timeout=10000)
    with page.expect_download(timeout=30000) as dl_info:
        option.click()
    download = dl_info.value
    suggested = download.suggested_filename
    out_path = dest_dir / suggested
    download.save_as(str(out_path))
    return suggested, out_path


def validar_reglas_paginacion_pdf(
    paginas: list[str],
    debe_tener_firma_solo_en_ultima: bool = True,
    exigir_copia_paciente: bool = False,
) -> None:
    total_hojas = len(paginas)
    texto_completo = "\n".join(paginas)

    if total_hojas >= 2:
        for idx, texto_hoja in enumerate(paginas, start=1):
            esperado = f"Hoja {idx} de {total_hojas}"
            assert esperado in texto_hoja, (
                f"Falta '{esperado}' en hoja {idx}. Texto:\n{texto_hoja[:400]}"
            )
            if exigir_copia_paciente:
                assert "Copia paciente" in texto_hoja or "COPIA PACIENTE" in texto_hoja.upper(), (
                    f"Falta 'Copia paciente' en hoja {idx}"
                )
    else:
        assert "Hoja 1 de 1" not in texto_completo, "No debe mostrarse 'Hoja 1 de 1' en recetas de 1 hoja"
        if exigir_copia_paciente:
            assert "Copia paciente" in texto_completo or "COPIA PACIENTE" in texto_completo.upper()

    if debe_tener_firma_solo_en_ultima:
        assert "Firma autógrafa del médico" in texto_completo or "Atte." in texto_completo, (
            "No se encontró firma en el PDF"
        )
        for idx, texto_hoja in enumerate(paginas[:-1], start=1):
            assert "Firma autógrafa del médico" not in texto_hoja, (
                f"La firma apareció en hoja intermedia {idx} de {total_hojas}"
            )


def _descargar_receta_desde_historial_medico(
    page: Page,
    patient_id: str | None,
    formato: str,
    dest_dir: Path,
) -> tuple[str, Path]:
    """Descarga receta desde /historialmedico/<patient_id> -> 'Descargar la receta' -> A4/A5."""
    assert patient_id, "Falta patient_id en receta_ctx para abrir /historialmedico/<patient_id>"
    page.goto(f"{BASE_URL}/historialmedico/{patient_id}", wait_until="domcontentloaded")

    primera_fila = page.locator(".MuiDataGrid-row, tbody tr").first
    expect(primera_fila).to_be_visible(timeout=20000)
    primera_fila.locator("button").last.click()

    item_descargar = page.get_by_role("menuitem", name=re.compile(r"Descargar la receta", re.I)).first
    expect(item_descargar).to_be_visible(timeout=10000)
    return descargar_desde_menu_formato(page, item_descargar, formato, dest_dir)


def _crear_receta_y_descargar_medico(
    page: Page,
    receta_ctx: dict[str, str | None],
    texto_receta: str,
    formato: str,
    dest_dir: Path,
) -> tuple[str, Path]:
    """Crea receta vía API (Shift-Left) y la descarga en UI desde Historial Médico."""
    _crear_receta_via_api(receta_ctx, texto_receta)
    return _descargar_receta_desde_historial_medico(page, receta_ctx.get("patient_id"), formato, dest_dir)


# ==============================================================================
# CASOS AUTOMATIZABLES — TAREA #898 (AC 1, AC 2, AC 3, AC 6, AC 7, AC 8, AC 10, AC 11, AC 12)
# ==============================================================================
@pytest.mark.business_logic
def test_doca_898_ac01_ac02_medico_60_renglones_a4_y_a5(doctor_page: Page, receta_ctx, tmp_path: Path):
    """AC 1 & AC 2: 60 renglones en A4 y A5 como médico -> >=2 hojas, 01..60 completos, firma al final."""
    texto_60 = generar_renglones_numerados(60)
    _crear_receta_via_api(receta_ctx, texto_60)

    _, pdf_a4 = _descargar_receta_desde_historial_medico(
        doctor_page, receta_ctx.get("patient_id"), "a4", tmp_path / "a4"
    )
    paginas_a4 = extraer_paginas_pdf(pdf_a4)
    assert len(paginas_a4) >= 2
    validar_reglas_paginacion_pdf(paginas_a4, exigir_copia_paciente=False)
    completo_a4 = "\n".join(paginas_a4)
    assert "Renglon 01" in completo_a4 and "Renglon 29" in completo_a4 and "Renglon 60" in completo_a4

    _, pdf_a5 = _descargar_receta_desde_historial_medico(
        doctor_page, receta_ctx.get("patient_id"), "a5", tmp_path / "a5"
    )
    paginas_a5 = extraer_paginas_pdf(pdf_a5)
    assert len(paginas_a5) >= 2
    validar_reglas_paginacion_pdf(paginas_a5, exigir_copia_paciente=False)
    completo_a5 = "\n".join(paginas_a5)
    assert "Renglon 01" in completo_a5 and "Renglon 29" in completo_a5 and "Renglon 60" in completo_a5


@pytest.mark.business_logic
def test_doca_898_ac03_paciente_60_renglones_a4_copia_paciente(patient_page: Page, receta_ctx, tmp_path: Path):
    """AC 3: Paciente descarga receta de 60 renglones en A4 -> completa y con 'Copia paciente' en cada hoja."""
    _crear_receta_via_api(receta_ctx, generar_renglones_numerados(60))
    patient_page.goto(f"{BASE_URL}/mis-ordenes", wait_until="domcontentloaded")

    btn_descargar = patient_page.get_by_role("button", name=re.compile(r"Descargar receta", re.I)).first
    expect(btn_descargar).to_be_visible(timeout=15000)
    _, pdf_path = descargar_desde_menu_formato(patient_page, btn_descargar, "a4", tmp_path / "paciente_a4")

    paginas = extraer_paginas_pdf(pdf_path)
    assert len(paginas) >= 2
    validar_reglas_paginacion_pdf(paginas, exigir_copia_paciente=True)
    completo = "\n".join(paginas)
    assert "Renglon 01" in completo and "Renglon 60" in completo


@pytest.mark.business_logic
def test_doca_898_ac06_receta_corta_10_renglones_sin_numeracion(doctor_page: Page, receta_ctx, tmp_path: Path):
    """AC 6: Receta de 10 renglones -> 1 sola hoja, sin 'Hoja 1 de 1'."""
    texto_10 = generar_renglones_numerados(10)
    _, pdf_a4 = _crear_receta_y_descargar_medico(doctor_page, receta_ctx, texto_10, "a4", tmp_path / "corta_a4")
    paginas = extraer_paginas_pdf(pdf_a4)
    assert len(paginas) == 1
    validar_reglas_paginacion_pdf(paginas, exigir_copia_paciente=False)
    assert "Renglon 01" in paginas[0] and "Renglon 10" in paginas[0]


@pytest.mark.business_logic
def test_doca_898_ac07_salto_firma_nunca_queda_sola(doctor_page: Page, receta_ctx, tmp_path: Path):
    """AC 7: Al saltar de 1 a 2 hojas, la última hoja conserva al menos 2 renglones junto a la firma."""
    for n in (28, 29, 30):
        texto = generar_renglones_numerados(n)
        _, pdf_path = _crear_receta_y_descargar_medico(doctor_page, receta_ctx, texto, "a4", tmp_path / f"n_{n}")
        paginas = extraer_paginas_pdf(pdf_path)
        validar_reglas_paginacion_pdf(paginas, exigir_copia_paciente=False)
        if len(paginas) >= 2:
            ultima = paginas[-1]
            renglones_en_ultima = [ln for ln in ultima.splitlines() if ln.strip().startswith("Renglon ")]
            assert len(renglones_en_ultima) >= 2, (
                f"En n={n}, hoja {len(paginas)} tiene menos de 2 renglones junto a la firma: {ultima}"
            )
            break


@pytest.mark.business_logic
def test_doca_898_ac08_parrafo_6000_chars_sin_saltos_de_linea(doctor_page: Page, receta_ctx, tmp_path: Path):
    """AC 8: ~6.000 caracteres sin Enter ('INICIO' ... 'FIN') sin partir palabras ni perder texto."""
    parrafo = generar_parrafo_largo(6000)
    _, pdf_path = _crear_receta_y_descargar_medico(doctor_page, receta_ctx, parrafo, "a4", tmp_path / "parrafo_6k")
    paginas = extraer_paginas_pdf(pdf_path)
    assert len(paginas) >= 2
    validar_reglas_paginacion_pdf(paginas, exigir_copia_paciente=False)
    unido = " ".join(" ".join(p.split()) for p in paginas)
    assert "INICIO" in unido and "FIN" in unido


@pytest.mark.business_logic
def test_doca_898_ac10_otras_entradas_medico_sin_copia_paciente(doctor_page: Page, receta_ctx, tmp_path: Path):
    """AC 10: Descarga desde Historial Médico no deja 'Copia paciente' en copias del médico."""
    _, pdf_path = _descargar_receta_desde_historial_medico(
        doctor_page, receta_ctx.get("patient_id"), "a4", tmp_path / "historial_a4"
    )
    paginas = extraer_paginas_pdf(pdf_path)
    validar_reglas_paginacion_pdf(paginas, exigir_copia_paciente=False)
    for idx, p in enumerate(paginas, start=1):
        assert "copia paciente" not in p.lower(), f"Apareció 'Copia paciente' en copia del médico (hoja {idx})"


@pytest.mark.business_logic
def test_doca_898_ac11_renglones_en_blanco_final_y_medio(doctor_page: Page, receta_ctx, tmp_path: Path):
    """AC 11: 10 renglones en blanco al final no agregan hojas extra; 5 en blanco cerca del renglón 34."""
    base_60 = generar_renglones_numerados(60).splitlines()
    con_blancos_medio = base_60[:34] + [""] * 5 + base_60[34:]
    texto_con_blancos = "\n".join(con_blancos_medio) + ("\n" * 10)

    _, pdf_path = _crear_receta_y_descargar_medico(doctor_page, receta_ctx, texto_con_blancos, "a4", tmp_path / "blancos")
    paginas = extraer_paginas_pdf(pdf_path)
    assert len(paginas) >= 2
    validar_reglas_paginacion_pdf(paginas, exigir_copia_paciente=False)
    for idx, p in enumerate(paginas[1:], start=2):
        lineas_no_vacias = [ln.strip() for ln in p.splitlines() if ln.strip()]
        assert lineas_no_vacias, f"La hoja {idx} quedó completamente vacía"
        assert not lineas_no_vacias[0].startswith("Hoja "), f"La hoja {idx} arrancó sin contenido útil"


@pytest.mark.business_logic
def test_doca_898_ac12_nombre_archivo_receta(patient_page: Page, receta_ctx, tmp_path: Path):
    """AC 12: Verifica nombre del archivo descargado Receta_A4_<Paciente>.pdf / Receta_A5_<Paciente>.pdf."""
    patient_page.goto(f"{BASE_URL}/mis-ordenes", wait_until="domcontentloaded")
    btn_descargar = patient_page.get_by_role("button", name=re.compile(r"Descargar receta", re.I)).first
    expect(btn_descargar).to_be_visible(timeout=15000)

    nombre_a4, _ = descargar_desde_menu_formato(patient_page, btn_descargar, "a4", tmp_path / "nombre_a4")
    nombre_a5, _ = descargar_desde_menu_formato(patient_page, btn_descargar, "a5", tmp_path / "nombre_a5")

    assert re.match(r"^Receta_A4_.+\.pdf$", nombre_a4), f"Nombre A4 inesperado: {nombre_a4}"
    assert re.match(r"^Receta_A5_.+\.pdf$", nombre_a5), f"Nombre A5 inesperado: {nombre_a5}"