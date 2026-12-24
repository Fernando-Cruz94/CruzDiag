# Internet por IP

- **Qué mide:** si el equipo llega a internet sin usar nombres de páginas.
- **Cómo lo mide:** envía 4 pruebas con `ping` a 1.1.1.1 (Cloudflare). Si no hay respuestas, intenta una conexión normal (TCP, puerto 443) a 1.1.1.1 y a 8.8.8.8 (Google). Hace lo mismo si Windows no puede ejecutar `ping`.
- **Por qué importa:** separa un problema de conexión de un problema de DNS.
- **Nivel y permisos:** Básico, sin administrador. **Costo:** rápida (unos 4 segundos; hasta 12 si falla). **Ediciones:** Cliente y Técnico.

| Dato | Estado |
| --- | --- |
| 4 de 4 respuestas | OK |
| 1 a 3 de 4 respuestas | Atención |
| Conecta (esta red bloquea la prueba de ping) | OK |
| Conexión a internet confirmada por TCP. No se pudo ejecutar ping | OK |
| 0 de 4 respuestas | Crítico |
| No se pudo ejecutar ping y la conexión normal tampoco funcionó | Omitida |

**Límites:** 4 pruebas detectan un corte, pero no miden la calidad ni la velocidad de la conexión.

Son pocas pruebas. En el Técnico, la [estabilidad de la conexión](estabilidad-de-la-conexion.md) hace 60.
