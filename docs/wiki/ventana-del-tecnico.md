# Ventana del Técnico

- **Qué es:** la ventana de la edición Técnico, con menú lateral. Se abre con `cruzdiag-tech`, sin nada más. Los [comandos de la terminal](terminal.md) siguen funcionando igual.
- **Edición:** solo Técnico. El [.exe del Cliente](exe-del-cliente.md) no la lleva.
- **Nivel y permisos:** Básico, sin administrador. No cambia nada en el equipo.

**Estado:** en construcción. Ya funcionan Primer uso, Inicio, y el idioma y el tema en Ajustes. Las demás pantallas dicen que no están listas y dan el comando de la terminal que hace lo mismo, si existe.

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

## De dónde sale "Último informe"

Al guardar un informe con `cruzdiag-tech scan --save`, CruzDiag anota en `%LOCALAPPDATA%\CruzDiag\last_report.json` el síntoma, la fecha, cuántos resultados hubo de cada tipo y dónde está el archivo. No copia el contenido y no se envía.

Si el informe se borró o se movió, Inicio dice que no hay informes.

## Idioma y tema

Se cambian en Ajustes, al momento y sin reiniciar. Los temas cambian solo los colores. El idioma es el mismo que usa la terminal.

## Límites

- Solo recuerda el último informe. Los anteriores siguen en la [carpeta de informes](ajustes.md).
- Los informes que guarda la ventana del Cliente no aparecen en Inicio.
- La terminal queda ocupada hasta que se cierra la ventana.
