# Changelog (Bitácora)

## Sin publicar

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
- **Registro más útil:** duración de cada revisión, resultados corregidos, revisiones no probadas, cancelaciones, versiones y fallos de los programas de Windows.
- **Pruebas automáticas en GitHub:** cada PR y cada cambio en `main` se revisa en un Windows limpio.
- **Pruebas de la ventana:** se abre la ventana real, oculta, y se recorren todas sus pantallas en inglés y español.
- La interfaz quedó dividida en una parte común y otra del Cliente, lista para la ventana del Técnico. El Cliente se ve igual. Hay una página de arquitectura en la wiki.
- **Primer .exe del Cliente:** un solo archivo que no lleva nada del Técnico, y una prueba lo comprueba. Es solo para pruebas; todavía no se reparte.
- Si el equipo no tiene WebView2, un mensaje de Windows lo explica y dice dónde conseguirlo.
- **Ventana del Técnico, primera parte:** `cruzdiag-tech` sin nada más la abre. Tiene menú lateral, Primer uso, Inicio (síntomas, último informe y resumen del equipo) y cambio de idioma y tema al momento. Las demás pantallas llegan en los próximos pasos.
- Wiki en español de las seis revisiones y de los informes de fallo.
- **Los demás síntomas todavía dan resultados de ejemplo**, y la ventana y el informe lo dicen.
