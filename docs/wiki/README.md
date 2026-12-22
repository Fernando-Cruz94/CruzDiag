# Wiki de CruzDiag

Una página por revisión: qué mide, cómo, por qué importa y sus límites.

## No hay internet

Se revisa por capas, en este orden. Si una capa falla, las siguientes salen como **"No probada"**.

1. [Adaptador de red](adaptador-de-red.md)
2. [Dirección IP local](direccion-ip-local.md)
3. [Router](router.md)
4. [Internet por IP](internet-por-ip.md)
5. [DNS](dns.md)
6. [Navegación web](navegacion-web.md)

**Tiempo:** unos 11 segundos estimados. Si algo falla, tarda más porque hay que esperar las respuestas. Los datos de red se piden a Windows una sola vez por escaneo, aunque no responda (20 segundos como máximo).

**Privacidad:** las tres últimas capas contactan direcciones públicas de prueba de Cloudflare, Google y Microsoft. No envían datos del equipo, aunque esos servicios ven la dirección pública de la conexión, como al abrir cualquier página. La revisión solo empieza cuando el usuario la inicia.

## Estados

| Estado | Significa |
| --- | --- |
| OK | Funciona |
| Atención | Funciona, pero con algún problema |
| Crítico | No funciona |
| Omitida | No se pudo revisar; el informe dice la razón |
| No probada | Falló una capa anterior |

Razones de "Omitida":

- **Tardó demasiado:** la revisión pasó su tiempo máximo.
- **Windows no entregó los datos:** PowerShell está bloqueado o respondió algo que no se pudo leer.
- **Esta revisión falló dentro de CruzDiag:** es un error del programa, no del equipo. Queda guardado en un [informe de fallo](informes-de-fallo.md).

## Límites comunes

- Solo se comprueban conexiones IPv4. Una red que use únicamente IPv6 puede salir como Crítico aunque funcione.
- En una empresa que obliga a usar un proxy, "Internet por IP" puede fallar aunque el navegador funcione.

## El programa

- [Escaneo en la terminal](terminal.md)
- [Causa raíz](causa-raiz.md) (solo Técnico)
- [Ajustes](ajustes.md)
- [Informes de fallo](informes-de-fallo.md)
