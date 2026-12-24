# Almacén de reparación de Windows

- **Qué mide:** si están sanas las copias que Windows guarda para actualizarse y repararse.
- **Cómo lo mide:** primero `DISM /CheckHealth`, que dice en segundos si ya se conoce un daño. Si no, `DISM /ScanHealth`, que lo busca a fondo.
- **Por qué importa:** con el almacén dañado, las actualizaciones fallan y `sfc` no puede reparar.
- **Nivel y permisos:** [Avanzado](nivel-avanzado.md), con administrador. **Costo:** lenta (unos 3 minutos). **Edición:** Técnico, en [modo Profundo](modo-profundo.md).

| Dato | Estado |
| --- | --- |
| Sin daños | OK |
| Dañado, y se puede reparar | Atención |
| Dañado, y no se puede reparar | Crítico |
| CruzDiag no se abrió como administrador | Omitida |

Si no se puede reparar, la conclusión dice que quizá haya que reinstalar Windows conservando los archivos.

## Límites

- No usa internet ni descarga nada.
- El comando que se muestra para copiar, `DISM /Online /Cleanup-Image /RestoreHealth`, **sí repara** y necesita internet. CruzDiag no lo ejecuta.
