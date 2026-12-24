# Cifrado del disco (BitLocker)

- **Qué mide:** cuántas unidades están protegidas con BitLocker.
- **Cómo lo mide:** lee el mismo dato que usa el Explorador de archivos para dibujar el candado. No cifra, no descifra y no lee la clave.
- **Por qué importa:** si roban el equipo, el cifrado evita que lean los archivos. También conviene saberlo antes de una reparación, porque puede hacer falta la clave de recuperación.
- **Nivel y permisos:** [Avanzado](nivel-avanzado.md), sin administrador. **Costo:** rápida (de 1 a 2 segundos). **Ediciones:** Técnico, en el diagnóstico general. En el Cliente, solo en [modo Completo](modo-completo.md).

| Dato | Estado |
| --- | --- |
| Protegidas o sin proteger | OK, solo es información |
| Alguna tiene la protección **suspendida** | Atención |
| Windows no entregó los datos de ninguna | Omitida |

- **Protegidas:** activado, cifrándose ahora o bloqueada.
- **Sin proteger:** desactivado, descifrándose, a la espera de activación o que no se puede cifrar.
- **Suspendida:** el disco está cifrado, pero su clave está a la vista. Windows lo hace a propósito durante una actualización.

## Límites

- No dice qué letra tiene cada unidad ni dónde está guardada la clave de recuperación.
- Solo cuenta las unidades fijas, no las memorias USB. Un disco externo puede contar como fijo.
- No reconoce otros programas de cifrado.
