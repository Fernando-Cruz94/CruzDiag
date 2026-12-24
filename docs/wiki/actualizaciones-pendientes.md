# Actualizaciones pendientes

- **Qué mide:** qué actualizaciones sabe Windows que faltan y cuándo las buscó por última vez.
- **Cómo lo mide:** pregunta al propio Windows Update del equipo **sin conectarse**. No busca en internet, no descarga y no instala nada.
- **Por qué importa:** las actualizaciones corrigen fallos y problemas de seguridad.
- **Nivel y permisos:** [Avanzado](nivel-avanzado.md), sin administrador. **Costo:** media (de 2 a 7 segundos, y hasta 60 en equipos lentos). **Ediciones:** Técnico, en el diagnóstico general. En el Cliente, solo en [modo Completo](modo-completo.md).

| Dato | Estado |
| --- | --- |
| No falta ninguna de Windows, y buscó en los últimos 30 días | OK |
| Falta alguna de Windows | Atención |
| Hace más de 30 días que Windows no busca | Atención |
| Windows no entregó los datos | Omitida |

Los drivers y las opcionales se cuentan aparte y no dan aviso.

## Límites

- La respuesta es tan reciente como la última búsqueda de Windows. Por eso se muestran los días que pasaron.
- Las definiciones del antivirus no se cuentan: llegan solas varias veces al día.
- Si Windows no dice la fecha de su última búsqueda, el resultado lo indica. Puede pasar en equipos de empresa.
- Si Windows Update está desactivado, sale como "Omitida". [Servicios esenciales](servicios-esenciales.md) lo detecta.
- Para responder, Windows puede poner en marcha su propio servicio de actualizaciones, igual que al abrir Windows Update.
