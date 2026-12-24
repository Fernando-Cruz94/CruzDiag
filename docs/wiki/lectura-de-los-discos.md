# Lectura de los discos

- **Qué mide:** si hay zonas de los discos internos que no se pueden leer.
- **Cómo lo mide:** abre cada disco solo para leer y lo recorre en bloques de 8 MB. Si un bloque falla, lo intenta otra vez, y solo cuenta si falla las dos.
- **Por qué importa:** una zona que no se lee puede ser un archivo perdido, y suele ir a más.
- **Nivel y permisos:** [Avanzado](nivel-avanzado.md), con administrador. **Costo:** lenta (unos 15 minutos, 30 como máximo). **Edición:** Técnico, en [modo Profundo](modo-profundo.md).

| Dato | Estado |
| --- | --- |
| Sin zonas dañadas | OK, y dice qué porcentaje se leyó |
| Alguna zona no se puede leer | Crítico |
| Algún disco no se pudo leer | Omitida, y dice cuántos se leyeron |
| La [salud de los discos](salud-de-los-discos.md) avisa de que uno va a fallar | Omitida: primero hay que copiar los datos |
| CruzDiag no se abrió como administrador | Omitida |

## Privacidad

Lee el disco como una superficie, sin saber qué archivo hay en cada parte. Lo leído pasa por la memoria y se borra con el bloque siguiente: no se mira, no se guarda y no se envía.

## Límites

- **Con un disco grande y lento no da tiempo a leerlo entero en 30 minutos.** Lo leído se reparte por todo el disco, y el resultado dice el porcentaje. Un problema en la parte que falta no se ve.
- Se detiene con 5 bloques dañados, para no forzar un disco que está fallando. Por eso dice "al menos".
- No prueba la escritura ni la velocidad.
- No lee discos externos ni memorias USB. En un RAID, lee el conjunto y no cada disco.
