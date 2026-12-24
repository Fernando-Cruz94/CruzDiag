# Estabilidad de la conexión

- **Qué mide:** cuántas pruebas se pierden, cuánto tardan y cuánto cambia ese tiempo, hasta el router y hasta internet.
- **Cómo lo mide:** hace 60 pruebas con `ping`, una por segundo, al router y a `1.1.1.1` (Cloudflare) a la vez. No envía datos del equipo.
- **Por qué importa:** una conexión puede funcionar y aun así cortar llamadas, juegos y páginas. Las 4 pruebas del modo Rápido no bastan para verlo.
- **Nivel y permisos:** Básico, sin administrador. **Costo:** lenta (1 minuto; hasta 3 si se pierden pruebas). **Edición:** Técnico, en [modo Profundo](modo-profundo.md).

Es inestable si se pierde el 5 % o más, si tarda 150 ms o más de media, o si varía 30 ms o más.

| Dato | Estado |
| --- | --- |
| Internet estable | OK, aunque el router responda mal a la prueba |
| Internet inestable y el router también | Atención: el problema está entre el equipo y el router (Wi-Fi o cable) |
| Internet inestable y el router bien | Atención: el problema está después del router (módem o proveedor) |
| Internet inestable y el router no responde | Atención: no se sabe en qué lado está |
| Internet no responde a la prueba | Omitida: algunas redes la bloquean |

Tiene la última palabra sobre las pruebas cortas: si [Router](router.md) o [Internet por IP](internet-por-ip.md) perdieron alguna de sus 4 respuestas, pasan a OK y solo cuenta esta.

## Límites

- Mide un minuto. Un corte que pasa una vez al día no se ve: repite el escaneo cuando falle.
- No mide la velocidad de la conexión.
- Las descargas y los videos de otros aparatos cambian el resultado.
