# CruzDiag

Herramienta de diagnóstico para PC y red en Windows, de **Cruz Tech Support**. Parte de un síntoma ("No hay internet", "La PC va lenta") o de una revisión general, relaciona lo que Windows sabe del equipo y dice qué falla, con qué evidencia y cómo arreglarlo, antes de pensar en formatear o reemplazar.

> **Estado: en desarrollo.** Todavía no hay una versión descargable.

## Qué hace (objetivo de la versión 1.0)

- Diagnóstico por síntoma: internet, lentitud, poco espacio, programas que se cierran, audio.
- Tres profundidades: Rápido, Completo y Profundo.
- Una causa principal y las demás posibles, con evidencia y confianza.
- Mantenimiento preventivo recomendado.
- Informes en HTML, Markdown y JSON, que identifican el equipo y ocultan IP, MAC y número de serie.
- Ficha del equipo (foto del momento).
- Informes de fallo del propio programa, sin duplicados.
- Inglés (predeterminado) y español. Temas Oscuro y Claro.

## Dos ediciones

| Edición | Para quién | Qué hace |
| --- | --- | --- |
| **Cliente** | Una persona con su equipo, con el técnico a distancia | Escanea y genera un solo archivo con el informe. Nada más. |
| **Técnico** | Soporte de Cruz Tech Support | Todas las funciones, incluido abrir los informes del Cliente |

## Principios

- **Solo lectura:** no cambia nada en el equipo.
- **Privacidad:** nada se envía solo y no se abren archivos personales. El informe muestra el nombre del equipo y del usuario, y se pueden ocultar.
- No corre en segundo plano.
- Si no puede hacer una revisión, lo dice y explica por qué.

## Compatibilidad

| Sistema | Estado |
| --- | --- |
| Windows 10 y 11 | Objetivo de la versión 1.0 (por probar) |
| Linux | Planeado para 1.x |
| macOS | Más adelante |

La tabla pasará a "Probado / Debería funcionar / No soportado" a medida que se pruebe.

## Documentación

- Wiki en español (en `docs/wiki/`, se irá escribiendo junto con cada función)

## Versiones

Versiones 0.x de desarrollo, una versión de pruebas y después la 1.0.0. Cada versión tiene su release en GitHub con el archivo .exe y su suma de comprobación SHA-256.

## Contribuciones

Por ahora el proyecto **no acepta contribuciones de código**. Los comentarios y reportes de problemas son bienvenidos.

## Licencia

Copyright (c) 2026 Fernando Cruz. Todos los derechos reservados.
