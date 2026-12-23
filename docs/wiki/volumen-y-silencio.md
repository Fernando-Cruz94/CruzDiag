# Volumen y silencio

- **Qué mide:** el volumen de la salida predeterminada y si está en silencio.
- **Cómo lo mide:** con Core Audio, la parte de Windows que maneja el sonido. Solo lee: no cambia el volumen ni quita el silencio.
- **Por qué importa:** es la causa más sencilla de que no se oiga nada, y la más fácil de pasar por alto.
- **Nivel y permisos:** Básico, sin administrador. **Costo:** rápida (menos de 1 segundo). **Ediciones:** Cliente y Técnico, en "No hay sonido" y "No lo sé", y en el diagnóstico completo del Técnico.

| Dato | Estado |
| --- | --- |
| Del 1 % al 100 %, sin silencio | OK |
| 0 % | Atención |
| En silencio | Atención |
| Falló el [servicio de audio](servicio-de-audio.md) o no hay [salida](dispositivos-de-sonido.md) | No probada |
| Windows no entregó los datos | Omitida |

No hay un estado Crítico: el sonido funciona y basta con subirlo.

## Límites

- No ve si un solo programa está en silencio en el mezclador de volumen.
- No ve el volumen propio de los altavoces, los audífonos o el monitor.
- Un volumen muy bajo, como 2 %, sale OK. El informe dice el número.
