# 🗺️ Mapa de Reconocimiento Web - Docappoint (Asistente)

## 📍 Ruta: `/login`
- **URL Final:** https://docappoint-git-staging-tech-x.vercel.app/login
- **Screenshot:** `docs\docappoint_spider\screenshot_login.png`

### 🎭 Aria Snapshot
```yaml
- button
- img "Inicia Sesión"
- paragraph: Iniciar Sesión
- paragraph: Ingresa los siguientes datos para poder acceder
- paragraph: Correo / Usuario
- textbox "Ingrese aquí su correo o usuario"
- paragraph: Contraseña
- textbox "Ingrese aquí su contraseña"
- button
- checkbox "Recuérdame"
- text: Recuérdame
- paragraph: ¿Olvidaste tu contraseña?
- button "Iniciar Sesión"
- complementary "Aviso de confidencialidad":
  - heading "Aviso de confidencialidad" [level=2]
  - paragraph: La información de salud de los pacientes en Docappoint es confidencial. Los cambios que hagas y los documentos que abras quedan registrados.
- paragraph:
  - text: ¿Aún no tienes una cuenta?
  - link "Da click aquí para registrarte":
    - /url: /register
- img "Inicia Sesión"
- button "notificaciones": "0"
```

---

## 📍 Ruta: `/terminos-y-condiciones`
- **URL Final:** https://docappoint-git-staging-tech-x.vercel.app/terminos-y-condiciones
- **Screenshot:** `docs\docappoint_spider\screenshot_terminos-y-condiciones.png`

### 🎭 Aria Snapshot
```yaml
- img
- list:
  - button "Doctores Doctores Asociados":
    - img "Doctores"
    - paragraph: Doctores Asociados
  - button "Consultorios":
    - img
    - paragraph: Consultorios
  - button "Citas":
    - img
    - paragraph: Citas
  - button "Chats Mensajes":
    - img "Chats"
    - paragraph: Mensajes
- button "Cerrar todas mis sesiones":
  - paragraph: Cerrar todas mis sesiones
- button "Cerrar Sesión":
  - img
  - paragraph: Cerrar Sesión
- main:
  - heading "Términos y condiciones de uso de DocAppoint" [level=1]
  - paragraph: "Última actualización: 30/03/2026"
  - heading "1. Aceptación de los términos" [level=2]
  - paragraph:
    - text: Bienvenido a DocAppoint (en adelante, la "Plataforma"), operada por DocAppoint (en adelante, la "Empresa" o "Nosotros"). Al acceder, navegar o utilizar nuestro sitio web
    - link "www.docappoint.com.mx":
      - /url: https://www.docappoint.com.mx
    - text: y cualquier aplicación asociada, usted acepta estar legalmente vinculado por estos Términos y Condiciones. Si no está de acuerdo, por favor absténgase de utilizar el servicio.
  - heading "2. Descripción del servicio y alcance" [level=2]
  - paragraph: "DocAppoint es una plataforma tecnológica en la nube (SaaS) que provee herramientas administrativas para la gestión de consultorios médicos, expedientes clínicos electrónicos y la intermediación de citas entre:"
  - list:
    - listitem: Pacientes.
    - listitem: Profesionales de la Salud (Médicos, Terapeutas, Nutriólogos, etc.).
    - listitem: Laboratorios Clínicos.
  - paragraph: "LIMITACIÓN DEL SERVICIO: DocAppoint provee exclusivamente la infraestructura tecnológica. NO prestamos servicios médicos, no emitimos diagnósticos, ni interpretamos estudios de laboratorio."
  - heading "3. Telemedicina y servicios de terceros" [level=2]
  - paragraph: "La Plataforma facilita la coordinación de consultas a distancia (\"Telemedicina\") mediante la generación y compartición de enlaces a servicios de videoconferencia de terceros. Al utilizar esta función, el Usuario reconoce y acepta que:"
  - list:
    - listitem: "Proveedor Externo: La videollamada se realiza fuera de la infraestructura de DocAppoint. No tenemos control sobre la calidad, disponibilidad, seguridad o funcionamiento de Google Meet."
    - listitem: "Exoneración: DocAppoint no será responsable por fallas técnicas, interrupciones de la llamada, o vulneraciones de seguridad que ocurran dentro de los servidores de terceros."
    - listitem: "Responsabilidad Médica: El Profesional de la Salud es el único responsable de determinar si la condición del paciente puede ser atendida vía remota y de cumplir con las Normas Oficiales Mexicanas aplicables a la atención médica a distancia, incluyendo la obtención del consentimiento informado del paciente antes de la sesión."
  - heading "4. Cuentas y registro" [level=2]
  - heading "4.1. Profesionales de la Salud" [level=3]
  - paragraph: Para contratar el servicio, el Profesional debe acreditar contar con Cédula Profesional vigente para ejercer en México. DocAppoint se reserva el derecho de suspender cuentas que no validen sus credenciales ante COFEPRIS/SEP si así fuera requerido por la autoridad.
  - heading "4.2. Pacientes" [level=3]
  - paragraph: El Paciente se compromete a proporcionar información veraz sobre su estado de salud e identidad. El uso de identidades falsas para obtener medicamentos controlados será reportado a las autoridades.
  - heading "5. Suscripciones y pagos" [level=2]
  - paragraph: El uso de la Plataforma para Profesionales de la Salud y Laboratorios está sujeto al pago de una suscripción.
  - list:
    - listitem: "Suscripción: El servicio se cobra bajo un modelo de suscripción recurrente (Mensual o Anual)."
    - listitem: "Pago por adelantado: El servicio se paga por adelantado. El ciclo de facturación comienza el día que se realiza el pago."
    - listitem: "Falta de Pago: En caso de que el método de pago sea rechazado o la suscripción no sea renovada, DocAppoint se reserva el derecho de suspender temporalmente el acceso al panel administrativo hasta que se regularice el saldo."
    - listitem: "Cambios de Precio: Nos reservamos el derecho de modificar las tarifas de suscripción, notificando al usuario con al menos 30 días de anticipación vía correo electrónico."
    - listitem: "Facturación: Es responsabilidad del Usuario solicitar su Comprobante Fiscal Digital por Internet (CFDI) dentro del mes en curso en el que realizó el pago. (pendiente a confirmar)."
  - heading "6. Propiedad de los datos y expediente clínico" [level=2]
  - list:
    - listitem: "Propiedad Intelectual: El código fuente, diseño y marca DocAppoint son propiedad de la Empresa."
    - listitem: "Propiedad de los Datos Clínicos: En cumplimiento con la NOM-004-SSA3-2012, la información contenida en el Expediente Clínico Electrónico es propiedad del Paciente. El Profesional de la Salud actúa como custodio legal de dicha información y DocAppoint actúa como encargado del tratamiento y almacenamiento seguro (Hosting)."
    - listitem: "Portabilidad: En caso de que el Profesional de la Salud decida cancelar su suscripción, DocAppoint proporcionará un mecanismo para que pueda descargar/exportar los expedientes clínicos de sus pacientes en un formato legible, garantizando la continuidad de la atención médica."
  - heading "7. Responsabilidad y deslinde" [level=2]
... (27 líneas más. Ver HTML completo)

```

