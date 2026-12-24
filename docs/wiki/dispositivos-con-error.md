# Dispositivos con error

- **Qué mide:** qué dispositivos marca Windows con un error, por ejemplo porque les falta el driver.
- **Cómo lo mide:** lee `Win32_PnPEntity`, los mismos datos que muestra el Administrador de dispositivos.
- **Por qué importa:** Windows no puede usar ese dispositivo, o solo usa una parte.
- **Nivel y permisos:** [Avanzado](nivel-avanzado.md), sin administrador. **Costo:** rápida (unos 2 segundos). **Ediciones:** Técnico, en "No hay internet", "No hay sonido" y en el diagnóstico general. En el Cliente, solo en [modo Completo](modo-completo.md).

| Dato | Estado |
| --- | --- |
| Ninguno con error | OK |
| Hay alguno con error | Atención |
| Windows no entregó los datos | Omitida |

- El **código 28** significa que falta el driver.
- Los desactivados por alguien (código 22) se cuentan aparte y no dan aviso.
- Los que no están conectados (45) o están listos para retirar (47) no cuentan.

## Privacidad

El nombre de un dispositivo puede llevar el de una persona, como "Audífonos de Ana". Por eso el [informe](informes.md) lleva su código y su modelo, pero no su nombre. La pantalla del Técnico muestra hasta 10, con su nombre, su código, y el fabricante y modelo (`VEN` y `DEV`, o `VID` y `PID`), que sirven para encontrar el driver. El número de serie y la dirección MAC no se guardan ni se muestran.

## Límites

- `ROOT` indica un dispositivo creado por un programa, no una pieza del equipo. Puede quedar después de desinstalarlo.
- Un driver viejo que funciona no sale aquí.
- CruzDiag no descarga ni instala drivers.
