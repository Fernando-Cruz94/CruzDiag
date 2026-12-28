# El .exe del Cliente

`CruzDiag.exe` es un solo archivo de unos 11 MB. No se instala y no necesita Python.

**Estado:** versión de pruebas, para familia y amigos. Cómo [descargarlo, comprobarlo y abrirlo](descargar-y-abrir.md).

## Cómo se construye

En la carpeta del proyecto, con su entorno ya instalado (`pip install -e ".[dev]"`):

```powershell
.venv\Scripts\python exe/build.py
```

Hace los dos programas en menos de un minuto y los deja en `dist/`, con sus SHA-256 en `SHA256SUMS.txt`. Las carpetas `build/` y `dist/` no se suben a GitHub.

## Qué lleva dentro

Solo lo que usa el Cliente. `exe/client.spec` tiene la lista de textos, pantallas y plantillas que entran: un archivo nuevo queda fuera hasta que alguien lo agrega. El código entra solo si la ventana del Cliente lo usa.

`tests/test_build.py` construye el programa y mira su contenido. Falla si aparece:

- un archivo o una pieza de CruzDiag que no está en la lista del Cliente, como la causa raíz, la conclusión, la ficha, los demás [documentos](informes.md) o los textos del Técnico;
- una librería que no está en la lista, como Typer, Rich o dnspython.

## Programas de Windows que abre

Para leer datos o mostrar una carpeta usa programas de Windows, como PowerShell, `ping` o el Explorador. Los abre siempre con su ruta completa, para que no se abra otro con el mismo nombre que esté junto a CruzDiag, por ejemplo en Descargas.

## Publicar una versión

Al subir el tag de una versión, por ejemplo `v0.10.1`, GitHub pasa las pruebas, construye los dos programas y los deja con sus SHA-256 en un **borrador**. Nadie lo ve hasta que se publica a mano. Si el tag no es la versión del programa, se detiene.

## Licencias

El .exe lleva dentro los avisos de todas las librerías que usa, de Python y de WebView2. Se abren en el Bloc de notas desde **Ajustes > Licencias de las librerías que usa**. Una prueba falla si a una librería le falta el suyo.

## Al abrirlo

1. El programa prepara sus piezas en una carpeta temporal de Windows y la borra al cerrarse. Si se cierra a la fuerza, esa carpeta puede quedarse.
2. Comprueba que el equipo tiene **Microsoft Edge WebView2**, el componente gratuito que muestra la ventana. Windows 11 lo trae.
3. Si falta, sale un mensaje normal de Windows que lo explica y da la página de Microsoft. CruzDiag no lo descarga ni lo instala.

Los ajustes, el registro y los informes de fallo se guardan en la carpeta del usuario, igual que al abrirlo con Python.

## Límites

- No está firmado. Windows (SmartScreen) o un antivirus pueden avisar al abrirlo en otro equipo.
- Solo funciona en Windows 10 u 11 de 64 bits. Se ha probado en un equipo con Windows 11; en Windows 10, todavía no.
