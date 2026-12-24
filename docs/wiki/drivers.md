# Drivers

- **Qué mide:** cuántos drivers no tienen firma y cuántos tienen más de 5 años.
- **Cómo lo mide:** pregunta a Windows por `Win32_PnPSignedDriver`. **CruzDiag no descarga ni instala drivers.**
- **Por qué importa:** un driver sin firma puede causar pantallas azules, y algunos programas maliciosos los usan.
- **Nivel y permisos:** [Avanzado](nivel-avanzado.md), sin administrador. **Costo:** media (de 2 a 5 segundos). **Modo:** [Completo](modo-completo.md). **Ediciones:** Cliente y Técnico.

| Dato | Estado |
| --- | --- |
| Todos tienen firma | OK |
| Alguno no tiene firma | Atención |
| Windows no entregó los datos | Omitida |

**Un driver antiguo no es un problema.** Muchos funcionan bien durante años. Por eso solo sale como consejo, en la parte de prevención del Técnico.

Los antiguos se buscan entre pantalla, red, sonido, discos, Bluetooth y USB. No se cuentan los del propio Windows ni los que tienen una fecha falsa: Intel, por ejemplo, usa 1968.

**Privacidad:** los nombres de los dispositivos solo salen en la pantalla del Técnico, 10 como máximo.

## Límites

- La fecha la pone el fabricante y no siempre es la real.
- No sabe si existe una versión más nueva. Hay que mirarlo en la página del fabricante del equipo.
- Un dispositivo **sin** driver sale en [Dispositivos con error](dispositivos-con-error.md).
