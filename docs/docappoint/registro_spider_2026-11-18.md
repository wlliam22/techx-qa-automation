# Registro QA Docappoint - 18 de noviembre de 2026

## Objetivo

Iniciar el inventario Spider de Docappoint en staging y documentar rutas, estructura
DOM y endpoints observados para los roles Paciente, Médico, Admin, Laboratorio y
Asistente médico.

## Alcance y salvaguardas

- Se usaron cuentas de prueba autorizadas en staging; no se copiaron ni imprimieron
  credenciales o valores del `.env`.
- El Spider inició sesión por UI y recorrió enlaces y controles identificados como
  navegación. No envió formularios de negocio.
- Se permitieron lecturas y `POST /login`; las demás solicitudes no-lectura se
  bloquearon antes de enviarse.
- No se guardaron HTML crudo, texto visible, valores de campos ni valores de payload.
  Los JSON se resumieron como nombres de campos y tipos; se redactaron emails,
  teléfonos, IDs y slugs de nombres.
- La inspección local de los documentos generados no encontró emails, teléfonos ni
  slugs de nombres sin redactar.

## Resultado de la captura

Las cuatro rutas públicas predeterminadas respondieron HTTP 200:

- `/login`
- `/terminos-y-condiciones`
- `/citas`
- `/laboratorios`

La navegación autenticada descubrió rutas adicionales, entre ellas `/messages`,
`/citasPaciente`, `/perfil`, `/historiasClinicas`, `/dashboard` y `/citas-secretaria`.

| Rol | Estado | Rutas | Controles de navegación | Timeouts |
|---|---|---:|---:|---:|
| Paciente | Capturado | 9 | 9 | 0 |
| Médico | Parcial | 9 | 11 | 2 |
| Admin | Parcial | 9 | 11 | 1 |
| Laboratorio | Parcial | 4 | 0 | 4 |
| Asistente médico | Capturado | 2 | 2 | 0 |

En total, el inventario final contiene 70 estados de página y 45 registros de
método/ruta. El OpenAPI observado incluye 34 rutas con respuestas observadas.
El documento es parcial y no sustituye el contrato oficial del backend.

Se bloquearon 9 solicitudes no-lectura, entre ellas `POST /patient-turnos`,
`POST /doctor-turnos`, llamadas de Socket.IO y solicitudes de reseñas/valoraciones.
No se crearon citas ni se modificaron datos de staging.

## Validación

- 11 pruebas unitarias del Spider: aprobadas.
- `py_compile`: aprobado.
- Diagnósticos Pylance en el Spider y sus pruebas: sin errores.
- `git diff --check`: aprobado.

## Limitaciones y siguientes pasos

- La captura documenta páginas, enlaces y algunos controles de navegación; no ejecuta
  acciones de negocio ni valida criterios de aceptación.
- Médico, Admin y Laboratorio quedaron parciales por timeouts al explorar controles.
  Conviene revisar esas pantallas y completar manualmente la navegación faltante.
- Antes de documentar agendamiento, gestión de turnos, pagos u otras operaciones que
  escriben datos, definir registros dummy y limpieza verificable para cada flujo.
- El Spider y las pruebas están en [docappoint_inventory.py](../../tools/docappoint_inventory.py)
  y [test_docappoint_inventory.py](../../tests/unit/test_docappoint_inventory.py).
- Los resultados generados están en [docappoint_inventory.md](../docappoint_spider/generated/docappoint_inventory.md),
  [openapi.observed.json](../docappoint_spider/generated/openapi.observed.json) y
  [docappoint_inventory.json](../docappoint_spider/generated/docappoint_inventory.json).
- La regla actual de `.gitignore` excluye `docs/*_spider/`; por eso los resultados
  generados permanecen localmente y no aparecen en Git. No se modificó esa regla.

## Resumen de continuidad para futuras sesiones

### Estado al retomar

- El Spider ya puede iniciar sesión como los cinco roles y descubrir rutas por enlaces
  y controles de navegación permitidos.
- Última captura conjunta: 70 estados de página, 45 registros de método/ruta,
  34 rutas OpenAPI con respuesta y 9 solicitudes no-lectura bloqueadas.
- Paciente y Asistente quedaron capturados. Médico, Admin y Laboratorio quedaron
  parciales por timeouts al hacer clic en controles. No confundir `partial` con un
  flujo aprobado.
