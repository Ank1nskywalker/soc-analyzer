# SOC Analyzer

Analizo registros de autenticación y de acceso a archivos, detecto patrones de
actividad potencialmente maliciosa, los mapeo contra MITRE ATT&CK, los enriquezco
con inteligencia de amenazas y genero un informe de incidente en PDF.

Lo hice para que se pueda usar sin saber programar: todo se maneja desde un menú
y la aplicación te va diciendo qué hacer en cada paso.

**Versión 0.20.2**

## Qué produce

Podés ver la salida sin ejecutar nada:

| Archivo | Qué es |
|---|---|
| [`ejemplos/informe_incidente.pdf`](ejemplos/informe_incidente.pdf) | El informe de incidente post mortem, sobre el conjunto de datos de ejemplo |
| [`ejemplos/R1_fuerza_bruta.yaral`](ejemplos/R1_fuerza_bruta.yaral) | La regla de detección traducida a YARA-L, lista para cargar en Google SecOps |

Los dos se generan con la opción **A** del menú. Los datos son sintéticos:
NovaBank Corp no existe y las cuentas son inventadas.

---

## Cómo ejecutar la aplicación

### Requisitos

**Python 3.7 o superior. Nada más.**

Viene preinstalado en macOS y en la mayoría de las distribuciones de Linux. En
Windows lo instalás en un paso desde [python.org](https://www.python.org/downloads/),
marcando la casilla **Add Python to PATH**.

| Sistema | Verificar | Ejecutar |
|---|---|---|
| **Windows** | `python --version` | `python soc.py` |
| **macOS** | `python3 --version` | `python3 soc.py` |
| **Linux** | `python3 --version` | `python3 soc.py` |

### Dependencias

**Ninguna.** No hace falta ejecutar `pip install` ni crear entornos virtuales.
Clonás la carpeta y ejecutás.

```bash
git clone <url-del-repositorio>
cd soc-analyzer
python3 soc.py
```

Hay dos componentes opcionales que amplían lo que la aplicación puede hacer.
Si no están, no pasa nada:

| Opcional | Para qué | Si no lo tenés |
|---|---|---|
| Un navegador basado en Chromium, o `wkhtmltopdf` | Convertir el informe a PDF | El informe queda en HTML, listo para que lo imprimas a PDF desde el navegador |
| [Ollama](https://ollama.com) con un modelo local | Redactar en prosa el párrafo dirigido a la conducción | El informe sale completo, sin ese párrafo |

### Claves de API

**Las cinco son opcionales y la aplicación funciona sin ninguna.** Sin claves el
análisis y el informe se producen igual; lo que falta es el contexto externo
sobre las direcciones de origen.

| Clave | Qué aporta | Dónde se obtiene |
|---|---|---|
| `ABUSEIPDB_KEY` | Reputación: cuántos operadores reportaron la dirección | `abuseipdb.com` → Account → API |
| `IPINFO_TOKEN` | Geolocalización, organización y sistema autónomo | `ipinfo.io/signup` |
| `CRIMINALIP_KEY` | Caracterización: VPN, proxy, Tor, hosting, puertos expuestos | `criminalip.io` → My Information → API |
| `GTI_KEY` | Veredicto agregado de múltiples motores de análisis | `virustotal.com` → API Key |
| `WEBHOOK_URL` | Envío de alertas de severidad alta a Slack, Discord o un endpoint propio | El canal donde esté tu equipo |

Se cargan desde el menú, **opción 10**. La aplicación te las pide una por una y
las guarda sola.

**No hay variables de entorno que definir.** Gestiono las credenciales por mi
cuenta justamente para que nadie tenga que editar archivos de shell ni exportar
valores a mano. Se guardan en `~/.soc-analyzer/`, fuera de la carpeta del
proyecto y con permisos restringidos a tu usuario.

### Ejecución

```bash
python3 soc.py        # macOS y Linux
python  soc.py        # Windows
```

Se abre un menú. Elegís una opción escribiendo su número.

```
╔══════════════════════════════════════════════════════════════╗
║                         SOC ANALYZER                         ║
║         Detección, triage, enriquecimiento e informe         ║
║         versión 0.20.2  ·  Fecha actual: 10-08-2026          ║
╚══════════════════════════════════════════════════════════════╝

  Dataset ........ 57 eventos de login, 15 de archivos
  Análisis ....... 12 alertas en 5 incidentes
  Inteligencia ... 4 direcciones enriquecidas
  Redacción ...... asistida con llama3.1:8b

  ──────────────────────────────────────────────────────────
   A.  Análisis completo   (hace todo: 1 a 4)

  PASO A PASO
   1.  Cargar dataset
   2.  Detección y correlación
   3.  Enriquecer con Threat Intelligence
   4.  Generar informe

  RESULTADOS
   5.  Ver incidentes
   6.  Ver enriquecimiento
   7.  Ver alertas (detalle)
   8.  Guardar alertas e incidentes
   9.  Notificar alertas altas al equipo

  CONFIGURACIÓN
  10.  Claves de API
  11.  Diagnosticar claves de API
  12.  Whitelist corporativa
  13.  Ajustes de detección
  14.  Redacción asistida (opcional)
  15.  Verificar instalación

   0.  Salir
  ──────────────────────────────────────────────────────────
```

**Arrancá por la opción 15.** Verifica que el entorno esté completo y que las
reglas funcionen. Si falta algo, te dice qué.

**Después elegí `A`.** Ejecuta las cuatro etapas en orden. Las que no puedan
ejecutarse —el enriquecimiento si no cargaste claves, por ejemplo— se omiten con
aviso y el resto sigue.

Las opciones 1 a 4 hacen lo mismo de a una, cuando querés revisar un paso
concreto.

También podés correr la verificación sin entrar al menú:

```bash
python3 autotest.py
```

Devuelve código de salida `0` si está todo bien y `1` si hay fallos, así que se
puede enganchar a un flujo de integración continua.

---

## Por qué Python y por qué sin librerías

### Por qué Python

Tres razones, en orden de peso.

**Está donde tiene que estar.** Viene preinstalado en macOS y Linux, y en
Windows se resuelve en un paso. Una herramienta que el equipo tiene que poder
clonar y usar el mismo día no puede empezar pidiendo que se instale una
plataforma.

**Se lee sin saber programar.** La lógica de detección de esta herramienta es su
contenido, no su implementación. Un analista tiene que poder abrir el archivo de
reglas y verificar que el criterio es el que cree que es. Eso me descartaba los
lenguajes cuya sintaxis exige formación previa para auditar una condición.

**Tenía todo lo que necesitaba en su biblioteca estándar.** Lectura de CSV y
JSON, comparación de rangos de red, peticiones HTTP, manejo de fechas y rutas
portables entre sistemas. Nada de lo que hace este proyecto me obligó a salir de
ahí.

### Por qué ninguna librería externa

Es la decisión más consecuente que tomé, y la que más trabajo me costó sostener:
tuve que escribir un lector de YAML propio en lugar de usar el habitual.

**No es una preferencia estética.** En macOS con Homebrew y en las
distribuciones de Linux recientes, `pip install` falla con
`externally-managed-environment` (PEP 668), y resolverlo obliga a crear entornos
virtuales. Para una herramienta pensada para que cualquiera del equipo la clone
y la use, esa fricción se paga en adopción: la mitad de la gente no llega a la
primera ejecución.

**Y hay una segunda razón, de seguridad.** Cada dependencia externa es
superficie de ataque en la cadena de suministro. En una herramienta de análisis
de seguridad, incorporar código de terceros que nadie del equipo revisó me
parecía difícil de justificar.

Si tenés PyYAML instalado, lo detecto y lo uso. Si no, funciona igual.

---

## Decisiones de diseño

Las decisiones que le dan forma a la herramienta, y por qué las tomé así.

### La herramienta analiza. No contiene, no notifica y no ejecuta

Y el informe lo refleja: distingue en todo momento lo que la aplicación midió de
lo que una persona declaró. Los tiempos de contención figuran como plazo
comprometido por el analista, no como medición. El protocolo de respuesta se
enumera como lo que corresponde hacer, y queda bajo la firma de quien emite el
documento.

Un informe que afirma haber ejecutado acciones que nadie verificó se cae ante la
primera repregunta, y en análisis de incidentes eso es más grave que no haber
concluido.

### No afirmo nada sin la evidencia que lo sostiene

Cada alerta muestra los eventos concretos que la generaron. El informe declara
explícitamente qué **no** puede afirmar con la telemetría disponible, y cierra
con un nivel de confianza por hallazgo: lo que se lee directamente del registro
tiene confianza alta; lo que depende de un dato declarado por la organización,
media.

Ese mismo criterio me llevó a **sacar una técnica de MITRE ATT&CK que yo mismo
había puesto**. La regla de acceso a archivos declaraba `T1039 — Data from
Network Shared Drive`, pero los registros no dicen dónde reside el archivo. Era
una suposición razonable, no un hallazgo. Hoy el mapeo se detiene en la táctica
`Collection (TA0009)` y explica por qué.

Un mapeo que no distingue lo observado de lo supuesto deja de ser verificable,
que es lo único que lo hacía valioso.

### La detección no depende de listas de indicadores conocidos

Las tres reglas comparan la actividad observada contra el comportamiento que la
propia organización declara legítimo: sus rangos de salida, su horario laboral,
sus cuentas de servicio.

Por eso habrían detectado el incidente el día que ocurrió, sin esperar a que
ninguna dirección apareciera en una lista pública. Ese es el circuito que el
proyecto vino a cerrar.

### Los umbrales y las exclusiones son configuración, no código

Un enunciado puede fijar cinco intentos fallidos, pero un atacante que acierte
al cuarto pasaría desapercibido. Todos los umbrales, el horario laboral y la
whitelist corporativa se ajustan sin tocar el programa: desde archivos de
configuración o desde el propio menú.

### Las credenciales viven fuera de la carpeta del proyecto

En `~/.soc-analyzer/`, con permisos restringidos al usuario. Actualizar la
aplicación implica reemplazar su carpeta, y las claves no pueden desaparecer en
esa operación.

La URL del webhook la trato igual que una clave de API. No lo parece, pero lo
es: quien la tenga puede publicar en el canal de tu equipo sin autenticarse de
ninguna otra forma.

### El modelo de lenguaje reescribe. No calcula

La redacción asistida es opcional, corre en tu propia máquina y recibe
únicamente datos agregados, nunca los registros originales. Se limita a un
párrafo dirigido a la conducción, al que le exijo expresamente que no contenga
cifras, condición que después verifico.

Todo lo demás del informe —incidentes, cronología, enriquecimiento,
recomendaciones, anexos— se genera de forma determinista: los mismos datos de
entrada producen el mismo informe.

Tuve que retirar una segunda sección asistida que había agregado antes. Escribía
las cantidades en palabras —«cinco intentos fallidos», «doscientos cincuenta
segundos»— y así atravesaba entera el control que busca cifras inventadas, que
trabaja sobre dígitos. Una sección que no agregaba ningún dato y sí agregaba una
vía de error no se corrige: se saca.

### Cada hora del informe declara su zona horaria

Una marca temporal sin zona no se puede correlacionar con el registro de otro
sistema, con un proveedor ni con una autoridad. Y eso es justamente para lo que
sirve un informe de incidente.

La zona se declara una vez en el encabezado, y toda hora que la herramienta
produce se calcula en ella, no en la del equipo que ejecuta el análisis. Si
alguien corre el análisis desde otro país, el informe sigue diciendo la hora de
la organización analizada.

### Funciona igual en Windows, macOS y Linux

No como aspiración, sino verificado: rutas portables, búsqueda del conversor de
PDF en los tres sistemas, protección de credenciales con el mecanismo propio de
cada uno, y caracteres de interfaz que se degradan a ASCII cuando el terminal no
admite Unicode, que es lo habitual en la consola de Windows.

### Todo cambio queda registrado con su fundamento

El [CHANGELOG](CHANGELOG.md) no documenta qué modifiqué, sino por qué. Una
decisión sin su razón escrita se revierte por desconocimiento seis meses
después, y ese es el error más caro que le puede pasar a un proyecto que dura.

### La aplicación se verifica a sí misma

**120 comprobaciones automáticas** cubren la lógica de detección, la consistencia
del informe, la portabilidad y el manejo de credenciales. Cada una corresponde a
un defecto concreto que encontré alguna vez, y existe para que no vuelva.

Las de lógica son las que más importan: construyen conjuntos de datos en memoria
donde ya sé cuál es la respuesta correcta, y verifican que cada regla la
encuentre. Cuatro fallos seguidos de un acceso exitoso **no deben** generar
alerta si el umbral es cinco. Si toco el código y esa condición deja de
cumplirse, la verificación lo detecta.

---

## Supuestos

Lo que doy por cierto, y que conviene revisar antes de aplicar la herramienta a
un entorno distinto del analizado.

**Sobre los datos de entrada**

- Las marcas temporales de los registros no traen zona horaria. Las interpreto
  en la que la organización declara en su configuración.
- El registro de acceso a archivos no incluye dirección de origen, así que esas
  alertas no se pueden vincular a una dirección por sí solas.
- El tipo de información de cada archivo lo infiero de su nombre, que es lo
  único que la telemetría me da. La confirmación le corresponde al dueño del
  dato.

**Sobre la configuración de la organización**

- La whitelist refleja la totalidad de los rangos de salida legítimos. Un rango
  nuevo y no declarado produce el mismo resultado que un origen adverso.
- El horario laboral declarado es el que efectivamente rige.

**Sobre el alcance del análisis**

- Los registros analizados son la única fuente disponible. No puedo determinar
  qué hicieron las cuentas comprometidas en otros sistemas, ni confirmar que la
  información haya salido del perímetro.
- Las reglas solo generan alerta cuando el acceso fue exitoso. Los intentos que
  no prosperan quedan fuera, y el informe lo declara como punto ciego.

---

## Datos de entrada

Los tres archivos van en `data/`. El repositorio incluye un conjunto de ejemplo
para que puedas probar la aplicación de inmediato.

### `auth_events.csv`

```csv
timestamp,username,source_ip,result
2026-06-27 02:04:50,jperez,203.0.113.77,login_success
```

| Campo | Descripción |
|---|---|
| `timestamp` | Fecha y hora, formato `AAAA-MM-DD HH:MM:SS` |
| `username` | Usuario que intenta autenticarse |
| `source_ip` | Dirección IP de origen |
| `result` | `login_success` o `login_failed` |

### `file_access.json`

```json
[
  {
    "timestamp": "2026-06-27 02:09:03",
    "username": "jperez",
    "file_name": "customer_database_export.csv",
    "classification": "confidential",
    "action": "download"
  }
]
```

| Campo | Descripción |
|---|---|
| `timestamp` | Fecha y hora, mismo formato que el CSV |
| `username` | Usuario que accede |
| `file_name` | Nombre del archivo |
| `classification` | `public`, `internal` o `confidential` |
| `action` | `read` o `download` |

### `whitelist_corporativo.yaml`

```yaml
rangos_ip_confiables:
  - 10.10.0.0/16      # Red interna corporativa
  - 198.51.100.0/24   # Rango de salida de la VPN

cuentas_de_servicio:
  - admin_svc
```

Podés editarlo a mano o desde la **opción 12** del menú, que valida lo que
escribís y te muestra el impacto antes de guardar.

---

## Reglas de detección

| Regla | Qué busca | MITRE ATT&CK | Severidad |
|---|---|---|---|
| **R1** | N o más fallos de autenticación desde la misma dirección dentro de una ventana de tiempo, seguidos de un acceso exitoso desde esa misma dirección | `T1110.001` Password Guessing | Alta |
| **R2** | Acceso a archivos confidenciales fuera del horario laboral declarado | Táctica `Collection (TA0009)`, sin técnica asignada | Alta si es descarga, media si es lectura |
| **R3** | Acceso exitoso desde una dirección ajena a los rangos de la whitelist | `T1078` Valid Accounts | Media |

**Sobre las severidades.** R1 y R2 marcan hechos consumados. R3 por sí sola es
*contexto*, no prueba de actividad adversa: podría ser un empleado en viaje. Su
valor aparece al correlacionarla con las otras sobre el mismo usuario o la misma
dirección.

**Cuándo un incidente supera la severidad de sus alertas.** La severidad del
incidente hereda de su alerta más grave, salvo en dos casos que lo elevan a
crítico: un acceso con credencial válida sin fallos previos —la credencial ya
estaba comprometida y ninguna regla basada en contar fallos puede verlo— y la
descarga de información confidencial, que deja de ser acceso indebido y pasa a
ser extracción.

**Qué reglas consultan la whitelist.** R3 compara el origen contra los rangos
declarados. R2 y R3 excluyen las cuentas de servicio. R1 no la consulta a
propósito: una fuerza bruta desde una dirección corporativa sigue siendo una
fuerza bruta.

---

## Whitelist corporativa

Excluye del análisis las direcciones y cuentas que ya sabés que son legítimas.
Sobre el conjunto de ejemplo evita **21 falsos positivos** de accesos desde la
red interna y la VPN.

Se configura de dos formas: editando `data/whitelist_corporativo.yaml`, o desde
la **opción 12** del menú, que además:

- **Valida el CIDR antes de guardarlo.** Un rango mal tipeado en el archivo
  rompe la carga del dataset entera, y el error aparece después, en otra
  pantalla, sin relación aparente con lo que tocaste.
- **Te dice cuántas alertas evitaría** el elemento que estás agregando, sobre el
  análisis en curso. Una whitelist se toca para reducir falsos positivos: ver
  cuántos reduce convierte una decisión a ciegas en una con evidencia.
- **Avisa si el rango es demasiado amplio.** Agregar `0.0.0.0/0` no produce un
  error: produce silencio. Desactiva la regla de origen no habitual por completo
  y la aplicación seguiría informando cero alertas como si todo estuviera en
  orden. Es la forma más fácil de romper una detección sin darse cuenta.
- **Recarga el dataset al salir**, que es el paso que nadie recuerda.

---

## Enriquecimiento con Threat Intelligence

Para cada dirección involucrada en un incidente consulto las fuentes cuyas
claves estén configuradas, y muestro **qué dijo cada una por separado**, sin
reducirlo a un puntaje único.

Ese criterio responde a algo que comprobé: ninguna plataforma clasifica
correctamente todas las direcciones. Una puede asignar severidad baja a una
dirección con miles de reportes públicos; otra puede describir como normal una
que está documentada como hostil. Mostrar las fuentes en paralelo deja ver la
discrepancia en lugar de esconderla detrás de un promedio.

### Antes de consultar, descarto

Las direcciones de rangos reservados no tienen reputación posible. Consultarlas
gasta cuota y devuelve resultados engañosos, así que las detecto y las omito
indicando el motivo con su norma de referencia:

```
     direcciones analizadas ....... 5
     consultadas .................. 4
     omitidas por rango reservado . 1

  Omitidas:
     203.0.113.77       documentación TEST-NET-3 (RFC 5737)
```

Reconozco rangos privados (RFC 1918), de documentación (RFC 5737), loopback,
enlace local, espacio compartido de operador (RFC 6598), multidifusión y
reservados para uso futuro.

### Otras decisiones

**Consulto por incidente, no por alerta.** Varias alertas comparten dirección.
Sobre el conjunto de ejemplo, esto baja las consultas de 12 a 5.

**Caché local.** Los resultados quedan en `cache/`. Una dirección ya consultada
no vuelve a consumir cuota, y el análisis se puede repetir sin conexión.

**Los errores no interrumpen.** Si una fuente no responde, registro el motivo
—clave rechazada, límite alcanzado, sin conexión— y sigo con las demás.

**Registro la fecha de consulta.** La reputación de una dirección cambia de una
semana a la otra. Sin la fecha, la tabla no es reproducible ni auditable, y
dentro de seis meses nadie puede distinguir si un resultado distinto significa
que la dirección cambió o que la consulta se hizo mal.

---

## Correlación de alertas en incidentes

Una misma actividad dispara varias reglas. Un acceso no autorizado seguido de la
descarga de tres archivos genera cinco alertas separadas, cuando en realidad es
un solo hecho. Leídas por separado se pierde la secuencia que las conecta, que
es justamente lo que revela la gravedad.

Agrupo las alertas que comparten **usuario o dirección** dentro de una ventana
de tiempo configurable. La relación es **transitiva**: si A se vincula con B, y
B con C, las tres forman un mismo incidente aunque A y C no compartan nada entre
sí.

Sobre el conjunto de ejemplo, la correlación reduce **12 alertas a 5
incidentes**.

---

## Notificación por webhook

Un informe se lee cuando alguien lo abre. Una alerta de severidad alta a las
tres de la mañana de un domingo necesita llegar antes.

Apenas terminan la detección y la correlación, la aplicación te ofrece avisar al
equipo. Va ahí y no al final a propósito: el sentido de un webhook es la
velocidad, y esperar a que se redacte el informe y se convierta el PDF
desperdicia justamente eso.

**Tres destinos, detectados por la URL.** Slack, Discord y cualquier endpoint
propio aceptan un POST con cuerpo JSON, pero esperan claves distintas: `text` en
Slack, `content` en Discord, estructura libre en el resto. Mandarle a uno el
cuerpo del otro no llega y no da error visible, así que deduzco el formato del
dominio en lugar de pedirte que lo declares.

**Un solo mensaje agrupado**, no uno por alerta. Seis mensajes seguidos son
ilegibles en un canal, y además chocan con los límites de envío.

**Te muestro el cuerpo exacto antes de mandarlo**, y espero confirmación. Una
notificación viaja a un canal, que es un destino más laxo que un informe
clasificado: se reenvía, se cita y queda alojado en una plataforma de terceros.
Ver lo que sale es la única forma de saber lo que sale.

**Aviso si el destino es un servicio público de captura** —webhook.site,
RequestBin y equivalentes—. No autentican a quien lee: cualquiera con la URL ve
el contenido. Sirven para probar con datos de ejemplo, no para operar con
registros reales.

Para probarlo sin permisos de nadie, [webhook.site](https://webhook.site) te da
una URL al instante y te muestra en pantalla lo que llega.

---

## Traslado de la detección al SIEM

Este proyecto nació porque un SIEM no detectó un compromiso de credenciales que
sí encontró un analista revisando los registros a mano. Detectarlo con esta
herramienta resolvía la mitad del problema. La otra mitad es que el SIEM lo
detecte solo la próxima vez.

Antes de generar el informe, la aplicación te ofrece traducir la regla R1 al
lenguaje **YARA-L 2.0 de Google SecOps** y dejarla en
`output/reglas/R1_fuerza_bruta.yaral`.

**Elegí R1 y no otra** por dos razones: es la que identificó el compromiso, y es
la única de las tres que ejercita la correlación entre eventos —dos variables de
evento unidas por un marcador, una ventana temporal y un conteo—. R2 y R3 son
reglas de evento único y no muestran lo que hace interesante al lenguaje.

**Los umbrales salen de tu configuración**, no están escritos en el código. Si
la aplicación está en cuatro fallos y la regla dijera cinco, el informe
afirmaría que la regla desplegada reproduce la detección que produjo los
hallazgos, y sería falso.

**La explicación de la estructura viaja adentro del archivo**, como comentarios
de encabezado. Así el archivo sigue siendo YARA-L válido y se pega en el editor
de reglas de SecOps sin editar nada. Un documento aparte se despega de la regla
en la primera modificación.

El despliegue en el SIEM, la validación en modo prueba y el ajuste de umbrales
le corresponden al equipo de Detection Engineering, y el informe lo declara como
pendiente, no como hecho.

---

## Informe de incidente

Genero el informe en tres formatos a partir de un mismo origen:

| Archivo | Para qué |
|---|---|
| `informe_incidente.pdf` | **El entregable.** Portada, tablas con formato, clasificación en cada página y numeración |
| `informe_incidente.html` | Versión maquetada para navegador. Te permite imprimir a PDF si no hay conversor |
| `informe_incidente.md` | Texto plano, para editar o versionar |

El contenido sale de una única fuente —el Markdown—, que convierto a HTML y
maqueto con una hoja de estilos de impresión. No existen dos versiones del texto
que puedan divergir.

Está pensado para que alguien que no vio el conjunto de datos entienda tres
cosas: **qué pasó, cómo se detectó y qué habría que hacer**.

| Sección | Qué responde |
|---|---|
| Resumen ejecutivo | Qué ocurrió, a cuántas cuentas alcanzó y en qué período |
| Cómo se detectó | Los tres criterios y por qué cada uno señala una anomalía |
| Cronología | Las alertas ubicadas en la hora del día y en orden de sucesión |
| Incidentes identificados | Uno por uno, con su secuencia y contexto de inteligencia |
| Contexto de inteligencia | Qué informó cada fuente sobre cada dirección, y cuándo se consultó |
| Alcance y limitaciones | Qué **no** puede afirmarse con la información disponible |
| Impacto | Qué información quedó alcanzada y qué decisiones abre |
| Línea de tiempo de la respuesta | Qué se midió y qué se declaró |
| Acciones | Lo que hizo la herramienta y lo que corresponde al analista |
| Recomendaciones | Detección e investigación pendiente |
| Conclusión | Con el nivel de confianza de cada hallazgo |
| Anexos A, B y C | Alertas, mapeo ATT&CK e indicadores de compromiso |

Todo el contenido se deriva de los datos: no hay texto fijo describiendo
hallazgos. Si cambia el conjunto de entrada, cambia el informe. Cuando el
análisis no identifica nada relevante, el informe lo declara en lugar de generar
un documento vacío.

**La sección de limitaciones no es un formalismo.** Un informe que afirma más de
lo que la evidencia sostiene se cae ante la primera repregunta.

**La clasificación TLP y su instrucción de manejo se derivan una de la otra.**
Antes eran dos textos independientes que nadie mantenía sincronizados, y no
coincidían: la portada decía AMBER, que autoriza a compartir con los clientes
del destinatario, mientras el aviso exigía destinatarios designados. Ante dos
reglas, el lector aplica la que le conviene y la clasificación deja de
restringir.

---

## Redacción asistida (opcional)

La aplicación puede usar un modelo de lenguaje **que corre en tu propia
máquina**, mediante [Ollama](https://ollama.com), para redactar el párrafo
dirigido a la conducción.

Está **desactivada por defecto**. Sin ella el informe sale completo, solo que sin
ese párrafo.

### Por qué un modelo local y no un servicio en la nube

Mandar los registros a un servicio externo implica mandar nombres de usuario,
direcciones internas, nombres de archivos y estructura organizativa de la
organización analizada. En un contexto profesional eso suele constituir una
violación contractual y, según el sector, también regulatoria.

Con Ollama el modelo corre en el equipo del analista y los datos no salen de ahí.

### Qué hace y qué no hace

| | |
|---|---|
| **Hace** | Reescribir en prosa un conjunto de hechos ya calculados |
| **No hace** | Calcular, deducir ni aportar información propia |

Esa separación es deliberada. Los hechos los produce la lógica determinista, que
es reproducible y auditable: el mismo conjunto de datos genera siempre el mismo
informe. El modelo solo cambia la forma. Si le permitiera producir hechos, el
informe perdería las dos propiedades que lo hacen utilizable como evidencia.

Solo le mando **datos agregados** —cantidades, fechas, nombres de cuenta— y
nunca los registros originales. Le pido expresamente que no use cifras, y
después lo verifico: si el texto trae un número, lo descarto.

### Cómo elegir el modelo

**No recomiendo un modelo**, y es deliberado. Los modelos de pesos abiertos se
publican con frecuencia semanal y cualquier recomendación fija queda vieja en
poco tiempo. En su lugar te doy el criterio.

**Lo que importa para esta tarea es el seguimiento de instrucciones, no el
conocimiento de seguridad informática.** El modelo reescribe hechos ya
calculados respetando restricciones estrictas: sin cifras, un párrafo, español
rioplatense, sin formato. Eso es seguimiento de instrucciones puro.

| Modelo | Descarga | Memoria | Para qué sirve |
|---|---|---|---|
| `llama3.2:3b` | 2,0 GB | 8 GB | El más liviano. Alcanza para esta tarea |
| `llama3.1:8b` | 4,7 GB | 16 GB | Mejor seguimiento de instrucciones |
| `qwen2.5:7b` | 4,7 GB | 16 GB | Buen desempeño en español |
| `mistral:7b` | 4,1 GB | 16 GB | Inferencia rápida |

Empezá por el más liviano. Si no te convence, probá uno de 7 u 8 mil millones
antes de subir de escala.

La **opción 14** del menú comprueba las tres condiciones —Ollama instalado,
servicio corriendo, algún modelo descargado— y ante la primera que falta te
muestra el comando exacto para tu sistema.

**No descargo ni instalo Ollama.** Que una herramienta de análisis de seguridad
baje binarios de Internet y los ejecute introduce un riesgo de cadena de
suministro que no corresponde asumir.

---

## Archivos de salida

Todo va a `output/`:

| Archivo | Contenido |
|---|---|
| `informe_incidente.pdf` | El entregable |
| `informe_incidente.html` | Misma información, para navegador |
| `informe_incidente.md` | Misma información, texto plano |
| `alertas.json` | Alertas completas con su evidencia. Lo ingiere un SIEM sin conversión |
| `alertas.csv` | Una fila por alerta, para abrir en una planilla |
| `incidentes.json` | Alertas agrupadas por hecho, con su cronología |
| `iocs.csv` | Indicadores, para pegar en una herramienta |
| `iocs.json` | Indicadores en STIX 2.1, para compartir con otro equipo |
| `reglas/R1_fuerza_bruta.yaral` | La regla de detección para el SIEM |

---

## Configuración

Los parámetros viven en `config.yaml`, comentado y editable con cualquier editor
de texto. Se crea solo la primera vez que ejecutás la aplicación.

```yaml
organizacion: NovaBank Corp
analista: Eduardo Perez
identificador_informe: IR-2026-0001
version_informe: v1
clasificacion_tlp: AMBER+STRICT
zona_horaria_utc: -4.0
zona_horaria_nombre: VET

deteccion:
  fuerza_bruta_min_fallos: 5      # cuántos fallos disparan la regla
  fuerza_bruta_ventana_min: 10    # en cuántos minutos
  horario_inicio: 8               # inicio de jornada
  horario_fin: 20                 # fin de jornada
  dias_habiles: [0, 1, 2, 3, 4]   # 0=lunes ... 6=domingo
  ventana_correlacion_min: 60     # agrupar alertas de un mismo hecho
```

La **opción 13** te muestra la configuración vigente y permite recargarla sin
reiniciar.

Sobre la zona horaria: la guardo como desplazamiento fijo respecto de UTC y no
como nombre de zona. El módulo `zoneinfo` de Python necesita la base de datos de
zonas del sistema operativo, que Windows no trae, y usarlo obligaría a instalar
un paquete externo.

---

## Estructura del proyecto

```
soc-analyzer/
├── soc.py             Programa principal y menú
├── ingesta.py         Lectura y validación de los archivos de entrada
├── deteccion.py       Las tres reglas de detección
├── correlacion.py     Agrupación de alertas en incidentes
├── inteligencia.py    Consulta a fuentes de Threat Intelligence
├── mitre.py           Catálogo local de ATT&CK (generado, no editar)
├── informe.py         Redacción del informe
├── documento.py       Maquetación en HTML y conversión a PDF
├── yaral.py           Traducción de R1 al lenguaje de Google SecOps
├── notificacion.py    Envío de alertas altas a un webhook
├── whitelist.py       Edición de la whitelist corporativa
├── asistente.py       Redacción asistida con modelo local (opcional)
├── credenciales.py    Gestión de claves de API
├── salidas.py         Persistencia de alertas e incidentes
├── config.py          Carga y guardado de la configuración
├── lector_yaml.py     Lectura de YAML sin dependencias externas
├── autotest.py        120 comprobaciones automáticas
├── config.yaml        Parámetros ajustables (se crea al primer arranque)
├── CHANGELOG.md       Registro de cambios, con el fundamento de cada uno
├── data/              Archivos de entrada
├── cache/             Caché de consultas de inteligencia
└── output/            Archivos generados
```

---

## Versiones

La versión en uso se muestra en el encabezado de la aplicación y en la
verificación automática.

Los cambios de cada versión están en [CHANGELOG.md](CHANGELOG.md), con el
detalle de qué se agregó, qué cambió de comportamiento y **qué decisión de
diseño motivó cada cambio**.

---

## Licencia

Uso interno.
