# Entrega de SuperIntelligence a App/Core — v1

## Responsabilidades y alcance

Rama fuente: feature/superintelligence. No fusionar la rama completa ni sustituir el RoadEngine de main. El servicio coordinador opera sobre una evaluacion ya realizada por el Core. No registra incidentes, no resuelve reportes, no modifica el grafo, no envia notificaciones ni implementa HTTP. Core conserva autenticacion, seleccion de hipotesis, validacion del baseline, presupuesto de calculo y persistencia. La interfaz corresponde a App/Core.

## Archivos a trasladar selectivamente

Nuevos: app/services/scenario_intelligence.py, decision_specialization.py, model_event_context.py, road_model_facts.py, grounded_report.py. Adaptadores: app/services/decision.py, generator.py, model_status.py. Avisos: notification_generator.py, notification_policy.py, notification_context.py (dependencias importadas). Conservar event_lifecycle.py y topology.py de main; los componentes nuevos son compatibles con model_context y suggest existentes. Trasladar tools/probe_models.py, tools/evaluate_specialization.py, tests/test_scenario_intelligence.py, tests/test_grounded_report.py, tests/test_specialization_suite.py, tests/test_decision.py, tests/test_generator.py. Los tests HTTP antiguos de model_status requieren adaptacion a los endpoints que decida Core; no copiar los routers experimentales. OSM ampliado opcional: seleccionar aparte osm_metadata.py y adaptar RoadContext conservando guardas de main, generar sidecar con audit_osm y comprobar huellas. No es requisito de la demo.

## Firma y uso

```python
from app.services.scenario_intelligence import coordinate
# analysis = salida de RoadEngine.evaluate(changes, baseline, factor, deadline=...)
# context = event_context de app.services.event_evaluation, calculado por Core.
bundle = coordinate(analysis, context, use_models=True)
```

La funcion es sincrona y no modifica sus entradas. Ejecutar en el mecanismo privado y acotado del Core, no en el polling publico. use_models=False por defecto; True permite Qwen configurado; el proveedor de decisiones requiere activacion experimental adicional. No aceptar analysis ni event_context arbitrarios del navegador. Core debe validar estos datos y el alcance antes de llamar. chooser y runner son inyecciones para pruebas unitarias, no parametros publicos.

Entrada analysis: is_simulated=true, persisted=false, results con segment_id, origin_node, target_node, before, after, new_status, previous_status, impact, lost_connection, recovered_connection, cost_change_pct, road_context. Los resultados del grafo se conservan intactos.
Entrada event_context: category, reported_severity, event_status, event_source, historical, lifecycle (created_at, updated_at, resolved_at, age_minutes, minutes_since_update, minutes_since_resolution, duration_minutes, freshness, timeline_valid), source_counts, observation_count, valid_observation_count, observations_omitted, observations_after_resolution, spatial_mismatch_count, latest_observed_at, latest_received_at, minutes_since_latest_observation, text_signals, observation_text_mentions, address_candidate_ids, review_flags. Se proyectan solo campos permitidos: sin nombres de informantes, texto libre, coordenadas, identificadores de observaciones ni referencias de evidencia. Las menciones nunca acreditan un cierre.

Salida bundle: contract_version=1.0, policy_version=road-review-v1, simulation=true, persisted=false, requires_review=true, rules (recomendaciones deterministas), recommendations (aceptadas), decision_source (rules/hybrid), model_inference_verified (alguna respuesta valida del proveedor, no calibracion ni verificacion semantica), event_context (proyectado), report, notification, model_execution.
Cada recomendacion conserva segment_id/origin_node/target_node/action/note; agrega review_priority, policy_reasons, decision_source (rules/laya), requires_review=true y model_score opcional. Acciones: monitor, review_detour, review_access. El orden de restriccion evita degradar la medida de revision; no es un orden de acciones de emergencia.
report: summary, computed_summary (cifras deterministas), source (rules/qwen), model, requires_review, execution. Mostrar primero computed_summary y recomendaciones. Desde la revision grounded_templates_v1, summary se renderiza con frases controladas; Qwen solo selecciona un motivo permitido (focus). Los motivos obligatorios nunca se omiten. Se agregan rendering, focus y focus_source (rules/qwen). source=qwen indica seleccion de enfoque, no autoria libre del texto. No presentar como entrenamiento de pesos. La notificacion de escenario se construye con resultados y recomendaciones aceptadas, sin una segunda llamada al generador. notification.delivery_allowed=false siempre.
model_execution: decision y generator; cada uno tiene model, status, inference_verified, reason y elapsed_ms opcionales. status: not_requested, not_configured, skipped (politica), success, fallback. Una respuesta de Laya valida pero rechazada por politica puede tener inference_verified=true con status=fallback. El score no es una probabilidad calibrada.

## Cambios que App/Core debe realizar

Mantener POST /events/{event_id}/evaluate y sus controles. Agregar una opcion explicita use_models (false por defecto) al modelo de solicitud. Despues de construir context y validar el escenario, llamar coordinate(analysis, context, use_models=request.use_models). Conservar analysis, event_revision, graph_revision, selection, metrics, assumptions y limitations de Core. Usar las recomendaciones y metadatos de bundle; no sobrescribir el contexto interno con el proyectado si se necesita auditoria. Adaptar response_model: permitir decision_source rules/hybrid en nivel superior, rules/laya por recomendacion; agregar report, notification, policy_version, campos de recomendacion y estados de ejecucion. No dejar el Literal[False] fijo para model_inference_verified. Incluir reason y elapsed_ms opcionales. Mantener requiere revision y limites de cuerpo/respuesta. No abrir las rutas internas al publico ni exponer secretos en el navegador; la UI autorizada debe mostrar origen, simulacion y estado de respaldo. Los adaptadores no autorizan cambios reales ni envio.