- Se descubrieron pantallas como `/messages`, `/citasPaciente`, `/perfil`,
  `/historiasClinicas`, `/dashboard` y `/citas-secretaria`. Esto da contexto para
  iniciar análisis de tickets, pero no constituye cobertura exhaustiva de acciones.
- La pasada es de inventario, no una ejecución de criterios de aceptación ni una
  recomendación para liberar a producción.
- Los tres documentos generados contienen observaciones de staging y se regeneran en
  `docs/docappoint_spider/generated/`. Esa carpeta está ignorada por Git.

### Cómo continuar

1. Cuando llegue una tarea del Gestor de pruebas, compartir el ticket y sus criterios
   de aceptación. Ya hay contexto suficiente para empezar a analizarlos y proponer
   pruebas específicas; no es necesario completar todo el Spider antes de comenzar.
2. Consultar el [inventario Markdown](../docappoint_spider/generated/docappoint_inventory.md)
   y contrastar cada criterio con las rutas/endpoints observados por rol en
   [OpenAPI observado](../docappoint_spider/generated/openapi.observed.json).
3. Tratar Médico, Admin y Laboratorio como cobertura parcial y confirmar manualmente
   las pantallas o controles que el inventario no logró recorrer.
4. Mantener bloqueadas las operaciones de negocio. Para documentar agendamiento o
   gestión de turnos, acordar primero el registro dummy, la acción exacta y la limpieza
   verificable; hacerlo como una fase separada.
5. No usar el OpenAPI observado como contrato autoritativo; contrastarlo con el backend
   y con las reglas de negocio.

### Comando de captura conjunta

Desde la raíz del repositorio:

```powershell
.\venv\Scripts\python.exe tools\docappoint_inventory.py --confirm-authorized-staging --use-vercel-bypass --role patient --role doctor --role admin --role lab --role assistant --click-navigation
```

Este comando vuelve a generar los tres archivos en la carpeta ignorada. Usar `--output`
con otra ruta si se necesita conservar una captura anterior. No agregar credenciales,
tokens ni datos de `.env` a este registro.

### Validación local

```powershell
.\venv\Scripts\python.exe -m pytest -q tests\unit\test_docappoint_inventory.py
.\venv\Scripts\python.exe -m py_compile tools\docappoint_inventory.py tests\unit\test_docappoint_inventory.py
```

## Seguimiento de tarea - 19 de noviembre de 2026

### Tarea compartida

Quitar `GET /stripe/subscribed-customers`, que hoy puede exponer la cartera de
suscriptores y claves de Stripe. La decisión funcional es responder 404 a todos los
roles, incluido Admin, y mantener sin cambios Membresías, el checkout/webhook,
los pagos de adelanto, la app y el carrusel público.

El repositorio actual es la suite QA; no contiene los repos de backend, frontend,
landing ni app. El backend corregido todavía no está desplegado en staging. Por eso
no se hizo ninguna petición a la ruta vulnerable ni se ejecutó una prueba que pudiera
recibir datos de suscriptores.

### Pruebas preparadas

- Se agregó
  [`test_doca_stripe_subscribed_customers_removed.py`](../../tests/docappoint/api/test_doca_stripe_subscribed_customers_removed.py),
  de prioridad alta. Cubre visitante, médico y administrador, con ruta base, barra
  final y query string, además del cuerpo 404 esperado.
- El módulo exige `DOCA_SUBSCRIBED_CUSTOMERS_REMOVAL_VERIFIED=true`; por defecto
  omite las pruebas. Configurar esa variable solo después de confirmar el despliegue
  corregido en staging.
- La corrida local fue `11 passed, 3 skipped`; los tres casos API fueron omitidos
  por falta del opt-in y no hicieron llamadas de red. `py_compile`,
  diagnósticos Pylance y `git diff --check` pasaron.
- Las instrucciones de habilitación están en
  [`qa-priorities.md`](./qa-priorities.md).

### Regresiones separadas aún pendientes

1. **Membresías y pagos web:** revisar suscripciones de prueba y checkout/webhook.
   Antes de crear una suscripción nueva, acordar cómo cancelarla y dejar el estado
   de staging limpio. Los datos de tarjeta no se guardan en este registro.
