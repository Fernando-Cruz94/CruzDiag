# Errores importantes de Windows

- **Qué mide:** los errores serios que Windows anotó en los últimos 7 días, o 30 en [modo Completo](modo-completo.md).
- **Cómo lo mide:** lee el registro "Sistema" con `Get-WinEvent`. Un catálogo corto dice cuáles importan, por su origen y su número. No lee el texto de los eventos, que puede llevar nombres o rutas.
- **Por qué importa:** una pantalla azul o un error de disco dejan rastro aquí antes de que el equipo deje de funcionar.
- **Nivel y permisos:** [Avanzado](nivel-avanzado.md), sin administrador. **Costo:** rápida (unos 2 segundos). **Ediciones:** Técnico, en "El equipo va lento", "Programas que se cierran" y en el diagnóstico general. En el Cliente, solo en [modo Completo](modo-completo.md).

| Dato | Eventos | Estado |
| --- | --- | --- |
| Disco | `disk` 7 y 52, `Ntfs` 55 | Crítico |
| Hardware | errores de `WHEA-Logger` | Crítico |
| Pantallas azules | `WER-SystemErrorReporting` 1001, o `Kernel-Power` 41 con código de fallo | Crítico |
| Disco lento o cortado | `disk` 11, 51 y 153, y 129 del controlador del disco | Atención |
| Apagados inesperados | `Kernel-Power` 41 o `EventLog` 6008 | Atención |
| Solo errores sin clasificar, o ninguno | los demás | OK |
| Windows no entregó los datos | | Omitida |

Cada tipo que aparece tiene su propia [causa](causa-raiz.md), con sus pasos.

## Sin clasificar

Un equipo sano puede tener más de cien errores en una semana sin que pase nada. CruzDiag no los oculta: dice cuántos hay, y la pantalla del Técnico muestra los 5 que más se repiten, con su origen y su número. El [informe](informes.md) lleva también el origen, el número y cuántas veces, y las fechas de los importantes. Nunca lleva el texto del error.

## Límites

- La pantalla del Técnico dice hace cuántos días fue el primero y el último de cada tipo. Si hay pantallas azules, no lo dice de los apagados, porque Windows usa el mismo evento para las dos cosas.
- Windows anota el mismo apagado hasta tres veces. CruzDiag lo cuenta una sola.
- Un disco externo que se desconecta de golpe también deja errores de disco. Antes de culpar al interno, mira cuál es en el Visor de eventos.
- Los errores que el hardware corrigió solo no se cuentan todavía.
- Si el registro llega a menos días atrás, "Días revisados" lo dice.
- Lee 5000 eventos como máximo.
