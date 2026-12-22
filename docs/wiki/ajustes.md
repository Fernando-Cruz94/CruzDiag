# Ajustes

- **Qué son:** las preferencias de CruzDiag. Se guardan en `%LOCALAPPDATA%\CruzDiag\settings.json`.
- **Nivel y permisos:** Básico, sin administrador.

| Ajuste | Cliente | Técnico |
| --- | --- | --- |
| Idioma | Sí, en la ventana | Usa el mismo |
| Carpeta de informes | No: siempre `Documentos\CruzDiag` | Sí, en la terminal |

## Comandos del Técnico

| Comando | Qué hace |
| --- | --- |
| `cruzdiag-tech settings` | Muestra los ajustes |
| `cruzdiag-tech settings --reports-folder "D:\Informes"` | Cambia la carpeta de informes |
| `cruzdiag-tech settings --reset-reports-folder` | Vuelve a la carpeta predeterminada |

Antes de guardar, CruzDiag crea la carpeta si no existe y comprueba que puede escribir en ella con un archivo vacío que borra al momento. Si no sirve, dice la razón y conserva la anterior.

Si el archivo de ajustes está dañado, lo avisa y usa los valores predeterminados. Antes guarda una copia en `settings.damaged.json`, en la misma carpeta. Solo conserva la última.

## Límites

- Si el archivo trae opciones de una versión más nueva, se ignoran y las demás se conservan. Al guardar un cambio, esas opciones se pierden.
- La ruta debe ser completa, como `D:\Informes`.
- Si la carpeta desaparece después (por ejemplo, un USB desconectado), el ajuste no se borra.
- Si Windows guarda Documentos en OneDrive, los informes de esa carpeta también se sincronizan con OneDrive. Lo hace Windows, no CruzDiag.
- Algunas palabras de la ayuda, como "Usage" y "Options", salen siempre en inglés porque las pone la librería Typer.
