# Espacio en disco

- **Qué mide:** el espacio libre del disco de Windows y de los otros discos internos.
- **Cómo lo mide:** lee las cifras con `Get-CimInstance Win32_LogicalDisk`. Con `MSFT_Partition` y `MSFT_Disk` sabe cuáles son externos. No abre carpetas ni archivos.
- **Por qué importa:** sin espacio, Windows no puede actualizarse, los programas fallan y el equipo puede ir lento.
- **Nivel y permisos:** Básico, sin administrador. **Costo:** rápida (unos 2 segundos). **Ediciones:** Cliente y Técnico.

| Espacio libre | Estado |
| --- | --- |
| Por encima de alguno de los límites de Atención | OK |
| Menos de 10 % **y** menos de 50 GB | Atención |
| Menos de 5 % **y** menos de 10 GB | Crítico |

Hacen falta las dos condiciones porque en un disco de 2 TB el 5 % son 100 GB, que es espacio de sobra. Los límites son una decisión de CruzDiag, no una norma de Microsoft. El Técnico puede cambiarlos en los [ajustes](ajustes.md).

## Qué se muestra

- **Disco de Windows:** por ejemplo, "C: 120 GB libres de 465 GB (25 %)". Las cifras se redondean hacia abajo y usan los mismos GB que el Explorador de archivos.
- **Otros discos internos:** si hay varios, cuántos tienen poco espacio y los datos del que está peor.

La letra del disco se muestra. El nombre que le puso el usuario no se lee.

## Límites

- No cuenta los discos externos (USB, FireWire), las tarjetas SD ni los discos de red. El de Windows cuenta siempre.
- No cuenta otros discos de menos de 32 GB: suelen ser de recuperación y el fabricante los deja casi llenos.
- Un disco bloqueado con BitLocker no da su tamaño, así que no sale. Tampoco sale un disco con cifras imposibles, como tamaño 0 o más espacio libre que tamaño. Los demás se revisan igual; si es el de Windows, su revisión sale como "Omitida".
- Si Windows no dice cómo está conectado un disco, se cuenta como interno.
- No dice qué ocupa el espacio.
