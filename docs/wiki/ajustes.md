# Ajustes

- **Qué son:** las preferencias de CruzDiag. Se guardan en `%LOCALAPPDATA%\CruzDiag\settings.json`.
- **Nivel y permisos:** Básico, sin administrador. El [nivel](nivel-avanzado.md) y el modo ([Completo](modo-completo.md) o [Profundo](modo-profundo.md)) del escaneo se eligen en Nuevo escaneo.

| Ajuste | Cliente | Técnico |
| --- | --- | --- |
| Idioma | Sí, en la ventana | Sí, en su [ventana](ventana-del-tecnico.md) |
| Tema | No: siempre Oscuro | Sí, en su ventana |
| Carpeta de informes | No: siempre `Documentos\CruzDiag` | Sí, en la ventana o la terminal |
| Servidores DNS para comparar | No los usa | Sí, en la ventana o la terminal |
| Sitios de prueba propios | No los usa | Sí, en la ventana o la terminal |
| Límites de Atención y Crítico | No: siempre los predeterminados | Sí, en la ventana o la terminal |
| Exportar e importar ajustes | No | Sí, en la ventana o la terminal |
| Buscar versiones nuevas | No | Sí, en la ventana o la terminal |
| Ver las [licencias](exe-del-cliente.md#licencias) | Sí, en la ventana | Sí, en la ventana |

## En la ventana del Técnico

- Cada cambio se guarda al salir del campo o con `Enter`. No hay botón de guardar.
- Un valor que no sirve sale en rojo, con la razón al lado, y no se guarda. Sigue ahí al volver a Ajustes, para corregirlo. En los servidores y en los sitios, un error en una línea impide guardar los cambios de toda la lista.
- Deja vacías las líneas que no uses. Tiene que haber al menos un servidor DNS.
- Los servidores DNS de aquí solo sirven para comparar: no cambian el DNS de Windows.
- **Volver a los valores predeterminados** cambia los límites y los servidores DNS, y quita tus sitios. Pide confirmación. No toca el idioma, el tema ni la carpeta.

## Comandos del Técnico

| Comando | Qué hace |
| --- | --- |
| `cruzdiag-tech settings` | Muestra los ajustes |
| `cruzdiag-tech settings --reports-folder "D:\Informes"` | Cambia la carpeta de informes |
| `cruzdiag-tech settings --reset-reports-folder` | Vuelve a la carpeta predeterminada |
| `cruzdiag-tech settings --dns-server 9.9.9.9` | Cambia los servidores [DNS](dns.md) para comparar. Repítelo para poner hasta 3; reemplazan a los anteriores |
| `cruzdiag-tech settings --add-site intranet.example.com` | Añade un [sitio de prueba](sitios-de-prueba.md). Hasta 5 |
| `cruzdiag-tech settings --remove-site intranet.example.com` | Quita ese sitio |
| `cruzdiag-tech settings --limit memory=80,90` | Cambia dónde empiezan Atención y Crítico |
| `cruzdiag-tech settings --export` | Guarda los ajustes en un archivo |
| `cruzdiag-tech settings --import "D:\ajustes.json"` | Usa los ajustes de ese archivo |
| `cruzdiag-tech updates` | Dice si hay una versión más nueva |
| `cruzdiag-tech settings --reset-tests` | Vuelve a los servidores DNS y límites predeterminados, y quita tus sitios |

## Llevar los ajustes a otro equipo

**Exportar** guarda en la carpeta de informes un archivo `CruzDiag-settings-2026-01-31.json`. En el otro equipo, **Importar** lo lee y cambia sus ajustes.

- Lleva el idioma, el tema, el nivel, el modo, los límites, los servidores DNS y tus sitios.
- No lleva la carpeta de informes, porque su ruta puede tener un nombre, ni el permiso del primer aviso, que es de cada persona.
- Si algún valor no es válido, no cambia nada.
- El archivo tiene las direcciones de tus sitios. Tenlo en cuenta antes de compartirlo.

## Buscar versiones nuevas

Solo pregunta cuando se pulsa el botón o se usa el comando. Lee la página pública de versiones de CruzDiag en GitHub y dice si hay una más nueva. No envía datos del equipo, aunque GitHub ve la dirección pública de la conexión, como al abrir cualquier página. **No descarga ni instala nada:** ofrece abrir la página.

## Límites de Atención y Crítico

| Nombre | Qué es | Predeterminado |
| --- | --- | --- |
| `disk-percent` | Espacio libre, en % | `10,5` |
| `disk-gb` | Espacio libre, en GB | `50,10` |
| `memory` | Memoria en uso, en % | `85,95` |
| `processor` | Procesador en uso, en % | `85,95` |

Se escribe primero Atención y después Crítico. En el disco, Crítico es el menor, porque es espacio libre; en los otros dos, el mayor. El disco avisa solo cuando está por debajo de **los dos**: el % y los GB.

Se usan en los escaneos y en la ficha, en la ventana y en la terminal. El informe lleva el estado, pero no dice que los límites se cambiaron.

Si algo está mal escrito, CruzDiag dice la razón y no cambia nada.

## La carpeta y el archivo

Antes de guardar, CruzDiag crea la carpeta si no existe y comprueba que puede escribir en ella con un archivo vacío que borra al momento. Si no sirve, dice la razón y conserva la anterior.

Si el archivo de ajustes está dañado, lo avisa y usa los valores predeterminados. Antes guarda una copia en `settings.damaged.json`, en la misma carpeta. Solo conserva la última.

## Límites

- Si la ventana y la terminal guardan a la vez, Windows da turno a cada una. Se conservan los cambios de ambas. Cada límite se guarda por separado, así que cambiar el de memoria conserva el del procesador. Si ambas cambian el mismo ajuste, vale el último que se guarda.
- La ventana muestra los cambios de la terminal al volver a abrirla. Si confirmas **Volver a los valores predeterminados**, también se restablecen los límites, servidores DNS y sitios que la terminal haya guardado desde que abriste la ventana.
- Si el archivo trae opciones de una versión más nueva, se ignoran y las demás se conservan. Al guardar un cambio, esas opciones se pierden.
- La ruta debe ser completa, como `D:\Informes`.
- Si la carpeta desaparece después (por ejemplo, un USB desconectado), el ajuste no se borra.
- Si Windows guarda Documentos en OneDrive, los informes de esa carpeta también se sincronizan con OneDrive. Lo hace Windows, no CruzDiag.
- Algunas palabras de la ayuda, como "Usage" y "Options", salen siempre en inglés porque las pone la librería Typer.
