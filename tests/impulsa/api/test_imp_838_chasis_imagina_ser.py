import os
import pytest
import requests
import openpyxl
from io import BytesIO
from dotenv import load_dotenv

load_dotenv()

# ==============================================================================
# CONFIGURACIÓN DEL ENTORNO Y SECRETS (Zero Trust)
# ==============================================================================
API_URL = os.getenv("IMP_API_URL")
TOKEN_AGENTE = os.getenv("IMP_JWT_TOKEN_AGENTE")

HEADERS = {
    "authorization": TOKEN_AGENTE,
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:159.0) Gecko/20100101 Firefox/159.0",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "es-ES,es;q=0.9,en-US;q=0.8,en;q=0.7",
    "Accept-Encoding": "gzip, deflate, br, zstd",
    "Origin": "https://aseguradora-impulsa-git-staging-tech-x.vercel.app",
    "Connection": "keep-alive"
}

# Rutas de los PDFs (nombres exactos confirmados)
PDF_IS10_COT = "tests/impulsa/adjuntos/Imagina Ser 10 pagos/Cotización Imagina Ser 10 Pagos.pdf"
PDF_IS10_PENS = "tests/impulsa/adjuntos/Imagina Ser 10 pagos/Pensiones Imagina Ser 10 Pagos.pdf"
PDF_IS15_COT = "tests/impulsa/adjuntos/Imagina Ser 15 pagos/Cotización Imagina Ser 15 Pagos.pdf"
PDF_IS15_PENS = "tests/impulsa/adjuntos/Imagina Ser 15 pagos/Pensiones Imagina Ser 15 pagos.pdf"
PDF_ISTP_COT = "tests/impulsa/adjuntos/Imagina Ser Todos Los Pagos/Cotización Imagina Ser Todos Los Pagos.pdf"
PDF_ISTP_PENS = "tests/impulsa/adjuntos/Imagina Ser Todos Los Pagos/Pensiones Imagina Ser Todos Los Pagos.pdf"


# ==============================================================================
# HELPERS
# ==============================================================================
def _descargar_excel(endpoint: str, pdf1: str, pdf2: str) -> openpyxl.Workbook:
    """Descarga el Excel desde el backend y lo carga en memoria."""
    assert os.path.exists(pdf1), f"PDF no encontrado: {pdf1}"
    assert os.path.exists(pdf2), f"PDF no encontrado: {pdf2}"
    
    with open(pdf1, "rb") as f1, open(pdf2, "rb") as f2:
        files = {
            "file": (os.path.basename(pdf1), f1, "application/pdf"),
            "file2": (os.path.basename(pdf2), f2, "application/pdf"),
        }
        response = requests.post(endpoint, headers=HEADERS, files=files, timeout=60)
    
    assert response.status_code in [200, 201], (
        f"Fallo en Upload. HTTP: {response.status_code}. Respuesta: {response.text[:300]}"
    )
    return openpyxl.load_workbook(BytesIO(response.content), data_only=False)


def _buscar_celda(sheet, texto: str, max_row=150, max_col=25):
    """Busca una celda que contenga el texto y devuelve (row, col, cell)."""
    for row in sheet.iter_rows(min_row=1, max_row=max_row, min_col=1, max_col=max_col):
        for cell in row:
            if isinstance(cell.value, str) and texto in cell.value:
                return cell.row, cell.column, cell
    return None, None, None


def _buscar_ultima_columna_pesos(sheet, max_row=150, max_col=30):
    """Busca la columna más a la derecha que contenga 'Pesos' en el encabezado."""
    ultima_col = 0
    for row in sheet.iter_rows(min_row=1, max_row=max_row, min_col=1, max_col=max_col):
        for cell in row:
            if isinstance(cell.value, str) and "Pesos" in cell.value:
                if cell.column > ultima_col:
                    ultima_col = cell.column
    return ultima_col


def _ancho_efectivo(sheet, col_idx: int) -> float:
    """Devuelve el ancho de la columna (o el default de Excel)."""
    col_letter = openpyxl.utils.get_column_letter(col_idx)
    dim = sheet.column_dimensions.get(col_letter)
    return dim.width if dim and dim.width else 8.43


