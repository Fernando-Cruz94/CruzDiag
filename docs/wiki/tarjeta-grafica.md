# Tarjeta gráfica

- **Qué mide:** si cada tarjeta gráfica funciona con su propio driver, y qué edad tiene ese driver.
- **Cómo lo mide:** pregunta a Windows por `Win32_VideoController`.
- **Por qué importa:** con el driver básico de Windows hay imagen, pero los juegos, el video y varias pantallas van lentos o fallan.
- **Nivel y permisos:** Básico, sin administrador. **Costo:** rápida (menos de 1 segundo). **Modo:** [Completo](modo-completo.md). **Ediciones:** Cliente y Técnico.

| Dato | Estado |
| --- | --- |
| Funciona | OK |
| No hay tarjeta gráfica, o está desactivada a propósito | OK |
| Windows le puso un error | Atención |
| Usa el driver básico de Windows | Atención |
| Windows no entregó los datos | Omitida |

Un driver de 2 años o más sale solo como consejo de prevención. El nombre y la versión salen en la pantalla del Técnico.

## Límites

- No mide la temperatura ni la velocidad de la tarjeta.
- Los fallos de la tarjeta mientras se usa salen en [Informes de fallo de Windows](informes-de-fallo-de-windows.md).
- En una máquina virtual es normal que use un driver básico.
