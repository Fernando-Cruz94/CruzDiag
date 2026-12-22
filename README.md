# CruzDiag

Asistente de diagnóstico de primer nivel para PC y red en Windows, de **Cruz Tech Support**. Parte de un síntoma ("No hay internet", "La PC va lenta"), revisa el equipo por capas, encuentra la causa raíz y genera un informe que dice qué falló, por qué importa y cómo arreglarlo.

> **Estado: en planeación.** Todavía no hay una versión descargable.

## Qué hace (objetivo de la versión 1.0)

- Diagnóstico por síntoma: internet, lentitud, poco espacio, programas que se cierran, audio.
- Se detiene en la primera capa que falla y reporta **una** causa raíz.
- Informes en HTML, Markdown y JSON, con datos personales ocultos por defecto.
- Ficha del equipo (foto del momento).
- Informes de fallo del propio programa, sin duplicados.
- Inglés (predeterminado) y español. Temas Oscuro y Claro.

## Dos ediciones

| Edición | Para quién | Qué hace |
| --- | --- | --- |
| **Cliente** | Una persona con su equipo, con el técnico a distancia | Escanea y genera el informe. Nada más. |
| **Técnico** | Soporte de Cruz Tech Support | Todas las funciones, incluido el nivel Avanzado |

## Principios

- **Solo lectura:** no cambia nada en el equipo.
- **Privacidad primero:** nada se envía solo; todo envío es opcional y con consentimiento.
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
