# BIOS

- **Qué mide:** la fecha y la versión de la BIOS (también llamada UEFI o firmware).
- **Cómo lo mide:** lee lo que Windows apunta en el registro al arrancar. No la actualiza ni la cambia.
- **Por qué importa:** sirve para compararla con la más nueva en la página del fabricante.
- **Nivel y permisos:** [Avanzado](nivel-avanzado.md), sin administrador. **Costo:** rápida (menos de 1 segundo). **Ediciones:** Técnico, en el diagnóstico general. En el Cliente, solo en [modo Completo](modo-completo.md).

| Dato | Estado |
| --- | --- |
| Fecha conocida o desconocida | OK, solo es información |
| Windows no entregó los datos | Omitida |

La fecha, el fabricante de la BIOS y la versión salen en el [informe](informes.md) y en la pantalla del Técnico.

## Límites

- **Que sea antigua no es una falla.** CruzDiag no sabe cuál es la más nueva, porque no se conecta para buscarla.
- Algunas máquinas virtuales y equipos muy viejos no dan la fecha, o dan una falsa.
