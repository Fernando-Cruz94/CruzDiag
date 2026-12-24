# Informes de fallo de Windows

- **Qué mide:** los fallos graves que Windows anotó para enviarlos a Microsoft: pantallas azules y fallos del sistema de los que se recuperó, como cuando la pantalla se congela y vuelve.
- **Cómo lo mide:** lee los eventos 1001 de `Windows Error Reporting` en el registro "Aplicación". El código de cada fallo dice si señala una pieza.
- **Por qué importa:** un driver gráfico que se reinicia, o una pieza que falla, dejan rastro aquí aunque el equipo siga funcionando.
- **Nivel y permisos:** [Avanzado](nivel-avanzado.md), sin administrador. **Costo:** rápida (alrededor de 1 segundo). **Modo:** [Completo](modo-completo.md). **Ediciones:** Cliente y Técnico.

No son los [informes de fallo de CruzDiag](informes-de-fallo.md), que son del propio programa.

| Dato | Códigos | Estado |
| --- | --- | --- |
| Pantallas azules | cualquiera | Crítico |
| Hardware | 101, 124 y 12B | Atención |
| Gráficos, 2 fallos distintos o más | EA, 113, 116, 117, 119 y 141 | Atención |
| Gráficos, uno solo | los mismos | OK |
| Sin clasificar | los demás | OK |
| Windows no entregó los datos | | Omitida |

## Un fallo no se cuenta dos veces

Windows vuelve a anotar el mismo informe cada vez que intenta enviarlo, a veces durante meses. En el equipo de pruebas, 4 fallos de agosto aparecían 664 veces en diciembre. CruzDiag cuenta **informes distintos** y usa la **fecha real** del fallo, así que uno viejo no sale como nuevo.

## Límites

- Los fallos de programas no se cuentan aquí: están en [Fallos de programas](fallos-de-programas.md).
- Lo que no señala una pieza queda "Sin clasificar". El Técnico ve los 5 que más se repiten, con su código, solo en pantalla.
- Si Windows no guarda la fecha real, se usa la del registro.
- Con los informes de errores desactivados en Windows, sale en cero.
