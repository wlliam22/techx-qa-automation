# 🗺️ Mapa QA Técnico — Proyecto Docappoint (Staging)
# 🗺️ Mapa QA Técnico — Proyecto Docappoint (Staging)

## 1. Entorno y Convenciones Técnicas (`docappoint-back` / Web)
* **Frontend Staging:** `https://docappoint-git-staging-tech-x.vercel.app`
* **API / Backend Staging:** Sin prefijo global; todas las rutas se montan sobre la raíz `/` (no usar `/api` ni `/v1`).
* **Repositorio:** Monorepo (`TechX-Mx/Docappoint`, rama `staging`) con `doca-front`, `doca-back`, `Analisis_API`, `doca-audio-resumen` y `docs/`.
* **Autenticación y Sesiones:**
  * Cabecera estándar: `Authorization: Bearer <token>`.
  * Sin token responde `400 {"msg": "Token inexistente", "ok": false, "errorCode": 7}` (no `401`).
  * Token inválido, expirado o sesión revocada responde `401` (validación contra sesión en BD; no usar JWTs firmados a mano).
  * Refresco de sesiones y JWTs: `python docs/docappoint/refresh_doca_sessions.py --roles admin` (actualiza `.env` y `auth/docappoint_<rol>.json`).
  * **Restricción conocida en Staging:** Cuentas de asistente médico pueden encontrarse bloqueadas por `PASSWORD_CHANGE_REQUIRED` al aceptar TyC.
  * **App Móvil Nativa:** Solo permite inicio de sesión a roles **Médico** y **Paciente** (no hay Admin, Lab o Asistente). Las validaciones de plataforma para la app se hacen manualmente con interceptores de tráfico.
* **Contratos y Endpoints Clave Validados:**
  * **Auditoría:** `GET /audit/events` (`page`, `limit`, `from`, `to`, `actorId`, `patientId`, `entityType`, `action`, `accountId`). Enviar siempre `from` en ISO 8601 UTC para evitar lecturas históricas en polling.
  * **Detalle de Auditoría:** `POST /audit/events/:sourceEventId/detail` (es `POST`, no `GET`). En listados para admin, `change_set_before` y `change_set_after` llegan en `null`; los campos modificados vienen en `change_fields`.
  * **Flags de Auditoría:** Si `GET /audit/events` responde `404 {"ok": false, "message": "Audit read deshabilitado"}`, revisar `AUDIT_READ_ENABLED` (además de `AUDIT_ENABLED` y `AUDIT_RELAY_ENABLED` en `true`). El relay copia de `audit_outbox` a `audit_events` cada ~5 s en lotes de 25 (~300 eventos/min); esperar `~10 s` tras una acción antes de consultar la vista.
  * **Plataforma (`X-Platform`):** El backend guarda el valor tal cual llega (`web`, `mobile`, `app`). Enviar `X-Platform: mobile` desde la web responsive se registra como `"mobile"` (no se normaliza a `"app"`). Se requiere validación manual para la app nativa.
  * **Secretarias (Admin):** `POST /secretarias`, `PATCH /secretarias/:id` (no `PUT`), `DELETE /secretarias/:id`. El cambio de contraseña registra el campo `contrasena` (`"sin cambio"` → `"cambiada"`).
  * **Documentos Legales (TyC):** `POST /tyc` con `type` en `terms | policies | security`, `version` en formato `N.N` único por tipo y `content` HTML con al menos un encabezado `h1–h6` y un bloque `p`/`ul`/`ol`.
  * **Categorías Predefinidas:** `POST /servicesLabs/categories/default` (sin body, idempotente, `200`).
  * **Horarios Ocupados:** `GET /turnosOcupados` (opcional `?doctorId=`), responde `200` con 8 campos base (`id`, `date`, `horaMedico`, `doctorId`, `consultorioId`, `state`, `type`, `serviceDurationMinutes`) y `userId` solo si el token corresponde al paciente dueño de la cita.
  * **Recetas:** `POST /createReceta` (flujo `Cita.jsx`: `{ "id_expediente": "<uuid>", "contenido": "<texto>" }`; flujo legacy `EspedienteModal.jsx`: `{ "id_expediente": "<uuid>", "medicamentos": [...] }`).
  * **DocaKids:**
    * `GET /docakids/by-guardian?email=<correo>` (exige sesión; sin relación devuelve `200 { ok: true, kids: [] }` sin `errorCode`).
    * `GET /docakids/guardian/:userId` (exige sesión y relación; sin relación devuelve `404 { ok: false, msg: "No se encontró información de representante para este usuario." }` sin `errorCode`).
    * `POST /login/docakids/switch`: Cambia la sesión al perfil del menor. **Requiere body `{ "kidId": "<uuid>" }`**. Si falta, retorna `400`. Si el menor no está asociado, retorna `403` y registra `DOCAKIDS_SWITCH_FAILED`.

---

## 2. Mapa de Rutas Reales (`doca-front/src/App.jsx`)

> **⚠️ Trampa de enrutamiento crítica:** `<Route path="/:ciudad" element={<Especialistas />} />` captura **cualquier** ruta de 1 segmento no declarada (por ejemplo `/citas` o `/mensajes` redirigen visualmente al buscador de especialistas como si fueran ciudades). Asimismo, `/:doctorSlug/:doctorUuid` resuelve perfil público de doctor o lab si el 2.º segmento es UUID; si no, abre landing ciudad+especialidad.

