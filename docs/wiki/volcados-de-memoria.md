# Volcados de pantallas azules

- **Qué mide:** cuántas pantallas azules dejaron un archivo en los últimos 30 días, y hace cuántos días fue la última.
- **Cómo lo mide:** mira la fecha de los archivos de `C:\Windows\Minidump` y de `C:\Windows\MEMORY.DMP`. **No los abre:** pueden tener cualquier cosa que estuviera en la memoria.
- **Por qué importa:** confirma por otro camino lo que dicen los [errores de Windows](errores-de-windows.md).
- **Nivel y permisos:** [Avanzado](nivel-avanzado.md). En algunos equipos necesita administrador; si es así, sale "Omitida". **Costo:** rápida (menos de 1 segundo). **Modo:** [Completo](modo-completo.md). **Ediciones:** Cliente y Técnico.

| Dato | Estado |
| --- | --- |
| Ninguno en el periodo | OK |
| Uno o más | Crítico |
| Windows no dejó mirar la carpeta | Omitida |

El archivo pequeño y el completo de un mismo fallo se cuentan una sola vez.

## Límites

- Un programa de limpieza puede haber borrado los archivos. Que no haya ninguno no prueba que no hubo pantallas azules.
- No dice la causa. Para eso está el código en [Informes de fallo de Windows](informes-de-fallo-de-windows.md).