def _validar_ancho_suficiente(sheet, col_idx: int, texto: str, margen: float = 1.0):
    """Valida que el ancho de la columna sea suficiente para el texto."""
    ancho = _ancho_efectivo(sheet, col_idx)
    # Heurística: 1 unidad de ancho ≈ 1.1 caracteres en Calibri 11
    chars_necesarios = len(texto) / 1.1
    if ancho < chars_necesarios:
        print(f"   ⚠️ Ancho insuficiente: {ancho:.2f} < {chars_necesarios:.1f} chars para '{texto}'")
        return False
    return True


# ==============================================================================
# TEST AC 1: CLIENTE completo en "Plan 10 Pagos"
# ==============================================================================
@pytest.mark.business_logic
def test_imp_838_ac1_cliente_completo_10_pagos():
    """
    AC 1: En "Plan 10 Pagos", la etiqueta CLIENTE se lee completa y separada de
    "ANDRES SANCHEZ".
    """
    print("\n[+] Test AC 1: CLIENTE completo en Plan 10 Pagos")
    endpoint = f"{API_URL}/chasis/3/IS10/dual"
    wb = _descargar_excel(endpoint, PDF_IS10_COT, PDF_IS10_PENS)
    sheet = wb.active
    
    row, col, cell_cliente = _buscar_celda(sheet, "CLIENTE")
    assert cell_cliente is not None, "No se encontró la etiqueta CLIENTE."
    
    print(f"[-] 'CLIENTE' en {cell_cliente.coordinate}: '{cell_cliente.value}'")
    
    # Validar etiqueta completa
    assert cell_cliente.value.strip() in ["CLIENTE", "CLIENTE:"], (
        f"Etiqueta truncada: '{cell_cliente.value}'"
    )
    
    # Validar nombre en celda contigua
    nombre_cell = sheet.cell(row=row, column=col + 1)
    assert nombre_cell.value is not None, "No hay nombre en la celda contigua."
    print(f"[-] Nombre en {nombre_cell.coordinate}: '{nombre_cell.value}'")
    
    assert "ANDRES SANCHEZ" in nombre_cell.value.upper(), (
        f"Nombre incorrecto: '{nombre_cell.value}'. Esperado: 'ANDRES SANCHEZ'."
    )
    
    # Validar ancho de columna
    assert _validar_ancho_suficiente(sheet, col, cell_cliente.value), (
        f"Ancho insuficiente para '{cell_cliente.value}'. Posible corte visual."
    )
    
    print("✅ [APROBADO] AC 1: CLIENTE completo y separado del nombre.")


# ==============================================================================
# TEST AC 2: CLIENTE completo en Todos y 15 pagos
# ==============================================================================
@pytest.mark.business_logic
@pytest.mark.parametrize("plazo, pdf_cot, pdf_pens", [
    ("ISTP", PDF_ISTP_COT, PDF_ISTP_PENS),
    ("IS15", PDF_IS15_COT, PDF_IS15_PENS),
])
def test_imp_838_ac2_cliente_completo_otros_plazos(plazo, pdf_cot, pdf_pens):
    """
    AC 2: En "Plan Todos los Pagos" y "Plan 15 Pagos", CLIENTE se lee completo.
    """
    print(f"\n[+] Test AC 2 [{plazo}]: CLIENTE completo")
    endpoint = f"{API_URL}/chasis/3/{plazo}/dual"
    wb = _descargar_excel(endpoint, pdf_cot, pdf_pens)
    sheet = wb.active
    
    row, col, cell_cliente = _buscar_celda(sheet, "CLIENTE")
    assert cell_cliente is not None, f"[{plazo}] No se encontró CLIENTE."
    
    print(f"[-] [{plazo}] 'CLIENTE' en {cell_cliente.coordinate}: '{cell_cliente.value}'")
    
    assert cell_cliente.value.strip() in ["CLIENTE", "CLIENTE:"], (
        f"[{plazo}] Etiqueta truncada: '{cell_cliente.value}'"
    )
    
    assert _validar_ancho_suficiente(sheet, col, cell_cliente.value), (
        f"[{plazo}] Ancho insuficiente para '{cell_cliente.value}'."
    )
    
    print(f"✅ [APROBADO] AC 2 [{plazo}]: CLIENTE completo.")


