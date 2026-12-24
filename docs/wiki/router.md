# Router

- **Qué mide:** si el router responde.
- **Cómo lo mide:** busca la ruta de salida con `Get-CimInstance MSFT_NetRoute` y envía 4 pruebas con `ping`.
- **Por qué importa:** el router es la puerta entre la red local e internet.
- **Nivel y permisos:** Básico, sin administrador. **Costo:** rápida (unos 4 segundos). **Ediciones:** Cliente y Técnico.

| Dato | Estado |
| --- | --- |
| 4 de 4 respuestas | OK |
| 1 a 3 de 4 respuestas | Atención |
| 0 respuestas y tampoco hay internet | Crítico |
| No responde a la prueba, pero internet funciona | OK |
| Conexión directa, sin router (algunas VPN y módems) | OK |
| No se encontró un router | Crítico |

Algunos routers ignoran el ping aunque funcionen. Por eso, con 0 respuestas se comprueba internet antes de culparlo.

**Límites:** con 0 respuestas y sin internet, el problema puede estar en el router o en la conexión hasta él.

Son pocas pruebas. En el Técnico, la [estabilidad de la conexión](estabilidad-de-la-conexion.md) hace 60.
