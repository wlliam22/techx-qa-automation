# Mapa QA — Proyecto Impulsa

## 1. Entorno y Autenticación
* **Frontend Staging:** `https://aseguradora-impulsa-git-staging-tech-x.vercel.app`
* **API / Backend:** Configurado mediante la variable `IMP_API_URL` en `.env` (con soporte opcional para `VERCEL_IMPULSA_BYPASS_SECRET`).
* **Autenticación Agente:** Token JWT en `IMP_JWT_TOKEN_AGENTE` enviado en la cabecera `authorization`.
* **Formato de Respuesta de Chasis:** El endpoint puede devolver el binario `.xlsx` directamente (`PK..`) o codificado en Base64 (`UEsDBBQ...`). Se audita en memoria con `openpyxl.load_workbook(BytesIO(...), data_only=False)`.
* **Tiempos de Ejecución:** Las peticiones duales (`/dual`) pueden tardar entre 15 segundos y ~2 minutos en Staging; usar `timeout >= 180` en scripts automatizados.

---

## 2. Endpoints de Chasis Documentados
* **Inversiones → Imagina Ser → Prima Única:**
  * `POST /chasis/6/ISPU/dual` (`multipart/form-data` con `file` y `file2`)
  * Descarga: `Chasis_Prima_Unica_UDIS.xlsx` · Hoja principal: `INVERSION_(P.UNICA)`
* **Retiro y Pensión → Imagina Ser:**
  * `POST /chasis/3/IS10/dual` (10 pagos)
  * `POST /chasis/3/IS15/dual` (15 pagos)
  * `POST /chasis/3/ISTP/dual` (Todos los pagos)
  * Hojas auditadas: hoja activa y `"Plan de pensiones"`
* **Ahorro / Protección:**
  * `POST /chasis/2/O10` (`file`): Ahorro Orvi 99 (10 pagos)
  * `POST /chasis/2/VM` (`file`): Vida Mujer

---

## 3. Estructura de Adjuntos y Pruebas (`techx-qa-automatio`)
* **Carpeta base de PDFs:** `tests/impulsa/adjuntos/`
  * **Inversiones Imagina Ser Prima Única:** `tests/impulsa/adjuntos/Inversiones Imagina Ser Prima Unica/`
    * *Caso GERA (Cotizador actual Solucionline 2.18.5.0):* `Desglose_de_seguro_GERA.pdf` y `Comparativomensualesgera.pdf`
    * *Caso Ejemplo (Cotizador anterior 2.8.3.0):* `Cotizaci_n_Imagina_Ser_Prima_Unica.pdf` y `Pensiones_Imagina_Ser_Prima_Unica.pdf`
  * **Imagina Ser 10 / 15 / Todos los Pagos:**
    * `tests/impulsa/adjuntos/Imagina Ser 10 pagos/`
    * `tests/impulsa/adjuntos/Imagina Ser 15 pagos/`
    * `tests/impulsa/adjuntos/Imagina Ser Todos Los Pagos/`
  * **Ahorro Orvi:**
    * `tests/impulsa/adjuntos/ahorro orvi 99 10 pagos/`
* **Scripts de Automatización:**
  * `tests/impulsa/e2e/test_imp_995_chasis_prima_unica_gera.py` (ISPU / Caso GERA, regresión versión anterior y cajas intercambiadas)
  * `tests/impulsa/e2e/test_imp_838_chasis_imagina_ser.py` (Formatos, etiquetas, bordes y totales en Imagina Ser)
  * `tests/impulsa/api/test_imp_672_chasis_primaunica_inversion.py` (Eliminación de columna `Aport. en udis` en ISPU)
  * `tests/impulsa/api/test_imp_vida_mujer_formatos.py` (Formatos numéricos y fórmulas en Vida Mujer)

---

## 4. Reglas de Negocio y Hallazgos Clave
* **Case-Insensitive en Planes (`#995`):** El parser de `ISPU` debe reconocer el plan `Imagina Ser` independientemente de mayúsculas o minúsculas (`IMAGINA SER 65 PU` vs. `Imagina Ser 65 PU`) tomando la suma asegurada exclusivamente de la tabla de Coberturas.
* **Tablas Multipágina (`#995`):** Las tablas de proyección mayores a 25 años (ej. 38 años en GERA) se dividen en múltiples páginas del PDF; el chasis debe consolidar todos los renglones consecutivos sin duplicar encabezados ni dejar filas residuales (máximo 47 años en plantilla).
* **Comparación Numérica en Excel:** `openpyxl` almacena los montos como valores numéricos sin comas de miles (`90000`, `32915`, `52795`); las aserciones automatizadas deben normalizar comas antes de validar.
* **Manejo de Errores en Upload Dual (`#995`):** Al intercambiar el PDF de Imagina Ser con el de Pensiones, el backend responde `HTTP 500` sin descarga de `.xlsx` y registra en logs internos qué archivo y dato fallaron.