# Identidad del equipo

- **Qué es:** el nombre del equipo, el usuario y la marca y el modelo. Dicen de qué equipo es cada informe.
- **Por qué importa:** con informes de varios equipos, sin estos datos es fácil confundirlos.
- **Nivel y permisos:** Básico, sin administrador. **Costo:** rápida (menos de un segundo). **Modo:** todos. **Edición:** las dos.

## De dónde sale

| Dato | De dónde sale |
| --- | --- |
| Nombre del equipo | El que Windows usa en la red |
| Usuario | La cuenta que inició la sesión de Windows. Si no se puede leer, la cuenta que abrió CruzDiag |
| Marca y modelo | Lo que el fabricante escribió en el equipo, que Windows copia al registro. En un equipo armado por piezas sale la placa base |

Se lee una sola vez, después de aceptar el primer aviso. Lo que Windows no entrega sale como **No se encontró** y no detiene el escaneo.

## Dónde se ve

- En los resultados, en la vista previa y en el informe.
- En el nombre del archivo: `CruzDiag_EQUIPO_Usuario_2026-01-31.html`. Si ya hay uno de ese día, el siguiente termina en `-2`.
- En el asunto del correo que prepara el Cliente.
- En Inicio y en la [ficha](ficha-del-equipo.md) del Técnico.

En el nombre del archivo, los espacios y los signos que Windows no permite se cambian por un guion. Las tildes se conservan. Cada nombre ocupa 40 letras como máximo.

## Cómo ocultar los nombres

| Dónde | Cómo |
| --- | --- |
| Ventana del Cliente | **Ver el informe antes** y marcar **Ocultar los nombres del equipo y del usuario** |
| Ventana del Técnico | La misma casilla, en **Informes**. El [archivo para la IA](archivo-para-la-ia.md) nunca los lleva |
| Terminal del Técnico | `cruzdiag-tech scan --hide-names`, con o sin `--save`, y `cruzdiag-tech open informe.html --hide-names` |

El informe dice entonces **[oculto]**, y los nombres tampoco van en las listas de programas y errores, en el nombre del archivo ni en el asunto. La marca y el modelo se siguen viendo. La elección dura hasta cerrar la ventana.

## Privacidad

- Las direcciones IP y MAC y el número de serie no van en el informe.
- Los nombres no se escriben en el registro, y se ocultan en los [informes de fallo](informes-de-fallo.md).
- Nada se envía solo.

## Límites

- Ocultar los nombres no cambia los informes que ya se guardaron.
- El usuario es el nombre de la cuenta de Windows, que puede no ser el de la persona.
- Al adjuntar el archivo, quien lo recibe ve también su nombre.
- La carpeta donde se guarda el informe puede llevar el nombre del usuario. Se ve en pantalla, pero no va dentro del informe.
