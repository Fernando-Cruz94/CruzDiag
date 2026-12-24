# Abrir el informe de un cliente

- **Qué hace:** abre el informe que guardó otro equipo y da el **mismo diagnóstico** que CruzDiag daría allí.
- **Edición:** solo Técnico.
- **Nivel y permisos:** Básico, sin administrador.

## Cómo

1. El cliente escanea su equipo y envía el archivo `.html`.
2. En la ventana del Técnico, pulsa **Abrir informe de un cliente…**, en Inicio o en Informes, y elige el archivo.
3. Salen los Resultados, con un aviso de que son de otro equipo. Desde ahí se hace cualquier [documento](informes.md).

En la terminal: `cruzdiag-tech open informe.html`.

## Por qué es seguro

El archivo viene de fuera, así que CruzDiag no se fía de él:

- **Nunca ejecuta ni muestra la página recibida.** Solo lee su parte de datos y descarta lo demás.
- **Tamaño máximo:** 2 MB. Uno real tiene menos de 100 KB.
- **Comprueba cada dato:** que la revisión, el estado y el texto existan en CruzDiag, que los números sean números y que los nombres no pasen de 200 letras. Si algo no cuadra, no abre nada.
- Los textos que se ven salen de CruzDiag, no del archivo. Los nombres se muestran como texto simple.
- No prueba la red ni lee este equipo: el resultado es solo del otro.

## Si no se abre

| Mensaje | Qué hacer |
| --- | --- |
| No es un informe que CruzDiag pueda abrir | Elige el "Informe del equipo". Los demás documentos y los informes anteriores a la 0.9 no sirven |
| Está dañado o fue cambiado | Pide el archivo otra vez |
| Es de una versión más nueva | Actualiza CruzDiag |
| Es demasiado grande | No es un informe de CruzDiag |

## Límites

- Comprueba que los datos tengan sentido, pero no puede saber si alguien los cambió por otros válidos.
- Si falla el DNS, no pregunta a otros servidores, porque diría algo de la red equivocada.
- No están los programas abiertos, los de inicio, los nombres de los drivers ni la hora de cada revisión, porque el informe no los lleva.
- Si el cliente ocultó sus nombres, no se pueden recuperar.
