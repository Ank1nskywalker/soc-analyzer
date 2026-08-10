# Registro de cambios

Todos los cambios relevantes de este proyecto se documentan en este archivo.

El formato sigue la convención de [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/)
y el versionado sigue [Versionado Semántico](https://semver.org/lang/es/).

## Cómo leer los números de versión

Se usan tres números: `MAYOR.MENOR.PARCHE`

| Número | Cuándo cambia | Ejemplo |
|---|---|---|
| **MAYOR** | Cambios que rompen el uso anterior: hay que ajustar archivos o rehacer algo | `1.0.0` → `2.0.0` |
| **MENOR** | Funcionalidad nueva que no rompe nada de lo anterior | `0.4.0` → `0.5.0` |
| **PARCHE** | Correcciones y mejoras menores | `0.5.0` → `0.5.1` |

Mientras la versión mayor sea `0`, el proyecto se considera en desarrollo: la
interfaz puede cambiar entre versiones menores.

Cada entrada se agrupa en cuatro categorías: **Agregado** (funcionalidad nueva),
**Cambiado** (comportamiento que se modificó), **Corregido** (errores resueltos)
y **Seguridad** (cambios con impacto en la protección de datos o credenciales).

---

## [Sin publicar]

Funcionalidad prevista para las próximas versiones:

- Generación automática del informe de incidente
- Regla de detección para intentos de compromiso sin éxito

---

## [0.20.2] — 2026-08-10

### Cambiado

- El mensaje de despedida al salir pasó de «Hasta luego» a «May the force be
  with you», a pedido del usuario. Se mantiene en ASCII puro, de modo que se
  muestra igual en los terminales que no admiten Unicode y que la aplicación
  ya contempla.

---

## [0.20.1] — 2026-08-10

### Corregido

- **El impacto que muestra la whitelist antes de guardar prometía de más.**
  Contaba toda alerta que tuviera esa dirección de origen, sin distinguir qué
  regla la había generado. Agregar el rango de una dirección con alertas de R1
  y R3 anunciaba dos alertas evitadas y desaparecía una sola.

  R1 no consulta la whitelist a propósito: una fuerza bruta desde una dirección
  corporativa sigue siendo una fuerza bruta. Su alerta sobrevive, y el número
  anunciado no se cumplía.

  Un número que promete algo que después no ocurre es peor que no mostrar
  ninguno: la próxima vez el usuario no le cree, y con razón. Ahora se cuentan
  solo las alertas de las reglas que efectivamente consultan la whitelist —R3
  para los rangos, R2 y R3 para las cuentas de servicio—.

  La comprobación automática correspondiente dejó de contrastar contra un
  número escrito a mano: agrega el rango, vuelve a ejecutar la detección y
  compara la diferencia real. Un valor esperado escrito a mano habría aceptado
  el defecto si se hubiera escrito con el mismo criterio equivocado.

---

## [0.20.0] — 2026-08-10

La whitelist corporativa se vuelve editable desde la aplicación, y la
exclusión de cuentas de servicio pasa a aplicarse donde efectivamente
producía falsos positivos.

### Agregado

- **Opción 12 del menú: «Whitelist corporativa»** (`whitelist.py`). Permite
  ver los rangos y cuentas cargados, agregar y quitar elementos, y recarga el
  dataset al salir para que el cambio tome efecto.

  La whitelist siempre fue configurable por archivo. El problema es que
  «configurable por archivo» exige, en la práctica, saber que el archivo
  existe, dónde está, qué sangría lleva el YAML y que después hay que volver a
  cargar el dataset. Quien nunca usó la aplicación no sabe nada de eso, y una
  configuración que solo puede tocar quien ya la conoce no reduce ningún falso
  positivo.

- **Validación antes de guardar.** Un CIDR mal tipeado que llegue al archivo
  rompe la carga del dataset entera, y el error aparece después, en otra
  pantalla, sin relación aparente con lo que se editó. Ahora se valida al
  escribirlo: se acepta una dirección suelta y se la normaliza a /32, y se
  canoniza el rango, de modo que `10.10.5.14/16` se guarda como
  `10.10.0.0/16`.

- **Advertencia sobre rangos demasiado amplios.** Un rango excesivo en la
  whitelist no produce un error: produce silencio. Agregar `0.0.0.0/0`
  desactiva la regla de origen no habitual por completo, y la aplicación
  seguiría informando cero alertas como si todo estuviera en orden. Es la
  forma más fácil de romper una detección sin darse cuenta.

  La advertencia no impide nada: puede haber motivos legítimos, y una
  herramienta que se niega a aceptar lo que el usuario sabe que corresponde
  termina usada por afuera.

- **El impacto del cambio se muestra antes de guardarlo**: cuántas alertas del
  análisis en curso dejaría de generar el elemento que se está agregando. Una
  whitelist se toca para reducir falsos positivos; ver cuántos reduce convierte
  una decisión a ciegas en una con evidencia.

- **Las descripciones de cada elemento se conservan.** El archivo se reescribe
  entero al guardar, así que el módulo trae su propio lector línea por línea:
  el lector de YAML descarta los comentarios, y sin ellos `10.10.0.0/16` es un
  número, mientras que «Red interna de oficinas» permite decidir seis meses
  después si todavía corresponde. Al agregar un elemento se pide su
  descripción, de modo que el dato pasa a ser estructurado en lugar de un
  comentario suelto.

- **Cinco comprobaciones automáticas**: que guardar y releer no pierda nada y
  que el archivo escrito siga siendo legible por la ingesta, la advertencia
  sobre rangos amplios, la validación de lo que se escribe, la exclusión en R2,
  y el cálculo de impacto. El total pasa de 115 a 120.

### Corregido

- **La regla R2 no consultaba la whitelist.** La exclusión de cuentas de
  servicio solo aplicaba a la regla de origen no habitual, de modo que una
  cuenta automatizada de respaldo que tocara un archivo confidencial de
  madrugada generaba alerta.

  Es exactamente el falso positivo que una whitelist existe para evitar: para
  esa cuenta el horario no es anómalo, es su horario. En el conjunto de
  ejemplo no se manifestaba porque `admin_svc` solo toca archivos de
  clasificación interna y en horario laboral, pero el hueco estaba.

  La exclusión sigue dependiendo del interruptor `excluir_cuentas_servicio` de
  `config.yaml`, igual que en R3.

### Cambiado

- **`dominios_confiables` queda declarado como reservado.** Se conserva en el
  archivo, pero tanto el comentario como la pantalla de la aplicación aclaran
  que ninguna regla lo consulta: los registros analizados no traen un campo de
  dominio contra el cual compararlo. Una entrada de whitelist que parece
  filtrar y no filtra es peor que no tenerla, porque induce a creer que algo
  quedó excluido.

- Las opciones de menú posteriores a la 12 corren un lugar: ajustes de
  detección pasa a 13, redacción asistida a 14 y verificar instalación a 15.

---

## [0.19.1] — 2026-08-10

### Corregido

- **La marca de generación del aviso por webhook usaba la hora del equipo.**
  El mismo objeto JSON declaraba `"zona_horaria": "VET"` y estampaba
  `"generado": "...-03:00"`: dos datos contradictorios en el mismo mensaje.
  Ocurría al ejecutar el análisis desde un huso distinto al de la organización
  analizada, que es exactamente el caso que la aplicación tiene que resolver.

  Quien recibe la notificación no tiene forma de saber cuál de los dos rige, y
  una hora que no se puede ubicar no sirve para correlacionar con nada, que es
  para lo que está.

  La marca ahora se calcula en la zona declarada, con el mismo criterio que la
  fecha de emisión del informe y la de consulta de las fuentes de inteligencia.
  Es el tercer lugar donde aparecía el mismo defecto; una comprobación
  automática lo vigila ahora en dos husos distintos, para que no haya un cuarto.

---

## [0.19.0] — 2026-08-10

Notificación de alertas de severidad alta por webhook. Con esto queda cubierto
el último punto pendiente del enunciado.

### Agregado

- **Envío de alertas de severidad alta a un webhook** (`notificacion.py`).
  Apenas terminan la detección y la correlación, la aplicación ofrece avisar al
  equipo.

  Se ubica ahí y no al final del análisis a propósito: el sentido de un webhook
  es la velocidad, avisarle a quien está de guardia. Esperar a que se redacte el
  informe y se convierta el PDF desperdicia justamente eso.

- **Tres destinos, detectados por la URL.** Slack, Discord y cualquier endpoint
  propio aceptan un POST con cuerpo JSON, pero esperan claves distintas: `text`
  en Slack, `content` en Discord, estructura libre en el resto. Mandarle a uno
  el cuerpo del otro no llega y no produce error visible.

  El formato se deduce del dominio en lugar de configurarse. Si hubiera que
  declararlo aparte, la mitad de las veces quedaría mal declarado y el envío
  fallaría sin motivo aparente.

- **Un solo mensaje agrupado**, no uno por alerta. Seis mensajes seguidos son
  ilegibles en un canal, y además chocan con los límites de envío: Slack admite
  alrededor de uno por segundo y Discord treinta por minuto. Para Discord se
  recorta el cuerpo si supera los 2.000 caracteres, porque el servicio rechaza
  el mensaje entero en lugar de truncarlo.

- **El cuerpo exacto se muestra antes de enviarlo**, y el envío requiere
  confirmación. Una notificación viaja a un canal, que es un destino más laxo
  que un informe clasificado: se reenvía, se cita y queda alojado en una
  plataforma de terceros. Ver lo que sale es la única forma de saber lo que
  sale.

- **Aviso al detectar servicios públicos de captura de webhooks**
  —webhook.site, RequestBin, Pipedream y equivalentes—. No autentican a quien
  lee: cualquiera con la URL ve el contenido. Sirven para probar con datos de
  ejemplo, no para operar con registros reales, y la aplicación lo dice antes
  de enviar en lugar de dejarlo pasar.

- **Opción 9 del menú**, para notificar sin repetir el análisis completo.

- **El informe declara la notificación** entre las acciones ejecutadas por la
  herramienta, con la cantidad de alertas y el destino. Solo se declara el
  envío que efectivamente salió: un intento fallido no es una notificación, y
  si el equipo no la recibió, el informe no puede decir que se le avisó.

- **Cinco comprobaciones automáticas**: cuerpo correcto por destino, respeto
  del límite de Discord, que un fallo de envío no interrumpa ni se declare,
  reconocimiento de endpoints públicos, y tratamiento de la URL como
  credencial. El total pasa de 109 a 114.

### Seguridad

- **La URL del webhook se guarda como credencial**, en `~/.soc-analyzer/` junto
  a las claves de API y fuera de la carpeta del proyecto. No parece una
  credencial, pero lo es: quien la tenga puede publicar en ese canal sin
  autenticarse de ninguna otra forma. En `config.yaml` habría quedado expuesta,
  porque ese archivo se comparte.

- **Se muestra enmascarada** al confirmar el envío: el dominio visible, para
  que el usuario confirme que apunta a donde cree, y el token oculto. Una URL
  impresa entera en pantalla termina en una captura, en un registro de terminal
  o en un ticket.

- **Aviso si la URL usa `http://` sin cifrar**: las alertas viajarían legibles
  por la red.

### Cambiado

- **La numeración del menú se alinea a la derecha.** Con indentación fija, las
  opciones de dos dígitos empujaban su texto una columna y la lista dejaba de
  leerse como una columna.

- Las opciones de configuración pasan de 9–13 a 10–14, por la opción nueva.

---

## [0.18.1] — 2026-08-10

### Cambiado

- **El encabezado de la aplicación muestra la fecha del día** en lugar de la
  fecha de publicación de la versión. Quien ejecuta la herramienta necesita
  saber en qué día está trabajando; la fecha de la versión ya está implícita en
  su número y sigue disponible en el registro de cambios.

  La fecha se calcula en la zona horaria que la organización declara, no en la
  del equipo. Es el mismo criterio que aplica el informe a su fecha de emisión:
  ejecutar el análisis desde otro huso haría que la pantalla muestre un día y
  el informe otro, sin forma de saber cuál rige. Si la configuración todavía no
  se cargó, cae a la hora local, que es lo único disponible en ese momento.

- **El subtítulo de la aplicación menciona el triage.** Decía «Detección,
  enriquecimiento e informe» y omitía una de las etapas que el analista
  efectivamente ejecuta.

- **El texto que ofrece generar la regla YARA-L se acortó.** La aclaración de
  que YARA-L es el lenguaje de reglas de Google SecOps sobraba: quien usa la
  herramienta ya lo sabe, y el archivo generado lo explica igual en su
  encabezado.

### Agregado

- Una comprobación automática sobre la fecha del encabezado: que use la zona
  declarada, que respete el formato, y que siga funcionando cuando la
  configuración todavía no se cargó. El total pasa de 108 a 109.

---

## [0.18.0] — 2026-08-09

Traslado de la detección al SIEM. Es el punto que cierra el circuito con el
que nació el proyecto: un SIEM no detectó un compromiso de credenciales que sí
encontró un analista revisando los registros a mano. Detectarlo con esta
herramienta resolvía la mitad; la otra mitad es que el SIEM lo detecte solo la
próxima vez.

### Agregado

- **Traducción de la regla R1 a YARA-L 2.0**, el lenguaje de reglas de Google
  SecOps (`yaral.py`). Al terminar el triage y antes de redactar el informe, la
  aplicación ofrece generar el archivo `R1_fuerza_bruta.yaral`.

  Se eligió R1 y no otra por dos razones. Es la que identificó el compromiso, y
  es la única de las tres que ejercita la correlación entre eventos: dos
  variables de evento unidas por un marcador, una ventana temporal y un conteo.
  R2 y R3 son reglas de evento único y no muestran lo que hace interesante al
  lenguaje; explicar la estructura con cualquiera de ellas dejaría una regla de
  cuatro líneas.

- **La explicación de la estructura viaja dentro del propio archivo**, como
  comentarios de encabezado. El archivo sigue siendo YARA-L válido y se pega en
  el editor de reglas de SecOps sin editar nada. Un documento aparte se separa
  de la regla en la primera modificación; un comentario en el encabezado, no.

  Además de la estructura, el encabezado declara qué detecta, cuántas alertas
  habría generado sobre el período analizado, las tres verificaciones que
  conviene hacer antes de activarla y el límite conocido de la regla.

- **Sección «Trabajo proactivo con Detection Engineering»** en el informe, con
  la regla generada, su técnica de ATT&CK y las alertas que habría producido.

  Va entre las acciones ejecutadas por la herramienta y no entre las del
  analista: generar el archivo lo hizo la aplicación y es comprobable —está o
  no está—. Lo que corresponde a una persona, que es el despliegue en el SIEM,
  la validación en modo prueba y el ajuste de umbrales, se declara como
  pendiente y no como hecho.

- **Los umbrales de la regla salen de `config.yaml`**, no están escritos en el
  código. Si la aplicación estuviera configurada en 4 fallos y la regla dijera
  5, el informe afirmaría que la regla desplegada reproduce la detección que
  produjo los hallazgos, y sería falso. Una comprobación automática lo vigila:
  genera la regla con dos configuraciones distintas y verifica que el resultado
  cambie.

- **Cinco comprobaciones automáticas** sobre la regla: umbrales tomados de la
  configuración, las cinco secciones del lenguaje en el orden que exige,
  presencia de la comparación temporal que ordena los eventos, que no se ofrezca
  la regla sin alertas que la respalden, y que el nombre del archivo sea
  utilizable en los tres sistemas operativos. El total pasa de 103 a 108.

### Quitado

- **La nota sobre lo que la herramienta no puede constatar**, en el protocolo de
  respuesta del analista. Era la aplicación hablando de sí misma dentro de un
  documento dirigido a terceros: al lector no le compete qué puede o no puede
  hacer la herramienta, y la justificación sobre plantillas vacías era
  argumentación de diseño, no contenido de informe.

  La responsabilidad sobre esas acciones queda establecida por la firma del
  analista en la portada, con nombre y cargo. Es la decisión de quien firma el
  documento y responde por lo que dice.

### Nota sobre el nombre del archivo

Se descartó nombrar el archivo por el título de la regla —«YARA - Fuerza bruta
/ Credential Access»— porque contiene una barra, que es separador de
directorios en los tres sistemas operativos: crear ese archivo falla o produce
una carpeta. El nombre `R1_fuerza_bruta.yaral` es a la vez nombre de archivo
portable e identificador dentro del SIEM, y ninguno de los dos admite lo que
admite un título.

---

## [0.17.1] — 2026-08-09

### Corregido

- **La advertencia de uso del anexo C contradecía la clasificación del
  documento.** Decía que las cuentas y los archivos «no deben compartirse
  fuera de los destinatarios designados», que era el texto de una
  clasificación anterior, mientras la portada declara desde la versión 0.17.0
  una restricción distinta: dentro de la organización nombrada y con necesidad
  de conocer.

  Dos reglas de manejo sobre lo mismo, dentro del mismo documento, no
  restringen: le dejan al lector elegir cuál aplica. La advertencia ahora
  repite la restricción de la portada en lugar de enunciar una propia, y toma
  el nombre de la organización de la configuración, igual que aquella.

  La comprobación del anexo C se extendió para que vigile esta coincidencia:
  si el texto de «destinatarios designados» reaparece, falla.

---

## [0.17.0] — 2026-08-09

Ajustes de clasificación y de presentación del informe, pedidos tras revisar
la emisión de la versión anterior. Ninguno altera el análisis: cambian qué
dice el documento sobre su propio manejo y cómo se leen sus anexos.

### Cambiado

- **La instrucción de manejo TLP nombra la organización.** Decía «puede
  compartirse únicamente dentro de la organización del destinatario, según
  necesidad de conocer». Obligaba a quien recibe el informe a deducir de qué
  organización se trata, y una instrucción de manejo que hay que interpretar
  deja de restringir con precisión.

  El texto nuevo nombra la organización, declara el propósito de la
  restricción y enumera de forma expresa a quién no alcanza:

  > El destinatario puede compartir esta información únicamente dentro de
  > {organización}, y solo con personal que tenga necesidad de conocer, con el
  > fin de proteger a la organización y prevenir daño adicional. No puede
  > compartirse con clientes, terceros, proveedores ni contratistas del
  > destinatario.

  Esa última frase es la que hace el trabajo. La diferencia entre AMBER y
  AMBER+STRICT es justamente si los clientes del destinatario quedan
  incluidos, y era lo único que el texto anterior no decía.

  Si la organización no está configurada, la frase vuelve a «la organización
  del destinatario»: es menos preciso, pero no queda coja.

- **La palabra AMBER va destacada** en la etiqueta de clasificación, en la
  portada, en el pie y en la tabla de metadatos. En un vistazo rápido, lo que
  distingue este documento de uno de difusión libre es esa palabra; el sufijo
  +STRICT acota su alcance pero no es la señal de alarma. El resalte se aplica
  solo donde corresponde: en TLP:CLEAR o TLP:RED no hay nada que destacar.

- **El anexo C pasa a llamarse «Indicadores de compromiso y artefactos».** El
  título anterior anunciaba solo indicadores y la tabla contenía además
  cuentas y archivos, que no lo son.

### Agregado

- **Columna «Clasificación» en el anexo C**, en primer lugar, con dos valores:

  - **IOC** para las direcciones IP. Describen infraestructura del adversario
    y su valor está en buscarlas en otros registros y en compartirlas: sirven
    fuera de esta organización.
  - **Artefacto** para las cuentas comprometidas y los archivos alcanzados.
    Son elementos propios, solo tienen sentido puertas adentro, y difundirlos
    expone en lugar de ayudar.

  Sin la distinción, quien quisiera compartir el anexo con otro equipo tenía
  que decidir elemento por elemento cuál podía salir. La advertencia de uso al
  pie ya explicaba la diferencia en prosa; la columna la hace operativa.

- **Tres comprobaciones automáticas** sobre estos cambios: que la instrucción
  de manejo nombre la organización y excluya a terceros, que el resalte de
  AMBER se aplique solo donde corresponde, y que el anexo C clasifique cada
  fila. El total pasa de 100 a 103.

---

## [0.16.0] — 2026-08-09

Revisión de consistencia del informe. Los defectos que se corrigen se
detectaron leyendo un informe ya emitido: ninguno impedía que la aplicación
funcionara, y todos comprometían lo que el documento afirma. Un informe de
incidente que se contradice a sí mismo pierde autoridad antes de que se
discuta su contenido.

### Quitado

- **Sección «Relato de los hechos».** Reescribía la cronología en prosa con el
  modelo local. Se retira porque introducía errores que la verificación no
  podía detectar, y no aportaba ningún dato que la cronología, la secuencia
  numerada y las fichas de incidente no dieran ya con marcas temporales
  exactas.

  El defecto de fondo estaba en el control, no en el texto: la comprobación de
  cifras inventadas busca dígitos, y esta sección enunciaba las cantidades en
  palabras —«cinco intentos fallidos», «doscientos cincuenta segundos»—. Un
  texto sin un solo dígito atravesaba la verificación entera sin ser
  comprobado. En una emisión real eso dejó pasar «cuatro minutos y doscientos
  cincuenta segundos», que se contradice solo, y un párrafo cortado a mitad de
  oración. Una sección que no agrega dato alguno y sí agrega una vía de error
  no se corrige: se saca.

  Se retira también `INSTRUCCION_NARRATIVA` de `asistente.py`, y no solo su
  uso, para que no quede disponible un encargo al modelo cuya salida la
  verificación no cubre. El párrafo de «Lectura para la conducción» permanece:
  reformula hechos que ya están en las tablas y se le exige expresamente no
  contener cifras, condición que sí se comprueba.

- **T1039 — Data from Network Shared Drive** como técnica de la regla R2. El
  registro de acceso a archivos trae marca temporal, usuario, nombre de
  archivo, clasificación y acción, y ningún campo que indique dónde reside el
  archivo. T1039 afirma que el dato estaba en un recurso compartido de red:
  era una suposición razonable, no un hallazgo.

  No se reemplaza por otra técnica porque no la hay. Todas las técnicas de la
  táctica Collection especifican el origen del dato —sistema local, recurso
  compartido, repositorio de información, almacenamiento en la nube, medio
  removible— y elegir cualquiera sería cambiar una afirmación no sostenida por
  otra. La táctica sí se sostiene, de modo que la regla declara **Collection
  (TA0009) sin técnica asignada**, y el anexo B explica por qué el mapeo se
  detiene ahí. Un mapeo que no distingue lo observado de lo supuesto deja de
  ser verificable, que es lo único que lo hacía valioso.

### Corregido

- **Inicio y duración de cada incidente se medían desde momentos distintos.**
  La duración se calcula desde el primer intento fallido de la serie, pero el
  inicio mostraba la marca de la primera alerta, que en la fuerza bruta apunta
  al acceso exitoso y llega minutos después. Con dos anclas, inicio + duración
  no daba fin: INC-001 declaraba cuatro minutos de duración con sus dos
  eventos en la misma marca temporal, y el lector no podía rehacer la cuenta
  con lo que el informe le mostraba. Ahora ambos se anclan al comienzo de la
  actividad, se agrega la fila «Fin», y la secuencia incluye el primer intento
  fallido con la aclaración de que no genera alerta propia.

- **El período analizado se declaraba mal.** El resumen afirmaba que los
  eventos estaban «registrados entre» las fechas de la primera y la última
  alerta, cuando el conjunto de entrada abarca varios días más. Además de ser
  inexacto, jugaba en contra del propio análisis: ocultaba que los días
  previos y posteriores también se examinaron y salieron limpios, que es lo
  que acota el episodio. La tabla ahora distingue «Período analizado» de
  «Período de la actividad detectada».

- **La conclusión omitía los incidentes de severidad crítica.** Enumeraba solo
  los de severidad alta, de modo que quien leía únicamente el cierre —que es
  lo que hace la mayoría— se llevaba una severidad menor que la real,
  contradicha por el resumen ejecutivo de la primera página.

- **La sección de inteligencia no cumplía lo que ella misma promete.** Su
  párrafo de apertura declara que muestra cada fuente por separado en lugar de
  reducirlas a un valor único, y a continuación imprimía exactamente un valor
  único: «2 de 4 adversas». Se agrega la tabla «Qué informó cada fuente». Dos
  fuentes de reputación coincidiendo no vale lo mismo que una de reputación y
  una de geolocalización, y esa diferencia era invisible.

- **La etiqueta TLP y la instrucción de manejo se contradecían.** La portada
  rotulaba TLP:AMBER, que autoriza a compartir con la organización del
  destinatario y sus clientes, mientras el aviso exigía destinatarios
  designados, que es una restricción distinta. Eran dos textos independientes
  que nadie mantenía sincronizados. Ahora la instrucción se deriva de la
  etiqueta y no puede discrepar, y la clasificación aparece en el encabezado
  de cada página: una hoja suelta impresa del documento viajaba sin rótulo
  propio.

- **Un incidente de una sola alerta se describía en plural.** «Simultáneo (las
  alertas comparten marca temporal)» con una única alerta es un error de
  concordancia sobre un hecho que además no ocurrió. Ahora dice «instantáneo
  (un único evento registrado)».

- **La severidad crítica se imprimía sin tilde.** Es una clave interna, y las
  claves conviene que no lleven acentos; pero una clave no es texto
  publicable. Se agrega una tabla de presentación que no altera los valores
  internos.

- **El resumen atribuía a los incidentes de severidad alta un rasgo común a
  todos**: el acceso exitoso desde una dirección ajena. Lo que efectivamente
  los separa es haber llegado por adivinación de contraseña sin actividad
  posterior registrada.

### Agregado

- **Zona horaria declarada en el informe.** Ninguna marca temporal la llevaba.
  Correlacionar con el registro de otro sistema, con un proveedor o con una
  autoridad exige saber respecto de qué está expresada una hora; sin eso, las
  del informe no son utilizables fuera de él. Se declara una vez en el
  encabezado, junto con el hecho de que los registros de origen no consignan
  zona y se interpretan en la declarada por la organización.

  La fecha de emisión, además, se calcula en esa zona. Antes tomaba la hora
  del equipo: ejecutar el análisis desde un huso distinto al de la
  organización analizada hacía que el informe declarara una hora falsa.

  El valor se guarda como desplazamiento fijo respecto de UTC y no como nombre
  de zona. El módulo `zoneinfo` necesita la base de datos de zonas del sistema
  operativo, que Windows no trae: usarlo obligaría a instalar `tzdata` y
  rompería el principio de que la aplicación no requiere dependencias.
  Venezuela no aplica horario de verano desde 2016, de modo que un
  desplazamiento fijo es exacto todo el año.

- **Declaración de confianza por hallazgo**, al cierre de la conclusión. Un
  informe que enuncia todos sus hallazgos con el mismo tono los vuelve
  equivalentes ante el lector, y no lo son: la adivinación de contraseñas se
  lee entera del registro de autenticación, mientras que la procedencia ajena
  depende de que la lista de rangos legítimos esté completa y actualizada. El
  nivel se deriva de qué sostiene cada afirmación, no se elige a mano.

- **Fecha de consulta de las fuentes de inteligencia.** El dato ya se
  registraba y no se mostraba. La reputación de una dirección cambia de una
  semana a la otra: sin la fecha, la tabla no es reproducible ni auditable, y
  dentro de seis meses nadie puede distinguir si un resultado distinto
  significa que la dirección cambió o que la consulta se hizo mal. La marca se
  guarda ahora con zona horaria explícita, por la misma razón que la fecha de
  emisión.

- **Revisión del documento y número de ticket** en el encabezado. Un informe
  de incidente se reemite cuando llega telemetría nueva o cambia una
  conclusión; sin número de revisión, dos copias con contenido distinto son
  indistinguibles y no hay forma de saber cuál es la vigente. El ticket lo
  vincula con el caso en el sistema de gestión, que es como el resto de la
  organización conoce el episodio.

- **Criterios que estaban en el código pero no en el informe.** La severidad
  de R2 depende de la acción —lectura da media, descarga da alta— y el anexo
  mostraba dos alertas de la misma regla con severidades distintas sin decir
  por qué. Las dos reglas que elevan un incidente a severidad crítica se
  explicaban dentro de cada ficha, de modo que parecían decisiones tomadas
  caso por caso; son criterios fijos y ahora se enuncian junto a las reglas de
  detección.

- **Siete comprobaciones automáticas** que vigilan estas correcciones. No son
  pruebas genéricas: cada una corresponde a un defecto encontrado en un
  informe ya emitido, y existe para que ese defecto no vuelva. El total pasa
  de 92 a 99.

### Cambiado

- **La lista de acciones del analista dejó de presentarse como ejecutada.**
  Figuraba bajo el título «Acciones ejecutadas» y enumeraba doce acciones que
  la herramienta no ejecuta ni observa: verificación del segundo factor,
  notificación fuera de banda, búsqueda cruzada. El informe ya aplicaba el
  criterio correcto a los tiempos de contención, consignándolos como
  atestación y no como medición; faltaba aplicarlo acá. Ahora la sección se
  titula «Protocolo de respuesta del analista» y declara de entrada que la
  herramienta no verifica esa lista.

- **Los tiempos de contención se presentan como plazo comprometido y no como
  momento medido.** Cinco episodios contenidos a exactamente sesenta minutos
  no le resultan creíbles a nadie: delata que el número salió de un parámetro
  de configuración y no de un reloj. Declararlo como objetivo dice lo mismo
  sin afirmar de más, y deja visible qué haría falta para convertirlo en
  medición: registrar la hora real de cada acción en el sistema que la
  ejecutó.

- **Las alertas guardan su táctica ATT&CK** en lugar de deducirla después a
  partir de la técnica. La táctica es un dato del análisis, no una inferencia
  posterior, y sigue disponible cuando la técnica no puede determinarse. Los
  archivos de alertas incorporan la columna correspondiente.

---

## [0.15.0] — 2026-08-09

### Agregado

- **Sección de impacto.** El informe describía qué había pasado y nunca decía
  qué significaba para la organización. `customer_database_export.csv` figuraba
  como un nombre de archivo; ahora figura como datos personales de clientes cuya
  exposición puede activar obligaciones de notificación que no decide el área
  técnica. Lo mismo con la documentación de fusiones y adquisiciones, que es
  información material no pública.

  La sección está dividida a propósito. Los hechos —qué archivos, de qué tipo,
  cuántas cuentas, qué quedó alcanzado— los calcula la aplicación y son
  verificables. La lectura en prosa la escribe el modelo de lenguaje y va
  marcada como tal. Esta es la sección que decide si el incidente escala a
  legales: dejar los hechos en manos de un modelo sería poner la parte más
  consecuente del informe donde menos control hay.

  El tipo de información se infiere del nombre del archivo, que es lo único que
  la telemetría aporta, y el informe lo declara como inferencia.

- **Severidad crítica, con escalada explícita.** Hasta ahora la severidad del
  incidente heredaba mecánicamente de su alerta más grave. Eso dejaba en
  «media» el caso más preocupante del conjunto de ejemplo: un acceso con
  credencial válida sin ningún intento fallido previo, donde la credencial ya
  estaba comprometida y el patrón no deja rastro que ninguna regla basada en
  contar fallos pueda ver.

  Dos condiciones elevan un incidente por encima de sus alertas: acceso con
  credencial válida sin fallos previos, y compromiso seguido de descarga de
  información confidencial —donde hubo extracción y no solo acceso—. Cada
  incidente elevado declara el motivo en su ficha: una severidad subida a mano
  sin justificación escrita parece arbitraria.

- **Línea de tiempo de la respuesta.** Con una columna que indica el origen de
  cada dato. Los momentos del primer evento y del último son medidos a partir
  de los registros; los de contención provienen de la declaración del analista
  responsable, porque la aplicación no ejecuta contención y no puede
  cronometrarla. La distinción no es una reserva sobre lo declarado: es lo que
  convierte una afirmación en una atestación con dueño, que es lo que la hace
  utilizable ante una revisión posterior.

- **Anexo C — Indicadores de compromiso**, y su exportación en dos formatos con
  propósitos distintos: `iocs.csv` para operar —abrir en una planilla, pegar en
  una herramienta— e `iocs.json` en STIX 2.1 para compartir, que es el estándar
  de intercambio y permite que otro equipo lo ingiera sin transcribir nada. Es
  JSON puro y no incorpora ninguna dependencia.

  El anexo advierte que las direcciones son indicadores de baja duración —sirven
  para búsquedas retrospectivas, no como lista de bloqueo permanente— y que las
  cuentas y los archivos son elementos propios de la organización que no deben
  compartirse fuera de los destinatarios designados.

- **Origen del informe configurable.** Un post mortem que no dice de dónde salió
  el caso deja sin respuesta la primera pregunta de cualquier revisión. Por
  defecto: escalamiento de un analista de nivel 1 del SOC.

- **Número de sistema autónomo** junto a la organización de cada dirección. El
  informe afirmaba que los orígenes no comparten infraestructura y no publicaba
  ni un ASN, que es el dato que sostiene esa afirmación.

### Cambiado

- **El modelo de lenguaje cambia de trabajo.** Reescribía en prosa el mismo
  resumen ejecutivo impreso en la página anterior, con las mismas seis cifras:
  correcto, verificable y redundante. Ahora tiene dos encargos que la prosa hace
  mejor que una tabla: un relato cronológico, que muestra el encadenamiento de
  los hechos donde la tabla solo muestra los hechos; y el párrafo de impacto
  para la conducción, escrito **sin ninguna cifra** —ya están en las tablas— y
  sin vocabulario técnico. Que no maneje números vuelve la verificación casi
  trivial de sostener: si aparece un dígito, el texto se descarta.

- **La duración de los incidentes cuenta desde el inicio real de la actividad.**
  La alerta de fuerza bruta lleva la marca temporal del acceso exitoso, no la
  del primer intento fallido, de modo que un incidente cuya evidencia hablaba de
  «5 intentos en 4,2 minutos» se declaraba de duración simultánea. Las alertas
  ahora informan cuándo empezó lo que describen.

- **El resumen ejecutivo declara el alcance real del ataque.** Reportaba las
  cuentas comprometidas e ignoraba las que solo recibieron intentos fallidos,
  que no generan alerta. Quien leía únicamente la primera página se llevaba un
  alcance menor que el verdadero, y es la página que más gente lee.

- **En el anexo A se cita la táctica principal.** T1078 pertenece a cuatro
  tácticas y listarlas todas hacía que cada fila ocupara cuatro líneas sin
  aportar: el uso observado acá es de acceso inicial. La lista completa sigue en
  el anexo B, que es donde el mapeo se explica.

- Siete comprobaciones nuevas: las dos escaladas a crítica, la ausencia de
  escalada cuando no corresponde, la duración real, los indicadores en ambos
  formatos, la clasificación de la información y la diferenciación de los dos
  encargos del modelo.

---

## [0.14.5] — 2026-08-09

### Agregado

- **Columna de exposición en el contexto de inteligencia.** Puertos TCP
  accesibles desde Internet en cada origen y vulnerabilidades conocidas
  asociadas; un `!` marca un puerto con vulnerabilidad publicada. Los datos ya
  se obtenían de la fuente de caracterización pero no llegaban al informe.

  La columna va acompañada de su lectura, porque el dato no se interpreta solo:
  un origen con servicios expuestos y vulnerables rara vez es la máquina de
  quien opera el ataque, sino un equipo de un tercero comprometido a su vez y
  usado como salto. Eso refuerza la conclusión sobre el escaso valor del
  bloqueo perimetral y abre una obligación distinta: notificar al responsable
  de ese equipo, que probablemente sea otra víctima.

- **Anexo B — Mapeo contra MITRE ATT&CK.** El anexo A responde qué alertas
  hubo; este responde qué buscaba el adversario, con qué medio, y qué evidencia
  concreta de este análisis lo sostiene. Cada técnica lleva su táctica, la regla
  que la detecta, las cuentas alcanzadas, los incidentes en que aparece, el
  enlace a la ficha de MITRE, la conducta observada en estos registros y las
  alertas que la respaldan.

  Sin esta sección el mapeo quedaba como una columna de códigos: correcto pero
  mudo. Un informe que cita ATT&CK debería poder explicar por qué cada técnica
  corresponde, no solo declararla.

### Cambiado

- **Las tácticas se citan con su identificador** (`Credential Access (TA0006)`),
  tomado del paquete oficial de ATT&CK. Una táctica nombrada sin código no se
  puede verificar contra la fuente con la misma facilidad.

- **En el anexo A la táctica precede a la técnica.** Es el orden del marco: la
  táctica es el objetivo del adversario y la técnica el medio. «Credential
  Access — Password Guessing» dice qué buscaba y cómo; al revés obliga a
  reconstruirlo.

- El anexo de alertas pasa a llamarse **Anexo A**.

- Dos comprobaciones: orden y código de táctica en el anexo A, e integridad del
  anexo B.

---

## [0.14.4] — 2026-08-09

### Cambiado

- **La distribución horaria pasa a ser un gráfico.** La representación con
  caracteres —una franja de veinticuatro posiciones por día— quedó alineada
  correctamente en la versión anterior, y aun así no se leía: veintitrés puntos
  y una marca no permiten que el ojo ubique un evento contra un eje de pocas
  etiquetas lejanas. Ahora es un gráfico vectorial con eje de horas, rejilla,
  la franja de horario laboral sombreada de fondo y una marca por alerta,
  coloreada y dimensionada según su severidad.

  Se dibuja en SVG, que es marcado y no una imagen generada: no incorpora
  ninguna biblioteca de gráficos y no rompe la regla de cero dependencias.
  Además es vectorial, de modo que se ve nítido en pantalla y en la impresión.
  El conversor de Markdown admite ahora bloques de HTML crudo delimitados, que
  es la vía por la que el gráfico llega al documento.

- **Se quitó la nota «Revisar antes de emitir».** Era una instrucción de la
  herramienta a su operador, en voseo imperativo, dentro de un documento
  dirigido a terceros: rompía el registro del informe y exponía funcionamiento
  interno de la aplicación a quien no tiene por qué conocerlo. La
  responsabilidad sobre las acciones declaradas queda establecida por la firma
  del analista.

- **El anexo cita nombre de técnica y táctica**, no solo el identificador. Un
  código de ATT&CK a secas solo es legible para quien ya conoce el marco.

### Agregado

- **Firma del informe.** Nombre y cargo del analista responsable, configurables,
  en la portada y en el encabezado. Un análisis post mortem sin autor
  identificado no tiene a quién repreguntarle, y la responsabilidad sobre las
  acciones que el documento declara ejecutadas queda sin dueño.

- Dos comprobaciones: generación del gráfico y su llegada efectiva al documento,
  y presencia de nombre y táctica en el anexo.

---

## [0.14.3] — 2026-08-09

### Corregido

- **La verificación automática destruía las claves de API del usuario en cada
  ejecución.** Es el defecto más serio encontrado en el proyecto hasta ahora.

  La comprobación del guardado de credenciales intentaba aislarse redirigiendo
  la ruta del archivo del proyecto a una carpeta temporal. Pero `ubicacion()`
  elegía entre esa ruta y la personal según si la primera **existía**, y el
  archivo temporal todavía no existía en ese momento. La condición daba falso,
  se devolvía la ubicación personal, y la prueba escribía sus dos valores de
  juguete —de 22 y 17 caracteres— directamente sobre `~/.soc-analyzer/.env`,
  dejando además vacías las dos claves que no figuraban en el diccionario de
  prueba.

  El efecto era silencioso y desconcertante: las claves funcionaban, se corría
  la verificación, y el siguiente análisis devolvía la tabla de inteligencia
  vacía sin ninguna indicación de por qué. Las credenciales había que
  regenerarlas en cada proveedor.

  Se corrigió de tres maneras. La ubicación ahora puede **forzarse** de forma
  explícita, sin depender de que un archivo exista: si está fijada, se usa. La
  prueba comprueba antes de escribir que el aislamiento efectivamente se aplicó,
  y si no, no escribe nada. Y se agregó una verificación permanente que compara
  la huella del archivo real antes y después de todo el bloque de credenciales:
  si algo lo modificó, falla y lo dice.

  Vale más una comprobación que no corre que una que destruye credenciales.

---

## [0.14.2] — 2026-08-09

### Corregido

- **El eje de horas de la cronología no alineaba con las franjas.** Estaba en el
  encabezado de la tabla, que usa negrita, otro color y otro relleno de celda:
  la grilla monoespaciada del encabezado y la del cuerpo no coinciden, y las
  marcas quedaban corridas respecto de la hora que indicaban. El eje pasa a ser
  la primera fila del cuerpo, donde comparte celda, fuente y relleno con las
  franjas.

- **Dos afirmaciones sobre consultas que no ocurrieron.** La sección de
  inteligencia abría diciendo que cada dirección «se consultó» y tres líneas
  después informaba que ninguna fuente había respondido. Y la tabla de acciones
  ejecutadas —que declara ser el registro verificable de lo que hizo la
  herramienta— contaba como «4 consultadas» cuatro direcciones sobre las que no
  se obtuvo ninguna respuesta. Ambas frases distinguen ahora entre enviar una
  consulta y obtener un resultado.

- **La ubicación del archivo de claves dependía del directorio de trabajo.** Se
  buscaba `.env` con una ruta relativa, de modo que ejecutar la aplicación desde
  otra carpeta podía hacerle leer —y después sobreescribir— un archivo distinto
  del esperado. Ahora la ruta está anclada a la carpeta donde vive la
  aplicación.

### Agregado

- **Copia automática de las claves antes de sobreescribirlas.** Escribir
  credenciales es una operación destructiva y silenciosa: si el archivo se
  sobreescribe con valores equivocados, las anteriores se pierden sin rastro y
  hay que regenerarlas en cada proveedor. La copia previa queda en
  `.env.anterior`, con los mismos permisos restringidos.

- **La configuración se completa sola.** Un `config.yaml` creado con una versión
  anterior no mostraba los campos nuevos: la aplicación funcionaba con los
  valores de fábrica y el usuario no tenía dónde cambiarlos ni forma de saber
  que existían. Ahora el archivo se reescribe conservando los valores propios y
  agregando los que falten con su explicación.

- **El informe declara el punto ciego de su propia detección.** Las tres reglas
  solo alertan cuando hubo acceso exitoso, de modo que las cuentas que
  recibieron intentos fallidos sin llegar a un acceso desaparecían por completo
  del documento. Un lector concluía que el ataque alcanzó únicamente a las
  cuentas comprometidas.

  La sección de limitaciones enumeraba las fuentes de registro ausentes, pero no
  la carencia del propio método de detección, que es la más importante de todas.
  El informe ahora cuenta esas cuentas, las nombra y explica la consecuencia
  analítica: si todas corresponden a usuarios existentes y ninguna es
  inexistente, quien atacó disponía de una lista previa de cuentas válidas. Esa
  conclusión antes se perdía junto con los datos que la sostienen.

- Dos comprobaciones: migración de configuración sin pérdida de valores y ruta
  de credenciales independiente del directorio de trabajo.

---

## [0.14.1] — 2026-08-09

### Corregido

- **El párrafo sobre infraestructura no aparecía nunca en la conclusión.** El
  código leía la organización de cada dirección en el nivel superior del
  registro de enriquecimiento, cuando en realidad vive anidada bajo la fuente
  que la aporta. El conjunto quedaba siempre vacío y el párrafo que sostiene
  toda la conclusión defensiva del informe —que bloquear direcciones tiene
  valor limitado cuando los orígenes no comparten infraestructura— no se
  dibujaba jamás.

  La prueba no lo detectó porque estaba escrita para encajar con el código y no
  con la estructura real de los datos: se construyó el dato de prueba poniendo
  la organización donde el código la buscaba. Una prueba así no verifica nada,
  solo confirma lo que ya se asumió. Se rehízo replicando la estructura que
  produce el módulo de inteligencia.

- **La caché archivaba las consultas fallidas.** Un error de credencial o de red
  quedaba guardado como si fuera un resultado, de modo que la aplicación seguía
  devolviendo ese fallo indefinidamente: se corregía la clave, se volvía a
  ejecutar, y aparecía el mismo «0 de 0» archivado sin ninguna indicación de que
  no se había consultado nada. Ahora solo se archivan las consultas que
  obtuvieron respuesta.

- **La caché se mudó a la carpeta personal.** Estaba dentro del proyecto, que es
  la carpeta que se reemplaza al actualizar. Es el mismo criterio ya aplicado a
  las claves de API.

- **Concordancia de número** en el mensaje de progreso y en el texto de
  exclusión de direcciones.

### Cambiado

- **Se eliminó el bloque de recomendaciones inmediatas.** Las tres medidas que
  contenía —restablecer credenciales, bloquear direcciones y revisar reglas de
  reenvío— ya figuraban entre las acciones ejecutadas por el analista. El
  informe se recomendaba a sí mismo lo que ya había hecho, y el efecto era de
  credibilidad: un informe de respuesta a incidentes que *recomienda* contener
  se lee como que nadie contuvo. En recomendaciones queda lo que la contención
  no resuelve: ingeniería de detección e investigación pendiente.

- **El bloqueo perimetral pasa a acciones ejecutadas y excluye los rangos
  reservados.** Recomendar el bloqueo de una dirección de documentación
  (RFC 5737) es una instrucción sin efecto posible, y el propio informe explica
  dos secciones antes por qué esa dirección no admite consulta.

- **Cronología rehecha.** La versión anterior era un mapa de densidad, no una
  cronología: sin eje de horas obligaba a contar caracteres para ubicar una
  marca, no permitía referenciar un evento y no decía qué había ocurrido. Ahora
  son dos piezas. La distribución horaria lleva eje y usa un carácter visible
  para las horas sin actividad, de modo que la escala no dependa de cómo cada
  visor trate los espacios consecutivos. Y se agrega una secuencia de eventos
  numerada, con hora completa, cuenta, descripción, severidad e incidente al que
  pertenece, para poder citar un evento por su número. No reemplaza al anexo:
  ese sigue siendo el índice técnico con la regla y la técnica de cada alerta.

- **La consola distingue «sin señales adversas» de «ninguna fuente respondió».**
  Con cero fuentes respondiendo, el primer texto afirmaba algo que nadie había
  verificado.

### Agregado

- **Identificador del informe y nombre de la organización, configurables.** Se
  adopta la convención `IR-AAAA-NNNN`: tipo de documento, año primero para que
  el orden alfabético coincida con el cronológico, y número correlativo con
  ceros para que ordene bien en un listado de archivos. No existe un estándar
  formal para esto; es una convención elegida por esas propiedades prácticas.

  Los incidentes pasan a colgar del identificador (`IR-2026-0001/INC-003`).
  Sin eso, dos informes distintos tienen cada uno un `INC-001` que no es el
  mismo y la referencia deja de ser única en cuanto hay más de un documento.

  La numeración es manual y deliberadamente no automática: un contador
  consumiría un número en cada prueba y dejaría huecos en la serie.

- **Aviso de formato al cargar una clave de API.** La aplicación aceptó en
  silencio una clave de AbuseIPDB de 22 caracteres cuando la de APIv2 ronda los
  80; el problema se descubrió tres análisis después, con la tabla de
  inteligencia vacía. Ahora se comprueba largo, alfabeto, comillas, espacios
  sobrantes y prefijos como `Bearer`. **Avisa, no rechaza**: los proveedores
  cambian el formato de sus claves, y una aplicación que se niega a guardar una
  clave válida por no reconocerla es peor que una que no comprueba nada.

- Dos comprobaciones: que la caché no archive fallos y que el aviso de formato
  detecte una clave truncada sin molestar con una correcta.

---

## [0.14.0] — 2026-08-09

### Corregido

- **El modelo de lenguaje inventaba las descripciones de las técnicas de
  ATT&CK.** En un informe generado con la versión anterior, el párrafo de
  síntesis afirmó que T1110.001 era explotación de vulnerabilidades, que T1078
  era enumeración de protocolos y que T1039 era búsqueda de credenciales
  robadas. Las tres son falsas, y el propio informe se contradecía: la tabla de
  criterios, que no pasa por el modelo, decía lo correcto.

  La verificación existente no lo detectó porque comprueba cifras, y los
  números de «T1110.001» sí figuraban entre los datos. Lo falsificado fueron
  las palabras.

  Se corrigió en tres capas. El modelo ya no recibe los identificadores entre
  los hechos. Se descarta todo texto generado que contenga el patrón de un
  identificador de ATT&CK: al no recibirlos, escribirlos solo puede venir de
  su memoria. Y la instrucción se lo prohíbe explícitamente.

  Se documentó además el alcance real de la verificación: cubre cifras e
  identificadores, pero **no detecta contradicciones internas ni afirmaciones
  cualitativas inventadas**. Eso hoy solo lo advierte una persona leyendo, y
  el nombre del control prometía más de lo que hacía.

- **Concordancia de número** en la mención de direcciones en rangos reservados
  y en el recuento de consultas: con un solo elemento la frase iba en plural.

- **Los espacios consecutivos se conservan en el PDF.** HTML los colapsa, lo
  que habría destruido la franja horaria de la cronología, donde la posición
  de cada marca es el dato.

### Agregado

- **Catálogo local de MITRE ATT&CK (`mitre.py`) y su generador.** El nombre y
  las tácticas de cada técnica se toman ahora del paquete oficial de ATT&CK
  Enterprise en formato STIX 2.1, no de lo que alguien recordara al escribir el
  código. El catálogo se genera con `herramientas/actualizar_mitre.py` y queda
  guardado en el repositorio: quien clona el proyecto no necesita conexión ni
  instalar nada, y la aplicación no consulta Internet para armar el informe.

  Se descartó consumir la API TAXII 2.1 de MITRE en tiempo de ejecución. Un
  informe de incidente tiene que ser reproducible: si el mapeo dependiera de
  una consulta en vivo, los mismos datos podrían producir informes distintos
  según el día, o ninguno con un proxy de por medio. La propia documentación de
  MITRE recomienda descargar los paquetes en lugar de consultar la API de forma
  frecuente, y limita el servicio a diez peticiones cada diez minutos.

  El informe declara la versión de ATT&CK empleada. Un informe que cita ATT&CK
  sin decir con qué versión mapeó es un informe cuyo mapeo no se puede
  verificar.

- **Sección de cronología.** Las alertas ubicadas en el tiempo, con una franja
  por día y una posición por hora. Una tabla ordenada por fecha responde qué
  pasó; la cronología muestra cómo se distribuye la actividad, que es lo que
  hace evidente la concentración de madrugada del fin de semana. Se dibuja con
  caracteres y hoja de estilos, sin biblioteca de gráficos, para no introducir
  dependencias.

- **Sección de acciones ejecutadas**, dividida en dos. Lo que hizo la
  herramienta es verificable y reproducible. Lo que hizo el analista no puede
  comprobarlo la aplicación, así que va marcado como material a revisar antes
  de emitir. Se entrega redactado y no como plantilla vacía, porque una lista
  concreta se corrige y una plantilla vacía se entrega vacía.

- **Conclusión final.** El informe terminaba en recomendaciones y dejaba al
  lector armando el cierre. La conclusión defensiva de este análisis no es
  evidente y merecía escribirse: cuando los orígenes no comparten
  infraestructura, bloquear direcciones tiene valor limitado y lo que sostiene
  la defensa son las contramedidas conductuales.

- **Contexto para los accesos sin intentos fallidos previos.** Un acceso
  exitoso sin fuerza bruta previa no es un hallazgo menor: significa que la
  credencial ya estaba en poder de quien la usó. El informe ahora lo explica y
  señala que ninguna regla basada en contar fallos puede detectar ese caso.

- **Aviso cuando ninguna fuente de inteligencia responde.** Mostrar «0 de 0
  adversas» se lee como reputación limpia, cuando en realidad no hubo consulta.
  El informe ahora distingue las dos situaciones.

### Cambiado

- «Resumen» pasa a «Resumen ejecutivo», por convención en informes de
  incidente.
- El encabezado de incidentes indica de cuántas alertas surgen, para que la
  correlación quede visible.
- Las técnicas se citan con su nombre oficial junto al identificador.

### Documentación

- Se corrigió el recuento de cuentas en `ESTADO_DEL_PROYECTO.md`. Decía cinco
  cuentas comprometidas mediante adivinación de contraseñas; son cuatro por
  adivinación y una con credenciales obtenidas por otra vía, que es un vector
  distinto y estaba mal agrupado.

- Cuatro comprobaciones nuevas: integridad del catálogo frente a las técnicas
  usadas por las reglas, comportamiento ante una técnica desconocida, ausencia
  de identificadores en los datos que recibe el modelo y descarte del texto que
  los contenga.

---

## [0.13.1] — 2026-08-09

### Cambiado

Refinamiento de la guía de instalación de Ollama. Detectar el sistema
operativo no alcanzaba: el comando sugerido podía no existir en el equipo.

- **Detección del gestor de paquetes.** La guía ofrecía `brew install ollama`
  en macOS y `winget install Ollama.Ollama` en Windows sin comprobar que esos
  programas estuvieran presentes. Homebrew no viene con macOS —se instala
  aparte— y `winget` no existe en las versiones de Windows 10 anteriores a la
  1809 ni en varias imágenes corporativas. El usuario recibía un comando que
  respondía «command not found», sin ninguna indicación de por qué. Ahora se
  comprueba si el gestor está instalado: si está, se muestra su comando; si no,
  se muestra directamente el enlace de descarga, que no depende de nada previo.

  Se detecta, no se pregunta. Añadir una pregunta sobre el sistema operativo
  habría sustituido un dato leído del equipo —siempre correcto— por uno
  declarado por el usuario, que puede equivocarse y recibir instrucciones que
  no le sirven.

- **La distribución de Linux se nombra en la guía.** No cambia los comandos
  —el script oficial funciona en cualquier distribución— pero permite que el
  usuario reconozca su equipo en la pantalla.

### Agregado

- **Instrucciones para otro sistema operativo.** Único caso en que elegir el
  sistema a mano es correcto: la aplicación se comparte con el equipo, y armar
  la guía para la máquina de un compañero es una necesidad que la detección no
  puede cubrir, porque ese dato no está en este equipo. Se muestran los
  comandos genéricos y se advierte explícitamente que no se comprobó nada sobre
  esa máquina. Accesible desde la pantalla de etapas y desde la selección de
  modelo.

- Dos comprobaciones: comportamiento del detector de gestores ante un sistema
  desconocido, e integridad de la guía para los tres sistemas sin detección
  local.

---

## [0.13.0] — 2026-08-09

### Cambiado

Revisión del acompañamiento para poner en marcha la redacción asistida. La
guía por etapas ya existía y era correcta, pero el estado de la función solo
se conocía entrando a la opción 12: desde el menú principal era invisible.

- **El panel del menú informa el estado real, no el declarado.** Antes mostraba
  el nombre del modelo anotado en la configuración, sin comprobar nada. Ese
  dato puede mentir de dos maneras: el servicio de Ollama puede estar apagado,
  o el modelo puede haberse borrado del equipo. En ambos casos el informe salía
  sin la sección asistida y el usuario se enteraba después, con el PDF ya
  generado. Ahora la línea distingue seis situaciones —desde "Ollama no
  instalado" hasta "asistida con X"— y en cada una indica qué falta.

  El sondeo se recuerda entre redibujados del menú y solo se repite al abrir
  la pantalla de redacción asistida, que es donde el usuario instala, arranca
  o descarga cosas. Consultar en cada redibujado agregaría una espera
  perceptible cuando el servicio no responde.

- **Cuarta etapa en el diagnóstico: "Modelo integrado a la aplicación".** La
  descripción de la función declaraba cuatro condiciones y el código evaluaba
  tres. Faltaba justamente la que cierra el circuito: las tres primeras podían
  estar en verde —Ollama instalado, servicio activo, modelo descargado— y la
  redacción asistida seguir sin usarse porque nunca se eligió el modelo. El
  tablero mostraba todo correcto y la función estaba apagada.

### Corregido

- **Los nombres de modelo se comparan normalizados.** Ollama identifica los
  modelos como `familia:etiqueta` y asume `latest` cuando la etiqueta se
  omite, de modo que `llama3.2` y `llama3.2:latest` son el mismo modelo.
  La comparación literal daba por ausente un modelo presente, lo que impedía
  que apareciera la marca `(en uso)` en el menú de selección. Con la cuarta
  etapa nueva, ese mismo error habría producido una advertencia falsa de
  modelo faltante.

- **Aviso explícito cuando el modelo configurado ya no está.** Al entrar a la
  selección se indica cuál era, que no se encuentra, y el comando para volver
  a descargarlo.

### Agregado

- Dos comprobaciones: equivalencia de nombres de modelo con y sin etiqueta
  (cuatro casos) e integridad del resumen de estado del menú. La comprobación
  de etapas pasa a exigir cuatro.

---

## [0.12.0] — 2026-08-09

### Corregido

Revisión de portabilidad. La aplicación presentaba supuestos de macOS y Linux
que impedían su funcionamiento correcto en Windows.

- **Búsqueda del navegador para convertir a PDF.** Solo se contemplaban rutas
  de macOS y nombres de ejecutable de Linux, de modo que en Windows nunca se
  encontraba un conversor y el informe quedaba en HTML. Ahora se consulta
  primero el PATH —válido en los tres sistemas— y después las rutas de
  instalación propias de cada uno, incluida la carpeta de datos del usuario en
  Windows, donde Chrome se instala cuando no hay permisos de administrador.

- **Caracteres de la interfaz.** El marco y los separadores usaban caracteres
  de dibujo Unicode sin comprobar si el terminal podía representarlos. En la
  consola de Windows, que no emplea UTF-8 de forma predeterminada, eso
  provocaba un error al arrancar. Ahora se reconfigura la salida a UTF-8 y, si
  el terminal aun así no admite esos caracteres, se emplea un juego ASCII
  equivalente.

- **Protección del archivo de claves.** Se aplicaban permisos `600` mediante
  `chmod`, que en Windows solo alterna el atributo de solo lectura y no
  restringe quién puede leer el archivo. La aplicación informaba que las
  claves estaban protegidas cuando no lo estaban. En Windows ahora se emplea
  `icacls` para cortar la herencia y conceder acceso únicamente al usuario
  actual, y el mensaje de estado refleja el mecanismo real de cada sistema.

- Las instrucciones para instalar un conversor de PDF se muestran según el
  sistema operativo detectado.

### Agregado

- Cuatro comprobaciones de portabilidad: rutas de navegador para los tres
  sistemas, uso del separador de rutas correcto en Windows, integridad del
  juego de caracteres de la interfaz y existencia del mecanismo de protección
  de credenciales.

---

## [0.11.1] — 2026-08-09

### Corregido

- **Error en el lector interno de YAML con claves sin valor.** Una clave
  declarada sin contenido —por ejemplo `modelo_asistente:`— seguida de otra
  clave al mismo nivel hacía que el lector interpretara el bloque siguiente
  como su valor. El efecto visible era que el panel de estado mostraba la
  configuración completa donde debía figurar el nombre de un modelo.

  El lector ahora compara la sangría de la línea siguiente: si no es mayor que
  la de la clave, esta se considera vacía y lo que sigue son claves hermanas.
  Se verificó la coincidencia con PyYAML en cinco casos límite.

  El error solo se manifestaba en equipos sin PyYAML instalado, que es
  justamente el escenario habitual de esta aplicación, dado que no requiere
  dependencias. Se agregaron comprobaciones automáticas que lo cubren.

- La carga de configuración descarta los valores cuyo tipo no coincide con el
  esperado, y el panel de estado ignora los que no son texto. Un archivo de
  configuración mal escrito ya no puede propagar un valor inesperado al resto
  de la aplicación.

---

## [0.11.0] — 2026-08-09

### Agregado

- **Generación del informe en PDF con formato profesional.** El documento
  incluye portada, tablas con encabezado y filas alternadas, tipografía
  jerarquizada, marca de clasificación en cada página y numeración con total
  de páginas.

  El contenido sigue proviniendo de un único origen —el informe en Markdown—,
  que se convierte a HTML y se maqueta mediante una hoja de estilos de
  impresión. De ese modo no existen dos versiones del texto que puedan
  divergir.

- **Conversión automática a PDF** con los conversores presentes en el equipo:
  se prueba wkhtmltopdf, que permite definir encabezado y pie con numeración,
  y en su defecto un navegador basado en Chromium. Si no hay ninguno, se deja
  el HTML ya maquetado con las instrucciones para imprimirlo a PDF desde el
  navegador, con resultado equivalente.

- El informe pregunta el nombre de la organización analizada, que se incorpora
  a la portada.

- Cuatro comprobaciones automáticas del documento: conversión a HTML,
  integridad de la plantilla, conservación de los datos y detección de
  conversores.

### Cambiado

- El bloque de metadatos del encabezado pasó de párrafo a tabla, para que sea
  legible tanto en el texto plano como en el documento maquetado.

### Nota sobre el papel del modelo de lenguaje

Se evaluó si la maquetación del informe podía delegarse en un modelo de
lenguaje local. No corresponde: un modelo produce texto, no documentos. La
tipografía, los saltos de página, la numeración, el diseño de las tablas y la
estructura del archivo se definen en la hoja de estilos de este módulo, y son
independientes de si el texto fue redactado por la lógica determinista o
asistido por un modelo.

---

## [0.10.0] — 2026-08-09

### Agregado

- **Opción de análisis completo.** Encadena las cuatro etapas —carga del
  dataset, detección y correlación, enriquecimiento e informe— en una sola
  acción, informando el progreso de cada una. Las etapas que no pueden
  ejecutarse se omiten con aviso explícito en lugar de interrumpir el proceso:
  si no hay claves de API configuradas, el informe se genera igual sin la
  sección de inteligencia.

- **Panel de estado** en el menú principal, que indica en qué punto del trabajo
  se encuentra el usuario: dataset cargado, análisis ejecutado y direcciones
  enriquecidas. Con varias etapas encadenadas, verlas juntas evita tener que
  recordar cuáles ya se ejecutaron.

- El panel de estado informa además si la redacción del informe es determinista
  o asistida por un modelo local. Antes ese dato solo era visible entrando a la
  opción correspondiente.

### Cambiado

- El menú se reorganizó en cuatro bloques: la acción completa primero, luego
  las etapas individuales, los resultados y la configuración. La generación del
  informe pasó al bloque de etapas, donde corresponde por secuencia de trabajo.

- La redacción asistida figura marcada como opcional. Es una mejora de forma y
  no aporta información adicional al informe: los incidentes, la cronología, el
  enriquecimiento y las recomendaciones son idénticos con o sin ella.

### Nota sobre el orden de la puesta a punto

Se evaluó anteponer la configuración del modelo local al resto del flujo, de
modo que fuera la primera tarea del usuario. Se descartó por tres razones:

1. El modelo interviene únicamente en un párrafo de síntesis. La cronología,
   los incidentes, el enriquecimiento, las recomendaciones y las limitaciones
   se generan de forma idéntica con o sin él.
2. El objetivo de un informe de incidente es la precisión y la
   reproducibilidad, no la calidad literaria. Una redacción más elaborada no
   agrega valor probatorio.
3. Anteponerlo obligaría a descargar entre 2 y 5 GB y a configurar un servicio
   antes de poder ejecutar el análisis, que es la función principal de la
   herramienta.

La configuración del modelo permanece disponible en el menú y su estado se
muestra de forma permanente, pero no bloquea ni precede al trabajo de análisis.

---

## [0.9.2] — 2026-08-09

### Cambiado

- **La aplicación ya no sugiere un modelo por defecto; explica el criterio de
  selección.** Los modelos de pesos abiertos se publican con frecuencia semanal
  y cualquier recomendación fija queda desactualizada en poco tiempo.

  El criterio para esta tarea es el seguimiento de instrucciones y la calidad
  del español, no el conocimiento de seguridad informática: el modelo solo
  reescribe hechos ya calculados respetando restricciones estrictas.

  Se documenta además por qué no aplican aquí los estudios de modelos locales
  para ciberseguridad, que miden capacidad de explotación —un problema
  distinto— y cuyos mejores resultados corresponden a modelos que requieren
  entre 16 y 32 GB de memoria. Se incluye la referencia al estudio de TrustedSec
  de abril de 2026 para quien quiera extender la herramienta en esa dirección.

- La lista de modelos sugeridos incorpora los requisitos de memoria de cada uno
  y una alternativa con mejor desempeño en español.

---

## [0.9.1] — 2026-08-09

### Agregado

- **Asistente guiado para la puesta en marcha de Ollama.** Comprueba tres
  condiciones por separado —programa instalado, servicio en ejecución y al menos
  un modelo descargado— y, ante la primera que no se cumple, muestra el comando
  exacto para resolverla en el sistema operativo detectado. Incluye una opción
  para volver a comprobar sin salir de la pantalla.

  La distinción entre las tres condiciones no es cosmética: estar instalado y
  estar en ejecución son situaciones distintas que requieren acciones distintas,
  y tratarlas como un único problema produce mensajes que no orientan.

- Instrucciones diferenciadas para macOS, Linux y Windows. En Linux, el
  procedimiento sugerido descarga el script de instalación y propone revisarlo
  antes de ejecutarlo, en lugar de canalizarlo directamente a un intérprete.

- Al seleccionar un modelo, la aplicación lo prueba con datos de ejemplo y
  muestra el resultado antes de guardarlo, de modo que se vea qué produce antes
  de incorporarlo al informe.

---

## [0.9.0] — 2026-08-09

### Agregado

- **Redacción asistida con un modelo de lenguaje local**, mediante Ollama.
  Añade al informe un párrafo de síntesis redactado a partir de los datos ya
  calculados. Está desactivada por defecto y es enteramente opcional: sin ella
  la aplicación produce el mismo contenido factual.

  El modelo corre en la máquina del analista. Los datos no salen del equipo,
  lo que evita el problema que impide usar servicios de terceros: enviar
  registros de una organización a un proveedor externo suele constituir una
  violación contractual y, según el sector, también regulatoria.

- **Verificación del texto generado.** Todo párrafo producido por el modelo se
  contrasta contra los datos de origen: si contiene una cifra que no figura
  entre ellos, se descarta y se utiliza la redacción determinista. Un modelo de
  lenguaje puede introducir información que no estaba en la entrada, y en un
  documento que se usa como evidencia eso es inadmisible.

- Cuatro comprobaciones automáticas del asistente: rechazo de cifras
  inventadas, detección del servidor local, verificación de que solo se envían
  datos agregados y no registros originales, y confirmación de que la función
  está desactivada mientras no se configure.

### Decisiones de diseño

- **La aplicación no descarga ni instala Ollama.** Detecta si está presente,
  informa qué modelos hay disponibles y muestra las instrucciones de
  instalación correspondientes al sistema operativo, pero no ejecuta
  instaladores. Que una herramienta de análisis de seguridad descargue binarios
  de Internet y los ejecute introduce un riesgo de cadena de suministro que no
  corresponde asumir.

- **El modelo reescribe, no calcula.** Recibe hechos ya computados por la lógica
  determinista y solo cambia su forma de expresión. Los hechos siguen siendo
  reproducibles y auditables; el modelo no interviene en ellos.

- **Solo se le envían datos agregados**, nunca los registros originales. El
  párrafo de síntesis no requiere direcciones ni nombres de archivo, y no
  corresponde exponerlos más de lo necesario.

---

## [0.8.0] — 2026-08-09

### Agregado

- **Generación del informe de incidente** en formato Markdown. Está estructurado
  para responder tres preguntas a alguien que no vio el conjunto de datos: qué
  pasó, cómo se detectó y qué habría que hacer.

  Todo el contenido se deriva de los datos analizados: no hay texto fijo
  describiendo hallazgos. Incluye una sección de alcance y limitaciones que
  declara qué no puede afirmarse con la información disponible, y otra que
  explica el criterio de cada regla de detección en lugar de limitarse a
  enumerar resultados.

  Cuando el análisis no identifica actividad relevante, el informe lo declara
  explícitamente en lugar de generar un documento sin contenido.

- Tres comprobaciones automáticas del informe: presencia de todas las secciones,
  correspondencia con los datos analizados y tratamiento del caso sin hallazgos.

### Cambiado

- El menú incorpora la generación del informe dentro del grupo de salidas.

---

## [0.7.0] — 2026-08-09

### Corregido

- **Se corrigió la lectura de las respuestas de Criminal IP.** El endpoint
  respondía correctamente, pero los campos se buscaban en rutas que no
  correspondían a su estructura real, de modo que los resultados llegaban
  vacíos. Los puntajes están en `ip_scoring`, los indicadores de tipo de
  dirección en `summary.detection` y las métricas de seguridad en
  `summary.security`.

### Agregado

- El enriquecimiento incorpora datos de Criminal IP que antes no se
  aprovechaban: veredicto propio de la plataforma, cantidad de registros de
  abuso, vulnerabilidades conocidas, puertos abiertos —señalando los que
  presentan vulnerabilidades—, propietario del rango y nombre de host.
- Comprobación automática del parseo de Criminal IP contra una respuesta con
  su estructura real.

---

## [0.6.4] — 2026-08-09

### Corregido

- El diagnóstico de claves usa una elección numerada en lugar de una pregunta
  de sí o no. Tras una pantalla extensa, un Enter reflejo respondía la pregunta
  sin que el usuario lo advirtiera, y la tecla siguiente terminaba en el prompt
  posterior. Las opciones numeradas no se saltean por accidente y permiten
  consultar varias fuentes sin repetir todo el diagnóstico.

---

## [0.6.3] — 2026-08-09

### Agregado

- **Volcado de la respuesta completa de una fuente**, disponible desde el
  diagnóstico de claves. Permite revisar qué devuelve realmente una API cuando
  responde de forma correcta pero los datos no aparecen en los resultados,
  situación que suele deberse a diferencias en los nombres de los campos. Las
  claves se enmascaran en la salida, incluso cuando viajan en la propia URL.

### Corregido

- El detalle de enriquecimiento ya no muestra campos vacíos como si fueran
  datos. Cuando una fuente responde sin información de caracterización, se
  indica de forma explícita.

---

## [0.6.2] — 2026-08-09

### Corregido

- **Las consultas se identifican con el nombre de la aplicación.** Sin esa
  identificación, las peticiones se anunciaban como `Python-urllib`, cadena que
  algunos proveedores rechazan de forma preventiva mediante su capa de
  protección antibots, antes incluso de validar la clave de API. El síntoma era
  un error de autorización que no correspondía a un problema de credenciales.

### Cambiado

- El diagnóstico de claves distingue los códigos de error de la capa de
  protección del proveedor de los errores de credencial propiamente dichos.
  Ambos devuelven el mismo código HTTP pero requieren soluciones distintas.

---

## [0.6.1] — 2026-08-09

### Agregado

- **Migración automática de claves.** Si al iniciar se detectan claves
  guardadas en la carpeta del proyecto —ubicación utilizada hasta la versión
  0.5.2—, la aplicación ofrece moverlas a la ubicación personal. Evita que
  quien actualice desde una versión anterior las pierda sin advertirlo.

---

## [0.6.0] — 2026-08-09

### Cambiado

- **Las claves de API se guardan fuera de la carpeta del proyecto**, en
  `~/.soc-analyzer/.env` dentro del directorio personal del usuario.

  El motivo es práctico: al actualizar la aplicación se reemplaza la carpeta del
  proyecto, y con ella se perdían las claves. Es además el criterio que siguen
  otras herramientas de línea de comandos, que guardan sus credenciales en el
  directorio personal y no junto al programa.

  Si existe un archivo `.env` dentro de la carpeta del proyecto, tiene
  prioridad sobre la ubicación personal. Eso permite mantener credenciales
  distintas por proyecto cuando hace falta.

- La verificación automática informa desde qué ubicación se leen las claves.

---

## [0.5.2] — 2026-08-09

### Cambiado

- Cuando no hay claves de API configuradas, la aplicación indica la ruta
  completa del archivo donde las busca y si ese archivo existe o no. Antes solo
  informaba la ausencia, sin dar elementos para resolverla.

### Agregado

- La verificación automática informa cuántas claves hay configuradas. No tener
  ninguna no constituye un fallo —la aplicación funciona igual y omite el
  enriquecimiento— pero conviene advertirlo antes de intentar usarlo.

---

## [0.5.1] — 2026-08-09

### Agregado

- **Diagnóstico de claves de API** (opción 10 del menú). Consulta una dirección
  conocida en cada fuente configurada y traduce el resultado a una explicación
  accionable. Distingue tres situaciones que producen el mismo código de error
  pero requieren soluciones distintas: clave inválida, clave válida sin
  cobertura en el plan contratado, y ausencia de conexión.

### Cambiado

- La consulta a Criminal IP prueba cuatro endpoints en orden hasta obtener
  respuesta. No todos están disponibles en todos los planes, y una respuesta
  negativa de uno no implica que la clave sea incorrecta.
- La lectura de indicadores de Criminal IP acepta variantes en el nombre de los
  campos, dado que los distintos endpoints los devuelven en ubicaciones
  diferentes.

---

## [0.5.0] — 2026-08-09

Primera versión con enriquecimiento de inteligencia de amenazas.

### Agregado

- **Enriquecimiento con Threat Intelligence** (opción 3). Consulta AbuseIPDB,
  ipinfo.io, Criminal IP y Google Threat Intelligence para cada dirección
  involucrada en un incidente.
- **Descarte de rangos reservados antes de consultar.** Las direcciones
  privadas, de documentación, loopback, enlace local, espacio compartido de
  operador, multidifusión y reservadas se identifican y se omiten, indicando el
  motivo con su norma de referencia. Evita consumir cuota en consultas que no
  pueden devolver información útil.
- **Caché local de consultas** en `cache/`. Una dirección ya consultada no
  vuelve a consumir cuota y el análisis puede repetirse sin conexión.
- **Gestión de claves de API** (opción 9). Las claves se cargan desde el menú y
  se guardan en un archivo `.env`.
- **Número de versión visible** en el encabezado de la aplicación y en la
  verificación automática.
- Seis comprobaciones de enriquecimiento y tres de credenciales en la
  verificación automática.

### Cambiado

- El menú se reorganizó en cuatro grupos —Análisis, Resultados, Salidas,
  Sistema— para que la numeración no cambie cada vez que se agrega una opción.
- Las consultas de enriquecimiento se realizan por incidente y no por alerta.
  Varias alertas comparten dirección, de modo que consultar por alerta
  multiplicaría el consumo sin agregar información. Sobre el conjunto de
  ejemplo, reduce las consultas de doce a cinco.

### Seguridad

- El archivo `.env` se crea con permisos `600`: solo el usuario propietario
  puede leerlo.
- Las claves nunca se muestran completas. La aplicación las presenta
  enmascaradas, con los primeros y últimos cuatro caracteres.
- `.env` está excluido del control de versiones y del paquete distribuible.
- Se incluye `.env.example` con los nombres de las variables y ningún valor,
  para que quien reciba el proyecto use sus propias credenciales.
- Una comprobación automática verifica que la clave completa no aparezca en el
  texto que la aplicación muestra por pantalla.

---

## [0.4.0] — 2026-08-09

### Agregado

- **Correlación de alertas en incidentes** (bonus 6 del enunciado). Las alertas
  que comparten usuario o dirección IP dentro de una ventana de tiempo
  configurable se agrupan en un mismo incidente. La relación es transitiva: si
  A se vincula con B y B con C, las tres forman un solo incidente aunque A y C
  no compartan ningún campo.
- Cada incidente incluye período, duración, usuarios, direcciones, técnicas
  ATT&CK involucradas y una descripción redactada automáticamente a partir de
  qué reglas se dispararon.
- **Persistencia de resultados** (punto 3 del enunciado): `alertas.json` con la
  evidencia completa, `alertas.csv` para planilla de cálculo, e
  `incidentes.json` con las alertas agrupadas.
- Seis comprobaciones de correlación y una de persistencia en la verificación
  automática.

### Cambiado

- La correlación se ejecuta automáticamente después de la detección, sin
  requerir un paso adicional del usuario.
- La opción de carga del dataset muestra siempre la ruta de la carpeta y el
  estado de cada archivo, no solo cuando falta alguno.

### Corregido

- Al indicar una carpeta de datos distinta, si está dentro del proyecto se
  guarda como ruta relativa. Antes se guardaba la ruta absoluta, lo que ataba
  la configuración al equipo donde se había ejecutado.

---

## [0.3.0] — 2026-08-09

### Cambiado

- **Se eliminó la dependencia de PyYAML.** La aplicación incorpora un lector de
  YAML propio que interpreta el subconjunto del formato que realmente utiliza.
  Si PyYAML está instalado en el sistema, se detecta y se usa; si no, funciona
  igual.

  El motivo es concreto: en macOS con Homebrew y en las distribuciones de Linux
  recientes, `pip install` falla con el error `externally-managed-environment`
  definido en PEP 668, y resolverlo obliga a crear entornos virtuales. Para una
  herramienta pensada para que la ejecute cualquiera que clone el repositorio,
  esa fricción es inaceptable. Como beneficio adicional, cero dependencias
  significa cero superficie de ataque en la cadena de suministro.

- El requisito mínimo pasó a Python 3.7. Antes exigía 3.9 sin declararlo, y
  quien tuviera una versión anterior recibía un error incomprensible al
  arrancar.

### Agregado

- Comprobación del entorno al inicio, con mensajes que indican qué falta y cómo
  resolverlo.
- Verificación de que el lector interno de YAML interprete correctamente el
  formato.

### Corregido

- Se eliminaron del código las referencias a un caso concreto y a nombres de
  usuario específicos que aparecían en los ejemplos de la documentación
  interna, para que el proyecto sea neutro respecto de cualquier organización.

---

## [0.2.0] — 2026-08-09

### Agregado

- **Tres reglas de detección** (punto 2 del enunciado), cada una documentada en
  el código con qué busca, por qué constituye una anomalía y a qué técnica de
  MITRE ATT&CK corresponde:
  - `R1` — Fuerza bruta con acceso exitoso (`T1110.001`)
  - `R2` — Acceso a información confidencial fuera de horario (`T1039`)
  - `R3` — Acceso exitoso desde origen no habitual (`T1078`)
- **Generación de alertas** con marca temporal, usuario, dirección de origen,
  técnica ATT&CK, severidad y la evidencia concreta que la sostiene.
- **Menú interactivo**, pensado para usarse sin conocimientos de programación.
- **Verificación automática** (`autotest.py`), con comprobaciones de entorno,
  integridad de datos y lógica de las reglas. Los casos de lógica construyen
  conjuntos de datos en memoria con resultado conocido de antemano, de modo que
  una modificación que rompa una regla se detecte de inmediato.
- **Configuración externa** en `config.yaml`, comentada y editable sin tocar el
  código. Los umbrales de las reglas, el horario laboral y los días hábiles son
  parámetros, no valores fijos.
- Whitelist configurable (bonus 7 del enunciado), incluida la exclusión de
  cuentas de servicio.

---

## [0.1.0] — 2026-08-09

### Agregado

- **Ingesta y validación del dataset** (punto 1 del enunciado): lectura de
  `auth_events.csv`, `file_access.json` y `whitelist_corporativo.yaml`.
- Conversión de marcas temporales a objetos de fecha durante la lectura.
  Compararlas como texto produce resultados incorrectos.
- Conversión de los rangos de la whitelist a objetos de red. Permite determinar
  si una dirección pertenece a un rango sin comparar cadenas de caracteres, que
  es el error más frecuente en este tipo de reglas.
- Mensajes de error orientados a la acción: qué archivo falta, en qué ruta se
  buscó y qué formato se esperaba.
