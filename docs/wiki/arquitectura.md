# Arquitectura

Cómo está organizado CruzDiag por dentro. Es una página para quien toque el código.

## La idea principal

El **motor** revisa el equipo y no sabe quién lo usa. La ventana y la terminal solo le piden un escaneo y muestran el resultado.

```text
Ventana (Cliente)      Ventana y terminal (Técnico)
        \                  /   \
         \                /     causa raíz, ficha, comparación de DNS...
          Motor de escaneo
                 |
      Revisiones (red, disco, memoria...)
                 |
        Windows (solo lectura)
```

## Las piezas

Todas están en `src/cruzdiag/`.

| Pieza | Archivos | Edición |
| --- | --- | --- |
| Motor | `scan.py` ejecuta las revisiones; `model.py` tiene sus piezas y los límites | Las dos |
| Revisiones | `network.py`, `disk.py`, `performance.py`, `startup.py`, `temporary.py`, `closings.py`, `audio.py` | Las dos |
| Datos de Windows | `windows.py` | Las dos |
| Identidad del equipo | `identity.py`: nombre, usuario, marca y modelo | Las dos |
| Informe del equipo | `report.py`, `details.py` (lo que lleva de Windows) y `templates/client_report.html` | Las dos |
| Informes del Técnico | `documents.py` y `templates/document.html`; `received.py` abre y valida un informe de fuera; `changes.py` compara dos | Técnico |
| Versiones nuevas | `releases.py` | Técnico |
| Ajustes y textos | `settings.py`, `i18n.py` y `locales/` | Las dos |
| Archivos | `storage.py`: guarda sin dejar nunca un archivo a medias y da turno si dos programas escriben a la vez | Las dos |
| Fallos del programa | `crash.py` | Las dos |
| Ventana, parte común | `app.py`, `ui/common.*` y `ui/tokens.css` | Las dos |
| Ventana del Cliente | `ui/client.*` | Cliente |
| Ventana del Técnico | `tech.py`, `last_report.py` y `ui/tech.*` | Técnico |
| Terminal | `cli.py` tiene los comandos, `cli_screen.py` lo que se muestra y `cli_settings.py` las opciones de `settings` | Técnico |
| Textos del Técnico | `locales/tech/` | Técnico |
| Nivel Avanzado | `health.py`, `events.py`, `services.py`, `devices.py`, `updates.py`, `security.py` y `firmware.py` | Las dos |
| Modo Completo | `full.py` tiene la lista; las revisiones están en `kernel.py`, `drivers.py`, `condition.py` y `updates.py` | Las dos |
| Modo Profundo | `deep.py` tiene las revisiones y `runner.py` ejecuta las herramientas largas de Windows y las cierra si se cancela | Técnico |
| Permiso de administrador | `admin.py` | Las dos |
| Diagnóstico | `explain.py`, `cause.py`, `compare.py`, `device.py`, `processes.py` | Técnico |

El Cliente nunca carga las piezas del Técnico y [su .exe](exe-del-cliente.md) no las lleva. Las pruebas comprueban las dos cosas.

## Qué pasa en un escaneo

1. La ventana o la terminal crea un `ScanSession` con el síntoma elegido.
2. `PLANS`, en `scan.py`, dice qué revisiones tocan y en qué orden. En el Técnico lo decide `plan()`, en `tech.py`, que añade el diagnóstico general, las revisiones elegidas a mano, las del nivel Avanzado y las de los modos Completo y Profundo. En el Cliente, el modo Completo hace `full.EVERY`. Su ventana y su terminal usan la misma función.
3. Cada revisión (`Step`) devuelve un resultado (`Check`) con su estado. Si no puede hacerse, sale como "Omitida" con su razón. Trabaja con una copia de los datos: si agota su tiempo, lo que escriba después no llega a las siguientes.
4. En "No hay internet", si una capa falla, las siguientes salen como "No probada".
5. El Técnico pasa el resultado a `explain.py`. Elige las causas con `cause.py` y, si hace falta, pregunta a otros DNS o abre los sitios propios con `compare.py`. La ventana y la terminal usan la misma función, así que dan la misma causa.

