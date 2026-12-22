# Archivos temporales

- **Qué mide:** cuánto ocupan los archivos temporales del usuario y los de Windows.
- **Cómo lo mide:** suma los tamaños de las carpetas `%TEMP%` y `C:\Windows\Temp`. No abre ningún archivo y no borra nada.
- **Por qué importa:** suelen ser lo primero que se puede limpiar cuando falta espacio.
- **Nivel y permisos:** Básico, sin administrador. **Costo:** media, unos 2 segundos y 20 como máximo. **Ediciones:** Cliente y Técnico, en "Poco espacio en disco".

| Dato | Estado |
| --- | --- |
| Al menos N MB o N GB | OK: solo informa |
| No se pudo leer ninguna de las dos carpetas | Omitida |

Dice **"al menos"** por dos razones: Windows no deja leer algunas carpetas sin administrador, y si el conteo llega a 20 segundos se detiene y muestra lo que sumó.

**Privacidad:** solo se guarda el tamaño. Los nombres de los archivos no se muestran ni van al informe.

## Límites

- No sigue los enlaces a otras carpetas, para no contar archivos personales.
- No cuenta la Papelera, las Descargas, la caché de los navegadores ni los restos de actualizaciones de Windows.
- Parte de esos archivos está en uso, así que al limpiar se puede recuperar menos.
