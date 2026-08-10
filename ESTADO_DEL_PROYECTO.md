# Estado del proyecto — SOC Analyzer

Documento de traspaso. Resume qué es este proyecto, en qué punto está y qué
falta, para poder retomarlo sin el historial de la conversación en la que se
construyó.

---

## Qué es

Una aplicación de línea de comandos que analiza registros de autenticación y
de acceso a archivos, detecta patrones de actividad potencialmente maliciosa,
los mapea contra MITRE ATT&CK, los enriquece con fuentes de inteligencia de
amenazas y genera un informe de incidente en PDF.

Responde a un ejercicio interno cuyo enunciado completo está en
`Proyecto_Interno.pdf`. Surgió de un caso real: un SIEM no detectó un
compromiso de credenciales que sí identificó un analista al revisar los
registros a mano.

**Versión actual: 0.20.2** — se muestra en el encabezado de la aplicación y en
la verificación automática.

---

## Estado de los requisitos

| # | Requisito | Estado | Dónde está |
|---|---|---|---|
| 1 | Ingesta y parsing | Completo | `ingesta.py` |
| 2 | Lógica de detección | Completo, las tres reglas | `deteccion.py` |
| 3 | Generación de alertas | Completo | `deteccion.py`, `salidas.py` |
| 4 | Enriquecimiento con Threat Intelligence | Completo, cuatro fuentes | `inteligencia.py` |
| 5 | Informe post mortem | Completo, en PDF | `informe.py`, `documento.py` |
| 6 | Correlación de eventos *(bonus)* | Completo | `correlacion.py` |
| 7 | Whitelist configurable *(bonus)* | Completo, por archivo y por menú | `whitelist.py`, `data/whitelist_corporativo.yaml` |
| 8 | Notificación por webhook *(bonus)* | Completo | `notificacion.py` |
| 9 | Regla en formato YARA-L *(bonus)* | Completo, regla R1 | `yaral.py` |

Extras no pedidos por el enunciado: verificación automática con 120
comprobaciones (`autotest.py`), redacción asistida opcional con modelo local
(`asistente.py`), y registro de cambios (`CHANGELOG.md`).

---

## Lo que falta

No queda funcionalidad pendiente del enunciado: los nueve requisitos, incluidos
los cuatro bonus, están implementados.

La mejora sin implementar más valiosa es una **cuarta regla de detección para
intentos de compromiso sin éxito**. Está descrita al final de este documento,
en «Límite conocido»: las tres reglas actuales solo alertan cuando el acceso
prosperó, de modo que el reconocimiento previo —probar contraseñas contra
cuentas que no caen— no produce ninguna alerta. En el conjunto de ejemplo son
dos cuentas que el informe declara pero que ninguna regla detecta.

---

## Cómo está construido

```
soc-analyzer/
├── soc.py             Programa principal y menú
├── ingesta.py         Lectura y validación del dataset
├── deteccion.py       Las tres reglas de detección
├── correlacion.py     Agrupación de alertas en incidentes
├── inteligencia.py    Consulta a fuentes de Threat Intelligence
├── mitre.py           Catálogo local de ATT&CK (generado, no editar)
├── yaral.py           Traducción de R1 al lenguaje de Google SecOps
├── notificacion.py    Envío de alertas altas a un webhook
├── whitelist.py       Edición de la whitelist corporativa
├── informe.py         Redacción del informe en Markdown
├── documento.py       Maquetación en HTML y conversión a PDF
├── asistente.py       Redacción asistida con modelo local (opcional)
├── credenciales.py    Gestión de claves de API
├── salidas.py         Persistencia de alertas e incidentes
├── config.py          Carga y guardado de la configuración
├── lector_yaml.py     Lectura de YAML sin dependencias externas
├── autotest.py        Verificación automática
├── data/              Archivos de entrada
└── output/            Archivos generados
```

Cada módulo se abre con una explicación de qué resuelve y por qué se resolvió
así. El `CHANGELOG.md` documenta las decisiones de diseño con su fundamento.