---

## 📍 Ruta: `/citas`
- **URL Final:** https://docappoint-git-staging-tech-x.vercel.app/citas
- **Screenshot:** `docs\docappoint_spider\screenshot_citas.png`

### 🎭 Aria Snapshot
```yaml
- 'heading "Médicos en Citas: agenda tu cita en línea" [level=1]'
- img
- list:
  - button "Doctores Doctores Asociados":
    - img "Doctores"
    - paragraph: Doctores Asociados
  - button "Consultorios":
    - img
    - paragraph: Consultorios
  - button "Citas":
    - img
    - paragraph: Citas
  - button "Chats Mensajes":
    - img "Chats"
    - paragraph: Mensajes
- button "Cerrar todas mis sesiones":
  - paragraph: Cerrar todas mis sesiones
- button "Cerrar Sesión":
  - img
  - paragraph: Cerrar Sesión
- paragraph: ¡Hola, Mario!
- paragraph: Docappoint le desea un excelente día
- paragraph:
  - text: En esta sección encontrará nuestros médicos asociados con
  - strong: Docappoint
  - text: .
- paragraph: 17:35 PM 11 de Noviembre de 2026
- paragraph:
  - img
  - text: "Filtros:"
- combobox "Especialidad":
  - emphasis: Especialidad
- combobox "Citas"
- link "Ver laboratorios →":
  - /url: /laboratorios
- textbox "Buscar por nombre o especialidad":
  - /placeholder: Buscar por nombre o especialidad...
- heading "No se encontraron doctores" [level=6]
- paragraph: No hay doctores disponibles en esta categoría o región. Intenta con otros filtros.
- navigation "pagination navigation":
  - list:
    - listitem:
      - button "Go to first page" [disabled]
    - listitem:
      - button "Go to previous page" [disabled]
    - listitem:
      - button "Go to next page" [disabled]
    - listitem:
      - button "Go to last page" [disabled]
- paragraph: ©Docappoint 2026, Todos los derechos reservados
- button "notificaciones": "0"
```