## Proveedores y validacion local

Variables configuradas en el proceso que ejecuta el coordinador:
- NEXUS_GENERATOR_URL=http://localhost:11434/api/generate (Ollama local; Qwen qwen3:1.7b).
- NEXUS_DECISION_URL: URL real confirmada del proveedor Laya; dejar sin configurar en la demo. Requiere NEXUS_ENABLE_EXPERIMENTAL_DECISION=true adicionalmente para pruebas futuras. No asumir /api/decide ni /v1/systemone sin comprobar el contrato real. Adaptador espera model=laya:multilingual, answers.action.choice/confidence y state_truncated no verdadero.

Qwen coordinado: JSON con focus perteneciente al enum de motivos permitidos, think=false, stream=false, timeout de socket 30 s, contexto 4096, salida hasta 64 tokens. La prueba individual antigua conserva JSON summary; no consumir texto libre como resultado operativo. Laya: timeout de socket 5 s, maximo una direccion elegible por escenario, score minimo provisional 0.6. Un slot por proveedor y proceso para evitar saturacion; la llamada puede tardar mas por red/lectura, no es deadline global. No usar el limite de 5 s de Dijkstra como timeout de inferencia. Configurar presupuesto de solicitud y separar tareas si el Core no puede esperar; no hacer multiples llamadas por direccion. Ambos proveedores opcionales.
Desde backend:

```bash
python -m pytest -q tests/
python -m tools.evaluate_specialization
python -m tools.probe_models
python -m tools.evaluate_specialization --models --output evaluation/specialization_models_v1.json
```

La suite especializada son ocho casos sinteticos con expectativas manuales, no datos reales ni entrenamiento. Los tests con proveedores simulados prueban contrato y fallback, no inferencia real. La suite --models registra estado, latencia, salida y regresiones; un resultado con fallback no prueba exito del proveedor. Revisar el enfoque seleccionado y la coherencia de la explicacion renderizada. Comparar latencias con la suite local anterior (media 5.179 s, 6/8 respuestas libres aceptadas, 2/8 fallback; la inspeccion humana detecto imprecisiones en las seis aceptadas). No usar la puntuacion sin calibracion. La politica es v1, provisional: gravedad reportada, conectividad, costo ponderado, vulnerabilidad, datos temporales, discrepancias espaciales y atributos OSM seleccionados si existen. No estima flujo, capacidad medida ni tiempo de viaje. No se han entrenado pesos ni validado etiquetas de expertos.

## Criterio de entrega

El coordinador debe funcionar sin proveedores y con Qwen solamente; el modo con ambos queda experimental; ninguna salida puede reducir la medida obligatoria, mutar entradas ni habilitar entrega de avisos. Core debe realizar una prueba integrada con un incidente real del entorno simulado y cuatro observaciones, validar el response_model, limites, autorizacion, regresion de UI y comprobacion local de proveedores antes de activar el servicio. Mantener los modelos fuera de produccion hasta autorizacion.

## Correccion posterior a la prueba local v1

Los resultados libres de Qwen confundieron baseline, recuperacion hipotetica y gravedad del reporte; afirmaron flujo normal sin mediciones. Se reemplazo la generacion libre en coordinate por seleccion estructurada de foco entre motivos calculados. La explicacion conserva todos los motivos, prioridad, estado del reporte, cantidades calculadas y limites de la simulacion. Rechazos de focus se distinguen de fallos de proveedor y no se imprime contenido arbitrario. No cambia la firma de coordinate; el contrato de reporte suma los tres campos descritos arriba. El generador libre anterior sigue para pruebas de compatibilidad y no debe exponerse como informe operativo. Ejecutar una nueva suite con archivo distinto: evaluation/specialization_models_v2.json.

## Perfil de demostracion — Qwen + reglas

Validacion local comunicada por el equipo: 110 pruebas aprobadas (1.61 s, una advertencia de dependencia); suite V2 con ocho escenarios aprobados, ocho respuestas Qwen aceptadas, cero fallback, proveedor de decisiones sin configurar. No se dispone de latencias V2 individuales ni de revision del archivo completo; la aceptacion estructural no equivale a precision general ni a mejora medida de velocidad. La version V2 renderiza hechos deterministas y usa Qwen solo para elegir el foco.

Configuracion recomendada: NEXUS_GENERATOR_URL apuntando al Ollama privado; Core conserva su opt-in NEXUS_ENABLE_MODELS. Omitir NEXUS_DECISION_URL y NEXUS_ENABLE_EXPERIMENTAL_DECISION (false por defecto). Aun si existe una URL heredada, coordinate, enrich y probe no llaman al proveedor de decisiones sin activacion explicita. Con URL presente y activacion ausente, status=skipped, reason=experimental_disabled. No desplegar contenedor de Laya. No borrar adaptadores ni cambiar firmas del contrato.

Prueba del grafo completo: python -m tools.evaluate_network --workers 2 --count 6 ; para Qwen local: python -m tools.evaluate_network --models --workers 1 --count 6 --output evaluation/network_qwen_v1.json . Son hipotesis sobre segmentos reales, no incidentes reales. El modo concurrente es solo smoke interno, no una carga HTTP o de Railway. La rama experimental no conserva el deadline de Dijkstra de main; Core debe conservar el motor y sus guardas. OSM opcional: python -m tools.audit_osm --output evaluation/osm_metadata_v1.json ; export NEXUS_OSM_METADATA=evaluation/osm_metadata_v1.json ; repetir smoke. Verificar cobertura, no asumir disponibilidad de carriles o velocidad. No modificar el grafo ni aplicar restricciones de giro a partir del sidecar.
