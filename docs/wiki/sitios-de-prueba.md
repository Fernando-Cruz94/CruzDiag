# Sitios de prueba propios

- **Qué mide:** si abren los sitios que tú eliges, como la web o la intranet de una empresa.
- **Cómo lo mide:** abre cada sitio después de la capa "Navegación web", todos a la vez. Espera hasta 6 segundos por respuesta.
- **Por qué importa:** distingue "no hay internet" de "no abre ese sitio".
- **Nivel y permisos:** Básico, sin administrador. **Costo:** rápida (alrededor de 1 segundo). **Edición:** solo Técnico, en la terminal y en la [ventana](ventana-del-tecnico.md).

| Resultado | Significa |
| --- | --- |
| Abre | El sitio respondió, aunque pida entrar o lleve a otra página |
| El sitio responde con un error | El servidor del sitio falla (códigos 500 a 599) |
| Certificado de seguridad no aceptado | Windows no confía en ese sitio |
| Nombre no encontrado | El DNS no conoce esa dirección, o está mal escrita |
| No responde | No hubo respuesta a tiempo |

Se eligen en los [ajustes](ajustes.md): hasta 5. Se suman a las dos páginas de Microsoft de siempre; no las reemplazan.

Si las páginas de Microsoft abren y un sitio tuyo no, sale como **problema principal** y no se culpa a la conexión.

**Privacidad:** los nombres de tus sitios solo salen en tu pantalla. El informe y el registro no los llevan.

## Límites

- Si falla una capa anterior o la red pide entrar primero, tus sitios no se prueban.
- Si fallan varios, los pasos y el comando son los del primero.
- "Abre" quiere decir que respondió, no que la página funcione bien.
- No acepta direcciones con contraseña ni con "?", porque podrían llevar datos privados. En la terminal, el aviso repite el sitio mal escrito, salvo que lleve signos como "@" o "?"; entonces sale como `[hidden]`.