---

## 📍 Ruta: `/mensajes`
- **URL Final:** https://docappoint-git-staging-tech-x.vercel.app/mensajes
- **Screenshot:** `docs\docappoint_spider\screenshot_mensajes.png`

### 🎭 Aria Snapshot
```yaml
- 'heading "Médicos en Mensajes: agenda tu cita en línea" [level=1]'
- img
- list:
  - button "Doctores Doctores Asociados":
    - img "Doctores"
    - paragraph: Doctores Asociados
  - button "Consultorios":
    - img
    - paragraph: Consultorios
  - button "Citas":
    - img
    - paragraph: Citas
  - button "Chats Mensajes":
    - img "Chats"
    - paragraph: Mensajes
- button "Cerrar todas mis sesiones":
  - paragraph: Cerrar todas mis sesiones
- button "Cerrar Sesión":
  - img
  - paragraph: Cerrar Sesión
- paragraph: ¡Hola, Mario!
- paragraph: Docappoint le desea un excelente día
- paragraph:
  - text: En esta sección encontrará nuestros médicos asociados con
  - strong: Docappoint
  - text: .
- paragraph: 17:35 PM 11 de Noviembre de 2026
- paragraph:
  - img
  - text: "Filtros:"
- combobox "Especialidad":
  - emphasis: Especialidad
- combobox "Mensajes"
- link "Ver laboratorios →":
  - /url: /laboratorios
- textbox "Buscar por nombre o especialidad":
  - /placeholder: Buscar por nombre o especialidad...
- heading "No se encontraron doctores" [level=6]
- paragraph: No hay doctores disponibles en esta categoría o región. Intenta con otros filtros.
- navigation "pagination navigation":
  - list:
    - listitem:
      - button "Go to first page" [disabled]
    - listitem:
      - button "Go to previous page" [disabled]
    - listitem:
      - button "Go to next page" [disabled]
    - listitem:
      - button "Go to last page" [disabled]
- paragraph: ©Docappoint 2026, Todos los derechos reservados
- button "notificaciones": "0"
```

---
---

## ⚙️ Convenciones Técnicas de Backend (`docappoint-back`)
* **Sin prefijo global:** Todas las rutas se montan en la raíz `/` (no usar `/api` ni `/v1`)[cite: 2].
* **Autenticación y Sesiones:**
  * Header: `Authorization: Bearer <token>`[cite: 2].
  * Sin token responde `400 {"msg": "Token inexistente", "ok": false, "errorCode": 7}` (no `401`)[cite: 2].
  * Token inválido o sesión revocada responde `401` (el servidor valida la sesión en BD; no usar JWTs firmados a mano)[cite: 2].
  * Refresco rápido de sesiones y JWTs: `python docs/docappoint/refresh_doca_sessions.py --roles admin` (actualiza `.env` y `auth/docappoint_<rol>.json`).
* **Contratos Clave Validados:**
  * **Bitácora:** `GET /audit/events` (query params: `page`, `limit`, `from`, `to`, `actorId`, `patientId`, `entityType`, `action`, `accountId`)[cite: 2]. Para evitar leer eventos históricos en polling, enviar siempre `from` en ISO 8601 UTC[cite: 2].
  * **Detalle de Bitácora:** `POST /audit/events/:sourceEventId/detail` (es `POST`, no `GET`)[cite: 2]. En el listado para admin, `change_set_before` y `change_set_after` siempre llegan `null`[cite: 2]. El arreglo de campos modificados se llama `change_fields`[cite: 2].
  * **Flag de entorno:** Si `GET /audit/events` responde `404 {"ok": false, "message": "Audit read deshabilitado"}`, la ruta existe pero falta activar `AUDIT_READ_ENABLED` en Staging[cite: 2].
  * **Secretarias (Admin):** `POST /secretarias`, `PATCH /secretarias/:id` (no `PUT`), `DELETE /secretarias/:id`[cite: 2, 4]. Al cambiar contraseña, la bitácora registra el campo como `contrasena` (`"sin cambio"` → `"cambiada"`)[cite: 4].
  * **Documentos Legales (TyC):** `POST /tyc` con `type` en `terms | policies | security`, `version` formato `N.N` único por tipo, y `content` HTML con al menos un `h1–h6` y un `p`/`ul`/`ol`[cite: 2].
  * **Categorías Predefinidas (API-only):** `POST /servicesLabs/categories/default` (sin body, idempotente, siempre `200`)[cite: 2].

---

