# Docappoint: prioridades y compuerta de liberación QA

Antes de diseñar criterios de aceptación o fixtures, consultar las
[reglas de negocio Docappoint para QA](./reglas-negocio-qa.md). Si un criterio
contradice el flujo confirmado, registrar la discrepancia y aclararla antes de
automatizarlo o clasificarlo como defecto.

Los casos permanecen organizados por ticket y tipo (`api/`, `e2e/`, `ui/`). La
prioridad se asigna con marcadores de pytest para ejecutar primero el riesgo más
alto sin duplicar ni mover módulos.

## Prioridad alta

Ejecutar primero. Un fallo detiene la validación de liberación hasta investigar,
corregir o aceptar formalmente el riesgo:

- Autenticación, autorización, BOLA/IDOR y acceso a expedientes, estudios o documentos.
- Privacidad, minimización de datos clínicos y auditoría.
- Integridad de citas, estados, agenda, pagos y precios.
- Suspensión de cuentas, consentimiento que bloquea el acceso y kill switch de IA.

Ejemplos actuales: DOCA-50, 61, 570, 582, 651, 684, 774, 799, 831 y los casos
API de auth, pagos, BOLA/IDOR y citas.

### Eliminación de `/stripe/subscribed-customers`

La regresión de alto riesgo está en
[`test_doca_stripe_subscribed_customers_removed.py`](../../tests/docappoint/api/test_doca_stripe_subscribed_customers_removed.py).
Valida visitante anónimo, médico y administrador, incluyendo la ruta base, barra
final y query string, sin imprimir cuerpos de respuesta inesperados.

El módulo omite los casos por defecto. **Solo después de confirmar el despliegue del
fix en staging** habilitarlos en la misma sesión de PowerShell:

```powershell
$env:DOCA_SUBSCRIBED_CUSTOMERS_REMOVAL_VERIFIED = "true"
.\venv\Scripts\python.exe -m pytest tests\docappoint\api\test_doca_stripe_subscribed_customers_removed.py -vv
Remove-Item Env:\DOCA_SUBSCRIBED_CUSTOMERS_REMOVAL_VERIFIED
```

Requiere `DOCA_API_URL` y las credenciales de staging `DOCA_DOCTOR_*` y
`DOCA_ADMIN_*`. No ejecutar si el cambio aún no está desplegado: la versión previa
del endpoint puede exponer datos de suscriptores. Las validaciones de pago/webhook,
Membresías, app instalada y carrusel de landing son regresiones separadas; las que
crean pagos o citas requieren plan de limpieza acordado.

#### Ejecución en staging - 19 de noviembre de 2026

El usuario confirmó que el fix está desplegado. La ruta base devolvió 404 a visitante,
doctor y admin; en los tres roles coincidieron `ok=false`, `error="Not Found"` y el
`path` canónico.

La barra final y la query string también devolvieron 404 y conservaron los campos
`ok` y `error`, pero el campo `path` no coincidió con el path canónico en ninguno de
los tres roles. El usuario acepta esa diferencia. La prueba se ajustó para exigir el
cuerpo canónico en la ruta base y, en las variantes, exigir 404 más los mismos campos
que no son `path`, además de que `path` siga siendo texto. La repetición en staging
pasó para los tres roles (3/3). No se imprimieron los valores de respuesta y no se
observó exposición de la lista.

Las rutas protegidas `/users/admin/memberships` y `/stripe/admin/memberships`
respondieron 200 con sesión de admin; los cuerpos no se leyeron en esa comprobación.
El panel visual no confirmó aún los datos de negocio solicitados.

El usuario reportó como satisfactorias las validaciones manuales en la app móvil
para el estado de membresía del médico (caso 5) y el adelanto de cita del paciente
(caso 6). Este resultado es manual y no sustituye la comprobación web de checkout,
webhook y Membresías. El usuario también reportó satisfactoria la prueba manual del
flujo de suscripción/membresía en staging.

```powershell
.\venv\Scripts\python.exe -m pytest tests\docappoint -m priority_high -vv
```

## Prioridad moderada

Ejecutar después de revisar y cerrar la prioridad alta. Incluye presentación,
formato visual y detalles no críticos que no exponen datos ni alteran la operación
central.

```powershell
.\venv\Scripts\python.exe -m pytest tests\docappoint -m priority_moderate -vv
```

La alineación y sangría de la vista de términos (DOCA-801 UI) está en esta categoría;
la validación backend del HTML (DOCA-801 API) permanece en prioridad alta por su
impacto de seguridad.

## Decisión por etapa

1. **Alta con fallo o bloqueada:** pausar la recomendación de release. Confirmar
   reproducibilidad, datos de prueba y ambiente; registrar evidencia redactada y
   devolver a desarrollo como bug si el comportamiento contradice el criterio.
2. **Alta cerrada:** ejecutar moderada y revisar fallos según impacto. Las pruebas
   saltadas o bloqueadas no cuentan como aprobadas.
3. **Ambas etapas satisfactorias:** preparar recomendación de release, dejando
   explícitas validaciones manuales, riesgos aceptados y cobertura faltante.
4. **Cierre final:** ejecutar la regresión completa acordada antes de recomendar
   producción; la prioridad organiza la secuencia, no reemplaza esa pasada.

La clasificación debe ajustarse si el ticket cambia el impacto o el dato clínico
involucrado. Las pruebas API que escriben datos deben limitarse a staging con datos
dummy y limpiar sus recursos de forma verificada.

## Lecciones para el siguiente ticket

- Antes de crear pruebas, confirmar despliegue, URL de staging, acceso/Tailscale y
  cuentas disponibles por rol.
- Precisar criterios observables para respuestas de error: status, campos del cuerpo
  y tratamiento de barra final/query string.
- Distinguir las cuentas de membresía por código de las cuentas con checkout Stripe;
  documentar cuál es apta para cada flujo.
- Acordar cómo se limpian pagos, suscripciones y citas de prueba, y registrar la
  limpieza como resultado separado.
- Marcar cobertura como aprobada, fallida, bloqueada o no comprobada; un cierre
  administrativo no convierte lo no comprobado en aprobado.
