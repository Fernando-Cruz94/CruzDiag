# Ventana del Técnico

- **Qué es:** la ventana de la edición Técnico, con menú lateral. Se abre con `cruzdiag-tech`, sin nada más. Los [comandos de la terminal](terminal.md) siguen funcionando igual.
- **Edición:** solo Técnico. El [.exe del Cliente](exe-del-cliente.md) no la lleva.
- **Nivel y permisos:** Básico, sin administrador, o [Avanzado](nivel-avanzado.md). No cambia nada en el equipo.

## Primer uso

Es el mismo aviso que ve el Cliente. Se acepta una sola vez por usuario de Windows, y vuelve a salir si una versión nueva cambia lo que dice. Hasta entonces, la ventana no lee nada del equipo.

## Inicio

| Parte | Qué muestra |
| --- | --- |
| Síntomas | Qué revisa cada uno, cuántas revisiones hace y cuánto tarda |
| Diagnóstico general | Todas las revisiones que ya existen, sin repetir ninguna. Las de red van al final, para que un fallo de red no impida las demás |
| Último informe | Síntoma, fecha y resultado del último informe guardado, con un enlace para abrirlo. El botón de arriba [abre el de un cliente](abrir-un-informe.md) |
| Este equipo | Nombre, usuario, sistema, memoria, disco de Windows y último reinicio, leídos como en la [ficha del equipo](ficha-del-equipo.md) |

"Este equipo" se lee una vez, al abrir la ventana, y tarda unos 2 segundos. No se actualiza sola.

## Nuevo escaneo

Hay dos formas de elegir qué se revisa:

- **Por síntoma:** a la derecha se marcan solas las revisiones que hará. Al pulsar un síntoma en Inicio, llega ya elegido.
- **A mano:** se marcan o desmarcan revisiones sueltas. El síntoma deja de estar elegido.

Las revisiones de **red** van en orden, porque cada una necesita las anteriores. Al elegir "DNS" se eligen también adaptador, dirección IP, router e internet. Al quitar "Router" se quitan las que van después. Sin esa regla, el escaneo podría culpar a la parte equivocada.

Junto al buscador se eligen el **modo**, Rápido, [Completo](modo-completo.md) o [Profundo](modo-profundo.md), y el **nivel**, Básico o [Avanzado](nivel-avanzado.md). Las revisiones de otro modo o nivel salen en la lista, pero no se pueden marcar.

Cada revisión muestra su nivel, su modo y su costo:

| Costo | Qué significa |
| --- | --- |
| Rápida | Termina en unos 4 segundos o menos |
| Media | Tarda unos 10 segundos, o bastante más en equipos lentos |
| Lenta | Tarda minutos. Solo en modo Profundo |

Arriba se ve siempre cuántas revisiones hay y el tiempo estimado. El **buscador** filtra síntomas y revisiones, sin distinguir mayúsculas ni acentos. Lo que ya estaba elegido sigue elegido aunque el filtro lo oculte.

## Escaneo en curso

A la izquierda, cada revisión con su estado: terminada, "Revisando…" o "En espera". A la derecha, el progreso, el tiempo restante y un **registro con la hora** de cada resultado. El registro no lleva datos personales. Si una revisión corrige a otra anterior, la línea dice "corregido".

- Si una revisión falla o tarda demasiado, sale como "Omitida" con su razón y el escaneo sigue.
- En las revisiones largas dice el porcentaje hecho y los minutos que faltan.
- **Cancelar** pide confirmación, y el escaneo sigue mientras tanto. Al detenerlo se conserva lo ya revisado, y el resultado dice que está incompleto.
- El menú se desactiva hasta que el escaneo termina o se detiene, para no dejar ninguno corriendo sin que se vea.

El escaneo usa los [límites](ajustes.md) de Atención y Crítico que haya elegido el Técnico.

## Resultados

Arriba, cuántas revisiones hay de cada estado; la suma es siempre el total. A la izquierda, todas las revisiones, con la del problema principal señalada. A la derecha, lo que hay que hacer:

