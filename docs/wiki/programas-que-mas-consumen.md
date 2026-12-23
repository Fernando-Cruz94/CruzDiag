# Programas que más consumen

- **Qué mide:** los 5 programas que más memoria usan y los 5 que más procesador usan.
- **Cómo lo mide:** con la librería `psutil`. Mira los programas al empezar y al terminar el escaneo; la diferencia da el uso del procesador durante la revisión.
- **Por qué importa:** dice qué programa cerrar, actualizar o quitar cuando el equipo va lento.
- **Nivel y permisos:** Básico, sin administrador. **Costo:** rápida, menos de 2 segundos además de la revisión. **Edición:** solo Técnico.

Salen en `cruzdiag-tech scan slow-pc`, en `scan full` y en los Resultados de la [ventana del Técnico](ventana-del-tecnico.md). En la ventana, la lista de memoria sale si se revisó la memoria, y la de procesador, si se revisó el procesador.

Un navegador abre muchos procesos. Los que tienen el mismo nombre se suman y salen en una sola línea.

**Privacidad:** los nombres de los programas dicen qué usa la persona. Solo salen en pantalla: no van al informe, ni con `--save`, ni al registro.

## Límites

- Son cifras aproximadas y pueden no coincidir con el Administrador de tareas, que cuenta la memoria de otra manera.
- No cuenta a CruzDiag ni a los programas que terminaron durante la revisión.
- Los programas que Windows no deja leer no salen.
- Solo informa. No dice si un programa es peligroso ni lo cierra.
- Si la revisión se detiene, no salen.
