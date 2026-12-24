# Wiki de CruzDiag

Una página por revisión: qué mide, cómo, por qué importa y sus límites.

## No hay internet

Se revisa por capas, en este orden. Si una capa falla, las siguientes salen como **"No probada"**.

1. [Adaptador de red](adaptador-de-red.md)
2. [Dirección IP local](direccion-ip-local.md)
3. [Router](router.md)
4. [Internet por IP](internet-por-ip.md)
5. [DNS](dns.md)
6. [Navegación web](navegacion-web.md)

**Tiempo:** unos 11 segundos estimados. Si algo falla, tarda más porque hay que esperar las respuestas. Los datos de red se piden a Windows una sola vez por escaneo, aunque no responda (20 segundos como máximo).

**Privacidad:** las tres últimas capas contactan direcciones públicas de prueba de Cloudflare, Google y Microsoft. La edición Técnico contacta también los sitios y servidores DNS que se elijan. No envían datos del equipo, aunque esos servicios ven la dirección pública de la conexión, como al abrir cualquier página. La revisión solo empieza cuando el usuario la inicia.

## El equipo va lento

Son revisiones independientes: si una encuentra un problema, las demás se hacen igual.

1. [Espacio en disco](espacio-en-disco.md), solo el disco de Windows
2. [Tipo de disco](tipo-de-disco.md)
3. [Programas de inicio](programas-de-inicio.md)
4. [Reinicio pendiente](reinicio-pendiente.md)
5. [Memoria](memoria.md)
6. [Procesador](procesador.md)

En el [nivel Avanzado](nivel-avanzado.md) se añaden antes la [salud de los discos](salud-de-los-discos.md), los [errores de Windows](errores-de-windows.md) y el [antivirus](antivirus.md).

**Tiempo:** unos 12 segundos, casi todos para medir el procesador. No usa internet. En la ventana del Cliente no mira qué programas están abiertos; la edición Técnico [sí los muestra](programas-que-mas-consumen.md).

**Consejo:** haz la revisión mientras el equipo va lento. Si ya se recuperó, puede salir todo OK.

## Poco espacio en disco

Son revisiones independientes: si una encuentra un problema, las demás se hacen igual.

1. [Espacio en disco](espacio-en-disco.md): el disco de Windows y los otros discos internos
2. [Tipo de disco](tipo-de-disco.md)
3. [Archivos temporales](archivos-temporales.md)

**Tiempo:** unos 4 segundos, o hasta 20 más si hay muchos archivos temporales. No abre ni borra archivos y no usa internet.

## Programas que se cierran

Son revisiones independientes: si una encuentra un problema, las demás se hacen igual.

1. [Fallos de programas](fallos-de-programas.md) de los últimos 7 días, o 30 en modo Completo
2. [Espacio en disco](espacio-en-disco.md), solo el disco de Windows
3. [Memoria](memoria.md)

Sin memoria o sin espacio, los programas también se cierran. Por eso se miran las tres cosas.

**Tiempo:** unos 3 segundos. No usa internet.

## No hay sonido

Se revisa en este orden. Si falla el servicio, las otras dos salen como **"No probada"**. Si no hay salida, el volumen también.

1. [Servicio de audio](servicio-de-audio.md)
2. [Dispositivos de sonido](dispositivos-de-sonido.md)
3. [Volumen y silencio](volumen-y-silencio.md)

**Tiempo:** alrededor de 1 segundo. No reproduce ningún sonido y no usa internet.

## No lo sé

Solo en la edición Cliente. Hace **todas** las revisiones de esta página una vez: 18 en total. Las de red van al final, para que un fallo de red no impida las demás. Si la red falla, avisa de que el correo podría no salir.

**Tiempo:** unos 27 segundos. En el Técnico, su equivalente es el **diagnóstico general** de la [ventana](ventana-del-tecnico.md).

## Solo en el nivel Avanzado

Las elige el Técnico; el Cliente las hace en [modo Completo](modo-completo.md). El [nivel Avanzado](nivel-avanzado.md) dice en qué síntoma va cada una:

