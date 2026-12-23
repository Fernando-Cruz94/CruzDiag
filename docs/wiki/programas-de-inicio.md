# Programas de inicio

- **Qué mide:** cuántos programas arrancan con Windows.
- **Cómo lo mide:** lee del registro las claves `Run`, las carpetas de Inicio y las aplicaciones de la Tienda. Descarta los que están desactivados en el Administrador de tareas.
- **Por qué importa:** cuantos más arrancan, más tarda el equipo en estar listo y más memoria usa.
- **Nivel y permisos:** Básico, sin administrador. **Costo:** rápida. **Ediciones:** Cliente y Técnico, en "El equipo va lento".

| Dato | Estado |
| --- | --- |
| Activados: el número | OK: solo informa |
| Windows no dejó leer el registro o una carpeta de Inicio | Omitida |

No hay un límite de Atención porque depende del equipo: ocho programas pueden ser normales en uno potente y demasiados en uno viejo.

**Privacidad:** el informe y la ventana del Cliente solo llevan el número. Los nombres salen únicamente en la pantalla del Técnico, con `cruzdiag-tech scan slow-pc` o `scan full` y en los Resultados de su [ventana](ventana-del-tecnico.md).

La lista se lee una sola vez, durante el escaneo, así que los nombres y el número siempre coinciden.

## Límites

- No cuenta los servicios de Windows ni las tareas programadas, que también pueden arrancar programas.
- El nombre es el que cada programa escribió en Windows, y a veces no es el que conoce la persona.
- El número puede no coincidir exactamente con el del Administrador de tareas.
- Solo mira la cuenta con la que se abrió CruzDiag y lo que es común a todas.
- No desactiva nada.
