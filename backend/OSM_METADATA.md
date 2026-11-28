# NEXUS — Metadatos cartográficos experimentales

Desde backend, con el entorno virtual activo:

    python -m pytest -q tests/
    python -m tools.audit_osm --output evaluation/osm_metadata_v1.json
    export NEXUS_OSM_METADATA="$PWD/evaluation/osm_metadata_v1.json"
    python -m tools.evaluate_models --count 12 --seed 42 --output evaluation/baseline_osm_v1.jsonl

El archivo de salida es local y no se sobrescribe. El entorno se configura antes de cargar el motor; reiniciar el proceso para cambiarlo. Sin la variable se conserva el comportamiento anterior. Para desactivar: unset NEXUS_OSM_METADATA.

El inventario cuenta etiquetas de todos los nodos, vías y relaciones del XML. La cobertura por segmento distingue al menos una vía original y todas las vías originales. Los valores múltiples y faltantes se conservan; no representan proporción de longitud. La asociación utiliza los identificadores OSM exportados, sin reconstruir el orden o la geometría de cada vía original. Los atributos de una vía no necesariamente se aplican a todos sus sentidos o condiciones. Se verifican huellas del grafo y GeoJSON; se registra la huella del XML.

Los metadatos de vías llegan al contexto de los modelos viales mediante una proyección acotada. Las etiquetas de nodos extremos se exponen en el resultado vial; semáforos y servicios situados en nodos eliminados durante la simplificación o fuera de la red aún no se asocian. Se conservan las relaciones de restricción para una fase posterior; no se aplican a Dijkstra. Las etiquetas son datos cartográficos no verificados, no instrucciones ni mediciones actuales. No representan capacidad, velocidad observada, restricciones verificadas ni tiempos de viaje.

El costo de ruta permanece sin cambios. Las reglas y el generador de notificaciones todavía no incorporan los nuevos atributos. Falta validar cobertura real, atributos direccionales/condicionales, asociación de puntos de interés y restricciones de giro antes de modificar rutas o prioridades. Comparar rutas y recomendaciones por separado: el JSON completo cambia al incorporar contexto. No desplegar ni integrar sin aprobación.
