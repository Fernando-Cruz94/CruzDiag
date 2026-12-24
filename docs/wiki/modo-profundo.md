# Modo Profundo

- **Qué es:** el escaneo más completo. Además de lo del [modo Completo](modo-completo.md), lee los archivos de Windows, el sistema de archivos y los discos, y prueba la conexión durante un minuto.
- **Edición:** solo Técnico. [El .exe del Cliente](exe-del-cliente.md) no lo lleva.
- **Nivel y permisos:** cuatro de sus cinco revisiones son del [nivel Avanzado](nivel-avanzado.md) y necesitan administrador. Sin él salen como "Omitida".
- **Solo comprueba.** No repara nada.

## Cómo se elige

| Dónde | Cómo |
| --- | --- |
| Ventana | En Nuevo escaneo, junto al nivel. Se recuerda y sale al pie del menú |
| Terminal | `cruzdiag-tech scan full --mode deep --level advanced`, en una terminal abierta como administrador |

## Qué añade

| Revisión | Nivel | Tiempo normal | Síntomas |
| --- | --- | --- | --- |
| [Estabilidad de la conexión](estabilidad-de-la-conexion.md) | Básico | 1 min | Sin internet |
| [Sistema de archivos](sistema-de-archivos.md) | Avanzado | 1 a 2 min | Lento, Poco espacio, Programas que se cierran |
| [Almacén de reparación](almacen-de-reparacion.md) | Avanzado | 3 min | Lento, Programas que se cierran, Sin sonido |
| [Archivos de Windows](archivos-de-windows.md) | Avanzado | 4 min | Lento, Programas que se cierran, Sin sonido |
| [Lectura de los discos](lectura-de-los-discos.md) | Avanzado | 15 min, y 30 como máximo | Lento, Programas que se cierran |

Todas van en el **diagnóstico general** y se pueden elegir a mano. Se hacen al final, de la más corta a la más larga, para que al cancelar se conserve lo más posible.

El diagnóstico general tarda de 20 minutos a una hora, según el equipo. Cada herramienta de Windows tiene un máximo de 45 minutos: si lo pasa, sale "Tardó demasiado" y el escaneo sigue.

## Mientras trabaja

- Dice el **porcentaje** de la revisión en curso y cuántos minutos faltan. Con el primer 5 % hecho, el tiempo se calcula con el ritmo real del equipo.
- **Se puede cancelar** en cualquier momento y se conserva lo ya revisado.
- **El equipo no se duerme** por inactividad mientras dura una revisión larga. No cambia ningún ajuste de energía, y cerrar la tapa sí lo puede dormir.
- **Nada queda trabajando:** si se cancela o se cierra CruzDiag, aunque sea de golpe, Windows cierra también la herramienta que estaba usando. El servicio de Windows que ayuda a `sfc` puede tardar un momento en parar.
- El equipo puede responder lento. En una laptop, conecta el cargador.

## Qué ejecuta

Solo estos comandos, y siempre con las opciones que comprueban:

| Comando | Qué hace |
| --- | --- |
| `sfc /verifyonly` | Compara los archivos de Windows |
| `DISM /Online /English /Cleanup-Image /CheckHealth` | Pregunta si ya se sabe de algún daño |
| `DISM /Online /English /Cleanup-Image /ScanHealth` | Busca daños en el almacén |
| `chkdsk C:` | Revisa la unidad, sin ninguna opción |
| `ping` | Prueba la conexión |

Una prueba automática comprueba que en el código que se ejecuta no aparecen `/scannow`, `/RestoreHealth`, `/f`, `/r` ni `/scan`.

**Windows sí escribe sus propios registros** al usar estas herramientas, en `C:\Windows\Logs\CBS` y `C:\Windows\Logs\DISM`. `chkdsk` puede crear una copia temporal de la unidad (una instantánea), que Windows borra al terminar.

## Límites

- Un resultado sin problemas no garantiza que el equipo esté sano: no prueba la memoria, el procesador, el calor ni la fuente de energía.
- Si el almacén o los archivos están dañados, el mensaje "puede venir de este otro problema" indica cuándo hay un disco detrás.
