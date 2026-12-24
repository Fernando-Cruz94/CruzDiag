# Causa raíz y problema principal

- **Qué hace:** de todo lo que falló, señala qué arreglar primero, dice por qué importa y cómo arreglarlo.
- **Por qué importa:** una falla suele provocar otras. Arreglar la primera evita perder tiempo con las demás.
- **Edición:** solo Técnico. El Cliente no ve la causa ni los pasos.
- **Nivel y permisos:** Básico, sin administrador. **Costo:** ninguno; usa los resultados del escaneo.

## Cómo la elige en "No hay internet"

1. La primera capa en "Crítico" es la causa.
2. Si después hay otra en "Crítico", sale como **consecuencia**. Ejemplo: el router no responde y por eso tampoco hay internet.
3. Si no hay ninguna en "Crítico", la causa es la primera en "Atención".
4. Si antes de la causa se omitió una revisión, avisa que el problema puede estar ahí.

## Cómo elige el problema principal del equipo

En "El equipo va lento", "Poco espacio en disco", "Programas que se cierran" y "No hay sonido" las revisiones se tratan como problemas separados. Por eso no se habla de causa y consecuencia:

1. El problema principal es el primero en "Crítico", en el orden del escaneo. Por ejemplo: salud de los discos (solo Avanzado), espacio en disco, memoria, procesador.
2. Si no hay ninguno en "Crítico", es el primero en "Atención".
3. Los demás salen en **"Otros problemas"**. Lo que solo está "A vigilar" va al final.
4. En "El equipo va lento", si Windows está en un disco mecánico, lo avisa aparte: no es una falla, pero explica la lentitud.

## Diagnóstico general y revisiones elegidas a mano

Solo en la [ventana del Técnico](ventana-del-tecnico.md). Se aplican las dos reglas a la vez:

1. La red da **una** sola causa, con sus consecuencias.
2. Cada revisión del equipo que falla es un problema aparte. Los [errores de Windows](errores-de-windows.md) dan uno por cada tipo que aparece.
3. Primero van los que están en "Crítico" y después los de "Atención", en el orden del escaneo. Dentro de cada grupo, los fallos de disco o de hardware van delante y lo que está "A vigilar" va al final. El primero es el principal.
4. Un sitio propio que no abre es un problema más, pero solo si la red está bien.

## Evidencia y confianza

Cada causa dice **qué se vio**: el resultado de la revisión y, en los errores de Windows, cuántas veces y hace cuántos días fue el primero y el último. Si dos revisiones ven el mismo problema, es una sola causa con dos evidencias.

| Confianza | Significa |
| --- | --- |
| Confirmado | Windows lo dice directamente, o lo dicen varias pruebas |
| Probable | Es lo que mejor explica lo que se vio |
| A vigilar | Fue una sola medida, o algo que también pasa en un equipo sano |

Sube un paso si pasó 3 veces o más, y otro si lo ven dos revisiones. En la red, baja a "A vigilar" si se omitió una revisión anterior.

Si hay un problema de disco o de hardware, las pantallas azules, los apagados, los fallos de programas y los daños de Windows dicen que **pueden venir** de ahí.

En los modos [Completo](modo-completo.md) y [Profundo](modo-profundo.md) hay además una conclusión y consejos de prevención.

## Causas y comandos

