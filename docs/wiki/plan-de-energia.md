# Plan de energía

- **Qué mide:** qué plan de energía está activo.
- **Cómo lo mide:** lee su identificador en el registro de Windows, que es igual en todos los idiomas.
- **Por qué importa:** el plan de ahorro frena el procesador, y el equipo puede sentirse lento sin tener ningún fallo.
- **Nivel y permisos:** Básico, sin administrador. **Costo:** rápida (menos de 1 segundo). **Modo:** [Completo](modo-completo.md). **Ediciones:** Cliente y Técnico.

| Dato | Estado |
| --- | --- |
| Equilibrado, Alto rendimiento u otro plan | OK |
| Ahorro de energía | Atención |
| Windows no entregó los datos | Omitida |

## Límites

- Windows 11 tiene aparte un "Modo de energía" y un ahorro de batería que se activa solo. Esta revisión no los mira.
- Los planes del fabricante salen como "Otro plan".
