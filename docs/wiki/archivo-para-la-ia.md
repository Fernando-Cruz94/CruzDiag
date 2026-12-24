# Archivo para la IA

- **Qué es:** el diagnóstico en Markdown, para pegarlo en una IA y pedir otra opinión. CruzDiag no se conecta a ninguna: lo pega el Técnico.
- **Edición:** solo Técnico.
- **Nivel y permisos:** Básico, sin administrador.

## Qué lleva

1. Una petición ya escrita: si está de acuerdo con las causas, qué más podría ser, qué probar después y que avise antes de cualquier paso que pueda perder datos.
2. Marca y modelo, sistema (solo si el escaneo es de este equipo), tipo de escaneo y fecha.
3. Las causas con su evidencia y su confianza, y todas las revisiones, también las omitidas.
4. Las listas de [lo que anotó Windows](informes.md#qué-lleva-el-informe-del-equipo), sin el texto de los errores.

## Qué se quita

- El nombre del equipo y el del usuario, también cuando son parte de otro nombre. Sale **[oculto]** o **[hidden]**.
- Cada parte de esos nombres con 3 letras o más. Por ejemplo, de "Ana López" se quitan "Ana" y "López".
- Direcciones IP y MAC, correos, páginas y carpetas de usuario.
- El número de caso y las notas del Técnico.
- El nombre del archivo tampoco lleva nombres: `CruzDiag_2026-01-31_ai.md`.

Una prueba automática crea un diagnóstico con nombres y datos personales inventados, y falla si alguno llega al archivo.

## Cómo

En **Informes**, elige **Para una IA** y pulsa **Copiar el texto** o **Guardar informe**. En la terminal: `cruzdiag-tech open informe.html --save ai`.

## Límites

- Léelo antes de pegarlo. CruzDiag no puede reconocer el nombre de otra persona dentro del nombre de un programa.
- Una IA puede equivocarse. No sigas un paso que borre o cambie datos sin comprobarlo.
