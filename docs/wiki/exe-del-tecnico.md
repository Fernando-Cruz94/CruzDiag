# El .exe del Técnico

`CruzDiag-Tech.exe` es un solo archivo de unos 18 MB. No se instala y no necesita Python. Lleva la [ventana del Técnico](ventana-del-tecnico.md) y los [comandos de la terminal](terminal.md).

**Estado:** es una prueba de empaquetado para el equipo de desarrollo. Todavía no se reparte.

## Cómo se usa

- **Doble clic:** abre la ventana.
- **Desde una terminal**, en la carpeta del archivo: los mismos comandos que `cruzdiag-tech`, por ejemplo:

```powershell
.\CruzDiag-Tech.exe scan slow-pc
```

## Cómo se construye

```powershell
.venv\Scripts\python -m PyInstaller --noconfirm exe/tech.spec
```

Tarda unos 17 segundos y queda en `dist/CruzDiag-Tech.exe`.

`tests/test_build.py` construye los dos programas. En este comprueba que no falta ninguna pieza y que sus comandos funcionan. En el [del Cliente](exe-del-cliente.md), que no lleva nada del Técnico.

## Límites

- Con doble clic, Windows abre también una terminal. En las consolas clásicas debería quedar oculta (sin comprobar en Windows 10); si el equipo usa la aplicación Terminal, como muchos con Windows 11, queda **minimizada** en la barra de tareas. Si se cierra, se cierra también CruzDiag.
- Necesita WebView2, no está firmado y usa el icono de PyInstaller, igual que el del Cliente.
- No lo entregues a un cliente: lleva todas las funciones.
