# Fallos de programas

- **Qué mide:** cuántas veces falló un programa o dejó de responder en los últimos 7 días, o 30 en [modo Completo](modo-completo.md).
- **Cómo lo mide:** lee el registro "Aplicación" de Windows con `Get-WinEvent`. Cuenta los eventos 1000 (el programa falló) y 1002 (dejó de responder), y los agrupa por programa.
- **Por qué importa:** un fallo suelto puede pasar en cualquier equipo. Si se repite en el mismo programa, el problema suele estar en él.
- **Nivel y permisos:** Básico, sin administrador. **Costo:** rápida (alrededor de 1 segundo). **Ediciones:** Cliente y Técnico, en "Programas que se cierran".

| Dato | Estado |
| --- | --- |
| Ninguno | OK |
| Hay fallos, pero ningún programa llega a 3 | OK |
| Un mismo programa falló 3 veces o más | Atención |
| Windows no entregó los datos | Omitida |

No hay un estado Crítico: el equipo funciona, aunque un programa falle.

**Privacidad:** el [informe](informes.md) lleva los nombres de los programas que fallaron, porque sin ellos no se puede arreglar el problema. El Cliente los ve antes de enviarlo. De los que no fallaron no se guarda nada. El Técnico ve los 5 que más fallaron en los Resultados de su [ventana](ventana-del-tecnico.md) y en `cruzdiag-tech scan apps-closing`.

## Días revisados

El registro de Windows tiene un tamaño fijo y borra lo más viejo. Si solo llega a 3 días atrás, el resultado dice "Días revisados: 3" en vez de afirmar que no hubo fallos en 7.

## Límites

- Solo ve los fallos que Windows anotó. Algunos programas, como los navegadores, se recuperan solos o usan su propio aviso, y no aparecen.
- Un programa que se cierra sin error, o que cierra el antivirus, no cuenta.
- También cuenta los programas del propio Windows, y los de otras cuentas del equipo.
- El nombre es el del archivo, por ejemplo `winword.exe`, y a veces no es el que conoce la persona.
- No dice por qué falló. El Monitor de confiabilidad (`perfmon /rel`) muestra cada fallo con su fecha.
- Cuenta 5000 fallos como máximo.