| Revisión | Causa | Comando que muestra |
| --- | --- | --- |
| Adaptador | Windows no lo encuentra | `devmgmt.msc` |
| Adaptador | Está desactivado | `ncpa.cpl` |
| Adaptador | No está conectado a ninguna red | `ncpa.cpl` |
| IP local | La red no dio una dirección | `ipconfig /renew` |
| IP local | No hay una dirección que sirva | `ipconfig /all` |
| Router | Windows no sabe cuál usar | `ipconfig /all` |
| Router | No responde | `ipconfig /all` |
| Router | Se pierden pruebas | `ping -n 20 ADDRESS` (con la dirección del router) |
| Internet por IP | Se corta antes de internet | `tracert -d 1.1.1.1` |
| Internet por IP | Se pierden pruebas | `ping -n 20 1.1.1.1` |
| DNS | Falla el de este equipo, y otro servidor sí responde | `ipconfig /all` |
| DNS | Ningún servidor responde | `nslookup www.microsoft.com` y el primer servidor para comparar |
| DNS | No funciona, y no se pudo comparar | `nslookup www.microsoft.com 1.1.1.1` |
| DNS | Responde a veces | `nslookup www.microsoft.com` |
| Web | La red pide entrar primero | `start http://www.msftconnecttest.com/redirect` |
| Web | Certificado no aceptado | `timedate.cpl` |
| Web | No abre ninguna página, o solo una | `curl.exe -I https://www.microsoft.com` |
| Salud de los discos | Un disco puede fallar pronto | `powershell -Command "Get-PhysicalDisk"` |
| Errores de Windows | Hay errores en un disco | `powershell -Command "Get-PhysicalDisk"` |
| Errores de Windows | Una pieza avisó de errores, o un disco se corta | `eventvwr.msc /c:System` |
| Errores de Windows | Hubo una pantalla azul o un apagado inesperado | `perfmon /rel` |
| Informes de fallo de Windows | Los gráficos dejaron de responder | `devmgmt.msc` |
| Tarjeta gráfica | No funciona con su propio driver | `devmgmt.msc` |
| Drivers | Hay alguno sin firma | `driverquery /si` |
| Actualizaciones fallidas | La misma falla una y otra vez | `start ms-settings:windowsupdate-history` |
| Salud de la batería | Está gastada | `powercfg /batteryreport` |
| Plan de energía | Windows está ahorrando energía | `powercfg.cpl` |
| Memoria reservada | Casi no queda | `SystemPropertiesPerformance` |
| Estabilidad | Windows ha sido inestable | `perfmon /rel` |
| Servicios esenciales | Uno está detenido o desactivado | `services.msc` |
| Dispositivos con error | Uno no funciona bien | `devmgmt.msc` |
| Actualizaciones | Windows no está al día | `start ms-settings:windowsupdate` |
| Antivirus | No hay ninguno activo, está en pausa o atrasado | `start windowsdefender://threat` |
| Firewall | Está desactivado o detenido, sin otro activo | `firewall.cpl` |
| BitLocker | La protección está suspendida | `control.exe /name Microsoft.BitLockerDriveEncryption` |
| TPM | Tiene un error | `tpm.msc` |
| Estabilidad de la conexión | Falla entre el equipo y el router | `netsh wlan show interfaces` |
| Estabilidad de la conexión | Falla después del router | `pathping -n 1.1.1.1` |
| Sistema de archivos | Una unidad tiene errores | `chkdsk C: /scan` (con la letra de la unidad) |
| Almacén de reparación | Está dañado | `DISM /Online /Cleanup-Image /RestoreHealth` |
| Almacén de reparación | No se puede reparar | `start ms-settings:recovery` |
| Archivos de Windows | Hay archivos dañados | `sfc /scannow` |
| Lectura de los discos | Hay zonas que no se leen | `powershell -Command "Get-PhysicalDisk"` |
| Reinicio pendiente | Windows espera un reinicio | `start ms-settings:windowsupdate` |
| Fallos de programas | El mismo programa falla 3 veces o más | `perfmon /rel` |
| Disco de Windows | Se queda sin espacio | `start ms-settings:storagesense` |
| Otros discos internos | Uno se queda sin espacio | `explorer.exe shell:MyComputerFolder` |
| Sitios propios | Hay internet, pero un sitio no abre | `curl.exe -I` y la dirección del sitio |
| Memoria | Está casi llena | `taskmgr` |
| Procesador | Está ocupado todo el tiempo | `taskmgr` |
| Servicio de audio | Está detenido o desactivado | `services.msc` |
| Salida de sonido | No hay ninguna activa | `mmsys.cpl` |
| Volumen | Está en silencio o a cero | `start ms-settings:sound` |

**CruzDiag nunca ejecuta estos comandos:** los muestra para que los copies. Casi todos solo leen o abren una ventana de Windows. `ipconfig /renew` pide otra dirección al router y corta la conexión un momento. `powercfg /batteryreport` crea un archivo con el historial de la batería. `DISM /RestoreHealth` y `sfc /scannow` **reparan** Windows, y `chkdsk /scan` puede corregir errores pequeños: la pantalla lo avisa antes del comando.

## Límites

- Es la causa más probable según las revisiones hechas, no una certeza.
- La terminal explica un problema cada vez y nombra los demás con su confianza. La ventana explica todos. Después de arreglar uno, revisa otra vez.
- Si el escaneo se detuvo, solo da una causa cuando hay algo en "Crítico".
- Si el router no responde y "Internet por IP" se omitió o no se eligió, no se culpa al router: se avisa que hay que revisar las dos.
- Sale en pantalla, no en el informe.
