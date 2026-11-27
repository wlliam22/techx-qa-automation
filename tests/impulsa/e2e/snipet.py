import os
import pytest
import requests
import openpyxl
from io import BytesIO
from dotenv import load_dotenv

load_dotenv()

API_URL = os.getenv("IMP_API_URL")
TOKEN_AGENTE = os.getenv("IMP_JWT_TOKEN_AGENTE")

HEADERS = {
    "authorization": TOKEN_AGENTE,
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:159.0) Gecko/20100101 Firefox/159.0",
    "Accept": "application/json, text/plain, */*",
    "Origin": "https://aseguradora-impulsa-git-staging-tech-x.vercel.app",
}

PDF_IS10_COT = "tests/impulsa/adjuntos/Imagina Ser 10 pagos/Cotización Imagina Ser 10 Pagos.pdf"
PDF_IS10_PENS = "tests/impulsa/adjuntos/Imagina Ser 10 pagos/Pensiones Imagina Ser 10 Pagos.pdf"


@pytest.mark.business_logic
def test_diagnostico_importe_total():
    """
    Diagnóstico: Muestra todo lo que hay en la hoja 'Plan de pensiones'
    alrededor de la etiqueta 'IMPORTE TOTAL A RECIBIR'.
    """
    print("\n🔍 Iniciando diagnóstico del IMPORTE TOTAL...")
    
    with open(PDF_IS10_COT, "rb") as f1, open(PDF_IS10_PENS, "rb") as f2:
        files = {
            "file": ("cot.pdf", f1, "application/pdf"),
            "file2": ("pens.pdf", f2, "application/pdf"),
        }
        r = requests.post(f"{API_URL}/chasis/3/IS10/dual", headers=HEADERS, files=files, timeout=60)

    assert r.status_code in [200, 201], f"Fallo en Upload: {r.status_code} - {r.text[:300]}"
    
    # Cargar con data_only=False (fórmulas) y data_only=True (valores calculados)
    wb_formulas = openpyxl.load_workbook(BytesIO(r.content), data_only=False)
    wb_valores = openpyxl.load_workbook(BytesIO(r.content), data_only=True)
    
    print(f"\n📑 Hojas del workbook: {wb_formulas.sheetnames}")
    
    sheet_f = wb_formulas["Plan de pensiones"]
    sheet_v = wb_valores["Plan de pensiones"]
    
    # Buscar la etiqueta "IMPORTE TOTAL"
    row_etq = None
    col_etq = None
    for row in sheet_f.iter_rows(min_row=1, max_row=150, min_col=1, max_col=30):
        for cell in row:
            if isinstance(cell.value, str) and "IMPORTE TOTAL" in cell.value:
                row_etq, col_etq = cell.row, cell.column
                print(f"\n📍 Etiqueta encontrada en {cell.coordinate}: '{cell.value}'")
                break
        if row_etq:
            break
    
    assert row_etq is not None, "No se encontró la etiqueta 'IMPORTE TOTAL'."
    
    # 1. Escanear fila completa (formulas)
    print(f"\n📋 Fila {row_etq} completa (fórmulas):")
    for col in range(1, 31):
        cell_f = sheet_f.cell(row_etq, col)
        if cell_f.value is not None:
            print(f"  {cell_f.coordinate}: {repr(cell_f.value)}")
    
    # 2. Escanear fila completa (valores calculados)
    print(f"\n📋 Fila {row_etq} completa (valores calculados):")
    for col in range(1, 31):
        cell_v = sheet_v.cell(row_etq, col)
        if cell_v.value is not None:
            print(f"  {cell_v.coordinate}: {repr(cell_v.value)}")
    
    # 3. Escanear filas 58-65 (fórmulas)
    print(f"\n📋 Filas {row_etq-2} a {row_etq+5} (fórmulas):")
    for r_idx in range(row_etq - 2, row_etq + 6):
        for c_idx in range(1, 31):
            cell = sheet_f.cell(r_idx, c_idx)
            if cell.value is not None:
                print(f"  {cell.coordinate}: {repr(cell.value)}")
    
    # 4. Celdas combinadas que tocan la fila
    print(f"\n🔗 Celdas combinadas que tocan la fila {row_etq}:")
    for merged_range in sheet_f.merged_cells.ranges:
        if merged_range.min_row <= row_etq <= merged_range.max_row:
            print(f"  {merged_range}")
    
    # 5. Buscar valores numéricos grandes (> 1,000,000) en toda la hoja
    print(f"\n💰 Valores numéricos grandes (> 1M) en toda la hoja:")
    for row in sheet_v.iter_rows(min_row=1, max_row=150, min_col=1, max_col=30):
        for cell in row:
            if isinstance(cell.value, (int, float)) and abs(cell.value) > 1_000_000:
                print(f"  {cell.coordinate}: {cell.value:,.2f}")