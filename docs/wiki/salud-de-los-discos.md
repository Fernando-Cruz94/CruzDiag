# Salud de los discos

- **Qué mide:** si algún disco interno avisa de que va a fallar o está muy gastado (datos SMART).
- **Cómo lo mide:** lee `Get-PhysicalDisk`, `Get-StorageReliabilityCounter` y `MSStorageDriver_FailurePredictStatus`. No hace ninguna prueba al disco ni escribe en él.
- **Por qué importa:** un disco que avisa puede dejar de funcionar de golpe. Lo primero es copiar los archivos.
- **Nivel y permisos:** [Avanzado](nivel-avanzado.md), con administrador. **Costo:** rápida (unos 3 segundos). **Ediciones:** Técnico y, en [modo Completo](modo-completo.md), Cliente.

| Dato | Estado |
| --- | --- |
| Sin avisos | OK |
| Windows marca el disco con un aviso | Atención |
| Desgaste del 90 % o más de su vida prevista | Atención |
| El disco avisa de que va a fallar, o Windows lo marca como dañado | Crítico |
| Los discos no informan de su salud | Omitida |
| CruzDiag no se abrió como administrador | Omitida |

Hay un solo resultado para todos los discos: el peor. Si falla, es el problema principal aunque también falte espacio.

## Límites

- **OK no es una garantía.** Un disco puede fallar sin avisar antes. La copia de seguridad hace falta igual.
- No dice cuál de los discos es. El comando que se muestra da la salud de cada uno.
- Los discos externos no cuentan, salvo que avisen ellos mismos de que van a fallar.
- En máquinas virtuales y en RAID, los datos pueden faltar o ser los del controlador.
