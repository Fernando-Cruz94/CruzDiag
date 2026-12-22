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

**Límites:** usa los servidores configurados en Windows. Un navegador con DNS propio puede funcionar aunque esta revisión falle. Si hay varios servidores y uno responde, puede salir OK.