# ==============================================================================
# TEST AC 4: Notas al pie dentro del borde de "Pesos" (CORREGIDO)
# ==============================================================================
@pytest.mark.business_logic
def test_imp_838_ac4_notas_dentro_del_borde():
    """
    AC 4: Las notas al pie no pasan del borde derecho de "Pesos".
    """
    print("\n[+] Test AC 4: Notas dentro del borde de 'Pesos'")
    endpoint = f"{API_URL}/chasis/3/IS10/dual"
    wb = _descargar_excel(endpoint, PDF_IS10_COT, PDF_IS10_PENS)
    sheet = wb.active
    
    # Buscar la nota "Pago Acelerado"
    row_nota, col_nota, cell_nota = _buscar_celda(sheet, "Pago Acelerado")
    assert cell_nota is not None, "No se encontró la nota 'Pago Acelerado'."
    
    print(f"[-] Nota 'Pago Acelerado' en {cell_nota.coordinate} (col {col_nota})")
    print(f"[-] Texto: '{cell_nota.value[:100]}...'")
    
    assert "durante la vigencia" in cell_nota.value, (
        f"Nota truncada: '{cell_nota.value}'"
    )
    
    # Buscar el BORDE DERECHO REAL de la tabla (última columna con "Pesos")
    col_borde = _buscar_ultima_columna_pesos(sheet)
    print(f"[-] Borde derecho de la tabla (última col con 'Pesos'): columna {col_borde}")
    
    assert col_borde > 0, "No se encontró ninguna columna con 'Pesos'."
    
    # La nota debe estar DENTRO del borde (no en una columna posterior)
    assert col_nota <= col_borde, (
        f"Nota en columna {col_nota} excede el borde de 'Pesos' (columna {col_borde}). "
        f"Posible desbordamiento visual."
    )
    
    print(f"✅ [APROBADO] AC 4: Nota en col {col_nota} dentro del borde (col {col_borde}).")


# ==============================================================================
# TEST AC 6: Encabezados completos en "Plan de pensiones"
# ==============================================================================
@pytest.mark.business_logic
def test_imp_838_ac6_encabezados_completos():
    """
    AC 6: Los encabezados de "Plan de pensiones" se leen completos.
    """
    print("\n[+] Test AC 6: Encabezados completos en 'Plan de pensiones'")
    endpoint = f"{API_URL}/chasis/3/IS10/dual"
    wb = _descargar_excel(endpoint, PDF_IS10_COT, PDF_IS10_PENS)
    
    assert "Plan de pensiones" in wb.sheetnames, (
        f"No se encontró 'Plan de pensiones'. Hojas: {wb.sheetnames}"
    )
    sheet = wb["Plan de pensiones"]
    
    encabezados_esperados = [
        "EDAD", "VALOR UDI", "PENSION ANUAL UDIS", "PENSION ANUAL PESOS",
        "PENSION MENSUAL UDIS", "PENSION MENSUAL PESOS"
    ]
    
    encontrados = []
    for encabezado in encabezados_esperados:
        row, col, cell = _buscar_celda(sheet, encabezado)
        if cell:
            encontrados.append(encabezado)
            print(f"[-] '{encabezado}' en {cell.coordinate} (ancho: {_ancho_efectivo(sheet, col):.2f})")
    
    assert len(encontrados) == len(encabezados_esperados), (
        f"Faltan encabezados. Encontrados: {encontrados}"
    )
    
    print("✅ [APROBADO] AC 6: Todos los encabezados presentes.")


