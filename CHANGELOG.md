# Changelog (Bitácora)

## Sin publicar

## 0.14.0 · 1 ene 2027

La ventana del Técnico se ordena por categorías. Hace lo mismo que antes, pero se encuentra más rápido. En la edición Cliente solo cambia una corrección del teclado.

- **Buscador en todas las pantallas,** también con `Ctrl`+`K`: encuentra revisiones, limpiezas, soluciones y ajustes, y entiende palabras como "internet", "lento" o "sonido".
- **Resultados en pestañas:** primero lo importante, y luego Disco, Rendimiento, Red, Windows, Seguridad, Dispositivos y Fallos. Una lista corta a la izquierda y la explicación a la derecha.
- **Inicio** enseña, después de un escaneo, el problema principal y cómo está cada categoría.
- **Limpieza** tiene su propio menú, con bloques tan grandes como lo que ocupa cada cosa y el total elegido siempre a la vista. Nada sale marcado.
- **Soluciones** tiene su propio menú: lo que se puede resolver y el historial para deshacer.
- **Nuevo escaneo y Ajustes** también van en pestañas.
- **Teclado:** las flechas recorren las pestañas, las listas y los resultados del buscador.
- **Corregido:** Inicio seguía mostrando el espacio libre de antes después de limpiar.
- **Teclado, corregido en las dos ediciones:** al pulsar un botón se perdía el sitio, y había que volver a empezar desde arriba con `Tab`.
- **Seguridad, corregido:** si otro programa convertía en enlace una carpeta mientras se vaciaba, la limpieza podía borrar archivos de fuera. Ahora comprueba dónde está de verdad cada archivo ya abierto, justo antes de borrarlo.
- **Limpieza:** avisa cuando no se pudo comprobar si el disco está fallando.
- **Inicio:** una categoría solo dice OK si se revisó entera. Con las soluciones apagadas ya no ofrece resolver.
- **Pruebas:** `python tests/check.py` hace lo mismo que GitHub antes de subir, y recorre la ventana también en lento.
- **Limpieza, corregido:** un navegador que se vuelve a abrir mientras se cierra ya no se cierra a la fuerza.
- **Limpieza, corregido:** lo recuperado se calcula con lo que había justo antes de limpiar, no con la vista previa.

## 0.13.0 · 1 ene 2027

El Técnico ya puede limpiar el disco de Windows. Se abre desde un escaneo o directamente en Inicio.

- **Eliges qué limpiar,** con su tamaño: temporales, caché de cada navegador y de la gráfica, miniaturas, descargas de Windows Update, Papelera, informes de fallo antiguos y Windows anterior. Nada sale marcado.
- **Avisa siempre de que no se puede deshacer,** y separa lo que Windows crea otra vez de lo que se pierde.
- **Nunca toca** documentos, Descargas, historial, contraseñas ni datos de extensiones. No sigue enlaces a otras carpetas, y deja lo que está en uso o es reciente.
- **El navegador abierto** se cierra solo si eliges su caché, y nunca a la fuerza si sigue con ventanas.
- **Un disco que falla** no se limpia: primero hay que copiar sus datos.
- **Al final mide otra vez:** dice lo recuperado de verdad y el espacio libre de antes y de ahora.
- **Deshacer, corregido:** un cambio ya devuelto no se repite, y un servicio que aún está arrancando o parando no impide deshacer después.
- **Interruptor, corregido:** apagar las soluciones mientras se prepara una también la detiene, y dos cambios de ajustes a la vez no se pisan.
- **Informes, corregido:** un intento que Windows rechazó sin cambiar nada ya no sale como aplicado.
- **Historial, corregido:** si el resultado no se pudo anotar, el último paso ya no sale como hecho.
- **Seguridad:** si Windows no permite asegurar que un comando termine con CruzDiag, ese comando no se ejecuta.

## 0.12.0 · 28 dic 2026

El Técnico ya puede resolver, no solo diagnosticar. El Cliente sigue siendo de solo lectura y no lleva nada de esto.

