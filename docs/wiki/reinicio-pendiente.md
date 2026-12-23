# Reinicio pendiente

- **Qué mide:** si Windows espera un reinicio para terminar una actualización.
- **Cómo lo mide:** mira si existen dos claves del registro de Windows, `RebootPending` y `RebootRequired`. Windows las crea cuando hace falta reiniciar y las quita después.
- **Por qué importa:** hasta entonces hay una actualización a medias, y el equipo puede ir lento o fallar.
- **Nivel y permisos:** Básico, sin administrador. **Costo:** rápida (menos de 1 segundo). **Ediciones:** Cliente y Técnico, en "El equipo va lento" y "No lo sé", y en el diagnóstico completo del Técnico.

| Dato | Estado |
| --- | --- |
| Ninguno | OK |
| Windows espera un reinicio | Atención |
| Windows no entregó los datos | Omitida |

CruzDiag nunca reinicia el equipo.

## Límites

- Windows guarda también una lista de archivos por cambiar en el próximo inicio (`PendingFileRenameOperations`). No se usa, porque muchos programas la llenan en equipos donde no falta nada.
- No ve los reinicios que pide un programa que no es de Windows.