| Parte | Qué muestra |
| --- | --- |
| Conclusión | Qué significa todo junto, en los modos [Completo](modo-completo.md) y [Profundo](modo-profundo.md) |
| Causa raíz o problema principal | Uno solo: su [confianza](causa-raiz.md#evidencia-y-confianza), qué se vio, por qué importa, los pasos para arreglarlo y un comando con el botón **Copiar**. CruzDiag no lo ejecuta |
| Otros problemas | Los demás, cerrados. Al pulsar uno se ven también su porqué, sus pasos y su comando |
| Otros servidores DNS | Si responden, solo cuando falla el [DNS](dns.md) del equipo |
| Tus sitios | Si abren los [sitios propios](sitios-de-prueba.md), cuando se revisó la navegación web |
| Programas que fallaron | Cuántas veces cada uno, si se revisaron los [fallos de programas](fallos-de-programas.md) |
| Servicios con un problema | Cuáles y si están detenidos o desactivados, si se revisaron los [servicios esenciales](servicios-esenciales.md) |
| Dispositivos con error | Su nombre, código y modelo, si se revisaron los [dispositivos](dispositivos-con-error.md) |
| Errores de Windows sin clasificar | Los 5 que más se repiten, si se revisaron los [errores de Windows](errores-de-windows.md) |
| Informes de fallo, actualizaciones, drivers y driver gráfico | Sus nombres o códigos, si se revisaron en modo Completo o Profundo |
| Para prevenir problemas | Consejos sobre lo que hoy no es un problema, en modo Completo o Profundo |
| Versión de la BIOS | Su fabricante y su versión, si se revisó la [BIOS](bios.md) |
| Programas que más usan | Los [5 primeros](programas-que-mas-consumen.md) de memoria y de procesador, si se revisó esa parte |
| Programas que arrancan con Windows | Sus nombres, si se revisaron los [programas de inicio](programas-de-inicio.md) |
| Registro del escaneo | La hora de cada resultado |

La [causa](causa-raiz.md) es la misma que da la terminal, porque las dos usan el mismo código. En el diagnóstico general hay una causa por problema: la red cuenta como uno solo, y cada revisión del equipo, como otro.

- Las fallas que vienen de la causa dicen **consecuencia**.
- **Sin problemas**, lo dice y sugiere qué hacer si el síntoma sigue.
- **Escaneo incompleto:** dice cuántas revisiones se hicieron y por qué se detuvo. Las que faltan dicen "No probada".
- Las revisiones aparecen al momento. La causa puede tardar unos segundos más si hay que preguntar a otros servidores DNS o abrir tus sitios.

**Privacidad:** los nombres de los programas abiertos y de inicio, dispositivos, drivers, sitios y servidores DNS solo salen en pantalla. Al informe van los [que ayudan a diagnosticar](informes.md#qué-lleva-el-informe-del-equipo), como los programas que fallaron. Al registro no va ninguno.

**Ver informe** abre el informe de ese escaneo.

## Ficha del equipo

La misma [ficha](ficha-del-equipo.md) que en la terminal. Se lee al entrar por primera vez, en unos 2 segundos, y dice qué parte está leyendo. Es una foto con su fecha: solo cambia al pulsar **Actualizar**.

En el [nivel Avanzado](nivel-avanzado.md), los [datos avanzados](ficha-del-equipo.md#qué-añade-el-nivel-avanzado) aparecen debajo poco a poco, en unos 15 segundos.

Las direcciones IP y MAC y el número de serie salen ocultos y no se leen hasta pulsar **Mostrar datos privados**. Se ocultan otra vez al pulsar el botón, al actualizar o al salir de la pantalla.

## Informes

Muestra el [documento](informes.md) elegido antes de guardarlo. Lo que se ve es lo mismo que se guarda.

| Parte | Qué hace |
| --- | --- |
| Documento | Informe del equipo, técnico, para el cliente, para una [IA](archivo-para-la-ia.md), o [antes y después](antes-y-despues.md) |
| Formato | Página web, Markdown o JSON, según el documento |
| Número de caso y notas | Van en el informe técnico y en el del cliente |
| Ocultar los nombres | Quita los del [equipo y el usuario](identidad-del-equipo.md) |
| Copiar resumen para el ticket | Copia un texto corto, listo para pegar |
| Guardar informe | Lo guarda y dice dónde. El informe del equipo se guarda una sola vez; los demás, cada vez que se pulsa |
| Abrir informe de un cliente… | [Abre el informe](abrir-un-informe.md) de otro equipo |
| Abrir carpeta de informes | Abre la carpeta, con lo recién guardado seleccionado. Si todavía no existe, la crea |
| Volver a los resultados | Vuelve a Resultados sin repetir el escaneo |

Si no se puede guardar, dice la razón y permite elegir otra carpeta. Si no hay ningún escaneo desde que se abrió el programa, ofrece hacer uno o abrir un informe.

## Ajustes

Idioma, tema, carpeta de informes, límites, servidores DNS y sitios de prueba. También permite llevar los ajustes a otro equipo y buscar versiones nuevas. Cada cambio se guarda al salir del campo o con `Enter`. Si un valor no sirve, el error sale junto al campo y no se guarda. Los detalles están en [Ajustes](ajustes.md).

## De dónde sale "Último informe"

Al guardar un informe en esta ventana o con `cruzdiag-tech scan --save`, CruzDiag anota en `%LOCALAPPDATA%\CruzDiag\last_report.json` el síntoma, la fecha, cuántos resultados hubo de cada tipo y dónde está el archivo, cuyo nombre puede llevar el del equipo y el del usuario. No copia el contenido y no se envía.

Si el informe se borró o se movió, Inicio dice que no hay informes.

## Idioma y tema

Se cambian en Ajustes, al momento y sin reiniciar. Los temas cambian solo los colores. Los dos son neutros, Oscuro casi negro y Claro gris muy claro, y el color se reserva para los estados, siempre con un texto y un icono. El idioma es el mismo que usa la terminal.

## Límites

- Desde Informes se puede volver a los resultados del último escaneo. Al empezar otro o cerrar la ventana, se pierden.
- Si Windows no deja copiar, lo avisa. El comando también se puede seleccionar con el ratón.
- El tiempo restante es una estimación. Cambia al terminar cada revisión, no cada segundo.
- Solo recuerda el último informe. Los anteriores siguen en la [carpeta de informes](ajustes.md).
- Los informes que guarda la ventana del Cliente no aparecen en Inicio.
- Si se abre desde una terminal, esa terminal queda ocupada hasta que se cierra la ventana. Con el [.exe](exe-del-tecnico.md), mira también sus límites.
