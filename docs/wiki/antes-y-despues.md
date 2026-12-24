# Antes y después

- **Qué es:** la comparación de dos escaneos del mismo equipo, para comprobar si un arreglo funcionó.
- **Edición:** solo Técnico.
- **Nivel y permisos:** Básico, sin administrador.

## Cómo

1. Antes de arreglar, escanea y guarda el **Informe del equipo**.
2. Arregla el problema.
3. Escanea otra vez, con el mismo síntoma, modo y nivel.
4. En **Informes**, elige **Antes y después** y el informe guardado. CruzDiag los ordena por fecha.

También sirve con dos informes de un cliente: abre uno y elige el otro. En la terminal: `cruzdiag-tech open antes.html --with despues.html`.

## Qué dice de cada problema

| Grupo | Significa |
| --- | --- |
| Resuelto | Estaba antes, y el segundo escaneo miró en el mismo sitio y no lo vio |
| Sigue ahí | Está en los dos |
| Nuevo | Solo está en el segundo |
| No se sabe | Estaba antes, pero el segundo escaneo no terminó o no hizo todas las revisiones que lo vieron |

Debajo sale cada revisión que cambió de estado, con sus datos de antes y de después.

## Límites

- Windows guarda sus errores durante semanas, así que un problema ya arreglado puede seguir saliendo. Mira la fecha del último error.
- Si los dos informes parecen de equipos distintos, lo avisa. Con los nombres ocultos solo puede comparar el modelo.
- Una revisión que cambia de cifras pero no de estado cuenta como igual.
