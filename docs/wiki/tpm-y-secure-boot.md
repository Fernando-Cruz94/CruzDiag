# TPM y Secure Boot

- **Qué mide:** si hay un chip de seguridad (TPM), su versión y si funciona, y si Secure Boot está activado.
- **Cómo lo mide:** busca el TPM en la lista de dispositivos de Windows y lee Secure Boot en el registro. No los cambia.
- **Por qué importa:** el TPM guarda las claves de BitLocker, el PIN y la huella. Secure Boot impide que arranque un sistema manipulado. Windows 11 pide TPM 2.0 y un equipo compatible con Secure Boot.
- **Nivel y permisos:** [Avanzado](nivel-avanzado.md), sin administrador. **Costo:** rápida (de 1 a 2 segundos). **Ediciones:** Técnico, en el diagnóstico general. En el Cliente, solo en [modo Completo](modo-completo.md).

| Dato | Estado |
| --- | --- |
| Activados | OK |
| Desactivados o no disponibles | OK, solo es información |
| El TPM tiene un error | Atención, con su código |
| Windows no entregó los datos | Omitida |

## Límites

- No distingue si Secure Boot está desactivado o si el equipo no lo tiene. Lo mismo pasa con un TPM apagado en la BIOS.
- Un TPM con error sale también en [Dispositivos con error](dispositivos-con-error.md).
- No dice si el equipo cumple los demás requisitos de Windows 11.
