# Reglas de negocio Docappoint para QA

## Propósito y alcance

Esta guía reúne reglas de negocio confirmadas durante el trabajo de QA para
Docappoint. Su objetivo es evitar casos de aceptación basados en estados o
acciones que no existen en el flujo real.

No sustituye el ticket ni el contrato del backend. Si un criterio de aceptación
contradice estas reglas, registrar la discrepancia y solicitar aclaración antes
de marcarlo como defecto o automatizarlo.

### Estado de la información

- **Confirmada por negocio/QA:** aclaración explícita del usuario sobre el flujo.
- **Observada:** respuesta o comportamiento visto en staging; no necesariamente
  cubre todos los roles o estados.
- **Pendiente:** falta una fixture válida, una aclaración o una ejecución.

## 1. Ciclo de vida de una cita

1. El paciente solicita una cita; queda pendiente de la acción del médico.
2. El médico puede aceptarla. La cita aceptada es una cita programada.
3. El médico finaliza la consulta.
4. El expediente clínico y las órdenes de laboratorio correspondientes se crean
   al finalizar la cita, no al solicitarla ni al aceptarla.
5. Si una cita aceptada se cancela antes de finalizarse, no se genera por ese
   hecho un expediente ni una orden de laboratorio.

**Implicación para QA:** no usar como fixture un expediente u orden que
supuestamente nació de una cita cancelada antes de finalizarse. Si el caso exige
ese recurso, primero confirmar que puede existir en el flujo de negocio.

## 2. Expediente clínico y acceso médico

- El médico consulta el histórico del expediente; no lo edita en el flujo actual.
- El control de privacidad que se está validando es el acceso de **lectura**.
- Según DOCA-831, al superar siete días desde la última consulta, el médico deja
  de ver el expediente en su módulo y la lectura backend debe ser rechazada.
- Una cita aceptada futura o una consulta aceptada/finalizada reciente puede
  mantener acceso para el paciente. Por eso, la antigüedad de un expediente, por
  sí sola, no demuestra que el acceso esté vencido.
- Para probar vencimiento, usar un paciente sin otra cita que mantenga el acceso.
  La cita debe ser el ID real de la cita, no el ID del médico ni un bloque de
  disponibilidad.

**Evidencia observada:** una lectura de historia clínica en staging devolvió
HTTP 403 con el código `WINDOW_EXPIRED` y el mensaje de privacidad. Esa captura
respalda el bloqueo de lectura para la petición probada; no demuestra un bloqueo
de escritura, que no es el comportamiento que se debe probar aquí.

**Implicación para QA:** no crear un caso AC3 de edición del expediente por parte
del médico. La automatización debe representar una lectura del histórico; el
caso `PUT /updateExpediente` actualmente presente en la suite no corresponde a
esta regla de negocio y debe corregirse antes de usarlo como evidencia de AC3.

## 3. Pre-registro

- Una cita pendiente no genera pre-registro.
- Las citas aceptadas sí pueden tener un pre-registro que el paciente llenó y
  guardó.
- Al abrir la cita y consultar el expediente, el médico puede leer el último
  pre-registro guardado por el usuario.
- La ausencia de un pre-registro en una cita pendiente no demuestra que la
  autorización haya sido aplicada correctamente: el recurso simplemente no
  existe para ese escenario.

**Pendiente de confirmar:** cómo se aplica exactamente la ventana de siete días
al pre-registro de una cita aceptada antigua. No asumir el resultado sin
contrastar el criterio y obtener una fixture que contenga un pre-registro real.

## 4. Orden de laboratorio

El flujo normal tiene dos acciones y dos actores:

1. **Médico:** al crear el expediente y solicitar exámenes, se genera una orden
   asociada al paciente. Aún no tiene un laboratorio seleccionado. El flujo
   observado usa `POST /v2/createExpediente` con la solicitud de examen y las
   categorías/subcategorías de servicio.
2. **Paciente:** desde su módulo, selecciona un laboratorio activo que ofrezca
   el servicio. El flujo observado usa `PUT /ordenesLab/{ordenId}` con
   `servicioId` y `labId`.