### 2.1 Público, Auth y Legales
| Ruta | Componente | Guard / Nota |
|---|---|---|
| `/` y `/home` | `Especialistas` | `/home` redirige a `/` |
| `/login` y `/login-docakids` | `Login` | `/login-docakids` redirige a `/login` |
| `/register` y `/register-docakids` | `RegisterGeneral` | `/register-docakids` redirige a `/register` |
| `/register-paciente` | `Register` | `RegRoute` |
| `/register-doctor` | `RegisterDoctor` | `RegRoute` |
| `/register-laboratorio` | `RegisterLab` | `RegRoute` |
| `/verify-email`, `/verify-email-pending`, `/registro-completado` | `VerifyEmail`, `EmailVerificationPending`, `RegistroCompletado` | Flujo verificación correo |
| `/docakids/verify-guardian` | `VerifyDocaKidsGuardian` | Verificación representante DocaKids |
| `/reset-password/:token` | `ResetPasswordForm` | Recuperación de contraseña |
| `/elige-tu-contrasena` | `EligeTuContrasena` | Sin `NotificationSystem` (#1009) |
| `/terminos-y-condiciones`, `/politica-de-privacidad`, `/politica-de-seguridad`, `/eliminar-cuenta` | `TermsConditions`, `PrivacyPolicy`, `SecurityPolicy`, `DeleteAccountTerms` | No montan `NewTermsModal` |
| `/laboratorios`, `/especialidad/:especialidad`, `/:ciudad`, `/:doctorSlug/:doctorUuid` | `Laboratorios`, `Especialistas`, `PublicProfileOrCityRoute` | Directorio y perfiles públicos |
| `/preregistro/:idPaciente/:idCita`, `/preregistro-exito`, `/calificar`, `/error-500` | `Preregistro`, `PreregistroExito`, `Calificar`, `Error500` | Flujos públicos / error |

### 2.2 Rol Médico (`doctor`)
| Ruta | Componente | Guard / Notas clave |
|---|---|---|
| `/dashboard` | `Dashboard` | `AllowedUserTypes(["doctor"])` (incluye `TurnosCardDoctores` legacy) |
| `/citasDoctor` | `CitasDoctor` | Calendario **Gestión de Citas** (ruta activa de citas del médico) |
| `/citasdoctor/cita` | `Cita` | **Vista activa de consulta:** apuntes, expediente, pestaña `Recetas` y modal `Finalizar Cita` (`Imprimir Receta` → `RecetaFormatMenu` A4/A5) |
| `/historialmedico/:pacienteId` | `HistorialMedico` | Historial del paciente + menú por fila (`Descargar la receta` → `RecetaFormatMenu` A4/A5) |
| `/viewreceta/:expedienteId` | `ViewRecetas` | Vista dedicada de receta por expediente |
| `/historiasClinicas` | `HistoriasClinicas` | `AllowedUserTypes(["doctor", "lab"])` |
| `/historia-clinica/:historiaId` | `HistoriaClinica` | Detalle de historia clínica |
| `/plan/:userType` | `Plan` | `AllowedUserTypes(["doctor", "lab"])` |
| `/successpayment` | `SuscriptionSuccess` | Retorno Stripe |

### 2.3 Rol Paciente (`patient`)
| Ruta | Componente | Guard / Notas clave |
|---|---|---|
| `/citasPaciente` | `CitasPaciente` | Citas del paciente |
| `/mis-ordenes` | `MisOrdenes` | Recetas y órdenes del paciente (`Descargar receta` → `RecetaFormatMenu` A4/A5 con `"Copia paciente"`) |
| `/Consultas` | `Consultas` | `AllowedUserTypes(["patient"])` |
| `/cita-confirmada` | `CitaConfirmada` | Confirmación de reserva |
| `/hospitales` y `/hospitales/:slug` | `Hospitales`, `HospitalDetalle` | `AllowedUserTypes(["patient"])` |
| `/docakids/internal/register` | `RegisterDocaKidsInternal` | `AllowedUserTypes(["patient"])` |

### 2.4 Rol Laboratorio (`lab`)
| Ruta | Componente | Guard / Notas clave |
|---|---|---|
| `/AnalisisLab` | `AnalisisLab` | Gestión de análisis |
| `/laboratorio` | `Laboratorio2` | Panel principal laboratorio |
| `/servicios` | `ServiciosLaboratorio` | Catálogo de servicios |
| `/tests` | `LabTests` | `AllowedUserTypes("lab")` |
| `/pedidos/*` | `LabOrder` | Órdenes de laboratorio |

### 2.5 Rol Secretaria / Asistente (`secretaria`)
| Ruta | Componente | Guard / Notas clave |
|---|---|---|
| `/doctores-asociados` | `DoctoresAsociados` | `AllowedUserTypes(["secretaria"])` |
| `/configurar-consultorios` | `ConfigurarHorariosConsultorio` | `AllowedUserTypes(["secretaria"])` |
| `/citas-secretaria` | `CitasSecretaria` | `AllowedUserTypes(["secretaria"])` |
| `/mensajes-secretaria` | `MensajesSecretaria` | `AllowedUserTypes(["secretaria"])` |

### 2.6 Compartidas, Admin y Vendedor
| Ruta | Componente | Guard / Notas clave |
|---|---|---|
| `/perfil/*` | `PerfilDoctores` / `PerfilLaboratorios` / `PerfilPacientes` | `ProfileRoute` |
| `/turnos/*` | `Turnos` | `LoginRoute` |
| `/messages/*` | `Messages` (`MensajesNEW.jsx`) | Mensajería autenticada (ojo: es `/messages`, no `/mensajes`) |
| `/admin/*` | `UserAdmin` | `AdminRoute` (incluye `/admin/audit?section=auditoria`) |
| `/Vendedor` | `Consultas` | `AllowedUserTypes("vendedor")` |

### 2.7 Modales y Watchers Globales (`RootContent`)
Siempre montados en sesión autenticada (pueden interceptar clics en E2E si no se contemplan):
* `NewTermsModal` (en todas las rutas salvo las 3 páginas legales)
* `AccountSuspensionWatcher`
* `RatingPopup` y `BirthdayModal`
* `PopupStripe` / `PopupStripeLab` y `PopupPerfil` / `PopupPerfilLab`
* Banner fijo superior de DocaKids (`"Viendo el perfil de: ..."` + botón `"Volver al representante"`)

---

## 3. Reglas E2E / Playwright (Docappoint Web)
* **Evitar `wait_for_load_state("networkidle")`:** Las vistas autenticadas mantienen tráfico en segundo plano (notificaciones/sockets) y pueden generar `TimeoutError`. Usar `wait_until="domcontentloaded"` y esperar explícitamente `.wait_for(state="visible")` en el elemento objetivo.
* **Comboboxes MUI:** El texto visible puede estar localizado mientras el valor real reside en `data-value`. Seleccionar y validar por `li[role="option"][data-value="ENUM"]` con fallback a texto.
* **Selectores en Panel Admin:** Al no haber `data-testid` garantizados, priorizar `get_by_role(...)` y `get_by_text(..., exact=True)` basados en Aria Snapshots.
* **Política de Eficiencia QA:**
  * Todo test E2E debe usar las fixtures de sesión de `conftest.py` (`doctor_page`, `patient_page`, etc.) y nunca mezclar logins manuales legacy.
  * Para tickets visuales/maquetación o flujos dependientes de estados de citas en Staging, priorizar validación manual o estrategia Shift-Left (sembrar datos por API + validar lectura/descarga en UI).
  * Límite de 2 iteraciones fallidas en Playwright antes de inspeccionar el código local o pasar a prueba manual.

---

## 4. Reconocimiento Web y Aria Snapshots

### Ruta: `/login`
* **URL Final:** `https://docappoint-git-staging-tech-x.vercel.app/login`
* **Screenshot:** `docs\docappoint_spider\screenshot_login.png`
* **Aria Snapshot:**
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

---

## 7. Contrato de API (`doca-back/src/routes/`)

### 7.0 Prefijos de Montaje (`index.js`)
* **Raíz `/`:** Todos los módulos se montan sin prefijo global, **excepto**:
  * `/home` (`home.routes.js`)
  * `/stripe` (`stripe.routes.js`)
  * `/notifications` (`notification.routes.js`)
  * `/tyc` (`tyc.routes.js`)
  * `/app-version` (`appVersion.routes.js`)
* **Deshabilitado (D-01):** `/api/transcripciones` (`transcripciones.routes.js`) está comentado intencionalmente en `index.js` (responde `404`).

### 7.1 Bloque 2A — Core Clínico y Citas

**Turnos / Citas (`turno.routes.js`)**
| Método | Ruta | Auth / Nota |
|---|---|---|
| `GET` | `/turnosOcupados` | `tryAuthenticateRequest` (opcional `?doctorId=`) |
| `POST` | `/occupied-turnos` | `jwtVerify` (`addOccupiedTurno`) |
| `POST` | `/nuevoTurnoCheckOut` | `jwtVerify` (`addNuevoTurnoCheckOut`) |
| `POST` | `/user-turnos` | `jwtVerify` (`getPacienteTurno`) |
| `POST` | `/patient-turnos` | `jwtVerify` (`getPacienteTurnoSafe`) |
| `POST` | `/doctor-turnos` | `jwtVerify` (`getDoctorTurno`) |
| `POST` | `/lab-turnos` | `jwtVerify` (`getLabTurno`) |
| `GET` | `/turno/:turnoId` | `jwtVerify` (`getDoctorTurnoById`) |
| `GET` | `/doctores/:doctorId/turnos` | `jwtVerify` (`getDoctorPatients`) |
| `GET` | `/getTurnosToday` | `jwtVerify` (`getAllTurnosForDay`) |
| `PUT` | `/modificar-turno` | `jwtVerify` |
| `PUT` | `/cancelar-turno` | `jwtVerify` (médico) |
| `PUT` | `/cancelar-turno-paciente` | `jwtVerify` (paciente) |
| `PUT` | `/aceptar-turno` | `jwtVerify` |
| `PUT` | `/reprogramacion/aceptar` | `jwtVerify` |
| `PUT` | `/reprogramacion/rechazar` | `jwtVerify` |
| `PUT` | `/finalizar-turno` | `jwtVerify` |
| `GET` | `/pending-rating/:userId` | `jwtVerify` |
| `POST` | `/dismiss-rating/:turnoId` | `jwtVerify` |
| `POST` | `/block-turno` | `jwtVerify` |
| `POST` | `/block-multiple-turnos` | `jwtVerify` |
| `GET` | `/blocked-turnos` | `jwtVerify` |
| `POST` | `/unblock-turno` | `jwtVerify` |
| `DELETE` | `/borrar-cita-cancelada` | `jwtVerify` |

**Expedientes (`expedientes.routes.js`)**
| Método | Ruta | Auth / Nota |
|---|---|---|
| `GET` | `/getExpedienteByPatientId` | `jwtVerify` |
| `GET` | `/getExpedienteByExpedienteId/:id_expediente` | `jwtVerify` |
| `GET` | `/getExpedientesByLaboratorioId` | `jwtVerify` |
| `POST` | `/createExpediente` | `jwtVerify` |
| `POST` | `/v2/createExpediente` | `jwtVerify` |
| `PUT` | `/updateExpediente/:id_expediente` | `jwtVerify` |
| `PATCH` | `/actualizarEstadoAnalisis` | `jwtVerify` |

**Recetas (`recetas.routes.js`)**
| Método | Ruta | Auth / Nota |
|---|---|---|
| `GET` | `/getRecetasByExpedienteId/:id_expediente` | `jwtVerify` |
| `GET` | `/recetas` | `jwtVerify` + `RECETAS_LIST_BY_PACIENTE` |
| `GET` | `/recetas/:receta_id` | `jwtVerify` + `RECETA_READ_BY_ID` |
| `POST` | `/createReceta` | `jwtVerify` + `RECETAS_CREATE` |
| `POST` | `/create-receta` | `jwtVerify` + `RECETAS_CREATE` (alias legacy) |
| `PUT` | `/update-receta` | `jwtVerify` + `RECETAS_UPDATE` |

**Historia Clínica (`historiaClinica.routes.js`)**
| Método | Ruta | Auth / Nota |
|---|---|---|
| `GET` | `/historia-clinica` | `jwtVerify` |
| `PUT` | `/historia-clinica/:pacienteId` | `jwtVerify` |

**Pre-registro (`preregistro.routes.js`)**
| Método | Ruta | Auth / Nota |
|---|---|---|
| `GET` | `/preregistro-contexto/:citaId` | `preregistroAccess("preregistro:contexto")` |
| `POST` | `/createPreregistro` | `preregistroAccess("preregistro:create")` |
| `GET` | `/getPreregistros` | `preregistroAccess("preregistro:list")` |
| `GET` | `/getPreregistroById/:id` | `preregistroAccess("preregistro:get")` |
| `PUT` | `/updatePreregistro/:id` | `preregistroAccess("preregistro:update")` |

**Documentos del Paciente (`patientDocuments.routes.js`)**
| Método | Ruta | Auth / Nota |
|---|---|---|
| `GET` | `/patient-documents` | `jwtVerify` |
| `POST` | `/patient-documents` | `jwtVerify` |
| `GET` | `/patient-documents/:documentId/signed-url` | `jwtVerify` |
| `DELETE` | `/patient-documents/:documentId` | `jwtVerify` |

### 7.2 Bloque 2B — Usuarios, Roles, Secretarias, Consultorios y Hospitales

**Usuarios, Auth, Sesiones y DocaKids (`user.routes.js`)**
| Método | Ruta | Auth / Nota |
|---|---|---|
| `POST` | `/login`, `/logout` | Auth (`publicAuthRateLimit` en login) |
| `GET` | `/me`, `/users/me/onboarding` | `jwtVerify` |
| `POST` | `/sessions/revoke-all` | `jwtVerify` |
| `POST` | `/users/:id/sessions/revoke`, `GET /admin/sessions/search` | `adminAuth` |
| `POST` / `DELETE` | `/users/me/push-device` | `jwtVerify` |
| `POST` | `/users`, `/users/verify-email`, `/users/resend-verification` | Público (registro y verificación) |
| `GET` | `/users/check-email`, `/users/check-phone` | Rate-limited (`check-phone` exige `jwtVerify`) |
| `POST` | `/forgot-password`, `/reset-password/:token` | Recuperación de contraseña |
| `PATCH` | `/users/:id/`, `/users/:id/password` | `jwtVerify` (`publicAuthRateLimit` en password) |
| `GET` | `/user/:id`, `/doctors`, `/labs`, `/users/filter` | `tryAuthenticateRequest` / Público |
| `GET` | `/api/catalog/doctors`, `/api/catalog/booking-blocks`, `/api/catalog/root`, `/api/catalog/page` | Catálogo público / `tryAuthenticateRequest` |
| `GET` | `/users`, `/users/admin/memberships`, `/admin/rate-limit/ip-counts` | `adminAuth` |
| `PATCH` | `/users/:id/suspend`, `/users/:id/reactivate`, `/users/:id/verify` | `adminAuth` |
| `POST` | `/users/merge`, `/users/admin/backfill-timezones-from-location` | `adminAuth` (#986 merge cuentas) |
| `GET` / `POST` / `DELETE` | `/admin/auditor` | `adminAuth` (cuenta única Administrador-Auditor NOM-024) |
| `POST` | `/upload-image`, `/profile-avatar`, `/upload-ced` | `jwtVerify` |
| `POST` | `/login/docakids/switch` | `jwtVerify`. **Espera body `{ "kidId": "<uuid>" }`**. Registra `DOCAKIDS_SWITCH_FAILED` si no está asociado. |
| `POST` | `/docakids/internal` | `jwtVerify` |
| `GET` | `/docakids/internal/requirements`, `/docakids/guardian/:userId`, `/docakids/by-guardian` | `jwtVerify` |
| `PATCH` | `/docakids/verify-guardian/:token`, `/admin/docakids/:docId/status` | Público / `adminAuth` |

**Médicos, Dashboard y Perfil (`doctor.routes.js`, `doctorProfile.routes.js`)**
| Método | Ruta | Auth / Nota |
|---|---|---|
| `POST` | `/uploadVerificationSingle`, `/uploadVerificationMultiple` | `jwtVerify` |
| `GET` | `/doctor/dashboard` (+ `/attendance`, `/volume`, `/peak-hours`, `/top-labs`, `/profile-views`, `/conversion`, `/reputation`, `/demographics`) | `jwtVerify` |
| `POST` | `/doctors/:doctorId/profile-views` | `jwtVerify` |
| `GET` | `/doctors/:doctorId/public-profile` | Público |
| `GET` / `POST` / `PUT` / `PATCH` / `DELETE` | `/doctor-services`, `/doctor-services/me`, `/doctor-services/:id`, `/doctor-services/:id/status` | Público (GET lista) / `jwtVerify` |
| `GET` / `PUT` | `/doctor-service-colors/:doctorId` | `jwtVerify` |
| `GET` / `POST` / `PUT` / `DELETE` | `/doctor-subspecialties`, `/doctor-subspecialties/me`, `/doctor-subspecialties/:id` | Público (GET lista) / `jwtVerify` |
| `GET` / `PUT` | `/doctor-profile-extras`, `/doctor-profile-extras/me` | Público (GET) / `jwtVerify` |

**Secretarias y Vínculo Médico-Secretaria (`secretaria*.routes.js`, `doctorSecretaria.routes.js`)**
| Método | Ruta | Auth / Nota |
|---|---|---|
| `GET` | `/secretarias/check-username` | `publicCheckUsernameRateLimit` |
| `POST` / `GET` / `PATCH` / `DELETE` | `/secretarias`, `/secretarias/:id` | `adminAuth` |
| `POST` / `DELETE` | `/secretarias/:id/doctors`, `/secretarias/:id/doctors/:doctorId` | `adminAuth` |
| `POST` | `/secretarias/:id/sessions/revoke` | `adminAuth` |
| `GET` | `/secretarias/me/doctors` | `secretariaAuth` |
| `GET` / `PATCH` | `/secretaria/requests`, `/secretaria/requests/:id` | `secretariaAuth` |
| `GET` / `POST` / `PUT` | `/secretaria/chat/doctors`, `/secretaria/chat/doctors/:doctorId/conversations`, `/secretaria/chat/conversations/:conversationId/messages`, `/secretaria/chat/messages`, `/secretaria/chat/conversations/:conversationId/read` | `secretariaAuth` |
| `GET` / `POST` / `PUT` | `/secretaria/mis-doctores`, `/secretaria/doctor/:doctorId/turnos`, `/secretaria/turno` (+ `/modificar`, `/cancelar`, `/aceptar`, `/bloquear`, `/desbloquear`) | `secretariaAuth` |
| `GET` | `/secretaria/consultorio/:consultorioId/calendario`, `/secretaria/consultorio/:consultorioId/ocupacion` | `secretariaAuth` |
| `GET` / `POST` / `PATCH` / `DELETE` | `/doctor/secretarias`, `/doctor/secretarias/discover`, `/doctor/secretarias/requests`, `/doctor/secretarias/requests/:id`, `/doctor/secretarias/:id`, `/doctor/secretarias/:id/consultorios/:consultorioId` | `jwtVerify` + `doctorAuth` |

**Consultorios, Horarios y CLUES (`consultorio.routes.js`)**
| Método | Ruta | Auth / Nota |
|---|---|---|
| `POST` / `GET` / `PATCH` / `DELETE` | `/consultorios`, `/consultorios/:id`, `/consultorios/:id/doctors`, `/consultorios/:id/doctors/:doctorId` | `adminAuth` |
| `GET` / `PATCH` | `/consultorios/:id/schedule`, `/consultorios/:id/schedules`, `/consultorios/:id/doctors/:doctorId/schedule` | `adminAuth` |
| `GET` / `PATCH` | `/consultorios/:id/my-schedule`, `/my-consultorios`, `/doctor/consultorios`, `/doctor/consultorio/:consultorioId/ocupacion`, `/doctor/consultorio/:consultorioId/schedule` | `jwtVerify` + `doctorAuth` |
| `GET` / `PATCH` | `/doctor/my-availability`, `/doctor/individual-calendar`, `/doctor/auto-accept-appointments`, `/doctor/notification-preferences`, `/doctor/office-location`, `/doctor/personal-clues` | `jwtVerify` + `doctorAuth` (#1045 CLUES) |
| `GET` / `PATCH` | `/doctor/onboarding-pending`, `/doctor/consultorio/:consultorioId/onboarding-seen` | `jwtVerify` + `doctorAuth` |
| `GET` / `POST` | `/consultorios/:id/doctors/:doctorId/available-slots`, `/validate-slot`, `/doctors/:doctorId/consultorios`, `/geocode/office-address` | `jwtVerify` |
| `GET` | `/doctors/:doctorId/availability` | Público |
| `GET` / `POST` / `PATCH` | `/secretaria/consultorios/:id/doctors/:doctorId/schedule`, `/available-slots`, `/validate-slot`, `/secretaria/doctors/:doctorId/consultorios`, `/availability`, `/individual-schedule` | `secretariaAuth` + `secretariaDoctorAccess` |
| `POST` / `GET` / `PATCH` | `/clinics/request`, `/clinics/requests`, `/clinics/request/:id` | `doctorAuth` (POST) / `adminAuth` (GET, PATCH) |
| `GET` | `/clues-pendientes` | `adminAuth` (#1045) |

**Hospitales (`hospital.routes.js`)**
| Método | Ruta | Auth / Nota |
|---|---|---|
| `GET` | `/hospitals/catalog`, `/hospitals/catalog/:slug` | `jwtVerify` |
| `POST` / `GET` / `PUT` / `PATCH` | `/hospitals/logo`, `/hospitals`, `/hospitals/:id`, `/hospitals/:id/status` | `adminAuth` |

### 7.3 Bloque 2C — Laboratorios y Análisis

**Análisis, Recursos y Resumen IA (`analisis.routes.js`)**
| Método | Ruta | Auth / Nota |
|---|---|---|
| `POST` / `PUT` | `/uploadFiles1` | `jwtVerify` |
| `GET` | `/getPdf` | `jwtVerify` + `ANALISIS_READ_PDF` (`500` `"Ha habido un error"` si falla bitácora) |
| `GET` | `/getAnalisisByExpedienteId` | `jwtVerify` |
| `POST` | `/getSignedUrlFromNotification` | `jwtVerify` |
| `GET` | `/pacientes/:pacienteId/ordenes-lab` | `jwtVerify` |
| `GET` | `/analisis/:id_analisis` | `jwtVerify`. **Hallazgo:** Devuelve `500` si `id_analisis` no es un UUID válido (ej. `999999999`), en lugar de `400` o `404`. |
| `POST` | `/analisis/:id_analisis/interpretar` | `jwtVerify` (no genera `READ` en #975) |
| `GET` | `/analisis/:id_analisis/resumen-ia.pdf` | `jwtVerify` (no genera `READ` en #975) |
| `GET` / `POST` | `/v2/analisis/:id_analisis/resources` | `jwtVerify` |
| `GET` / `DELETE` | `/v2/analisis/:id_analisis/resources/:resourceId/access` (GET) y `/resources/:resourceId` (DELETE) | `jwtVerify` |

**Órdenes, Estudios, Perfil y Pruebas de Lab (`ordenesLab.routes.js`, `estudiosLab.routes.js`, `labProfile.routes.js`, `labtest.routes.js`)**
| Método | Ruta | Auth / Nota |
|---|---|---|
| `GET` / `POST` / `PUT` | `/ordenesLab/paciente/:pacienteId` (GET), `/ordenesLab/particular` (POST), `/ordenesLab/:ordenId` (PUT) | `jwtVerify` |
| `GET` / `POST` | `/labs/:labId/estudios-lab` | Comentadas en `estudiosLab.routes.js` |
| `GET` / `PUT` | `/lab-profile-extras` (público), `/lab-profile-extras/me` (`jwtVerify`) | Perfil extra del laboratorio |
| `GET` / `POST` / `PATCH` | `/getUserLabs`, `/labtests`, `/labtests` | `jwtVerify` |

**Servicios, Categorías y Valoraciones de Lab (`servicesLabs.routes.js`, `labValoraciones.routes.js`)**
| Método | Ruta | Auth / Nota |
|---|---|---|
| `GET` / `POST` / `PUT` / `PATCH` / `DELETE` | `/servicesLabs`, `/servicesLabs/:id`, `/servicesLabs/:id/status` | Público (GET lista) / `jwtVerify` |
| `GET` / `POST` / `PATCH` | `/servicesLabs/categories`, `/servicesLabs/categories/admin`, `/servicesLabs/categories/:id/status`, `/servicesLabs/categories/default` | Público (GET lista) / `jwtVerify` |
| `GET` / `POST` / `PUT` / `PATCH` | `/servicesLabs/subcategories`, `/servicesLabs/categories/:categoryId/subcategories/request`, `/categories/:categoryId/subcategories`, `/subcategories/:id`, `/subcategories/:id/status` | Público (GET lista) / `jwtVerify` |
| `GET` / `POST` | `/lab-valoraciones` (GET público / POST `jwtVerify`), `/lab-valoraciones/pending/me` (GET `jwtVerify`), `/lab-valoraciones/:analisisId/dismiss` (POST `jwtVerify`) | Valoraciones de laboratorio |

### 7.4 Bloque 2D — Auditoría, TyC, Mensajería, Notificaciones, Pagos y Resto de Módulos

**Auditoría, TyC y DGIS (`audit.routes.js`, `tyc.routes.js`, `dgis.routes.js`)**
| Método | Ruta | Auth / Nota |
|---|---|---|
| `GET` / `POST` | `/audit/events` (GET), `/audit/events/:sourceEventId/detail` (POST) | `jwtVerify` |
| `GET` / `POST` | `/tyc/latest` (GET público), `/tyc/accept` (POST `jwtVerify`), `/tyc/` (GET/POST `jwtVerify` + `isAdmin`) | Montado bajo `/tyc` |
| `GET` | `/dgis/diagnosticos`, `/dgis/paises`, `/dgis/tipos-personal`, `/dgis/servicios-atencion` | `jwtVerify` |

**Mensajería y Notificaciones (`message.routes.js`, `notification.routes.js`)**
| Método | Ruta | Auth / Nota |
|---|---|---|
| `POST` | `/messages` (`jwtVerify` + `convoVerify`), `/lab/messages` (`jwtVerify`) | Mensajería REST |
| `GET` / `PUT` | `/conversations/user`, `/conversations/messages`, `/messages/:messageId/read`, `/messages/unread/:userId` | `jwtVerify` |
| `GET` / `PATCH` / `DELETE` | `/notifications/` (GET, `/unread` GET), `/:notificationId/read` (PATCH), `/mark-all-read` (PATCH), `/:notificationId` (DELETE) | Montado bajo `/notifications` (`jwtVerify`) |

**Pagos, Suscripciones, Liquidaciones y Licencias (`stripe.routes.js`, `mp.routes.js`, `pago.routes.js`, `subscription.routes.js`, `settlement.routes.js`, `license.routes.js`)**
| Método | Ruta | Auth / Nota |
|---|---|---|
| `POST` / `GET` | `/stripe/webhook` (público), `/stripe/create-checkout-session`, `/cancel-subscription`, `/advance-checkout`, `/advance-payments/:id/status`, `/customer/:id` (+ `/payments`, `/periods`), `/admin/memberships` (`isAdmin`) | Montado bajo `/stripe` |
| `GET` / `POST` | `/pagos/:pagoId`, `/getConsultas/:userId` | `jwtVerify` + `requireAccessCase` |
| `GET` / `POST` | `/turnos-ocupados` (en `subscription.routes.js`), `/create-suscription` | `subscription.routes.js` |
| `GET` / `POST` | `/admin/settlements/collected`, `/pending`, `/pending/:doctorId`, `/:doctorId/settle`, `/reconcile`, `/history`, `/unclosed`, `/orphans` | `jwtVerify` + `isAdmin` |
| `GET` | `/doctor/advance-balance`, `/doctor/advance-payments` | `jwtVerify` |
| `POST` / `DELETE` / `GET` / `PUT` | `/licenses/redeem`, `/licenses/me` (`jwtVerify`), `/licenses` y `/licenses/:id` (+ `/cancel`, `/reactivate`) (`adminAuth`) | Licencias |

**Valoraciones, Agenda Externa, Chatbot, Biometría, Catálogo y Sistema (`valoracion.routes.js`, `meet*.js`, `googleCalendarSync.routes.js`, `chatbot.routes.js`, `biometric.routes.js`, `catalogWeb.routes.js`, `especialidad.routes.js`, `home.routes.js`, `locations.routes.js`, `appVersion.routes.js`, `health.routes.js`, `twilio.routes.js`, `transcripciones.routes.js`)**
| Método | Ruta | Auth / Nota |
|---|---|---|
| `GET` / `POST` | `/setValoration/` (`jwtVerify`), `/getValoration`, `/getResenia`, `/rating-link/:token` (GET/POST sin `jwtVerify`) | Valoraciones (DOCA-157) |
| `GET` / `POST` | `/google/auth`, `/oauth2callback`, `/meet/create` (`jwtVerify`), `/calendar/conference-support` | `meet.routes.js` / `meetRoutes.js` |
| `GET` / `POST` | `/sincronizar-calendarios`, `/google-calendar/oauth-callback`, `/oauth-callback-mobile`, `/oauth-status`, `/auth-url`, `/configurar-secretario`, `/sincronizacion-inicial`, `/configuracion` | Google Calendar Sync |
| `POST` | `/consult` | `chatbot.routes.js` |
| `GET` / `POST` / `DELETE` | `/biometric/devices`, `/biometric/challenge`, `/biometric/login`, y rutas `/admin/biometric-devices/*` (`adminAuth`) | Biometría |
| `GET` | `/api/catalog/web/page`, `/api/catalog/web/enrich`, `/api/catalog/labs` | Catálogo Web (`tryAuthenticateRequest` / rate limit) |
| `GET` / `POST` / `PUT` / `DELETE` | `/especialidades`, `/especialidades/:id` (POST/PUT/DELETE `adminAuth`) | Especialidades |
| `GET` | `/home/carousel` (bajo `/home`), `/locations/countries`, `/locations/states`, `/locations/cities`, `/app-version/:app` (bajo `/app-version`), `/health` | Públicos / Catálogos base |
| `POST` | `/api/transcripciones/upload`, `/api/transcripciones/:id/notify` | Comentado / inactivo en `index.js` (D-01) |

---

## 8. Datos, Estados y Reglas de Negocio (`doca-back/src/utils/` & `controllers/`)

### 8.1 Máquina de Estados de Citas / Turnos (`turnoStateGuards.js`)
* **Estados mutables (`MUTABLE_APPOINTMENT_STATES`):** permiten cancelar o modificar/reagendar:
  * `"pendiente"` (esperando aceptación del médico)
  * `"pendiente_aprobacion_paciente"` (creada/modificada desde panel médico/secretaría, esperando aprobación del paciente)
  * `"aceptada"` / `"aprobada"` / `"confirmado"` (turnos aceptados/confirmados)
* **Estados cerrados / no mutables:** excluidos de cancelación/modificación:
  * `"finalizado"` (protege adelantos ya devengados o liquidados al médico)
  * `"cancelado"` / `"rechazado"`
  * `"bloqueado"` (bloqueo de agenda/consultorio)
* **Estados que ocupan horario (`GET /turnosOcupados`):**
  * `"pendiente"` y `"pendiente_aprobacion_paciente"` ocupan slot activamente; `"cancelado"` y `"rechazado"` se excluyen de ocupación (`[Op.notIn]: ["cancelado", "rechazado"]`).
* **Guards adicionales verificados en `turno.controller.js`:**
  * `isClinicalAccessState` / `isFinalizableAppointmentState` / `finalizarInvalidStateMessage` regulan el acceso clínico y el cierre (`PUT /finalizar-turno`) según estado de la cita.

### 8.2 Dependencias Clínicas y Reglas de Integridad
* **Expediente → Receta:** `POST /createReceta` exige un `id_expediente` válido (UUID) ya creado para el expediente clínico; sin expediente válido el flujo bloquea la prescripción (`"Debes crear primero un expediente médico antes de prescribir recetas"`).
* **Auditoría clínica (#975):** las lecturas clínicas (`EXPEDIENTE`, `PRESCRIPTION`, `LAB_ANALYSIS`, `LAB_ORDER`, `PATIENT_DOCUMENT`, `HISTORIA_CLINICA`, `PREREGISTRO`) solo se consideran válidas si queda registrada la bitácora; si falla el registro de auditoría, el backend debe responder `500` sin entregar el dato clínico (y sin cerrar sesión ni devolver `401`/`403`/`errorCode: 7`).
* **Pre-registro:** `POST /createPreregistro` y `PUT /updatePreregistro/:id` ejecutan operaciones atómicas (registro + bloques + baja de enlace + evento de auditoría).
* **Cambio de contraseña ajena (#935):** `PATCH /users/:id/password` con el token de un usuario distinto debe responder `403` y registrar `PASSWORD_CHANGE_FAILED` con motivo `Cuenta ajena` sin exponer la contraseña en el evento.
* **Logout Idempotente (#935):** `POST /logout` revoca la sesión activa y registra un solo evento `LOGOUT`. Invocarlo de nuevo con el token revocado devuelve `200` sin duplicar el registro en la bitácora.

### 8.3 Regla de Creación de Turnos (`appointmentCreateState.js`)
* **El servidor manda el estado inicial:** aunque el cliente envíe `stateTurno` o `state` en el payload de checkout, el backend lo ignora y resuelve el estado en `resolveCheckoutInitialState(isDoctorCreating)`.
* **Creado por médico / asistente / admin (`isDoctorCreating = true`):** arranca en `"pendiente_aprobacion_paciente"` (`withPatientApprovalWindow: true`), esperando aprobación del paciente.
* **Creado por paciente (`isDoctorCreating = false`):** arranca en `"pendiente"` (`withPatientApprovalWindow: false`), esperando aceptación del médico (o auto-aceptación si el doctor tiene activa esa preferencia).
* **Ocupación de agenda propia:** `OCCUPIED_SLOT_OWN_AGENDA_MESSAGE` restringe la ocupación directa de horario a bloques del propio médico (para agendar a un paciente se usa el flujo de cita).

---

## 9. Guía Operativa QA y Estrategia Shift-Left (`techx-qa-automatio`)

### 9.1 Matriz de Decisión: ¿API/Shift-Left, UI E2E o Prueba Manual?
| Tipo de validación | Estrategia recomendada | Motivo técnico / ROI |
|---|---|---|
| **Preparación / siembra de datos** (expedientes, recetas, pre-registros, estados iniciales) | **API / Shift-Left** (`requests` con JWT del rol correspondiente) | Evita depender de citas abiertas/cerradas en el calendario de Staging o flujos largos de UI. |
| **Permisos, auth, códigos de error, auditoría (`READ`/`CREATE`/`UPDATE`) y contratos** | **API / Integración** | Respuesta determinista, rápida y sin ruido de modales globales ni sockets. |
| **Navegación por rol, guards, formularios clave y descarga/flujo real en pantalla** | **UI E2E (Playwright)** | Usa `wait_until="domcontentloaded"` y fixtures de sesión (`doctor_page`, `patient_page`, etc.). |
| **Maquetación visual, saltos de página PDF o casos borde puntuales de un ticket** | **Manual primero** | Mayor velocidad y menor costo de mantenimiento frente a cambios de diseño o datos de Staging. |
| **Intercepción de tráfico de la App Móvil Nativa** | **Manual (Proxy)** | La app nativa no es automatizable directamente en este repo; usar Proxyman/Charles para verificar headers y payloads. |

### 9.2 Checklist Antes de Crear o Correr un Script E2E
1. **Actualizar el monorepo:** ejecutar `git pull origin staging` en `Docappoint` antes de mapear o validar cambios recientes de `doca-front` o `doca-back`.
2. **Verificar ruta y componente real en `App.jsx`:** confirmar si la URL abre el componente esperado o cae en `/:ciudad` (`Especialistas`) o en una vista de solo lectura si la cita ya está `finalizado`.
3. **Refrescar sesiones si hay 401/expiración:** correr `python docs/docappoint/refresh_doca_sessions.py --roles ...` para sincronizar `.env` y `auth/docappoint_<rol>.json`.
4. **Respetar el límite de 2 iteraciones:** si un script falla dos veces seguidas por selectores, estado de datos o modales superpuestos, inspeccionar el componente local o pasar a validación manual.

---

## 10. Rate Limit, `TRUST_PROXY` y Compatibilidad Móvil (Ticket #915)

### 10.1 Resolución de IP y Límites Públicos (`publicRateLimit.js`, `trustProxy.js`, `app.js`)
* **Comportamiento con `TRUST_PROXY` definida:** `parseTrustProxyValue(process.env.TRUST_PROXY)` configura `trust proxy` en Express (`server.set("trust proxy", trustProxyValue)`) y `normalizeClientIp(req)` toma la IP resuelta por el servidor (`req.ip` / socket), ignorando cabeceras falsificables del cliente (`X-Forwarded-For`, `X-Real-IP`).
* **Advertencia si `TRUST_PROXY=true`:** confiar en todos los proxies permite que el cliente falsifique la primera IP en `X-Forwarded-For`; usar la cantidad exacta de saltos delante (p. ej. `1`) según la topología real (`Q4`).
* **Comportamiento sin `TRUST_PROXY` (Regla 10):** si no está definida o está vacía (`""`), el servidor arranca con aviso `[SEGURIDAD] TRUST_PROXY no está definida...` y el limitador mantiene el comportamiento previo sin bloquear a todos los usuarios detrás del balanceador. Staging y producción deben tener `TRUST_PROXY` configurada y verificada antes de liberar.
* **Contrato `429` intocable (Regla 11):** ante exceso de límite responde `429` con `{ ok: false, code: "TOO_MANY_REQUESTS", msg: "Demasiados intentos. Intenta más tarde.", retryAfter }` y cabecera `Retry-After` (leído por la app en pre-registro y por la web).
* **Auditoría de IPs:** `GET /admin/rate-limit/ip-counts?routeKey=auth:login&minutes=15` permite verificar que se registren las IP reales y no IPs inventadas (`10.0.0.x`) ni la IP interna del balanceador.

### 10.2 Invariantes de Compatibilidad con App Instalada (Regla 4)
* **Socket.IO:** mantener `socket.io` 4.x en backend y `socket_io_client` 4.x en app, con `websocket` y `polling`, `allowEIO3: true`, `pingInterval: 25000`, `pingTimeout: 60000` y mismos orígenes.
* **JWT / Sesiones:** mantener `jsonwebtoken` 9.x y compatibilidad con tokens HS256 ya emitidos (incluyendo sesiones de larga duración de la app móvil) sin invalidar sesiones activas.
* **Rutas con barra final y Stripe:** conservar rutas con/sin trailing slash (`/users/:id/`, `/setValoration/`, `/users/:id/password/`, `/doctor/auto-accept-appointments/`) y el middleware raw del webhook de Stripe (`/stripe/webhook`).

### 10.3 Normativa Operativa QA (Sesiones y Ejecución)
* **Manual primero, automatización con ROI:** priorizar pruebas manuales para explorar, validar UI/UX, maquetación/PDFs o estados cambiantes en Staging; automatizar flujos estables y repetitivos.
* **Shift-Left por API:** preparar/verificar datos, permisos, bloqueos de estado, rate limit y auditoría vía endpoints (`Authorization: Bearer <token>`) cuando aporte mayor velocidad y control.
* **Mapa primero, código después:** consultar `Docappoint_mapa.md` antes de crear scripts o ejecutar pruebas y actualizarlo ante cambios de contrato o estado.
* **Regla de los 2 intentos y Playwright:** si un script falla 2 veces seguidas, detener la depuración a ciegas, revisar el código o pasar a manual; evitar `networkidle` y usar `domcontentloaded` + esperas explícitas de visibilidad.