## 🛠️ Reglas E2E / Playwright (Docappoint Web)
* **No usar `wait_for_load_state("networkidle")`:** Las vistas autenticadas mantienen tráfico en segundo plano (notificaciones) y provocan `TimeoutError` de 30s. Usar `wait_until="domcontentloaded"` + `.wait_for(state="visible")` sobre el elemento objetivo.
* **Comboboxes MUI:** El texto visible puede estar localizado en español mientras el enum real vive en `data-value`. Seleccionar y validar siempre por `li[role="option"][data-value="ENUM"]` con fallback a texto.
* **Sin `data-testid` en Panel Admin:** Priorizar `get_by_role(...)` basado en Aria Snapshots[cite: 11, 14].

---

## 📍 Ruta: `/admin/audit?section=auditoria` (Admin)
- **URL Final:** `https://docappoint-git-staging-tech-x.vercel.app/admin/audit?section=auditoria`[cite: 14]
- **Nota de Navegación:** Entrar a `/admin/audit` sin query param abre por defecto la pestaña `"Verificación de Documentos"`[cite: 11, 12]. Para ir a bitácora usar `?section=auditoria` o hacer clic en el texto exacto `"Auditoria"` (sin tilde)[cite: 11, 14].

### 🎛️ Selectores Estables (Aria)
* Heading de confirmación: `get_by_text("Auditoria de eventos", exact=True)`[cite: 14]
* Filtros: `get_by_role("combobox", name="Accion")`, `get_by_role("combobox", name="Entidad")`, `get_by_role("textbox", name="Actor ID")`, `get_by_role("textbox", name="Paciente ID")`[cite: 14]
* Acciones: `get_by_role("button", name="Aplicar filtros")`, `get_by_role("button", name="Limpiar")`, `get_by_role("button", name="Exportar CSV")`, `get_by_role("button", name="Crear usuario auditor")`[cite: 14]
* Tabla: `table tbody tr` | Botón de detalle por fila: `button "Ver"`[cite: 14]
* **Horarios Ocupados (Público / Sesión Opcional):** `GET /turnosOcupados` (filtro opcional `?doctorId=`). Siempre responde `200` (nunca `401` ni `errorCode` con token vencido). Devuelve solo 8 campos (`id`, `date`, `horaMedico`, `doctorId`, `consultorioId`, `state`, `type`, `serviceDurationMinutes`) y agrega `userId` únicamente si el token pertenece al paciente dueño de la cita.

// DocaKids 
* **DocaKids — Lista de Menores:** `GET /docakids/by-guardian?email=<correo>` (exige sesión; sin relación responde `200 { ok: true, kids: [] }` sin `errorCode`).
 * **DocaKids — Datos del Tutor:** `GET /docakids/guardian/:userId` (exige sesión + relación: menor, tutor, médico con cualquier cita, asistente de ese médico o admin; sin relación responde `404 { ok: false, msg: "No se encontró información de representante para este usuario." }` sin `errorCode`).

 # Rutas y Reglas de Auditoría — Tarea #975 (Docappoint)

| # | Flujo / Acción | Método y Ruta (verificar en `src/routes/`) | `action` | `entity_type` | `entity_id` / Regla de conteo |
|---|---|---|---|---|---|
| 1 | Expedientes de paciente | `GET .../getExpedienteByPatientId` | `READ` | `EXPEDIENTE` | Paciente (listado) |
| 4 | Historia clínica | `GET .../historia-clinica` | `READ` | `HISTORIA_CLINICA` | Historia (o paciente si no existe) |
| 8 | PDF de resultado | `GET .../getPdf` | `READ` | `LAB_ANALYSIS` | Análisis (`500` si falla bitácora) |
| 17 | Contexto pre-registro | `GET .../preregistro-contexto/:citaId` | `READ` | `PREREGISTRO` | Cita (siempre que responda ok) |
| 18 | Pre-registros | `GET .../getPreregistros` | `READ` | `PREREGISTRO` | 1 por paciente distinto |
| E1 | Alta pre-registro | `POST .../createPreregistro` | `CREATE` | `PREREGISTRO` | Atómico (pre-reg + bloques + baja link + evento) |
| E2 | Edición pre-registro | `PUT .../updatePreregistro/:id` | `UPDATE` | `PREREGISTRO` | Atómico + antes/después (solo auditor) |
```[cite: 18]

Como ya tienes el script para obtener los JWT y los IDs, puedes ir completando la columna de ruta exacta desde `src/routes/` de tu copia local y luego armamos el script de `pytest` sobre las rutas confirmadas. ¿Quieres que hagamos primero la tabla completa de las 19 lecturas + escrituras para que la llenes con los paths exactos de tu repo local?