**Implicaciones para QA:**

- No atribuir al médico la selección del laboratorio.
- No confundir la creación de la orden dentro del expediente con
  `POST /labtests` para un pedido suelto. Son rutas/operaciones diferentes.
- Los AC18–AC20, tal como se interpretaron inicialmente como “pedido suelto”,
  no representan el flujo normal descrito por negocio. Alinear su redacción con
  Desarrollo antes de usarlos para evaluar este flujo.
- Para probar cada paso, verificar actor, orden existente, servicio solicitado y
  laboratorio activo; no reutilizar una petición de un paso como evidencia del
  otro.

## 5. Datos que se muestran en el detalle de una cita

- **Cita pendiente (AC21):** el detalle debe exponer solo la ficha mínima del
  paciente. El conjunto definido para este criterio es `id`, `name`,
  `lastName`, `email`, `phone`, `userType`, `isDocaKids` y
  `profile_picture_url`.
- **Cita aceptada vigente (AC22):** se espera la ficha completa como regresión.
  La automatización actual comprueba, entre otros campos, `age`, `gender`,
  `bloodType`, `weight` y `height`; confirmar contra el criterio original si
  ese conjunto es exhaustivo.
- El estado de la cita y su relación con el médico autenticado deben comprobarse
  antes de interpretar el resultado de `GET /turno/{turnoId}`.

**Estado de la ronda actual:** las pruebas automatizadas de AC21 y AC22
recibieron HTTP 403 cuando esperaban HTTP 200. No se pudo validar la forma de la
ficha. Antes de reportarlo como defecto, confirmar que las fixtures siguen en
estado pendiente/aceptada y pertenecen al médico autenticado.

## 6. Lista de comprobación antes de diseñar un caso de aceptación

1. **Actor:** ¿qué rol realiza la acción en el flujo real?
2. **Estado:** ¿la cita está pendiente, aceptada, finalizada o cancelada?
3. **Existencia:** ¿el recurso ya debe existir en ese punto del ciclo?
4. **Relación:** ¿paciente, médico, cita, expediente y orden están vinculados
   entre sí en la fixture?
5. **Ventana de acceso:** ¿hay otra cita futura o reciente que mantenga el
   acceso?
6. **Acción real:** ¿se está validando lectura, escritura, creación o asignación?
   No sustituir una operación por otra.
7. **Petición:** confirmar método, ruta y estructura del payload con el flujo
   real; no inferirlos solo por el nombre del endpoint.
8. **Efectos y limpieza:** identificar si la prueba modifica datos y acordar
   limpieza antes de ejecutarla.
9. **Resultado:** informar cada caso como aprobado, fallido, bloqueado, no
   aplicable o no comprobado. Una respuesta inesperada con una fixture incorrecta
   no confirma por sí sola un defecto.

## 7. Decisiones de alcance registradas para DOCA-831

| Criterio | Decisión o estado |
|---|---|
| AC1–AC2 | No aplicables según la decisión del usuario: el escenario asumía recursos que no se crean antes de finalizar la cita. |
| AC3 | Validar lectura del histórico, en web/API. La edición del expediente por el médico no forma parte del flujo actual. La evidencia manual de lectura devolvió 403 `WINDOW_EXPIRED`. |
| AC5 | Reportado satisfactorio por el usuario en la app. |
| AC6 | La cita pendiente no genera pre-registro; no probar denegación de lectura de un recurso inexistente. |
| AC7 | Regla normal aclarada: la cita aceptada puede tener pre-registro guardado y el médico lee el último al abrir la cita. El vencimiento para citas antiguas aún requiere confirmar el criterio aplicable. |
| AC18–AC20 | Alinear con el flujo real de orden dentro del expediente y selección posterior del laboratorio por el paciente; no evaluar el flujo normal como pedido suelto. |
| AC21–AC22 | Pendientes de resolver: las pruebas actuales recibieron 403; confirmar estado y relación de las fixtures antes de concluir si existe un defecto. |

