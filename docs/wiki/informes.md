# Informes

- **Qué son:** los documentos que CruzDiag hace con un escaneo. Todos se ven antes de guardarlos.
- **Edición:** el Cliente solo guarda el **informe del equipo**. El Técnico hace todos.
- **Nivel y permisos:** Básico, sin administrador. No cambian nada en el equipo y nada se envía solo.

| Documento | Para quién | Qué lleva | Formatos |
| --- | --- | --- | --- |
| Informe del equipo | El Técnico, que puede [abrirlo en otro equipo](abrir-un-informe.md) | Resultados y lo que anotó Windows. Sin causas ni pasos | HTML |
| Informe técnico | El Técnico | Conclusión, causas con su evidencia, pasos y comandos, todas las revisiones y, si se marca, la [ficha del equipo](ficha-del-equipo.md) | HTML, Markdown y JSON |
| Para el cliente | La persona dueña del equipo | Logo, número de caso, qué se encontró y qué se recomienda, en palabras sencillas. Sin comandos | HTML y Markdown |
| Para una IA | Una IA, si el Técnico quiere otra opinión | El diagnóstico y la evidencia **sin nombres**, y una petición ya escrita. [Más detalles](archivo-para-la-ia.md) | Markdown |
| Antes y después | El Técnico o la persona | Qué cambió entre dos escaneos. [Más detalles](antes-y-despues.md) | HTML y Markdown |

## Cómo se usan

En la [ventana del Técnico](ventana-del-tecnico.md), **Informes** muestra a la izquierda el documento y a la derecha sus opciones.

- **Número de caso:** CruzDiag propone uno con la fecha y la hora del escaneo, como `CTS-20260131-1030`. Se puede escribir otro.
- **Notas:** lo que el Técnico quiera añadir, por ejemplo lo que hizo. Van en el informe técnico y en el del cliente.
- **Copiar resumen para el ticket:** copia un texto corto con el caso, el equipo, la conclusión, las causas y cuántas revisiones hubo de cada estado.

En la terminal: `cruzdiag-tech open informe.html --save customer --case CASO-1`. Las opciones están en [Escaneo en la terminal](terminal.md#abrir-un-informe-y-hacer-documentos).

## Qué lleva el informe del equipo

1. La [identidad del equipo](identidad-del-equipo.md), que se puede ocultar.
2. Cada revisión, con sus datos y su estado.
3. **Lo que anotó Windows**, si se revisó. Son 10 líneas de cada lista como máximo:

| Lista | Qué se guarda | Qué no se guarda |
| --- | --- | --- |
| Programas que fallaron | Su nombre y cuántas veces | Los que no fallaron |
| Servicios con un problema | Su nombre y su estado | |
| Dispositivos con error | Código y modelo | Su nombre, que puede llevar el de una persona |
| Errores de Windows | Origen, número y cuántas veces | El texto del error |
| Informes de fallo de Windows | Tipo, código y cuántos | |
| Actualizaciones que fallaron | Su número KB y cuántas veces | Su nombre, que puede decir qué programas hay |
| Driver gráfico y BIOS | Fabricante o modelo, y versión | |
| Errores importantes | Hace cuántos días fue el primero y el último | |

4. **Datos para CruzDiag:** la misma información, escrita para que otro CruzDiag la lea. Se abre con un clic y no tiene nada que no esté arriba.

Los programas abiertos, los de inicio y los nombres de los drivers no van en ningún documento.

## Privacidad

- Las direcciones IP y MAC, el número de serie y los correos no van en ningún documento.
- **Ocultar los nombres** los quita también de las listas y del nombre del archivo.
- Las direcciones de tus [sitios de prueba](sitios-de-prueba.md) no se guardan.

## Límites

- El informe técnico y el del cliente usan el idioma de los ajustes.
- La ficha solo se puede añadir si el escaneo es de este equipo.
- En JSON, las causas y los estados van con sus claves en inglés, para que las lea otro programa.
- Las notas se guardan tal como se escriben: no pongas contraseñas.
