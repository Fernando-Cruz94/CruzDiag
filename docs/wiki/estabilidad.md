# Estabilidad

- **Qué mide:** la nota que Windows se pone a sí mismo, de 1 a 10, y la más baja de los últimos 30 días.
- **Cómo lo mide:** lee `Win32_ReliabilityStabilityMetrics`, los mismos datos del Monitor de confiabilidad.
- **Por qué importa:** resume en un número si el equipo viene fallando o si fue algo de un solo día.
- **Nivel y permisos:** Básico, sin administrador. **Costo:** rápida (alrededor de 1 segundo). **Modo:** [Completo](modo-completo.md). **Ediciones:** Cliente y Técnico.

| Dato | Estado |
| --- | --- |
| 5 puntos o más hoy | OK |
| Menos de 5 | Atención |
| Windows no entregó los datos | Omitida |

El límite es una decisión de CruzDiag, no una norma de Microsoft.

## Límites

- Baja con cada fallo y sube sola tras unos días sin ninguno. Una nota baja puede ser de un problema ya resuelto, así que empieza como "A vigilar".
- No dice qué falló. El Monitor de confiabilidad (`perfmon /rel`) lo muestra por días.
- En un equipo recién instalado, o con esta función apagada, sale "Omitida".
