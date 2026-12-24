# Salud de la batería

- **Qué mide:** cuánta carga conserva la batería respecto a cuando era nueva.
- **Cómo lo mide:** compara la capacidad de fábrica con la actual, que da la propia batería a Windows (`BatteryStaticData` y `BatteryFullChargedCapacity`).
- **Por qué importa:** una batería gastada dura poco y puede apagar el equipo sin aviso.
- **Nivel y permisos:** Básico, sin administrador. **Costo:** rápida (alrededor de 1 segundo). **Modo:** [Completo](modo-completo.md). **Ediciones:** Cliente y Técnico.

| Dato | Estado |
| --- | --- |
| No hay batería | OK |
| Conserva el 60 % o más | OK |
| Conserva menos del 60 % | Atención |
| La batería no dice su capacidad | Omitida |

Entre el 60 y el 79 % sale solo como consejo de prevención. Los límites son una decisión de CruzDiag.

## Límites

- Si hay dos baterías, se suman.
- Algunas baterías no dan estos datos, o los dan mal después de cambiarlas.
- La carga de ahora está en la [ficha del equipo](ficha-del-equipo.md).
- Falta probarla en un equipo portátil real: hasta ahora solo se ha probado con datos simulados y en un equipo sin batería.