- **Botón Resolver** en cada causa que tiene arreglo: adaptador desactivado, dirección IP, DNS, hora, servicios de Windows, sonido, firewall, plan de energía y programas de inicio.
- **Siete pasos, siempre iguales:** repite la revisión, muestra qué cambiará, pregunta, guarda cómo estaba, hace el cambio, vuelve a revisar y anota el resultado. Dice "Resuelto" solo si la revisión da bien.
- **Deshacer** desde el Historial de soluciones, en Ajustes. Si el equipo se apaga a la mitad, CruzDiag avisa al abrirse y permite volver a como estaba.
- **Deshacer es estricto:** si una solución más nueva cambió lo mismo, hay que deshacer antes esa. Lo que se confirma lleva el nombre que da Windows, y se comprueba otra vez justo antes de aplicarlo.
- **Un cierre brusco** de CruzDiag termina también el comando de Windows que estaba en marcha.
- **Simulacro e interruptor** en Ajustes: ver los pasos sin cambiar nada, o apagar todas las soluciones. Vale también para otra ventana de CruzDiag que ya esté abierta.
- **Los informes** técnico y del cliente dicen qué se cambió y sigue cambiado, con su fecha, aunque después se haya escaneado otra vez.
- **Si algo falla,** la pantalla dice en qué paso se detuvo, y el historial, qué cambios no se hicieron. Deshacer devuelve todo lo que puede, aunque Windows rechace una parte.
- **Seguridad:** el informe recibido de un cliente nunca puede cambiar nada, nada sale marcado y no se aceptan comandos escritos. Varias pruebas vigilan que ninguna revisión ni el .exe del Cliente puedan usar las soluciones.
- **Pruebas:** GitHub rompe, resuelve y deshace cada arreglo en equipos temporales. El volumen se prueba solo con datos simulados.

## 0.11.0 · 27 dic 2026

Diagnostica mejor. Sigue siendo de solo lectura.

- **Qué más ocupa espacio:** Papelera, cachés de navegadores y de la gráfica, miniaturas, volcados, restos de Windows Update, Windows anterior e hibernación. Separa lo que se puede recuperar, lo que haría perder algo y lo que no se debe tocar. Solo mide tamaños.
- **Programas que estorban:** más de un antivirus (confirmado con Seguridad de Windows), optimizadores y programas del fabricante. El informe lleva solo números; los nombres salen en la pantalla del Técnico.
- **Instalado justo antes de los fallos:** en modo Completo, y siempre como algo "A vigilar".
- **Ajustes que causan problemas:** modo seguro, límites al arrancar, archivo de paginación, límite del procesador, proxy, archivo hosts, actualizaciones y reloj.
- **"Se queda sin espacio"** dice ahora qué lo ocupa, y un fallo de la web dice si puede venir de un proxy o de otro ajuste.
- **Los informes de la 0.9 y la 0.10** se abren igual. Los de esta versión necesitan un Técnico 0.11.
- **GitHub publica solo la edición Cliente.**
- **Seguridad:** una prueba impide que entre en el código un comando que cambie Windows.
- **Corregido:** la revisión de programas de inicio fallaba si otro programa había escrito mal su marca en Windows, y podía mostrar un nombre vacío.
- **Corregido:** buscar actualizaciones daba un error interno si GitHub cortaba la respuesta a la mitad.
- **Privacidad, corregido:** una dirección de red o un correo dentro del nombre de un programa salía en el informe si no se ocultaban los nombres. Ahora se quitan siempre.
- **Corregido:** el informe y el archivo para la IA fallaban si el nombre del usuario formaba parte de una palabra interna, como `stop`.
- **Corregido:** el Técnico rechazaba un informe con un nombre de más de 200 letras. Ahora se corta al guardar.
- **Corregido:** al ocultar los nombres, la versión de un driver o de la BIOS podía tomarse por una dirección y borrarse.

## 0.10.2 · 27 dic 2026

Mejores informes de fallo y preparación para equipos con Windows 10.

- **Informes de fallo más completos:** llevan el recorrido del error (archivo, línea y función) y la pantalla que estaba abierta.
- **Un archivo por cada error distinto.** Antes, dos errores del mismo tipo en la ventana compartían archivo y el segundo borraba los datos del primero.
- **Se anotan errores que antes se perdían:** los de la ventana fuera de un botón, los de las tareas internas y los cierres bruscos. Tras un cierre brusco, CruzDiag avisa al abrirse otra vez.
- **Ajustes > Informes de fallo:** muestra todos los de ese equipo y permite copiarlos o guardarlos en un solo archivo, con el final del registro.
- **El informe del Cliente** lleva el recorrido del error si falla una revisión, para que el Técnico lo reciba.
- **Equipos lentos:** Windows tiene 45 segundos para contestar, en vez de 20, y el tiempo que falta se ajusta al ritmo del equipo.
- **Corregido:** el .exe del Técnico decía "Windows 10 (9200)" en cualquier equipo.
- **Corregido:** con un WebView2 antiguo no se veía qué modo o nivel estaba elegido en el Técnico.
- **Seguridad:** la ventana no puede cargar nada de fuera ni abrir un archivo que se suelte encima, y las librerías y los módulos de PowerShell salen solo de la carpeta de Windows.

