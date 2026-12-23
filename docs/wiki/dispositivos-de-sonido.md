# Dispositivos de sonido

- **Qué mide:** si Windows tiene una salida de sonido activa y de qué tipo es la que usa. Cuenta también las salidas y los micrófonos activos.
- **Cómo lo mide:** con Core Audio, la parte de Windows que maneja el sonido. Pide la salida predeterminada y su tipo.
- **Por qué importa:** sin una salida no se oye nada. Y si Windows envía el sonido al monitor, los altavoces callan aunque estén bien.
- **Nivel y permisos:** Básico, sin administrador. **Costo:** rápida (menos de 1 segundo). **Ediciones:** Cliente y Técnico, en "No hay sonido" y "No lo sé", y en el diagnóstico completo del Técnico.

| Dato | Estado |
| --- | --- |
| Altavoces, Audífonos, Monitor o TV, Salida digital u Otro tipo | OK |
| Ninguna salida activa | Crítico |
| Falló el [servicio de audio](servicio-de-audio.md) | No probada |
| Windows no entregó los datos | Omitida |

**Privacidad:** no se lee el nombre de ningún dispositivo, porque puede llevar el de una persona ("AirPods de Ana"). Solo el tipo y las cantidades.

## Límites

- El tipo es el que declara el driver. Unos audífonos conectados a la salida de los altavoces pueden salir como "Altavoces".
- Un programa puede usar otra salida distinta de la predeterminada, y eso no se ve aquí.
- No reproduce ningún sonido de prueba: un altavoz roto, apagado o con el cable suelto puede salir OK.
- No revisa si el driver tiene un error.
- Los programas de sonido virtual cuentan como salidas y micrófonos.