# ==============================================================================
# TEST AC 7: IMPORTE TOTAL completo (no "#########") - VERSIÓN DEFINITIVA
# ==============================================================================
@pytest.mark.business_logic
def test_imp_838_ac7_importe_total_completo():
    """
    AC 7: El "IMPORTE TOTAL A RECIBIR" se ve completo (no "#########").
    
    El valor está en H60 como FÓRMULA (=SUM(H25:H59)*12).
    Openpyxl no evalúa fórmulas, así que validamos:
      1. Que la fórmula exista (estructura correcta).
      2. Que el ancho de H60 sea suficiente para el resultado esperado.
    """
    print("\n[+] Test AC 7: IMPORTE TOTAL completo")
    endpoint = f"{API_URL}/chasis/3/IS10/dual"
    wb = _descargar_excel(endpoint, PDF_IS10_COT, PDF_IS10_PENS)
    sheet = wb["Plan de pensiones"]
    
    # 1. Buscar la etiqueta "IMPORTE TOTAL A RECIBIR"
    row_etq, col_etq, cell_etq = _buscar_celda(sheet, "IMPORTE TOTAL")
    assert cell_etq is not None, "No se encontró 'IMPORTE TOTAL A RECIBIR'."
    print(f"[-] Etiqueta en {cell_etq.coordinate}: '{cell_etq.value}'")
    
    # 2. La etiqueta está en una celda combinada (C60:E60).
    #    La fórmula del total está en H60 (según diagnóstico).
    #    Calculamos la columna de H60: col_etq + 5 (C=3, H=8, diferencia=5)
    col_formula = col_etq + 5  # H = C + 5
    cell_formula = sheet.cell(row=row_etq, column=col_formula)
    
    print(f"[-] Fórmula en {cell_formula.coordinate}: {repr(cell_formula.value)}")
    
    # 3. Validar que la fórmula exista y sea una suma
    assert cell_formula.value is not None, (
        f"No se encontró la fórmula en {cell_formula.coordinate}. "
        f"Revisar estructura del Excel."
    )
    
    formula_str = str(cell_formula.value)
    assert formula_str.startswith("="), (
        f"El valor en {cell_formula.coordinate} no es una fórmula: {formula_str}"
    )
    assert "SUM" in formula_str.upper(), (
        f"La fórmula no es una suma: {formula_str}"
    )
    print(f"[-] Fórmula válida: {formula_str}")
    
    # 4. Validar el ancho de la columna H60 (para evitar "#########")
    #    La fórmula =SUM(H25:H59)*12 con los PDFs de ANDRES SANCHEZ debería dar ~$32.5M
    #    Asumimos un valor esperado de ~11-12 caracteres formateados ($32,500,000)
    ancho = _ancho_efectivo(sheet, col_formula)
    chars_esperados = 12  # "$32,500,000" = 11 chars + margen
    chars_necesarios = chars_esperados / 1.1  # Heurística de Calibri 11
    
    print(f"[-] Ancho de columna {openpyxl.utils.get_column_letter(col_formula)}: {ancho:.2f}")
    print(f"[-] Chars necesarios (estimado): {chars_necesarios:.1f}")
    
    assert ancho >= chars_necesarios, (
        f"Ancho insuficiente: {ancho:.2f} < {chars_necesarios:.1f}. "
        f"Posible '#########' visual para un total de ~$32.5M."
    )
    
    print(f"✅ [APROBADO] AC 7: Fórmula válida en {cell_formula.coordinate} y ancho suficiente ({ancho:.2f}).")

# ==============================================================================
# TEST AC 11: Regresión (Orvi 10 años)
# ==============================================================================
@pytest.mark.business_logic
def test_imp_838_ac11_regresion_orvi():
    """
    AC 11: Orvi 10 años sigue funcionando (regresión).
    """
    print("\n[+] Test AC 11: Regresión Orvi 10 años")
    PATH_PDF_ORVI = "tests/impulsa/adjuntos/ahorro orvi 99 10 pagos/1.- Ahorro Orvi 99 10 pagos-2.pdf"
    if not os.path.exists(PATH_PDF_ORVI):
        pytest.skip("PDF de Orvi no encontrado.")
    
    endpoint = f"{API_URL}/chasis/2/O10"
    with open(PATH_PDF_ORVI, "rb") as f:
        files = {"file": (os.path.basename(PATH_PDF_ORVI), f, "application/pdf")}
        response = requests.post(endpoint, headers=HEADERS, files=files, timeout=30)
    
    assert response.status_code in [200, 201], (
        f"Orvi falló. HTTP: {response.status_code}"
    )
    
    wb = openpyxl.load_workbook(BytesIO(response.content), data_only=False)
    assert len(wb.sheetnames) > 0, "Excel de Orvi vacío."
    
    print(f"✅ [APROBADO] AC 11: Orvi sigue funcionando ({len(wb.sheetnames)} hojas).")