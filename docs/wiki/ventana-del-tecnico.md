# Ventana del Técnico

- **Qué es:** la ventana de la edición Técnico, con menú lateral. Se abre con `cruzdiag-tech`, sin nada más. Los [comandos de la terminal](terminal.md) siguen funcionando igual.
- **Edición:** solo Técnico. El [.exe del Cliente](exe-del-cliente.md) no la lleva.
- **Nivel y permisos:** Básico, sin administrador. No cambia nada en el equipo.

**Estado:** en construcción. Ya funcionan Primer uso, Inicio, Nuevo escaneo, Escaneo en curso, y el idioma y el tema en Ajustes. Resultados muestra cada revisión, pero todavía no la causa ni los pasos para arreglarla. Ficha del equipo e Informes dan el comando de la terminal que hace lo mismo.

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

## De dónde sale "Último informe"

Al guardar un informe con `cruzdiag-tech scan --save`, CruzDiag anota en `%LOCALAPPDATA%\CruzDiag\last_report.json` el síntoma, la fecha, cuántos resultados hubo de cada tipo y dónde está el archivo. No copia el contenido y no se envía.

Si el informe se borró o se movió, Inicio dice que no hay informes.

## Idioma y tema

Se cambian en Ajustes, al momento y sin reiniciar. Los temas cambian solo los colores. El idioma es el mismo que usa la terminal.

## Límites

- Los [sitios propios](sitios-de-prueba.md), la comparación de DNS y los programas que más consumen todavía salen solo en la terminal.
- La ventana del Técnico todavía no guarda informes; la terminal sí, con `--save`.
- El tiempo restante es una estimación. Cambia al terminar cada revisión, no cada segundo.
- Solo recuerda el último informe. Los anteriores siguen en la [carpeta de informes](ajustes.md).
- Los informes que guarda la ventana del Cliente no aparecen en Inicio.
- La terminal queda ocupada hasta que se cierra la ventana.
