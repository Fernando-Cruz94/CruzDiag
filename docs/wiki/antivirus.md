# Antivirus

- **Qué mide:** si hay un antivirus activo, si protege en tiempo real y si está al día.
- **Cómo lo mide:** pregunta a Windows qué antivirus tiene registrados y en qué estado están. Si es Microsoft Defender, le pide sus propios datos. No analiza archivos ni cambia nada.
- **Por qué importa:** sin él, un virus puede entrar sin que nadie lo note.
- **Nivel y permisos:** [Avanzado](nivel-avanzado.md), sin administrador. **Costo:** rápida (de 1 a 3 segundos). **Ediciones:** Técnico, en "No hay internet", "El equipo va lento" y el diagnóstico general. En el Cliente, solo en [modo Completo](modo-completo.md).

| Dato | Estado |
| --- | --- |
| Defender activo, con definiciones de hace 7 días o menos | OK |
| Hay un antivirus de otro fabricante activo y al día | OK |
| Las definiciones de Defender tienen más de 7 días, o el otro antivirus dice que están atrasadas | Atención |
| La protección en tiempo real de Defender está desactivada | Atención |
| No hay ninguno activo, o está en pausa o caducado | Atención |
| Windows no entregó los datos | Omitida |

## Límites

- No busca virus. Un OK no significa que el equipo esté limpio.
- De un antivirus de otro fabricante solo se sabe lo que él mismo le dice a Windows. No da los días de sus definiciones.
- Microsoft no explica con detalle ese dato. Con Defender se comprobó en un equipo real; con otros antivirus, solo con datos inventados.
- Windows Server no tiene esa lista: allí solo se mira Defender.
- No dice el nombre del antivirus.