## 0.10.1 · 27 dic 2026

- **Ventanas nuevas**, en el Cliente y en el Técnico: tema Oscuro casi negro y tema Claro gris muy claro, paneles redondeados, botones en forma de píldora y la letra Urbanist, que va dentro del programa. El color se reserva para los estados: OK, Atención y Crítico. Las pantallas y las funciones son las mismas.
- **Modo y nivel** se eligen en una sola barra junto al buscador de Nuevo escaneo.
- **Logo** con fondo transparente.
- **Seguridad:** los programas de Windows se abren siempre con su ruta completa, y esa ruta se pregunta a Windows. Antes, un `explorer.exe` falso en la misma carpeta que CruzDiag se habría abierto al mostrar la carpeta del informe.

## 0.10.0 · 23 dic 2026

Primera versión preparada para probarse en otros equipos.

- **Icono propio** en los dos programas.
- **Licencias completas:** se añaden las de Python y WebView2, y se corrige la de proxy_tools. Van dentro del programa y se abren desde Ajustes.
- **El Técnico ya no abre una terminal con doble clic** en Windows 11 24H2 o más nuevo. Sigue siendo un solo .exe.
- **SHA-256** junto a los programas, para comprobar la descarga.
- Al subir el tag de una versión, GitHub pasa las pruebas, construye los programas y prepara un borrador para publicar.

## 0.9.0 · 23 dic 2026

Informes. Es de desarrollo y todavía no se puede descargar.

- **El Técnico abre el informe de un cliente** y obtiene el mismo diagnóstico que en ese equipo. El archivo se valida entero y nunca se ejecuta nada de él.
- **El informe del Cliente lleva ahora la evidencia:** los programas que fallaron, y el origen, el número y las fechas de los errores de Windows, sin su texto. Todo se ve antes de enviarlo. El primer aviso lo explica y vuelve a salir una vez.
- **Informe técnico,** con la conclusión, las causas, la evidencia, los pasos y la ficha del equipo si se quiere.
- **Informe para el cliente,** con logo, número de caso y palabras sencillas.
- **Archivo para la IA,** sin nombres ni datos personales. Una prueba automática lo comprueba.
- **Antes y después:** compara dos escaneos y dice qué se resolvió, qué sigue, qué es nuevo y qué no se sabe.
- Formatos HTML, Markdown y JSON, y un resumen corto para copiar en un ticket.
- **Ajustes:** exportar, importar y buscar versiones nuevas a mano. No descarga nada.
- En la terminal, `cruzdiag-tech open`, `cruzdiag-tech updates`, `settings --export` y `settings --import`.

## 0.8.0 · 23 dic 2026

Modo Profundo, solo en la edición Técnico. Es de desarrollo y todavía no se puede descargar.

- **Modo Profundo:** comprueba los archivos de Windows (`sfc /verifyonly`), su almacén de reparación (`DISM`), el sistema de archivos (`chkdsk`) y lee los discos en busca de zonas dañadas. Solo comprueba: no repara nada.
- **Estabilidad de la conexión:** 60 pruebas al router y a internet a la vez. Dice si el problema está en casa o después del router.
- **Avance dentro de cada revisión larga,** con su porcentaje y los minutos que faltan. Se puede cancelar y conserva lo ya revisado.
- **Nada queda trabajando:** si se cancela o se cierra CruzDiag, se cierra también la herramienta de Windows que estaba usando.
- Si un disco avisa de que va a fallar, CruzDiag no lo lee entero para no forzarlo.
- Una sola respuesta perdida en la prueba corta ya no sale como problema si la larga sale bien.
- La conclusión puede decir que Windows no puede repararse solo y que quizá haya que reinstalarlo conservando los archivos.
- Los fallos de disco o de hardware van delante de los demás problemas críticos.
- Los tiempos largos se muestran en minutos.

## 0.7.0 · 23 dic 2026

Modo Completo. Es de desarrollo y todavía no se puede descargar.

