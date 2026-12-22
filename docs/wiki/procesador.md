# Procesador

- **Qué mide:** cuánto trabaja el procesador, contando todos sus núcleos juntos.
- **Cómo lo mide:** con la librería `psutil`, durante 10 segundos, y da el promedio. Una sola lectura no serviría, porque el uso cambia a cada instante.
- **Por qué importa:** si el procesador está ocupado todo el tiempo, los programas tienen que esperar.
- **Nivel y permisos:** Básico, sin administrador. **Costo:** media (10 segundos). **Ediciones:** Cliente y Técnico.

| Uso promedio | Estado |
| --- | --- |
| Menos de 85 % | OK |
| De 85 % a menos de 95 % | Atención |
| 95 % o más | Crítico |

Los límites son una decisión de CruzDiag, no una norma de Microsoft. El Técnico puede cambiarlos en los [ajustes](ajustes.md).

## Límites

- Un uso alto es normal durante una tarea pesada, como exportar un video, instalar una actualización o jugar.
- Un programa que ocupa un solo núcleo puede ir lento aunque el promedio salga OK.
- El Administrador de tareas puede mostrar otra cifra: tiene en cuenta la velocidad del procesador y se actualiza cada segundo.
- No mide la temperatura ni dice qué programas lo usan.
