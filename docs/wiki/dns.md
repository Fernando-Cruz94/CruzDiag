# DNS

- **Qué mide:** si el equipo puede convertir nombres de páginas en direcciones.
- **Cómo lo mide:** pide a Windows dos nombres (`www.msftconnecttest.com` y `www.microsoft.com`) sin usar la memoria de búsquedas anteriores. Espera hasta 8 segundos.
- **Por qué importa:** con el DNS mal, las páginas no abren aunque haya internet.
- **Nivel y permisos:** Básico, sin administrador. **Costo:** rápida (hasta 8 segundos si falla). **Ediciones:** Cliente y Técnico.

| Dato | Estado |
| --- | --- |
| 2 de 2 nombres de prueba encontrados | OK |
| 1 de 2 | Atención |
| 0 de 2 | Crítico |

## Comparar con otros servidores (solo Técnico)

Si esta revisión no sale OK, `cruzdiag-tech scan` pregunta lo mismo a otros servidores: 1.1.1.1 (Cloudflare) y 8.8.8.8 (Google), o los que elijas en los [ajustes](ajustes.md). Usa la librería `dnspython` y tarda hasta unos 8 segundos si no responden.

| Los otros servidores | Causa que señala, si el DNS está en Crítico |
| --- | --- |
| Responde al menos uno | Falla el DNS de este equipo |
| No responde ninguno | Ningún servidor DNS responde: la red puede estar bloqueándolo |

Solo pregunta: no cambia el DNS de Windows. Los servidores no van al informe.

En una empresa es normal que los servidores de fuera estén bloqueados. Pon ahí la dirección del servidor DNS de la empresa.

**Límites:** usa los servidores configurados en Windows. Un navegador con DNS propio puede funcionar aunque esta revisión falle. Si hay varios servidores y uno responde, puede salir OK.