- **Modo Rápido o Completo en las dos ediciones.** El Completo mira los últimos 30 días y añade 9 revisiones: informes de fallo de Windows, volcados de pantallas azules, actualizaciones que fallan, drivers, tarjeta gráfica, estabilidad, memoria reservada, plan de energía y batería.
- **El Cliente puede hacer el escaneo completo.** Explica para qué sirve el permiso de administrador y también funciona sin él. No muestra causas, pasos ni comandos.
- **Cada causa dice qué se vio y con qué confianza:** Confirmado, Probable o A vigilar. Si dos revisiones ven el mismo problema, es una sola causa. Lo que solo está "A vigilar" va al final.
- **Conclusión y consejos de prevención (Técnico),** solo en el modo Completo y sin prometer nada.
- **Un fallo viejo ya no parece nuevo:** Windows repite durante meses el mismo informe de fallo. CruzDiag lo cuenta una vez y con su fecha real.
- En la terminal, `--mode quick` o `--mode full`. Los demás problemas salen con su estado y su confianza.
- El informe dice si el escaneo fue rápido o completo.
- El "Diagnóstico completo" del Técnico se llama ahora **Diagnóstico general**, para no confundirlo con el modo Completo.

## 0.6.0 · 23 dic 2026

Primera versión anotada con su número: reúne todo lo hecho desde el principio. Es de desarrollo y todavía no se puede descargar.

- Ventana de la edición Cliente con el diseño aprobado: primer uso, elegir, revisar, resultado, vista previa, correo y ajustes.
- Inglés (predeterminado) y español. Temas Oscuro y Claro.
- Guarda el informe en HTML. El correo solo se prepara; nunca se envía solo.
- **"No hay internet" ya revisa el equipo de verdad:** adaptador, dirección IP, router, internet, DNS y navegación web. Si una revisión no se puede hacer, sale como "Omitida" con su razón.
- **"Poco espacio en disco" ya revisa el equipo de verdad:** espacio del disco de Windows, de los otros discos internos y tipo de disco (SSD o mecánico). Avisa por debajo de 10 % y 50 GB libres; es crítico por debajo de 5 % y 10 GB.
- **"El equipo va lento" ya revisa el equipo de verdad:** disco de Windows, tipo de disco, memoria y procesador (promedio de 10 segundos). Avisa desde el 85 % en uso; es crítico desde el 95 %.
- **Informes de fallo del programa:** si CruzDiag falla, guarda un informe local con código, sin duplicados y con los datos personales ocultos. Se puede abrir, guardar o copiar. Nada se envía.
- Si Windows no deja copiar, CruzDiag lo avisa en vez de dejar de funcionar.
- Un error interno en la revisión de DNS ya no puede confundirse con un fallo de DNS.
- **Terminal del Técnico:** `cruzdiag-tech settings` muestra los ajustes y permite cambiar la carpeta de informes. El Cliente no cambia.
- **Escaneo en la terminal del Técnico:** `cruzdiag-tech scan` revisa "No hay internet" y muestra cada resultado. Con `--save` guarda también el informe en la carpeta elegida.
- **Causa raíz en la terminal del Técnico:** `cruzdiag-tech scan` señala un solo problema, por qué importa, cómo arreglarlo y un comando para copiar. CruzDiag no lo ejecuta. El Cliente no cambia.
- **La terminal del Técnico revisa también el equipo:** `cruzdiag-tech scan slow-pc` y `cruzdiag-tech scan low-disk` señalan el problema principal, cómo arreglarlo y qué más conviene revisar. `slow-pc` muestra además los 5 programas que más memoria y procesador usan, solo en pantalla.
- **Ficha del equipo en la terminal del Técnico:** `cruzdiag-tech device` muestra sistema, modelo, procesador, memoria, discos, último reinicio, red, batería, pantallas y hora. Los datos personales salen ocultos; `--show-personal` los muestra.
- **"El equipo va lento" cuenta los programas de inicio.** Los nombres solo salen en la pantalla del Técnico, nunca en el informe.
- **"Poco espacio en disco" dice cuánto ocupan los archivos temporales.** Solo mide; no borra nada.
- **Causa del DNS más precisa (Técnico):** si el DNS falla, pregunta a otros servidores y dice si el problema es el de este equipo o si la red lo bloquea. Los servidores se eligen con `--dns-server`.
- **Sitios de prueba propios (Técnico):** hasta 5, con `--add-site`. Si uno no abre pero hay internet, lo señala sin culpar a la conexión.
- **Límites de Atención y Crítico configurables (Técnico):** disco, memoria y procesador, con `--limit`. El Cliente usa siempre los predeterminados.
- **Correcciones:**
  - Si Windows no entrega los adaptadores, la IP, la MAC o el número de serie, la ficha dice "Omitida" en vez de "No tiene".
  - Si Windows no entrega los datos de red, se le pregunta una sola vez y no tres. Antes la espera podía llegar a un minuto.
  - Las opciones desconocidas ya no borran los ajustes, y un archivo dañado se copia antes de restaurar.
  - Si falla el guardado de un informe, ya no queda un archivo a medias.
  - Un informe de fallo viejo que no se puede borrar ya no provoca un aviso falso.
  - Una dirección vacía de Windows sale como "Windows no entregó los datos", no como error de CruzDiag.
  - Si un router o una página de acceso responde algo que no es una página web, sale como fallo de la red y no como error de CruzDiag.
  - La ventana y la terminal conservan los cambios en ajustes y límites distintos aunque guarden a la vez. Restablecer los valores predeterminados también quita los cambios recientes de la otra.
  - Cerrar el programa que recibe la salida de la terminal ya no crea un informe de fallo. Si se llena el disco al guardar la salida, CruzDiag avisa y trata de guardar el informe.
  - Una revisión que agota su tiempo ya no puede cambiar los datos de las siguientes.
  - La ventana del Técnico ya no lee los programas abiertos antes de aceptar el primer aviso.
  - Si Windows entrega datos incompletos o imposibles, la revisión sale como "Omitida" en vez de dar un resultado falso. Un disco con cifras raras no impide revisar los demás.
  - Si Windows no puede ejecutar `ping`, se prueba una conexión normal antes de decir si hay internet.
  - La dirección IP y el router ya no se toman de un adaptador que no es el que da la salida.
  - "No se encontraron problemas" ya no aparece si alguna revisión se omitió, y la vista previa del Cliente avisa si el escaneo quedó incompleto.
  - Los nombres de los programas de inicio salen del mismo escaneo que su número.
  - Guardar informes, fallos y registro desde dos ventanas a la vez ya no pierde ninguno. Una carpeta sin permiso da el aviso al momento.
  - Los informes de fallo ocultan también las direcciones web y las contraseñas.
  - Si se cambian varios ajustes casi a la vez, ya se guardan todos. Antes, alguno podía dar error y no guardarse.
