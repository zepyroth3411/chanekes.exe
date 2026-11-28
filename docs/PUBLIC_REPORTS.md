# Registro colaborativo de incidentes — NEXUS

El sitio de demostración de NEXUS permite publicar incidentes **simulados**
sin habilitar la edición general de la plataforma.

## Configuración Railway

Servicio `nexus-interface`:

```dotenv
NEXUS_DEMO_WRITES=false
NEXUS_PUBLIC_REPORTS=true
```

- `POST /api/events/public` se permite cuando `NEXUS_PUBLIC_REPORTS=true`.
- `POST /api/events/{id}/impact` se mantiene como cálculo sin mutaciones.
- `POST /api/presence` mantiene el contador de visitantes.
- `PATCH /api/events/{id}/resolve` y `PATCH /api/roads/{id}/status`
  permanecen bloqueados en público.
- El Core sigue **sin dominio público**.

## Límites y condiciones

- Un nombre o apodo de 2 a 40 caracteres es obligatorio en cada reporte nuevo.
- Solo se admiten reportes con `source=simulation`.
- Se permiten como máximo **3 reportes cada 15 minutos por UUID de navegador**.
- Capacidad global: **60 reportes por hora por instancia del Core**.
- Las cuotas se aplican en el backend y responden HTTP 429.
- El UUID se genera y conserva en el navegador; puede renovarse. Por ello,
  la cuota por navegador no es una defensa sólida contra abuso deliberado.
- Las cuotas viven en memoria; un reinicio las restablece.
- Los incidentes se guardan en el volumen persistente del Core y aparecen
  en todos los mapas mediante sincronización cada 15 segundos.

## Validación

1. Acceder desde dos navegadores e introducir apodos diferentes.
2. Crear un incidente con el usuario A. Comprobar que el usuario B lo
   recibe al sincronizarse y que el pin muestra «Reportado por».
3. Crear tres reportes desde el mismo navegador; el cuarto debe recibir 429.
4. Confirmar que resolver eventos y modificar calles continúa devolviendo 403.
5. Revisar los registros de Core y consumo del volumen durante la demo.

**Nota:** este es un prototipo colaborativo. Antes de abrirlo a una audiencia
amplia se requieren mecanismos de identidad, moderación, cuotas resistentes
a evasión, límites de solicitudes por IP y almacenamiento transaccional.
