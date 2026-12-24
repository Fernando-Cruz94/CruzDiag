# Escaneo en la terminal

- **Qué es:** las mismas revisiones que la ventana, desde la terminal y con la explicación para el Técnico.
- **Edición:** solo Técnico.
- **Nivel y permisos:** Básico, sin administrador, o [Avanzado](nivel-avanzado.md). No cambia nada en el equipo.

| Comando | Qué hace |
| --- | --- |
| `cruzdiag-tech` | Abre la [ventana del Técnico](ventana-del-tecnico.md) |
| `cruzdiag-tech scan` | Revisa "No hay internet" y muestra los resultados. No guarda ningún informe |
| `cruzdiag-tech scan slow-pc` | Revisa "El equipo va lento" |
| `cruzdiag-tech scan low-disk` | Revisa "Poco espacio en disco" |
| `cruzdiag-tech scan apps-closing` | Revisa "Programas que se cierran" |
| `cruzdiag-tech scan no-audio` | Revisa "No hay sonido" |
| `cruzdiag-tech scan full` | Diagnóstico general: todas las revisiones, las mismas que en la [ventana](ventana-del-tecnico.md) |
| `cruzdiag-tech scan --save` | Además guarda el informe HTML en la [carpeta de informes](ajustes.md) |
| `cruzdiag-tech scan --save --hide-names` | Guarda el informe [sin los nombres](identidad-del-equipo.md) del equipo y del usuario |
| `cruzdiag-tech scan slow-pc --level advanced` | Añade las revisiones del [nivel Avanzado](nivel-avanzado.md). Con `--level basic` no se hacen. Sin la opción, usa el nivel guardado |
| `cruzdiag-tech scan full --mode full` | Hace el [modo Completo](modo-completo.md). Con `--mode deep`, el [Profundo](modo-profundo.md), y con `--mode quick`, el Rápido. Sin la opción, usa el modo guardado |
| `cruzdiag-tech open informe.html` | [Abre el informe](abrir-un-informe.md) de otro equipo y da su diagnóstico |
| `cruzdiag-tech updates` | Dice si hay una [versión más nueva](ajustes.md#buscar-versiones-nuevas) |
| `cruzdiag-tech device` | Muestra la [ficha del equipo](ficha-del-equipo.md). También admite `--level advanced` |

## Qué muestra

1. De qué equipo se trata y el tiempo estimado, antes de empezar.
2. Cada resultado cuando está listo. Una capa posterior puede corregir una anterior: un router que no responde a la prueba se marca OK si internet funciona.
3. Un resumen con los puntos para revisar y lo que se omitió. Los [estados](README.md#estados) son los mismos que en la ventana.
4. La [causa raíz o el problema principal](causa-raiz.md), su confianza, qué se vio, por qué importa, los pasos para arreglarla y un comando para copiar. Si todo está bien, dice qué probar si el problema sigue.
5. Si falla el DNS, qué responden [otros servidores](dns.md). Si elegiste [sitios propios](sitios-de-prueba.md), cuáles abren.
6. Con `slow-pc` y `full`, los [programas que más consumen](programas-que-mas-consumen.md) y los [programas de inicio](programas-de-inicio.md). Con `apps-closing` y `full`, los [programas que fallaron](fallos-de-programas.md). En el nivel Avanzado, los servicios y dispositivos con un problema, los errores sin clasificar y la versión de la [BIOS](bios.md).

`full` hace 18 revisiones en Básico, en unos 27 segundos, y 28 en Avanzado, en unos 45. En modo Completo y Avanzado son 37, en unos 55, con una conclusión y consejos al final. En modo Profundo y Avanzado son 42, en unos 25 minutos o más. Primero revisa el equipo y al final la red; las revisiones del modo Profundo van las últimas.

El idioma es el de los ajustes. Las direcciones de red salen ocultas, en pantalla y en el informe.

## Abrir un informe y hacer documentos

Opciones de `cruzdiag-tech open informe.html`:

| Opción | Qué hace |
| --- | --- |
| `--save technical` | Guarda además el informe técnico. También `customer` (cliente), `ai` (IA) o `compare` (antes y después) |
| `--format md` | Formato: `html`, `md`, o `json` solo para `technical`. El de `ai` siempre es `md` |
| `--case CASO-1` | Número de caso. Sin la opción, usa uno con la fecha del escaneo |
| `--with otro.html` | [Compara](antes-y-despues.md) con otro informe del mismo equipo |
| `--hide-names` | Oculta los nombres del equipo y del usuario |

## Detener

`Ctrl+C` detiene el escaneo. Se muestra lo que se alcanzó a revisar y se avisa que está incompleto. Con `--save`, ese informe también se guarda y lo dice.

## Si algo falla

- **No se puede guardar el informe:** dice la razón y los resultados siguen en pantalla.
- **Falla CruzDiag:** muestra el código y los datos del [informe de fallo](informes-de-fallo.md).

## Código de salida

Para quien lo use en un script:

| Código | Significa |
| --- | --- |
| 0 | El escaneo terminó, aunque haya encontrado problemas |
| 1 | Quedó incompleto, no se guardó o no se pudo abrir un informe, o falló el programa |
| 2 | El comando está mal escrito |

## Límites

- "No lo sé" es del Cliente y aquí no se ofrece. El Técnico tiene `full`, que hace lo mismo y admite el nivel Avanzado.
- Con `full`, explica el problema principal y nombra los demás. La ventana los explica todos.
- Elegir revisiones a mano solo se puede en la ventana.
- El informe de `scan --save` es el mismo del Cliente: lleva los resultados, sin la causa ni los pasos. Para hacer los demás [documentos](informes.md), ábrelo con `cruzdiag-tech open`.
- Las notas y la ficha del equipo solo se añaden desde la ventana.
