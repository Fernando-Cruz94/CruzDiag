# Nivel Avanzado

- **Qué es:** añade al escaneo revisiones que miran más a fondo. Algunas necesitan permiso de administrador.
- **Ediciones:** el Técnico elige el nivel. El Cliente no lo ve: hace estas revisiones solo en [modo Completo](modo-completo.md).
- **No cambia nada en el equipo.** El permiso solo sirve para leer datos que Windows no da a los demás.

## Cómo se elige

- **En la ventana:** en Nuevo escaneo, junto al buscador. Se recuerda para la próxima vez y sale al pie del menú.
- **En la terminal:** `cruzdiag-tech scan slow-pc --level advanced`. La opción vale solo para ese escaneo.

El nivel es distinto del **modo**: el nivel dice qué tan técnica es una revisión, y el [modo](modo-completo.md) cuánto se mira hacia atrás. Se eligen por separado.

## Qué añade

| Revisión | Dónde | Necesita administrador |
| --- | --- | --- |
| [Salud de los discos](salud-de-los-discos.md) | "El equipo va lento" | Sí |
| [Errores importantes de Windows](errores-de-windows.md) | "El equipo va lento" y "Programas que se cierran" | No |
| [Servicios esenciales](servicios-esenciales.md) | "Programas que se cierran" | No |
| [Dispositivos con error](dispositivos-con-error.md) | "No hay internet" y "No hay sonido" | No |
| [Actualizaciones pendientes](actualizaciones-pendientes.md) | Solo en los dos de abajo | No |
| [Antivirus](antivirus.md) | "No hay internet" y "El equipo va lento" | No |
| [Firewall](firewall.md) | "No hay internet" | No |
| [Cifrado del disco (BitLocker)](bitlocker.md) | Solo en los dos de abajo | No |
| [TPM y Secure Boot](tpm-y-secure-boot.md) | Solo en los dos de abajo | No |
| [BIOS](bios.md) | Solo en los dos de abajo | No |

Todas van también en el **diagnóstico general** y se pueden elegir **a mano**. "Poco espacio en disco" hace lo mismo en los dos niveles.

Con el modo Completo se suman cuatro más: [informes de fallo de Windows](informes-de-fallo-de-windows.md), [volcados](volcados-de-memoria.md), [actualizaciones fallidas](actualizaciones-fallidas.md) y [drivers](drivers.md). Con el [modo Profundo](modo-profundo.md), otras cuatro.

La [Ficha del equipo](ficha-del-equipo.md) también muestra los resultados de casi todas. La excepción son los servicios esenciales.

## El permiso de administrador

Si CruzDiag no lo tiene, Nuevo escaneo lo avisa y hay dos caminos:

1. **Reiniciar como administrador.** Windows pregunta si lo permites. Si dices que sí, se abre otra ventana de CruzDiag y esta se cierra. Si dices que no, todo sigue igual.
2. **Seguir así.** Se pulsa Empezar, y las revisiones que lo necesitan salen como "Omitida", con su razón.

Con el permiso, al pie del menú dice **Administrador**. En la terminal hay que abrirla como administrador antes de escribir el comando.

## Límites

- Al reiniciar se pierden los resultados que no se hayan guardado.
- Si se entra con la contraseña de **otro** usuario, CruzDiag usa los ajustes y la carpeta de informes de ese usuario, y vuelve a mostrar el primer uso.
