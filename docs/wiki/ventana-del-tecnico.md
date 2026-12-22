# Ventana del Técnico

- **Qué es:** la ventana de la edición Técnico, con menú lateral. Se abre con `cruzdiag-tech`, sin nada más. Los [comandos de la terminal](terminal.md) siguen funcionando igual.
- **Edición:** solo Técnico. El [.exe del Cliente](exe-del-cliente.md) no la lleva.
- **Nivel y permisos:** Básico, sin administrador. No cambia nada en el equipo.

**Estado:** en construcción. Ya funcionan Primer uso, Inicio, Nuevo escaneo, Escaneo en curso, Resultados, y el idioma y el tema en Ajustes. Ficha del equipo e Informes dan el comando de la terminal que hace lo mismo.

## Primer uso

Es el mismo aviso que ve el Cliente. Se acepta una sola vez por usuario de Windows. Hasta entonces, la ventana no lee nada del equipo.

## Inicio

| Parte | Qué muestra |
| --- | --- |
| Síntomas | Qué revisa cada uno, cuántas revisiones hace y cuánto tarda |
| Diagnóstico completo | Todas las revisiones que ya existen, sin repetir ninguna. Las de red van al final, para que un fallo de red no impida las demás |
| Último informe | Síntoma, fecha y resultado del último informe guardado, con un enlace para abrirlo |
| Este equipo | Sistema, memoria, disco de Windows y último reinicio, leídos como en la [ficha del equipo](ficha-del-equipo.md) |

"Programas que se cierran" y "No hay sonido" salen como **Todavía no disponible**: no se ofrecen con datos de ejemplo.

"Este equipo" se lee una vez, al abrir la ventana, y tarda unos 2 segundos. No se actualiza sola. El nombre del equipo sale como **[oculto]** y ni siquiera se lee.

## Nuevo escaneo

Hay dos formas de elegir qué se revisa:

- **Por síntoma:** a la derecha se marcan solas las revisiones que hará. Al pulsar un síntoma en Inicio, llega ya elegido.
- **A mano:** se marcan o desmarcan revisiones sueltas. El síntoma deja de estar elegido.

Las revisiones de **red** van en orden, porque cada una necesita las anteriores. Al elegir "DNS" se eligen también adaptador, dirección IP, router e internet. Al quitar "Router" se quitan las que van después. Sin esa regla, el escaneo podría culpar a la parte equivocada.

Cada revisión muestra su nivel y su costo:

| Costo | Qué significa |
| --- | --- |
| Rápida | Termina en unos 4 segundos o menos |
| Media | Tarda unos 10 segundos, o puede llegar a 20 en algunos equipos |
| Lenta | Tarda más. Hoy no hay ninguna |

Arriba se ve siempre cuántas revisiones hay y el tiempo estimado. El **buscador** filtra síntomas y revisiones, sin distinguir mayúsculas ni acentos. Lo que ya estaba elegido sigue elegido aunque el filtro lo oculte.

## Escaneo en curso

A la izquierda, cada revisión con su estado: terminada, "Revisando…" o "En espera". A la derecha, el progreso, el tiempo restante y un **registro con la hora** de cada resultado. El registro no lleva datos personales. Si una revisión corrige a otra anterior, la línea dice "corregido".

- Si una revisión falla o tarda demasiado, sale como "Omitida" con su razón y el escaneo sigue.
- **Cancelar** pide confirmación, y el escaneo sigue mientras tanto. Al detenerlo se conserva lo ya revisado, y el resultado dice que está incompleto.
- El menú se desactiva hasta que el escaneo termina o se detiene, para no dejar ninguno corriendo sin que se vea.

El escaneo usa los [límites](ajustes.md) de Atención y Crítico que haya elegido el Técnico.

## Resultados

Arriba, cuántas revisiones hay de cada estado; la suma es siempre el total. A la izquierda, todas las revisiones, con la del problema principal señalada. A la derecha, lo que hay que hacer:

| Parte | Qué muestra |
| --- | --- |
| Causa raíz o problema principal | Uno solo: por qué importa, los pasos para arreglarlo y un comando con el botón **Copiar**. CruzDiag no lo ejecuta |
| Otros problemas | Los demás, cerrados. Al pulsar uno se ven también su porqué, sus pasos y su comando |
| Otros servidores DNS | Si responden, solo cuando falla el [DNS](dns.md) del equipo |
| Tus sitios | Si abren los [sitios propios](sitios-de-prueba.md), cuando se revisó la navegación web |
| Programas que más usan | Los [5 primeros](programas-que-mas-consumen.md) de memoria y de procesador, si se revisó esa parte |
| Programas que arrancan con Windows | Sus nombres, si se revisaron los [programas de inicio](programas-de-inicio.md) |
| Registro del escaneo | La hora de cada resultado |

La [causa](causa-raiz.md) es la misma que da la terminal, porque las dos usan el mismo código. En el diagnóstico completo hay una causa por problema: la red cuenta como uno solo, y cada revisión del equipo, como otro.

- Las fallas que vienen de la causa dicen **consecuencia**.
- **Sin problemas**, lo dice y sugiere qué hacer si el síntoma sigue.
- **Escaneo incompleto:** dice cuántas revisiones se hicieron y por qué se detuvo. Las que faltan dicen "No probada".
- Las revisiones aparecen al momento. La causa puede tardar unos segundos más si hay que preguntar a otros servidores DNS o abrir tus sitios.

**Privacidad:** los nombres de programas, sitios y servidores solo salen en pantalla. No van al informe ni al registro.

## De dónde sale "Último informe"

Al guardar un informe con `cruzdiag-tech scan --save`, CruzDiag anota en `%LOCALAPPDATA%\CruzDiag\last_report.json` el síntoma, la fecha, cuántos resultados hubo de cada tipo y dónde está el archivo. No copia el contenido y no se envía.

Si el informe se borró o se movió, Inicio dice que no hay informes.

## Idioma y tema

Se cambian en Ajustes, al momento y sin reiniciar. Los temas cambian solo los colores. El idioma es el mismo que usa la terminal.

## Límites

- Al salir de Resultados no se puede volver a ese escaneo; hay que repetirlo.
- Si Windows no deja copiar, lo avisa. El comando también se puede seleccionar con el ratón.
- La ventana del Técnico todavía no guarda informes; la terminal sí, con `--save`.
- El tiempo restante es una estimación. Cambia al terminar cada revisión, no cada segundo.
- Solo recuerda el último informe. Los anteriores siguen en la [carpeta de informes](ajustes.md).
- Los informes que guarda la ventana del Cliente no aparecen en Inicio.
- La terminal queda ocupada hasta que se cierra la ventana.
