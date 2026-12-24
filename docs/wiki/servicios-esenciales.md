# Servicios esenciales

- **Qué mide:** si funcionan 17 servicios que Windows necesita.
- **Cómo lo mide:** pregunta a Windows el estado y el tipo de inicio de cada uno. No los inicia, no los detiene ni los cambia.
- **Por qué importa:** sin ellos pueden fallar las actualizaciones, la red o los programas.
- **Nivel y permisos:** [Avanzado](nivel-avanzado.md), sin administrador. **Costo:** rápida (menos de 1 segundo). **Ediciones:** Técnico, en "Programas que se cierran" y en el diagnóstico general. En el Cliente, solo en [modo Completo](modo-completo.md).

| Dato | Estado |
| --- | --- |
| Todos bien | OK |
| Está detenido uno que siempre debe estar en marcha | Crítico |
| Está desactivado, o no existe, uno que Windows abre cuando hace falta | Atención |
| Windows no entregó los datos | Omitida |

- **Siempre en marcha:** `RpcSs`, `PlugPlay`, `Power`, `EventLog`, `ProfSvc`, `Schedule`, `Winmgmt`, `CryptSvc`, `nsi`, `Dhcp`, `Dnscache` y `LanmanWorkstation`.
- **Cuando hace falta:** `wuauserv`, `UsoSvc`, `BITS`, `TrustedInstaller` y `msiserver`. Es normal que estén detenidos.

El [informe](informes.md) lleva cuántos son, cuáles y si están detenidos o desactivados.

## Por qué una lista cerrada

En un equipo sano hay varios servicios automáticos detenidos, como los que actualizan Edge o Google. Avisar de todos daría falsas alarmas.

## Límites

- No revisa los servicios de otros programas.
- El [sonido](servicio-de-audio.md), el [antivirus](antivirus.md) y el [firewall](firewall.md) tienen su propia revisión.
- Una empresa puede desactivar alguno a propósito. Pregunta antes de cambiarlo.
- No dice por qué se detuvo.
