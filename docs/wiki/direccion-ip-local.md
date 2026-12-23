# Dirección IP local

- **Qué mide:** si la red le dio una dirección al equipo.
- **Cómo lo mide:** lee las direcciones con `Get-CimInstance MSFT_NetIPAddress`. Si hay una ruta de salida, solo cuenta el adaptador que la usa; si no, todos los conectados.
- **Por qué importa:** sin dirección, el equipo no puede hablar con el router.
- **Nivel y permisos:** Básico, sin administrador. **Costo:** rápida. **Ediciones:** Cliente y Técnico.

| Dato | Estado |
| --- | --- |
| Asignada [oculta] | OK |
| La red no dio una dirección | Crítico |
| Sin dirección | Crítico |

"La red no dio una dirección" significa que Windows se puso una que empieza por 169.254, porque el router no respondió.

**Límites:** no comprueba si una dirección puesta a mano es correcta para esa red. La dirección nunca se guarda en el resultado.
