# tools/spider_doca_831_endpoints.py
import os
import json
import requests
from dotenv import load_dotenv

load_dotenv()

API_URL = os.getenv("DOCA_API_URL", "https://test-docappoint.techxmx.com")
TOKEN_MEDICO = os.getenv("STAGING_JWT_TOKEN_MEDICO_WILLIAM")
TOKEN_ASISTENTE = os.getenv("STAGING_JWT_TOKEN_ASISTENTE")

HEADERS = {
    "Authorization": f"Bearer {TOKEN_MEDICO}",
    "Content-Type": "application/json",
    "Origin": "https://docappoint-git-staging-tech-x.vercel.app",
    "Referer": "https://docappoint-git-staging-tech-x.vercel.app/",
}

# Endpoints a verificar (método, ruta, descripción)
ENDPOINTS = [
    # Detalle y agenda
    ("GET", "/turno/test-id", "Detalle de cita"),
    ("POST", "/doctor-turnos", "Agenda del médico", {"doctorId": "test-doctor-id"}),
    
    # Reagendar y cancelar
    ("PUT", "/modificar-turno", "Reagendar", {"turnoId": "test-id", "date": "2026-12-01T10:00:00.000Z"}),
    ("PUT", "/cancelar-turno", "Cancelar", {"turnoId": "test-id"}),
    
    # Guardar consulta
    ("POST", "/createExpediente", "Guardar consulta", {"turnoId": "test-id", "data": {}}),
    
    # Lecturas del autor (estudios, documentos)
    ("GET", "/analisis/test-id", "Estudio por ID"),
    ("GET", "/getAnalisisByExpedienteId?id_expediente=test-id", "Estudios por expediente"),
    ("GET", "/patient-documents?patientId=test-id&expedienteId=test-id", "Documentos"),
    
    # Pre-registro
    ("GET", "/getPreregistros?citaId=test-id&pacienteId=test-id", "Pre-registro por cita+paciente"),
    ("GET", "/getPreregistroById/test-id", "Pre-registro por ID"),
    ("PUT", "/updatePreregistro/test-id", "Editar pre-registro", {}),
    
    # Pedido de análisis
    ("POST", "/labtests", "Crear pedido de análisis", {"labId": "test-lab", "userId": "test-user"}),
    
    # Escrituras
    ("PUT", "/historia-clinica/test-patient", "Editar historia clínica", {}),
    ("PUT", "/updateExpediente/test-exp", "Corregir expediente", {}),
    ("POST", "/createReceta", "Crear receta", {"expedienteId": "test-id", "medicamentos": []}),
    ("PUT", "/ordenesLab/test-orden", "Actualizar orden", {}),
    ("PATCH", "/actualizarEstadoAnalisis", "Marcar estudio", {"id_analisis": "test-id", "estado": "revisado"}),
    ("DELETE", "/patient-documents/test-doc", "Borrar documento"),
    
    # Pagos
    ("GET", "/getConsultas/test-user", "Ver pagos"),
]

results = []

for endpoint in ENDPOINTS:
    method = endpoint[0]
    path = endpoint[1]
    desc = endpoint[2]
    payload = endpoint[3] if len(endpoint) > 3 else None
    
    url = f"{API_URL}{path}"
    
    try:
        if method == "GET":
            r = requests.get(url, headers=HEADERS, timeout=10)
        elif method == "POST":
            r = requests.post(url, headers=HEADERS, json=payload or {}, timeout=10)
        elif method == "PUT":
            r = requests.put(url, headers=HEADERS, json=payload or {}, timeout=10)
        elif method == "PATCH":
            r = requests.patch(url, headers=HEADERS, json=payload or {}, timeout=10)
        elif method == "DELETE":
            r = requests.delete(url, headers=HEADERS, timeout=10)
        
        status_emoji = "✅" if r.status_code < 400 else "⚠️" if r.status_code < 500 else "❌"
        print(f"{status_emoji} {method:6} {path[:60]:60} → {r.status_code} ({desc})")
        
        results.append({
            "method": method,
            "path": path,
            "desc": desc,
            "status": r.status_code,
            "body": r.text[:200] if r.text else "",
        })
        
        # Si es 404, probar sin / y con /api/
        if r.status_code == 404:
            alt_path = path.lstrip("/")
            alt_url = f"{API_URL}/{alt_path}"
            r_alt = requests.get(alt_url, headers=HEADERS, timeout=10) if method == "GET" else None
            if r_alt:
                print(f"   ↳ Alternativa sin /: {r_alt.status_code}")
        
    except Exception as e:
        print(f"❌ {method:6} {path[:60]:60} → ERROR: {str(e)[:50]}")

print("\n" + "="*80)
print("RESUMEN:")
for r in results:
    if r["status"] != 404:
        print(f"  {r['method']} {r['path']} → {r['status']}")