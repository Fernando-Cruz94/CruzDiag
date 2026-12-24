# El .exe del Técnico

`CruzDiag-Tech.exe` es un solo archivo de unos 18 MB. No se instala y no necesita Python. Lleva la [ventana del Técnico](ventana-del-tecnico.md) y los [comandos de la terminal](terminal.md).

**Estado:** versión de pruebas, para familia y amigos. Cómo [descargarlo, comprobarlo y abrirlo](descargar-y-abrir.md).

## Cómo se usa

- **Doble clic:** abre la ventana.
- **Desde una terminal**, en la carpeta del archivo: los mismos comandos que `cruzdiag-tech`, por ejemplo:

```powershell
.\CruzDiag-Tech.exe scan slow-pc
```

## Cómo se construye

```powershell
.venv\Scripts\python exe/build.py
```

Es el mismo comando que para el [del Cliente](exe-del-cliente.md) y hace los dos.

`tests/test_build.py` construye los dos programas. En este comprueba que no falta ninguna pieza y que sus comandos funcionan. En el [del Cliente](exe-del-cliente.md), que no lleva nada del Técnico.

## Límites

- Con doble clic en Windows 11 24H2 o más nuevo solo se abre la ventana. En los anteriores, Windows abre también una terminal: en las consolas clásicas debería quedar oculta (sin comprobar en Windows 10) y en la aplicación Terminal queda **minimizada**. Si se cierra, se cierra también CruzDiag.
- Necesita WebView2 y no está firmado, igual que el del Cliente.
- No lo entregues a un cliente: lleva todas las funciones.