---

## Decisiones de diseño que conviene no revertir

Están todas argumentadas en `CHANGELOG.md` y `README.md`. Se resumen acá para
que no se deshagan por desconocimiento.

**Cero dependencias obligatorias.** Se escribió un lector de YAML propio para
evitar `pip install`, que falla con `externally-managed-environment` (PEP 668)
en macOS con Homebrew y en Linux reciente. Para una herramienta que cualquiera
debe poder clonar y ejecutar, esa fricción es inaceptable.

**El enriquecimiento muestra cada fuente por separado**, sin reducirlas a un
puntaje único. Durante la investigación que originó el proyecto se comprobó
que ninguna plataforma clasifica correctamente todas las direcciones: una
asignó 1 sobre 100 a una dirección con 8.676 reportes públicos. La discrepancia
entre fuentes es información, no ruido.

**Se descartan los rangos reservados antes de consultar.** Las direcciones
privadas, de documentación (RFC 5737), loopback y similares no tienen
reputación posible. Consultarlas gasta cuota y devuelve resultados engañosos.

**Los umbrales son configuración, no código.** El enunciado fija cinco fallos
para la regla de fuerza bruta, pero un atacante que acierte al cuarto intento
pasaría desapercibido con ese valor fijo.

**El informe declara sus limitaciones.** La sección correspondiente enumera qué
no puede afirmarse con la telemetría disponible. Un informe que afirma más de
lo que la evidencia sostiene se cae ante la primera repregunta, y en análisis
de incidentes eso es más grave que no haber concluido.

**El modelo de lenguaje reescribe, no calcula.** La redacción asistida es
opcional, corre en local mediante Ollama, recibe únicamente datos agregados
—nunca los registros originales— y todo texto que produce se verifica: si
contiene una cifra que no está en los datos, se descarta. La maquetación del
PDF no depende del modelo: tipografía, saltos de página y numeración se definen
en la hoja de estilos de `documento.py`.

**La aplicación no descarga ni ejecuta instaladores.** Detecta si Ollama está
presente y muestra el comando correspondiente al sistema operativo, pero no lo
instala. Que una herramienta de análisis de seguridad baje binarios de Internet
y los ejecute introduce un riesgo de cadena de suministro que no corresponde
asumir.

**El mapeo ATT&CK se detiene donde se detiene la evidencia.** La regla R2
identifica la táctica Collection (TA0009) y ninguna técnica. El registro de
acceso a archivos no consigna dónde reside el archivo, y todas las técnicas de
esa táctica especifican el origen del dato. Hasta la versión 0.15.0 se
declaraba T1039, que era una suposición razonable pero no un hallazgo. Un mapeo
que no distingue lo observado de lo supuesto deja de ser verificable, que es lo
único que lo hace valioso. No reintroducir una técnica sin telemetría que
identifique el sistema de archivos o el protocolo de acceso.

**La zona horaria es un desplazamiento fijo, no un nombre de zona.** El módulo
`zoneinfo` necesita la base de datos de zonas del sistema operativo, que
Windows no trae: usarlo obligaría a instalar `tzdata` y rompería el principio
de cero dependencias. Venezuela no aplica horario de verano desde 2016, de modo
que un desplazamiento fijo de -4 es exacto todo el año. Si el país reinstaura
el horario estacional, hay que revisar `zona_horaria_utc` en `config.yaml`.

**Toda hora que el informe declara se calcula en la zona de la organización**,
no en la del equipo que ejecuta el análisis. Ejecutarlo desde otro huso hacía
que el informe declarara una hora falsa. Aplica a la fecha de emisión y a la
fecha de consulta de las fuentes de inteligencia.

**Lo que la herramienta no puede constatar no se presenta como hecho.** Los
tiempos de contención son un plazo comprometido, no una medición; el protocolo
de respuesta del analista declara de entrada que la aplicación no verifica esa
lista. La herramienta analiza: no contiene, no notifica y no observa lo que
hace una persona. Cuando el informe dice "ejecutado", tiene que poder
demostrarlo.

