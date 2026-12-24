# Firewall

- **Qué mide:** si el firewall de Windows está activado en los tres tipos de red: dominio (empresa), privada y pública.
- **Cómo lo mide:** pregunta a Windows qué se aplica de verdad, con las reglas de la empresa incluidas. Mira también si su servicio está en marcha y si hay otro firewall activo. No activa ni desactiva nada.
- **Por qué importa:** bloquea las conexiones que nadie pidió.
- **Nivel y permisos:** [Avanzado](nivel-avanzado.md), sin administrador. **Costo:** rápida (unos 2 segundos). **Ediciones:** Técnico, en "No hay internet" y el diagnóstico general. En el Cliente, solo en [modo Completo](modo-completo.md).

| Dato | Estado |
| --- | --- |
| Activado en los tres tipos de red | OK |
| Hay un firewall de otro fabricante activo | OK |
| Desactivado en alguno, sin otro activo | Atención |
| Su servicio está detenido, sin otro activo | Atención |
| Windows no entregó los datos | Omitida |

## Límites

- No revisa las reglas, así que no dice qué programa está bloqueado.
- Avisa aunque el tipo de red desactivado no se esté usando ahora.
- No sabe quién lo desactivó. Pregunta antes de activarlo: puede ser a propósito.
- El firewall del router no se revisa.
