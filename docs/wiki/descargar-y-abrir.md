# Descargar y abrir CruzDiag

Las versiones se publican en la [página de versiones de GitHub](https://github.com/Fernando-Cruz94/CruzDiag/releases). Descárgalo solo de ahí o pídeselo a Cruz Tech Support.

| Archivo | Para quién |
| --- | --- |
| `CruzDiag.exe` | El cliente, en su equipo |
| `CruzDiag-Tech.exe` | El técnico |
| `SHA256SUMS.txt` | Para comprobar los otros dos |

## Comprobar el archivo

El SHA-256 es una huella del archivo. Si coincide con la publicada, llegó entero y nadie lo cambió por el camino.

1. Abre PowerShell en la carpeta de la descarga.
2. Escribe:

```powershell
Get-FileHash .\CruzDiag.exe
```

3. Compara el resultado con la línea de ese archivo en `SHA256SUMS.txt`. Da igual que las letras sean mayúsculas o minúsculas.

Si no coincide, no lo abras: bórralo y descárgalo otra vez.

## El aviso de Windows

CruzDiag todavía no está firmado. Al abrirlo, Windows puede mostrar **"Windows protegió su PC"** (*Windows protected your PC*). Si la huella coincide:

1. Pulsa **Más información** (*More info*).
2. Pulsa **Ejecutar de todas formas** (*Run anyway*).

No apagues el antivirus. Si lo bloquea, avisa a Cruz Tech Support.

## Límites

- La huella dice que el archivo es el publicado. No sustituye a la firma de código, que queda para más adelante.
- Necesita Windows 10 u 11 de 64 bits. No funciona en Windows 7, 8 ni 8.1, porque Python 3.13 y WebView2 actual ya no los admiten.
- Necesita Microsoft Edge WebView2. Windows 11 lo trae y muchos equipos con Windows 10 también. Si falta, CruzDiag lo dice y da la página de Microsoft.
- En un equipo con disco mecánico puede tardar varias veces más. El tiempo que falta se corrige durante el escaneo.
