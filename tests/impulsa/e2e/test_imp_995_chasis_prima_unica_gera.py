import base64
import os
import re
from io import BytesIO
import openpyxl
import pytest
import requests
from dotenv import load_dotenv

load_dotenv()

# ==============================================================================
# CONFIGURACIÓN DEL ENTORNO Y ADJUNTOS (TAREA #995 — ISPU / GERA)
# ==============================================================================
API_URL = (os.getenv("IMP_API_URL") or "").rstrip("/")
TOKEN_AGENTE = os.getenv("IMP_JWT_TOKEN_AGENTE")
BYPASS_SECRET = os.getenv("VERCEL_IMPULSA_BYPASS_SECRET") or os.getenv("VERCEL_DOCAPPOINT_BYPASS_SECRET")

ADJUNTOS_DIR = os.path.join("tests", "impulsa", "adjuntos", "Inversiones Imagina Ser Prima Unica")

# Adjuntos de GERA (cotizador actual)
PDF_GERA_DESGLOSE = os.getenv("IMP_995_GERA_DESGLOSE") or os.path.join(
    ADJUNTOS_DIR, "Desglose_de_seguro_GERA.pdf"
)
PDF_GERA_PENSIONES = os.getenv("IMP_995_GERA_PENSIONES") or os.path.join(
    ADJUNTOS_DIR, "Comparativomensualesgera.pdf"
)

# Par de ejemplo / versión anterior
PDF_EJEMPLO_COT = os.getenv("IMP_995_EJEMPLO_COT") or os.path.join(
    ADJUNTOS_DIR, "Cotizaci_n_Imagina_Ser_Prima_Unica.pdf"
)
PDF_EJEMPLO_PENS = os.getenv("IMP_995_EJEMPLO_PENS") or os.path.join(
    ADJUNTOS_DIR, "Pensiones_Imagina_Ser_Prima_Unica.pdf"
)

ENDPOINT_ISPU_DUAL = f"{API_URL}/chasis/6/ISPU/dual"


def _headers() -> dict[str, str]:
    headers = {
        "authorization": TOKEN_AGENTE or "",
        "Accept": "application/json, text/plain, */*",
        "Origin": "https://aseguradora-impulsa-git-staging-tech-x.vercel.app",
    }
    if BYPASS_SECRET:
        headers["x-vercel-protection-bypass"] = BYPASS_SECRET
    return headers


def _post_ispu_dual(pdf_imagina: str, pdf_pensiones: str) -> requests.Response:
    assert API_URL and TOKEN_AGENTE, "Faltan IMP_API_URL o IMP_JWT_TOKEN_AGENTE en .env"
    assert os.path.exists(pdf_imagina), f"No existe archivo Imagina Ser: {pdf_imagina}"
    assert os.path.exists(pdf_pensiones), f"No existe archivo Pensiones: {pdf_pensiones}"

    with open(pdf_imagina, "rb") as f1, open(pdf_pensiones, "rb") as f2:
        files = {
            "file": (os.path.basename(pdf_imagina), f1, "application/pdf"),
            "file2": (os.path.basename(pdf_pensiones), f2, "application/pdf"),
        }
        return requests.post(
            ENDPOINT_ISPU_DUAL,
            headers=_headers(),
            files=files,
            timeout=180,
        )


def _cargar_xlsx_desde_respuesta(response: requests.Response) -> openpyxl.Workbook:
    """Soporta tanto binario XLSX directo como payload en base64 (UEsDBBQ...)."""
    content = response.content
    if not content.startswith(b"PK"):
        text = response.text.strip().strip('"')
        match = re.search(r"UEsDBB[A-Za-z0-9+/=]+", text)
        b64_str = match.group(0) if match else text
        content = base64.b64decode(b64_str)

    assert content.startswith(b"PK"), "La respuesta no contiene un binario XLSX/ZIP válido."
    return openpyxl.load_workbook(BytesIO(content), data_only=False)


def _texto_completo_hoja(sheet) -> str:
    partes = []
    for row in sheet.iter_rows(values_only=True):
        for val in row:
            if val is not None:
                partes.append(str(val))
    return " ".join(partes)