2. **App instalada:** el usuario confirmó que puede validar manualmente estado de
   suscripción del médico y adelanto/cita del paciente, una vez esté coordinado el
   entorno correcto.
3. **Landing:** validar el carrusel y confirmar que no haya errores por la ruta
   retirada. El código de landing no está en este workspace.
4. **Citas:** staging es de prueba; se puede crear/modificar/eliminar una cita con
   autorización, pero definir limpieza y capturar evidencia antes de ejecutar.

No ejecutar pagos ni la ruta de suscriptores hasta que se cumplan sus precondiciones.

### Actualización de ejecución - 19 de noviembre de 2026

El usuario confirmó que el cambio de backend ya está desplegado en staging.

- La prueba API de ruta base verificó HTTP 404 para visitante, doctor y admin, con el
  cuerpo canónico esperado. Las versiones con barra final y query también respondieron
  404, pero el campo `path` difirió del valor canónico en los tres roles. El usuario
  acepta esa diferencia. La prueba automatizada se ajustó para comprobar el cuerpo
  completo en la ruta base y, en las variantes, el 404 y los campos distintos de
  `path`, manteniendo `path` como texto. La repetición en staging pasó para los tres
  roles (3/3). El cuerpo no se imprimió.
- Las rutas `/users/admin/memberships` y `/stripe/admin/memberships` respondieron 200
  con sesión de Admin. Se cerraron las respuestas sin leer sus cuerpos.
- La página admin cargó y solicitó `/users/admin/memberships`, pero no se verificó la
  presencia de los datos de negocio esperados en la interfaz.
- La URL de staging de la landing respondió 200 y terminó en `/login`; no se observó
  `/home/carousel` ni una llamada a la ruta retirada. El caso del carrusel sigue
  bloqueado por esa redirección.
- La cuenta doctor configurada pudo entrar a `/plan/doctor`; no se encontró un control
  evidente de checkout y no se inició ningún pago.
- El usuario reportó satisfactorias las pruebas manuales en la app móvil: caso 5,
  estado de membresía del médico; caso 6, adelanto de cita del paciente. Los detalles
  de la ejecución no se registraron y no se guardaron datos de tarjeta.
- El usuario autorizó uso de Stripe Test Mode y operaciones de prueba en staging,
  incluida la creación/cancelación de suscripción y la manipulación de citas.
  El usuario reportó satisfactoria la prueba manual web del flujo de
  suscripción/membresía.

Validación previa del módulo: 11 pruebas pasaron y sus 3 casos de staging se omitieron
por defecto. Al habilitarlos contra staging con el criterio actualizado, los 3 casos
pasaron en 9.20 segundos.

#### Validaciones no comprobadas al momento del cierre

1. La landing redirigió a `/login`; el carrusel no se verificó.
2. No quedó registrado si la suscripción de prueba y la cita creadas durante las
   validaciones fueron limpiadas.
3. La presencia de membresías por código en la interfaz administrativa no quedó
   confirmada por separado, salvo que haya formado parte de la prueba manual reportada.

#### Cierre y aprendizaje - 19 de noviembre de 2026

El usuario declaró cerrado el ticket y aceptó la diferencia del campo `path` en las
variantes de URL. El seguimiento QA queda cerrado según esa decisión. El cierre no
cambia el hecho de que el carrusel no se pudo observar por la redirección a `/login`;
esa cobertura se registra como no comprobada, no como aprobada.

Lecciones para los siguientes tickets:

- Confirmar al inicio que el cambio está desplegado en staging, que la URL es la
  correcta y que el acceso (incluido Tailscale) funciona antes de preparar pruebas.
- Acordar qué significa “mismo error” en los criterios: código HTTP, forma/campos del
  JSON y comportamiento de variantes de ruta. Mantener el test alineado con esa
  aceptación explícita.
- Mapear cuentas de prueba por rol y estado de negocio: membresía por código,
  suscripción Stripe activa y cuenta elegible para checkout no son necesariamente
  intercambiables.
- Para pruebas con efectos, acordar antes el modo test, la cuenta elegible y la
  limpieza posterior de citas/suscripciones; registrar si la limpieza se completó.
- Informar cada resultado como aprobado, fallido, bloqueado o no comprobado. El cierre
  administrativo del ticket no debe convertir cobertura pendiente en un resultado
  aprobado.