- **Registro más útil:** duración de cada revisión, resultados corregidos, revisiones no probadas, cancelaciones, versiones y fallos de los programas de Windows. También dice por qué no se pudo guardar un archivo o entender una respuesta de Windows, sin datos personales.
- **La versión que muestra CruzDiag ya es la real (0.6.0)** y está escrita en un solo lugar. Los informes de fallo de versiones distintas ya no se mezclan.
- **Pruebas automáticas en GitHub:** cada PR y cada cambio en `main` se revisa en un Windows limpio.
- **Pruebas de la ventana:** se abre la ventana real, oculta, y se recorren todas sus pantallas en inglés y español.
- La interfaz quedó dividida en una parte común y otra del Cliente, lista para la ventana del Técnico. El Cliente se ve igual. Hay una página de arquitectura en la wiki.
- **Primer .exe del Cliente:** un solo archivo que no lleva nada del Técnico, y una prueba lo comprueba. Es solo para pruebas; todavía no se reparte.
- Si el equipo no tiene WebView2, un mensaje de Windows lo explica y dice dónde conseguirlo.
- **Ventana del Técnico, primera parte:** `cruzdiag-tech` sin nada más la abre. Tiene menú lateral, Primer uso, Inicio (síntomas, último informe y resumen del equipo) y cambio de idioma y tema al momento. Las demás pantallas llegan en los próximos pasos.
- **Nuevo escaneo en la ventana del Técnico:** por síntoma, diagnóstico completo o revisiones elegidas a mano, con buscador y tiempo estimado siempre a la vista.
- **Escaneo en curso en la ventana del Técnico:** progreso, estado de cada revisión y registro con hora. Cancelar pide confirmación y conserva lo ya revisado.
- **Resultados en la ventana del Técnico:** problema principal con su porqué, sus pasos y un comando para copiar; los demás problemas se despliegan. Incluye la comparación de DNS, los sitios propios, los programas que más consumen y los que arrancan con Windows.
- **Ficha del equipo en la ventana del Técnico:** los datos personales no se leen hasta que se pide mostrarlos.
- **Informes en la ventana del Técnico:** vista previa del último escaneo, guardar, abrir la carpeta y elegir otra si no se puede guardar. Desde ahí se vuelve a los resultados sin repetir el escaneo.
- **Ajustes completos en la ventana del Técnico:** carpeta, límites, servidores DNS y sitios. Un valor que no sirve muestra su error junto al campo.
- **Primer .exe del Técnico:** la ventana y los comandos de la terminal en un solo archivo. Es solo para pruebas.
- Si se cambia el idioma después de guardar un informe, al guardar otra vez se crea uno en el idioma nuevo, en las dos ediciones.
- **Diagnóstico completo:** da una causa por problema.
- Si el router no responde y nada pudo aclarar si funciona, CruzDiag lo dice en vez de callarlo, también en la terminal.
- Durante un escaneo, el teclado ya no pierde su sitio cada vez que termina una revisión, en las dos ediciones.
- **Nivel Avanzado (Técnico):** se elige en Nuevo escaneo o con `--level`, y se recuerda. Si falta el permiso de administrador, lo explica y permite reiniciar CruzDiag con él o seguir igual.
- **Salud de los discos (Técnico, Avanzado):** avisa si un disco dice que va a fallar o está muy gastado. Va en "El equipo va lento" y en el diagnóstico completo.
- **"Programas que se cierran" ya revisa el equipo de verdad:** fallos de los últimos 7 días, espacio del disco de Windows y memoria. Avisa si el mismo programa falló 3 veces o más. Los nombres solo salen en la pantalla del Técnico, nunca en el informe. En la terminal: `cruzdiag-tech scan apps-closing`.
- **El informe dice de qué equipo es:** nombre, usuario, marca y modelo, en pantalla, en el informe, en el nombre del archivo y en el asunto del correo. Una casilla oculta los nombres; en la terminal, `--hide-names`. Las direcciones de red y el número de serie siguen ocultos. El primer aviso lo explica, y quien ya lo aceptó lo ve una vez más.
- **"No hay sonido" ya revisa el equipo de verdad:** servicio de audio, salida que usa Windows, y volumen o silencio. No lee el nombre de los dispositivos ni reproduce ningún sonido. En la terminal: `cruzdiag-tech scan no-audio`. El diagnóstico completo lo incluye.
- **"No lo sé" ya revisa el equipo de verdad:** hace todas las revisiones básicas en unos 27 segundos. **Ya no queda ningún resultado de ejemplo.**
- **Reinicio pendiente:** avisa si Windows espera un reinicio para terminar una actualización. Va en "El equipo va lento", "No lo sé" y el diagnóstico completo.
- **Revisiones de Windows (Técnico, Avanzado):** errores importantes de los últimos 7 días, servicios esenciales, dispositivos con error y actualizaciones pendientes, sin conectarse a internet. Los errores que CruzDiag no conoce se cuentan como "Sin clasificar". Los nombres solo salen en pantalla, nunca en el informe.
- **Seguridad y hardware (Técnico, Avanzado):** antivirus, firewall, cifrado del disco (BitLocker), TPM con Secure Boot y BIOS, sin permiso de administrador. Avisa si nada protege el equipo, si las definiciones tienen más de 7 días, si el firewall está desactivado, si BitLocker está suspendido o si el TPM tiene un error. Lo demás es solo información. La versión de la BIOS solo sale en pantalla.
- **Datos avanzados en la Ficha del equipo (Técnico, Avanzado):** discos, seguridad, errores, dispositivos, programas de inicio y actualizaciones, debajo de lo de siempre. En la terminal, `cruzdiag-tech device --level advanced`. Además, cada parte de la Ficha tiene un tiempo máximo, para que una que no responde no la detenga.
- **Diagnóstico completo en la terminal del Técnico:** `cruzdiag-tech scan full` hace las mismas revisiones que la ventana, en Básico y en Avanzado.
- GitHub muestra en cada PR qué parte del código ejecutan las pruebas. Solo informa.
- La fecha de la BIOS sale siempre con dos cifras en el mes y el día (2025-04-29).
- Los ajustes del Técnico aclaran que los servidores DNS para comparar no cambian el DNS de Windows.
- Wiki en español de las seis revisiones y de los informes de fallo.