Un `Check` solo guarda claves de texto, cantidades y letras de unidad. Así una revisión no puede poner un nombre ni una dirección en el informe. La [identidad del equipo](identidad-del-equipo.md) va aparte. Las listas con nombres quedan en `ScanSession.facts`, y al [informe](informes.md) solo llegan las que elige `details.py`.

`documents.py` escribe cada documento como una lista de bloques, y los mismos bloques se convierten en HTML o en Markdown. Así los dos formatos dicen lo mismo.

## La ventana

Está hecha con HTML y CSS dentro de `ui/`:

| Archivo | Qué contiene |
| --- | --- |
| `tokens.css` | Colores de los dos temas, tipografías y radios. Es el único lugar con colores de la ventana, menos el blanco de la página del informe |
| `urbanist-*.woff2` | La letra Urbanist, con licencia SIL Open Font 1.1. Va dentro del programa: no se descarga nada. Si no carga, sale Segoe UI |
| `common.css`, `common.js` | Lo que comparten las ventanas: botones, textos, primer uso, aviso de fallo y seguimiento del escaneo |
| `client.html`, `client.css`, `client.js` | Las pantallas del Cliente |
| `tech.html`, `tech.css`, `tech.js` | Las pantallas del [Técnico](ventana-del-tecnico.md) |

`client.js` y `tech.js` entregan sus pantallas a `common.js` con `launch()`.

La página habla con Python por la clase `Api` de `app.py`. Solo puede usar sus métodos públicos, y una prueba tiene la lista exacta. El Técnico usa `TechApi`, en `tech.py`, que añade los suyos.

## Cómo agregar una revisión

1. Escribe la función en el archivo de su tema. Debe devolver un `Check`, o lanzar `Skipped` con la razón.
2. Crea su `Step`, con el tiempo normal, el máximo y el costo, y agrégalo a `PLANS`.
3. Escribe sus textos `check.*`, `doing.*` y `data.*` en `locales/en.toml` y `locales/es.toml`.
4. Si puede fallar, escribe su causa y sus pasos en `locales/tech/` y su comando en `cause.py`.
5. Agrega sus pruebas y su página de la wiki.

Un síntoma nuevo se agrega solo en `PLANS`: la terminal y la ventana del Técnico toman de ahí su lista. La ventana del Cliente tiene la suya en `client.js`, con sus iconos.

Si es del [nivel Avanzado](nivel-avanzado.md) o del [modo Completo](modo-completo.md), su `Step` lo dice en `level` y `mode`, y se agrega a `ADVANCED` o a `HISTORY` en `full.py`. El Cliente también la hace, así que su resultado va en los textos comunes. La causa y los pasos van siempre en `locales/tech/`.

Si es del [modo Profundo](modo-profundo.md), va en `deep.py` y todos sus textos en `locales/tech/`. Una revisión larga avisa de cuánto lleva con `context.tell()`.

## Pruebas

- `pytest` ejecuta todas y `ruff check .` revisa el estilo.
- `pytest --cov=cruzdiag` mide además la **cobertura**: qué parte del código llegan a ejecutar las pruebas. En GitHub sale en el resumen de cada PR. Solo informa, y no cuenta lo que se prueba en otro proceso, como los .exe.
- Las revisiones se prueban con datos inventados, sin tocar la red.
- `test_window.py` abre las dos ventanas reales, ocultas, y las recorre con pulsaciones de verdad. Si el equipo no tiene WebView2, esa prueba se omite.
- `test_build.py` construye los dos .exe en una carpeta temporal y revisa lo que llevan dentro.

## Protección de la ventana y de las consultas

- Cada página lleva una política (CSP) que solo permite sus propios archivos. Nada de internet puede cargarse dentro.
- Un archivo que se suelta sobre la ventana no se abre: podría ser una página que llamara a CruzDiag.
- Los programas y las librerías de Windows se abren por su ruta completa, y PowerShell solo busca módulos en la carpeta de Windows. Así, un archivo con el mismo nombre en Descargas o en Documentos no se usa, tampoco con permiso de administrador.
