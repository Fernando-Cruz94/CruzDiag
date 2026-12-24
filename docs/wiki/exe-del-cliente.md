# El .exe del Cliente

`CruzDiag.exe` es un solo archivo de unos 11 MB. No se instala y no necesita Python.

**Estado:** es una prueba de empaquetado para el equipo de desarrollo. Todavía no se reparte.

## Cómo se construye

En la carpeta del proyecto, con su entorno ya instalado (`pip install -e ".[dev]"`):

```powershell
.venv\Scripts\python -m PyInstaller --noconfirm exe/client.spec
```

Tarda unos 15 segundos. El resultado queda en `dist/CruzDiag.exe`. Las carpetas `build/` y `dist/` no se suben a GitHub.

## Qué lleva dentro

Solo lo que usa el Cliente. `exe/client.spec` tiene la lista de textos, pantallas y plantillas que entran: un archivo nuevo queda fuera hasta que alguien lo agrega. El código entra solo si la ventana del Cliente lo usa.

`tests/test_build.py` construye el programa y mira su contenido. Falla si aparece:

- un archivo o una pieza de CruzDiag que no está en la lista del Cliente, como la causa raíz, la conclusión, la ficha, los demás [documentos](informes.md) o los textos del Técnico;
- una librería que no está en la lista, como Typer, Rich o dnspython.

## Al abrirlo

1. El programa prepara sus piezas en una carpeta temporal de Windows y la borra al cerrarse. Si se cierra a la fuerza, esa carpeta puede quedarse.
2. Comprueba que el equipo tiene **Microsoft Edge WebView2**, el componente gratuito que muestra la ventana. Windows 11 lo trae.
3. Si falta, sale un mensaje normal de Windows que lo explica y da la página de Microsoft. CruzDiag no lo descarga ni lo instala.

Los ajustes, el registro y los informes de fallo se guardan en la carpeta del usuario, igual que al abrirlo con Python.

## Límites

- No está firmado. Windows (SmartScreen) o un antivirus pueden avisar al abrirlo en otro equipo.
- Solo funciona en Windows de 64 bits. Se ha probado en un equipo con Windows 11.
- Usa el icono de PyInstaller hasta que tenga el suyo.
