# Causa raíz

- **Qué hace:** de todo lo que falló en "No hay internet", señala un solo problema, dice por qué importa y cómo arreglarlo.
- **Por qué importa:** una falla suele provocar otras. Arreglar la primera evita perder tiempo con las demás.
- **Edición:** solo Técnico. El Cliente no ve la causa ni los pasos.
- **Nivel y permisos:** Básico, sin administrador. **Costo:** ninguno; usa los resultados del escaneo.

## Cómo la elige

1. La primera capa en "Crítico" es la causa.
2. Si después hay otra en "Crítico", sale como **consecuencia**. Ejemplo: el router no responde y por eso tampoco hay internet.
3. Si no hay ninguna en "Crítico", la causa es la primera en "Atención".
4. Si antes de la causa se omitió una revisión, avisa que el problema puede estar ahí.

## Causas y comandos

| Revisión | Causa | Comando que muestra |
| --- | --- | --- |
| Adaptador | Windows no lo encuentra | `devmgmt.msc` |
| Adaptador | Está desactivado | `ncpa.cpl` |
| Adaptador | No está conectado a ninguna red | `ncpa.cpl` |
| IP local | La red no dio una dirección | `ipconfig /renew` |
| IP local | No hay una dirección que sirva | `ipconfig /all` |
| Router | Windows no sabe cuál usar | `ipconfig /all` |
| Router | No responde | `ipconfig /all` |
| Router | Se pierden pruebas | `ping -n 20 ADDRESS` (con la dirección del router) |
| Internet por IP | Se corta antes de internet | `tracert -d 1.1.1.1` |
| Internet por IP | Se pierden pruebas | `ping -n 20 1.1.1.1` |
| DNS | No funciona | `nslookup www.microsoft.com 1.1.1.1` |
| DNS | Responde a veces | `nslookup www.microsoft.com` |
| Web | La red pide entrar primero | `start http://www.msftconnecttest.com/redirect` |
| Web | Certificado no aceptado | `timedate.cpl` |
| Web | No abre ninguna página, o solo una | `curl.exe -I https://www.microsoft.com` |

**CruzDiag nunca ejecuta estos comandos:** los muestra para que los copies. Casi todos solo leen o abren una ventana de Windows. `ipconfig /renew` pide otra dirección al router y corta la conexión un momento.

## Límites

- Es la causa más probable según las seis revisiones, no una certeza.
- Muestra un problema cada vez. Después de arreglarlo, revisa otra vez.
- Si el escaneo se detuvo, solo da una causa cuando hay algo en "Crítico".
- Si el router no responde y "Internet por IP" se omitió, no se culpa al router.
- Sale en la terminal, no en el informe que guarda `--save`.
