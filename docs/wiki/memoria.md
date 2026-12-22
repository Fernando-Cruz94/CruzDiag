# Memoria

- **Qué mide:** qué parte de la memoria RAM está en uso en ese momento.
- **Cómo lo mide:** con la librería `psutil`, que lee el total y la memoria disponible de Windows.
- **Por qué importa:** cuando casi no queda memoria, Windows usa el disco en su lugar, que es mucho más lento.
- **Nivel y permisos:** Básico, sin administrador. **Costo:** rápida. **Ediciones:** Cliente y Técnico.

| Memoria en uso | Estado |
| --- | --- |
| Menos de 85 % | OK |
| De 85 % a menos de 95 % | Atención |
| 95 % o más | Crítico |

Los límites son una decisión de CruzDiag, no una norma de Microsoft. El Técnico puede cambiarlos en los [ajustes](ajustes.md).

## Límites

- Es una foto del momento, no un promedio.
- La memoria que Windows guarda como caché cuenta como libre, porque la entrega cuando un programa la pide.
- No dice qué programas la usan.
- No busca fallos físicos en la memoria.
