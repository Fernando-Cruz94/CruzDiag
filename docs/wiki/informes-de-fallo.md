# Informes de fallo

- **Qué son:** un archivo que CruzDiag guarda cuando falla el propio programa. No hablan de los problemas del equipo.
- **Por qué importan:** permiten saber qué falló y dónde, sin pedirle al cliente que lo recuerde.
- **Nivel y permisos:** Básico, sin administrador. **Costo:** rápida. **Ediciones:** Cliente y Técnico.

## Dónde se guardan

En `%LOCALAPPDATA%\CruzDiag`:

| Carpeta | Contenido |
| --- | --- |
| `crashes` | Un archivo `crash-CÓDIGO.json` por cada error distinto, y `open-….txt` mientras la ventana está abierta. Máximo 20: al pasar el límite se borra el que lleva más tiempo sin repetirse. |
| `logs` | Registro de cada escaneo. Máximo 3 archivos de unos 200 KB. |

## Qué dice el registro

| Línea | Qué significa |
| --- | --- |
| `scan started` | Síntoma, versión de CruzDiag y versión de Windows |
| `check` | Resultado de cada revisión y cuánto tardó. Las que no se probaron salen como `not_tested`. |
| `corrected` | Una revisión posterior cambió un resultado. Es el que vale y el que sale en el informe. |
| `command` | Un programa de Windows no abrió, tardó demasiado o terminó con un código distinto de 0. En `ping`, el código 1 es normal si nadie responde. |
| `answer about ... not understood` | Windows respondió algo que CruzDiag no pudo leer. Dice qué se le preguntó y el tipo de error, nunca la respuesta. |
| `not written` o `not read` | No se pudo guardar o leer un archivo: ajustes, informe o informe de fallo. Dice el nombre del archivo y el tipo de error, sin la carpeta. |
| `device` | Cada parte de la ficha del equipo: si se pudo leer y cuánto tardó, sin los datos |
| `scan ended` o `scan cancelled` | Revisiones hechas y tiempo total |

El registro no guarda lo que responden esos programas, porque puede traer direcciones o nombres.

## Qué contiene un informe de fallo

| Dato | Qué es |
| --- | --- |
| `code` | La huella del error |
| `kind` y `cause` | Tipo de error y causa probable |
| `step` | La revisión que falló, o `scan` (el escaneo), `window` (la ventana), `background` (una tarea interna), `terminal` o `start` (al abrir) |
| `place` | Archivo y línea del código |
| `screen` | La pantalla que estaba abierta |
| `trace` | El recorrido del error: archivo, línea y función. La última línea es donde falló. |
| `message` | Mensaje del error, con los datos personales ocultos |
| `version` y `system` | Versión de CruzDiag y de Windows |
| `first`, `last` y `count` | Primera vez, última vez y cuántas veces |

Causas conocidas: Windows no dio permiso, falta un archivo, memoria agotada, disco lleno y CruzDiag se cerró solo. Las demás salen como **"Error inesperado"**.

## La huella

El código sale del tipo de error, la revisión, el lugar del código y la versión. Si el error se repite, no se crea otro archivo: sube el contador y se actualizan la fecha y el mensaje.

## Qué ve el usuario

- **Falla una revisión:** sale como "Omitida" y el escaneo continúa. Al final hay un enlace a los detalles, y el código aparece en el informe.
- **Se detiene el escaneo:** el resultado sale como incompleto, con el mismo enlace.
- **Falla la ventana:** aparece la pantalla "CruzDiag dejó de funcionar". Si la ventana no llega a abrirse, sale un mensaje normal de Windows.

- **CruzDiag se cierra solo:** al abrirlo otra vez, un aviso dice que el informe está en Ajustes. Lleva la última revisión que estaba haciendo y, si Python pudo anotarlo, el lugar del código. Cerrar la ventana, apagar Windows o cerrar la sesión no cuenta como fallo.

Los botones permiten abrir la carpeta, copiar los datos o guardar una copia de texto en `Documentos\CruzDiag`.

## Cómo enviar los fallos a quien corrige el programa

1. Abre **Ajustes > Informes de fallo**.
2. Pulsa **Guardar todo en un archivo**. Queda en `Documentos\CruzDiag`, o en la carpeta de informes que haya elegido el Técnico.
3. Entrega ese archivo. Lleva todos los informes de ese equipo y las últimas 60 líneas del registro.

Si falla una revisión en el Cliente, el recorrido del error también va dentro del informe que se guarda.

## Privacidad

Nada se envía. Antes de guardar se ocultan el usuario, el nombre del equipo, las direcciones IP y MAC, los correos, las direcciones web y lo que sigue a palabras como `password` o `token`.

## Límites

- Si otro programa corta la salida de la terminal, como `more` al cerrarlo antes del final, no es un fallo de CruzDiag y no deja informe.
- Si rediriges la salida a un archivo y se llena el disco, CruzDiag intenta guardar el informe de fallo y muestra el aviso por la salida de errores de la terminal.
- El recorrido guarda las 16 líneas más cercanas al error.
- Si el informe no se puede escribir, CruzDiag lo avisa y no lo intenta otra vez hasta que se abra de nuevo. Copiar y Guardar siguen disponibles.
- Si la ventana y la terminal fallan a la vez, Windows da turno a cada una y el contador las suma.
- Tras un cierre brusco se sabe qué revisión estaba en marcha, pero no siempre la línea. En la terminal, un cierre brusco no deja informe.
- Si alguien termina CruzDiag desde el Administrador de tareas, también sale como cierre brusco.
- Se ocultan los datos personales con formato conocido. Conviene leer el informe antes de compartirlo.
