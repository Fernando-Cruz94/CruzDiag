# Ficha del equipo

- **Qué es:** una foto de cómo es el equipo en este momento. No es un monitor: para actualizarla, pulsa **Actualizar** en la [ventana](ventana-del-tecnico.md) o ejecuta el comando otra vez.
- **Por qué importa:** antes de dar soporte conviene saber qué Windows, qué modelo y cuánta memoria tiene el equipo.
- **Nivel y permisos:** Básico, sin administrador. **Costo:** rápida (unos 2 segundos). **Edición:** solo Técnico.

| Comando | Qué hace |
| --- | --- |
| `cruzdiag-tech device` | Muestra la ficha con los datos privados ocultos |
| `cruzdiag-tech device --show-personal` | Muestra también los datos privados |

## Qué muestra y de dónde sale

| Dato | De dónde sale |
| --- | --- |
| Nombre del equipo y usuario | Como en [Identidad del equipo](identidad-del-equipo.md) |
| Sistema, versión y compilación | `Win32_OperatingSystem` y el registro |
| Fabricante y modelo | `Win32_ComputerSystem`. En un equipo armado por piezas, la placa base (`Win32_BaseBoard`) |
| Procesador, núcleos e hilos | `Win32_Processor` |
| Memoria | `psutil`, con los límites de [Memoria](memoria.md) |
| Discos internos | Como en [Espacio en disco](espacio-en-disco.md) y [Tipo de disco](tipo-de-disco.md) |
| Último reinicio | `psutil` |
| Adaptadores de red y si están conectados | `MSFT_NetAdapter` |
| Batería | `psutil` |
| Resolución de cada pantalla | La función `EnumDisplaySettings` de Windows |
| Fecha, hora y zona horaria | El reloj y el registro |

Solo la memoria y el espacio en disco llevan estado (OK, Atención o Crítico). Lo que no se pudo leer sale como **Omitida**, con su razón. Lo que el equipo no tiene, como la batería en uno de escritorio, sale como **No tiene**.

## Datos privados

Las direcciones IP y MAC y el número de serie salen como **[oculto]**. CruzDiag ni siquiera los pide para la ficha hasta que se usa `--show-personal` o el botón **Mostrar datos privados** de la ventana.

La ficha solo sale en pantalla: no se guarda en el informe ni en el registro, y no se envía.

## Límites

- "Apagar" con el inicio rápido de Windows no cuenta como reinicio. Por eso el último reinicio puede ser de hace muchos días aunque el equipo se apague cada noche.
- La hora se muestra, pero no se compara con la de internet.
- No salen los discos externos ni los adaptadores virtuales (VPN, máquinas virtuales).
- La IP y la MAC son las del adaptador con salida a la red. Si ninguno la tiene, salen las de todos los que tienen dirección.
- El usuario es quien inició la sesión de Windows, aunque CruzDiag se abra con el permiso de otra cuenta.
