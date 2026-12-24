# Memoria reservada

- **Qué mide:** cuánta memoria han reservado los programas y cuánta pueden reservar en total. El total es la memoria física más el archivo de paginación.
- **Cómo lo mide:** con `GetPerformanceInfo` de Windows. Solo lee totales, nunca qué programas hay abiertos.
- **Por qué importa:** cuando se acaba, los programas se cierran solos, aunque parezca que queda [memoria](memoria.md) libre.
- **Nivel y permisos:** Básico, sin administrador. **Costo:** rápida (menos de 1 segundo). **Modo:** [Completo](modo-completo.md). **Ediciones:** Cliente y Técnico.

| Dato | Estado |
| --- | --- |
| Menos del 85 % del límite | OK |
| 85 % o más | Atención |
| Windows no entregó los datos | Omitida |

No hay estado Crítico, porque Windows puede agrandar su archivo de paginación. El Técnico cambia el 85 % con el límite de memoria de sus [ajustes](ajustes.md).

## Límites

- Es una foto del momento. Conviene revisar mientras el equipo falla.
- El Administrador de tareas la llama "Confirmada".
