# Actualizaciones fallidas

- **Qué mide:** qué actualizaciones de Windows fallaron en los últimos 30 días y siguen sin instalarse.
- **Cómo lo mide:** lee del registro "Sistema" los eventos 19 (instalada) y 20 (falló) de Windows Update, y los compara. No se conecta ni instala nada.
- **Por qué importa:** si la misma falla una y otra vez, faltan sus arreglos y el equipo pierde tiempo intentándolo.
- **Nivel y permisos:** [Avanzado](nivel-avanzado.md), sin administrador. **Costo:** rápida (alrededor de 1 segundo). **Modo:** [Completo](modo-completo.md). **Ediciones:** Cliente y Técnico.

| Dato | Estado |
| --- | --- |
| Ninguna, o las que fallaron se instalaron después | OK |
| Fallaron, pero ninguna dos veces | OK |
| Una misma actualización falló 2 veces o más y sigue sin instalarse | Atención |
| Windows no entregó los datos | Omitida |

**Privacidad:** el nombre puede decir qué programas usa la persona. Solo sale en la pantalla del Técnico. El [informe](informes.md) lleva su número KB y cuántas veces falló.

## Límites

- Incluye los programas de la Store, que también se actualizan por aquí.
- Si Windows ofrece una versión nueva de la misma actualización, cuenta como otra.
- Lo que falta por instalar está en [Actualizaciones pendientes](actualizaciones-pendientes.md).