**Al modelo de lenguaje solo se le hace un encargo, y es verificable.** Queda
el párrafo de "Lectura para la conducción", al que se le exige expresamente no
contener cifras, condición que sí se comprueba. La sección "Relato de los
hechos" se retiró en la 0.16.0: enunciaba las cantidades en palabras y por eso
atravesaba entera la verificación de cifras inventadas, que busca dígitos.
Antes de agregar un encargo nuevo, comprobar que su salida pueda verificarse.

**Las claves viven fuera de la carpeta del proyecto**, en `~/.soc-analyzer/`,porque actualizar la aplicación implica reemplazar esa carpeta. En Windows el
acceso se restringe con `icacls`; `chmod` no sirve allí.

**Funciona en Windows, macOS y Linux.** Rutas con `pathlib`, búsqueda de
navegador por PATH y por rutas de instalación de cada sistema, y caracteres de
interfaz que se degradan a ASCII si el terminal no admite Unicode.

---

## Antes de dar por terminado cualquier cambio

```
python3 autotest.py        # macOS y Linux
python  autotest.py        # Windows
```

Debe informar **120 correctas, 0 fallidas**. Entre las comprobaciones hay una
que verifica que la versión declarada en `soc.py` esté documentada en
`CHANGELOG.md`: si se sube la versión sin registrar el cambio, falla.

Las comprobaciones de lógica construyen conjuntos de datos en memoria con
resultado conocido de antemano. Si una modificación rompe una regla, se
detecta de inmediato.

---

## Cómo se prueba de punta a punta

```
python3 soc.py
```

Opción **A** (análisis completo). Sobre el conjunto de ejemplo debe producir:

- 57 eventos de autenticación y 15 de acceso a archivos
- **12 alertas** agrupadas en **5 incidentes**
- 5 direcciones únicas, de las cuales **una se omite** por pertenecer a un
  rango reservado
- `informe_incidente.pdf` en A4, con portada y numeración

Si alguno de esos números cambia sin que se haya modificado el dataset ni la
configuración, hay una regresión.

---

## Contexto del caso que originó el proyecto

El conjunto de ejemplo reproduce un incidente analizado previamente. Los
hallazgos que la aplicación debe reproducir:

- Cinco cuentas comprometidas mediante adivinación de contraseñas
- Una de ellas usada para acceder a tres archivos confidenciales, dos
  descargados, en once minutos, un sábado a las 02:00
- Las siete cuentas atacadas corresponden a empleados reales: no hubo un solo
  intento contra cuentas inexistentes
- Los orígenes no comparten infraestructura entre sí: cada dirección
  pertenece a un sistema autónomo distinto

  *Nota: el conjunto de ejemplo actual produce 5 direcciones de origen, de las
  cuales 4 admiten consulta y se distribuyen en 4 organizaciones distintas. La
  descripción del caso original hablaba de siete orígenes en cinco países;
  conviene verificar cuál de las dos corresponde antes de citar la cifra.*

Ese último punto sostiene la conclusión defensiva del informe: bloquear
direcciones tiene valor limitado, y las contramedidas duraderas son las de
naturaleza conductual.

---

## Límite conocido

Las reglas actuales solo generan alerta cuando hay un **acceso exitoso**. Dos
de las cuentas atacadas en el conjunto de ejemplo —`cnunez` y `dventura`— no
aparecen en los incidentes porque solo registraron intentos fallidos.

Es correcto según el enunciado, pero constituye un hueco de detección real:
*intento de compromiso sin éxito* no produce alerta. Una cuarta regla que lo
cubriera sería una mejora legítima y está sin implementar.

Desde la versión 0.14 el informe declara este punto ciego de forma explícita,
nombra las cuentas afectadas y corrige el alcance total. Eso lo hace visible
para el lector, pero no lo resuelve: las cuentas siguen sin generar alerta.
