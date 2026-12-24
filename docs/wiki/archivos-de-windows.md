# Archivos de Windows

- **Qué mide:** si algún archivo protegido de Windows está dañado o cambiado.
- **Cómo lo mide:** ejecuta `sfc /verifyonly`, que compara cada archivo con su copia y no repara.
- **Por qué importa:** un archivo dañado puede causar errores, programas que se cierran y actualizaciones que fallan.
- **Nivel y permisos:** [Avanzado](nivel-avanzado.md), con administrador. **Costo:** lenta (unos 4 minutos). **Edición:** Técnico, en [modo Profundo](modo-profundo.md).

| Dato | Estado |
| --- | --- |
| Todos están como deben | OK |
| Hay archivos dañados o cambiados | Atención |
| Sin archivos dañados, pero los datos para compararlos lo están | Atención: es un daño del [almacén](almacen-de-reparacion.md) |
| Windows tiene una reparación o actualización a medias | Omitida, con lo que hay que hacer |
| CruzDiag no se abrió como administrador | Omitida |

El resultado se reconoce por el número del mensaje de Windows, no por su texto, así que no depende del idioma.

## Límites

- No dice qué archivos son. Están en `C:\Windows\Logs\CBS\CBS.log`, en las líneas con `[SR]`.
- El comando que se muestra para copiar, `sfc /scannow`, **sí repara**. CruzDiag no lo ejecuta.
- Solo mira archivos de Windows, no los de los programas.
