# Modo Completo

- **Qué es:** un escaneo que mira más cosas y más atrás. El modo Rápido mira lo que tiene que ver con el síntoma; el Completo añade la historia de los últimos 30 días y el estado del equipo.
- **Ediciones:** Cliente y Técnico. El Técnico tiene además el [modo Profundo](modo-profundo.md).
- **Nivel y permisos:** casi todo funciona sin administrador. Lo que lo necesita sale como "Omitida", con su razón.
- **No cambia nada en el equipo.**

## Cómo se elige

| Dónde | Cómo |
| --- | --- |
| Ventana del Cliente | Debajo de los síntomas. Cada vez que se abre empieza en Rápido |
| Ventana del Técnico | En Nuevo escaneo, junto al nivel. Se recuerda y sale al pie del menú |
| Terminal | `cruzdiag-tech scan full --mode full`. Sin la opción, usa el modo guardado |

El tiempo estimado sale antes de empezar. Se puede cancelar, y se conserva lo ya revisado.

## Qué añade

| Revisión | Nivel | Síntomas del Técnico |
| --- | --- | --- |
| [Informes de fallo de Windows](informes-de-fallo-de-windows.md) | Avanzado | Lento, Programas que se cierran |
| [Volcados de pantallas azules](volcados-de-memoria.md) | Avanzado | Programas que se cierran |
| [Actualizaciones fallidas](actualizaciones-fallidas.md) | Avanzado | Programas que se cierran |
| [Drivers](drivers.md) | Avanzado | Sin internet, Lento, Sin sonido |
| [Tarjeta gráfica](tarjeta-grafica.md) | Básico | Lento, Programas que se cierran |
| [Estabilidad](estabilidad.md) | Básico | Lento, Programas que se cierran |
| [Memoria reservada](memoria-reservada.md) | Básico | Lento, Programas que se cierran |
| [Plan de energía](plan-de-energia.md) | Básico | Lento |
| [Salud de la batería](salud-de-la-bateria.md) | Básico | Lento |

Todas van también en el **diagnóstico general** y se pueden elegir a mano.

Además, los [errores de Windows](errores-de-windows.md) y los [fallos de programas](fallos-de-programas.md) pasan de 7 a **30 días**.

## En el Cliente

Hace las 37 revisiones, sea cual sea el síntoma, incluidas las del [nivel Avanzado](nivel-avanzado.md). Son unos 55 segundos estimados.

1. Al pulsar Empezar se explica para qué sirve el permiso de administrador.
2. **Continuar con permiso:** Windows pregunta. Si se acepta, se abre otra ventana con la elección hecha y esta se cierra. Solo queda pulsar Empezar.
3. **Revisar sin él:** el escaneo se hace igual y dice "Omitida" en lo que no pudo leer.

El Cliente ve cuántos puntos hay para revisar. No ve causas, conclusión, pasos ni comandos, y [su .exe](exe-del-cliente.md) no los lleva.

## En el Técnico

Los resultados añaden dos partes, en la ventana y en la terminal:

**Conclusión.** Resume lo encontrado, sin prometer nada:

| Dice | Cuándo |
| --- | --- |
| Copia tus datos ya | La salud de un disco avisa, o hay errores de disco |
| Parece un fallo físico | Un disco está por fallar, el hardware anotó errores o hay zonas del disco que no se leen |
| Quizá haya que reinstalar Windows conservando los archivos | Windows no puede repararse solo (solo en modo Profundo) |
| Parece tener arreglo sin formatear | Hay problemas y ninguno parece físico |
| No se encontraron problemas | Todo se revisó y salió bien, o dice si algo no se pudo revisar |
| Todavía no hay conclusión | El escaneo no terminó |

**Para prevenir problemas.** Consejos sobre cosas que hoy **no** son un problema: copia de seguridad, batería por debajo del 80 %, driver gráfico de 2 años o más, drivers de más de 5 años, actualizaciones opcionales, 10 programas de inicio o más y 5 GB o más de archivos temporales. Solo salen cuando hay un motivo, menos la copia de seguridad, que sale siempre.

La [evidencia y la confianza](causa-raiz.md#evidencia-y-confianza) de cada causa salen en los dos modos.

## Límites

- El registro de Windows puede guardar menos de 30 días. "Días revisados" dice cuántos había.
- No detecta calor ni prueba las piezas. "Parece un fallo físico" es una sospecha con evidencia, no una certeza.
- Si el permiso se da con la contraseña de **otro** usuario, el informe, los ajustes y los programas de inicio son los de ese usuario.