def _normalizar_numeros(texto: str) -> set[str]:
    limpio = re.sub(r"(?<=\d),(?=\d{3}\b)", "", texto)
    return set(re.findall(r"\d+", limpio))


# ==============================================================================
# AC 1 & AC 2: Caso GERA (cotizador actual) -> XLSX válido sin Error 500
# ==============================================================================
@pytest.mark.business_logic
def test_imp_995_ac1_ac2_gera_genera_chasis_prima_unica():
    """
    AC 1 y AC 2: Con el Desglose y Comparativo de GERA se genera el Excel
    con los datos clave del asegurado, suma asegurada, prima básica y rentas.
    """
    resp = _post_ispu_dual(PDF_GERA_DESGLOSE, PDF_GERA_PENSIONES)
    assert resp.status_code in (200, 201), (
        f"🚨 AC 1 Fallido: HTTP {resp.status_code} - {resp.text[:400]}"
    )

    wb = _cargar_xlsx_desde_respuesta(resp)
    hoja = wb["INVERSION_(P.UNICA)"] if "INVERSION_(P.UNICA)" in wb.sheetnames else wb.active
    contenido = _texto_completo_hoja(hoja)
    numeros = _normalizar_numeros(contenido)

    assert "GERARDO JOSE PONCE DE LEON RAMOS" in contenido.upper(), (
        "🚨 AC 1: Falta el nombre del asegurado GERA en la hoja."
    )
    for esperado in ("27", "90000", "32915", "419", "405", "386", "361", "333", "308", "171"):
        assert esperado in numeros, (
            f"🚨 AC 1: Dato esperado '{esperado}' no encontrado en el Excel generado."
        )

    # AC 2: Verificar hitos de tabla de 38 años (años 25, 26 y 38)
    for hito in ("58635", "60327", "85916", "90438"):
        assert hito in numeros, (
            f"🚨 AC 2: Valor de tabla '{hito}' no encontrado en el Excel generado."
        )


# ==============================================================================
# AC 3: Par de ejemplo (versión anterior del cotizador) -> sin regresión
# ==============================================================================
@pytest.mark.business_logic
def test_imp_995_ac3_ejemplo_version_anterior_sin_regresion():
    """
    AC 3: El par de ejemplo de la versión anterior sigue generando el chasis
    con edad 42, suma asegurada 90,000, prima básica 52,795 y rentas esperadas.
    """
    resp = _post_ispu_dual(PDF_EJEMPLO_COT, PDF_EJEMPLO_PENS)
    assert resp.status_code in (200, 201), (
        f"🚨 AC 3 Fallido (Regresión): HTTP {resp.status_code} - {resp.text[:400]}"
    )

    wb = _cargar_xlsx_desde_respuesta(resp)
    hoja = wb["INVERSION_(P.UNICA)"] if "INVERSION_(P.UNICA)" in wb.sheetnames else wb.active
    contenido = _texto_completo_hoja(hoja)
    numeros = _normalizar_numeros(contenido)

    assert "EDUARDO LOPEZ VERASTEGUI" in contenido.upper(), (
        "🚨 AC 3: Falta 'Eduardo Lopez Verastegui' en el Excel."
    )
    for esperado in ("42", "90000", "52795", "363", "351", "335", "313", "297", "276", "178"):
        assert esperado in numeros, (
            f"🚨 AC 3: Dato esperado '{esperado}' no encontrado en el Excel del ejemplo."
        )


# ==============================================================================
# AC 6: Cajas intercambiadas -> Error 500 y sin descarga XLSX
# ==============================================================================
@pytest.mark.business_logic
def test_imp_995_ac6_cajas_intercambiadas_error_500():
    """
    AC 6: Si se intercambian las cajas (Comparativo en Imagina Ser y Desglose en Pensiones),
    no debe generar un XLSX válido y debe responder Error 500.
    """
    resp = _post_ispu_dual(PDF_GERA_PENSIONES, PDF_GERA_DESGLOSE)
    assert resp.status_code == 500, (
        f"🚨 AC 6 Fallido: Se esperaba HTTP 500 al intercambiar cajas, llegó HTTP {resp.status_code}"
    )
    assert not resp.content.startswith(b"PK"), (
        "🚨 AC 6 Fallido: No debería devolverse un archivo XLSX con las cajas intercambiadas."
    )