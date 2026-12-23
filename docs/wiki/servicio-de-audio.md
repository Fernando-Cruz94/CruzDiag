# Servicio de audio

- **Qué mide:** si están en marcha los dos servicios de Windows que hacen funcionar el sonido.
- **Cómo lo mide:** pregunta a Windows el estado de `AudioEndpointBuilder` (Windows Audio Endpoint Builder) y `Audiosrv` (Windows Audio). No los inicia ni los detiene.
- **Por qué importa:** sin ellos ningún programa puede reproducir ni grabar sonido, aunque los altavoces funcionen.
- **Nivel y permisos:** Básico, sin administrador. **Costo:** rápida (menos de 1 segundo). **Ediciones:** Cliente y Técnico, en "No hay sonido" y "No lo sé", y en el diagnóstico completo del Técnico.

| Dato | Estado |
| --- | --- |
| En marcha | OK |
| Detenido | Crítico |
| Desactivado en Windows | Crítico |
| Windows no entregó los datos | Omitida |

Si sale Crítico, la [salida de sonido](dispositivos-de-sonido.md) y el [volumen](volumen-y-silencio.md) salen como **"No probada"**: sin el servicio, Windows no puede decir nada de ellos.

## Límites

- Un servicio que todavía está arrancando, justo después de encender el equipo, sale como "Omitida". Revisa otra vez en un minuto.
- No dice por qué se detuvo.
