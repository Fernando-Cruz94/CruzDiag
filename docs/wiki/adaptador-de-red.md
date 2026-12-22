# Adaptador de red

- **Qué mide:** si el equipo está conectado a una red por Wi-Fi o por cable.
- **Cómo lo mide:** lee los adaptadores con `Get-CimInstance MSFT_NetAdapter`. Los virtuales solo cuentan si el tráfico sale por ellos (VPN, Hyper-V).
- **Por qué importa:** sin conexión a una red, nada de lo que sigue puede funcionar.
- **Nivel y permisos:** Básico, sin administrador. **Costo:** rápida (unos 2 segundos). **Ediciones:** Cliente y Técnico.

| Dato | Estado |
| --- | --- |
| Wi-Fi conectado, Cable de red conectado o Conectado | OK |
| Sin conexión a ninguna red | Crítico |
| Desactivado en Windows | Crítico |
| No se encontró un adaptador de red | Crítico |

**Límites:** no mide la señal del Wi-Fi ni distingue entre Wi-Fi apagado y Wi-Fi sin elegir red.
