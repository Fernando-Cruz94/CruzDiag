# Sistema de archivos

- **Qué mide:** si el índice que dice dónde está cada archivo tiene errores.
- **Cómo lo mide:** ejecuta `chkdsk` en cada unidad interna, sin ninguna opción. Así solo lee.
- **Por qué importa:** con errores se pueden perder archivos o pueden dejar de abrirse.
- **Nivel y permisos:** [Avanzado](nivel-avanzado.md), con administrador. **Costo:** lenta (1 a 2 minutos; mucho más en discos mecánicos). **Edición:** Técnico, en [modo Profundo](modo-profundo.md).

| Dato | Estado |
| --- | --- |
| Sin problemas en todas las unidades | OK |
| Alguna unidad tiene problemas | Atención |
| Sin problemas, pero alguna no se pudo revisar | Omitida, y dice cuántas se revisaron |
| CruzDiag no se abrió como administrador | Omitida |

El resultado se reconoce por el número del mensaje de Windows, no por su texto, así que no depende del idioma.

## Límites

- Con el equipo en uso, `chkdsk` ve a veces errores que no existen. Por eso la causa sale como "Probable" y el primer paso es confirmarla.
- Solo revisa unidades NTFS, FAT y exFAT. No revisa memorias USB, discos externos ni unidades bloqueadas por BitLocker.
- No busca zonas dañadas del disco: eso lo hace la [lectura de los discos](lectura-de-los-discos.md).