1. [Salud de los discos](salud-de-los-discos.md)
2. [Errores importantes de Windows](errores-de-windows.md)
3. [Servicios esenciales](servicios-esenciales.md)
4. [Dispositivos con error](dispositivos-con-error.md)
5. [Actualizaciones pendientes](actualizaciones-pendientes.md)
6. [Antivirus](antivirus.md)
7. [Firewall](firewall.md)
8. [Cifrado del disco (BitLocker)](bitlocker.md)
9. [TPM y Secure Boot](tpm-y-secure-boot.md)
10. [BIOS](bios.md)

## Solo en el modo Completo

En las dos ediciones. El [modo Completo](modo-completo.md) dice en qué síntoma va cada una:

1. [Informes de fallo de Windows](informes-de-fallo-de-windows.md)
2. [Volcados de pantallas azules](volcados-de-memoria.md)
3. [Actualizaciones fallidas](actualizaciones-fallidas.md)
4. [Drivers](drivers.md)
5. [Tarjeta gráfica](tarjeta-grafica.md)
6. [Estabilidad](estabilidad.md)
7. [Memoria reservada](memoria-reservada.md)
8. [Plan de energía](plan-de-energia.md)
9. [Salud de la batería](salud-de-la-bateria.md)

## Solo en el modo Profundo

Solo en la edición Técnico. El [modo Profundo](modo-profundo.md) dice cuánto tardan y en qué síntoma va cada una:

1. [Estabilidad de la conexión](estabilidad-de-la-conexion.md)
2. [Sistema de archivos](sistema-de-archivos.md)
3. [Almacén de reparación de Windows](almacen-de-reparacion.md)
4. [Archivos de Windows](archivos-de-windows.md)
5. [Lectura de los discos](lectura-de-los-discos.md)

## Estados

| Estado | Significa |
| --- | --- |
| OK | Funciona |
| Atención | Funciona, pero con algún problema o cerca del límite |
| Crítico | No funciona o está casi agotado |
| Omitida | No se pudo revisar; el informe dice la razón |
| No probada | Falló una revisión anterior de la que depende |

Razones de "Omitida":

- **Tardó demasiado:** la revisión pasó su tiempo máximo.
- **Windows no entregó los datos:** PowerShell está bloqueado o respondió algo que no se pudo leer.
- **Necesita abrir CruzDiag como administrador:** en el [nivel Avanzado](nivel-avanzado.md) o en el modo Completo.
- **Esta revisión falló dentro de CruzDiag:** es un error del programa, no del equipo. Queda guardado en un [informe de fallo](informes-de-fallo.md).

## Límites comunes de "No hay internet"

- Solo se comprueban conexiones IPv4. Una red que use únicamente IPv6 puede salir como Crítico aunque funcione.
- En una empresa que obliga a usar un proxy, "Internet por IP" puede fallar aunque el navegador funcione.

## El programa

- [Arquitectura](arquitectura.md): las piezas del programa y cómo se conectan
- [Descargar y abrir CruzDiag](descargar-y-abrir.md)
- [El .exe del Cliente](exe-del-cliente.md)
- [El .exe del Técnico](exe-del-tecnico.md) (solo Técnico)
- [Ventana del Técnico](ventana-del-tecnico.md) (solo Técnico)
- [Modo Completo](modo-completo.md)
- [Modo Profundo](modo-profundo.md) (solo Técnico)
- [Nivel Avanzado](nivel-avanzado.md)
- [Identidad del equipo](identidad-del-equipo.md)
- [Escaneo en la terminal](terminal.md)
- [Ficha del equipo](ficha-del-equipo.md) (solo Técnico)
- [Causa raíz y problema principal](causa-raiz.md) (solo Técnico)
- [Programas que más consumen](programas-que-mas-consumen.md) (solo Técnico)
- [Sitios de prueba propios](sitios-de-prueba.md) (solo Técnico)
- [Informes](informes.md)
- [Abrir el informe de un cliente](abrir-un-informe.md) (solo Técnico)
- [Archivo para la IA](archivo-para-la-ia.md) (solo Técnico)
- [Antes y después](antes-y-despues.md) (solo Técnico)
- [Ajustes](ajustes.md)
- [Informes de fallo](informes-de-fallo.md)
