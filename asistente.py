"""
asistente.py — Redacción asistida con un modelo de lenguaje local
==================================================================

Permite mejorar la redacción del informe usando un modelo de lenguaje que
corre en la propia máquina, a través de Ollama.

POR QUÉ UN MODELO LOCAL Y NO UN SERVICIO EN LA NUBE

    Enviar los registros a un servicio externo implica enviar nombres de
    usuario, direcciones internas, nombres de archivos y estructura
    organizativa de la organización analizada. En un contexto profesional eso
    suele ser una violación contractual y, según el sector, también regulatoria.

    Con Ollama el modelo corre en la máquina del analista. Los datos no salen.

QUÉ HACE Y QUÉ NO HACE EL MODELO

    HACE:    reescribir en prosa un conjunto de hechos ya calculados.
    NO HACE: calcular, deducir, ni aportar información propia.

    Esa separación importa. Los hechos los produce la lógica determinista de
    la aplicación, que es reproducible y auditable. El modelo solo cambia la
    forma. Si se lo dejara producir hechos, el informe perdería las dos
    propiedades que lo hacen utilizable como evidencia.

VERIFICACIÓN POSTERIOR

    Un modelo de lenguaje puede introducir cifras que no estaban en los datos.
    Por eso, todo texto generado se verifica: si aparece un número que no
    figura entre los hechos suministrados, el texto se descarta y se usa la
    redacción determinista.

NADA DE ESTO ES OBLIGATORIO

    Sin Ollama la aplicación funciona exactamente igual. La redacción asistida
    es una mejora de forma, no una dependencia.
"""

from __future__ import annotations

import json
import platform
import re
import shutil
import urllib.error
import urllib.request

SERVIDOR = "http://localhost:11434"
TIEMPO_ESPERA = 120          # generar texto puede tardar en equipos modestos

# ----------------------------------------------------------------------
# Criterio de selección del modelo
#
#   La tarea de esta aplicación no es razonar sobre seguridad informática:
#   es reescribir en español un conjunto de hechos ya calculados, siguiendo
#   restricciones estrictas (no inventar cifras, un solo párrafo, sin
#   formato). Lo que importa, por lo tanto, es el seguimiento de
#   instrucciones y la calidad del español, no el conocimiento de seguridad.
#
#   Los modelos que encabezan los estudios de capacidad ofensiva —del orden
#   de 24 a 31 mil millones de parámetros— requieren entre 16 y 32 GB de
#   memoria y resuelven un problema distinto del nuestro.
#
#   Deliberadamente no se designa un modelo "recomendado": los modelos de
#   pesos abiertos se publican con frecuencia semanal y cualquier
#   recomendación fija queda desactualizada en poco tiempo. Se describe el
#   criterio para que quien elija pueda hacerlo con fundamento.
# ----------------------------------------------------------------------
MODELOS_SUGERIDOS = [
    ("llama3.2:3b", "2,0 GB", "8 GB de RAM",
     "El más liviano. Alcanza para reescribir texto a partir de datos dados"),
    ("llama3.1:8b", "4,7 GB", "16 GB de RAM",
     "Mejor seguimiento de instrucciones. Es el punto de partida más habitual"),
    ("qwen2.5:7b", "4,7 GB", "16 GB de RAM",
     "Alternativa con buen desempeño en español"),
    ("mistral:7b", "4,1 GB", "16 GB de RAM",
     "Alternativa liviana, de inferencia rápida"),
]

CRITERIO = """La tarea es reescribir hechos ya calculados, no razonar sobre
seguridad. Por eso conviene elegir según el seguimiento de instrucciones y la
calidad del español, y no según los estudios de capacidad ofensiva: esos miden
si un modelo puede construir exploits, que es un problema distinto, y sus
ganadores requieren entre 16 y 32 GB de memoria solo para el modelo.

Con el más liviano de la lista alcanza. Si el resultado no convence, probar uno
de 7 u 8 mil millones de parámetros antes de subir de escala."""


# ----------------------------------------------------------------------
# Detección
# ----------------------------------------------------------------------
def _pedir(ruta: str, cuerpo: dict | None = None, espera: int = 5):
    """Consulta al servidor local de Ollama. Devuelve (datos, error)."""
    url = f"{SERVIDOR}{ruta}"
    try:
        if cuerpo is None:
            peticion = urllib.request.Request(url)
        else:
            peticion = urllib.request.Request(
                url,
                data=json.dumps(cuerpo).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
        with urllib.request.urlopen(peticion, timeout=espera) as respuesta:
            return json.loads(respuesta.read().decode("utf-8")), ""
    except urllib.error.URLError:
        return None, "no hay ningún servidor de Ollama escuchando en este equipo"
    except json.JSONDecodeError:
        return None, "el servidor respondió algo que no se pudo interpretar"
    except Exception as e:
        return None, f"{type(e).__name__}"


def disponible() -> tuple[bool, str]:
    """¿Hay un Ollama corriendo en esta máquina?"""
    datos, error = _pedir("/api/tags")
    if error:
        return False, error
    return True, ""


def modelos_instalados() -> list:
    """Lista los modelos ya descargados en este equipo."""
    datos, error = _pedir("/api/tags")
    if error or not datos:
        return []
    return [m.get("name", "") for m in datos.get("models", []) if m.get("name")]


def instrucciones_instalacion(sistema: str = "") -> str:
    """Explica cómo instalar Ollama, sin instalarlo.

    La aplicación no descarga ni ejecuta instaladores: hacerlo desde una
    herramienta de análisis de seguridad sería un riesgo de cadena de
    suministro que ningún revisor debería aceptar.
    """
    import platform
    sistema = sistema or platform.system()

    if sistema == "Darwin":
        pasos = [
            "  1. Descargá Ollama desde:  https://ollama.com/download",
            "     (o instalalo con Homebrew:  brew install ollama)",
            "",
            "  2. Abrilo una vez. Queda corriendo en segundo plano.",
        ]
    elif sistema == "Linux":
        pasos = [
            "  1. Revisá el script de instalación antes de ejecutarlo:",
            "",
            "         curl -fsSL https://ollama.com/install.sh -o ollama.sh",
            "         less ollama.sh",
            "         sh ollama.sh",
            "",
            "  2. Iniciá el servicio:  ollama serve",
        ]
    else:
        pasos = [
            "  1. Descargá Ollama desde:  https://ollama.com/download",
            "  2. Instalalo y ejecutalo.",
        ]

    return "\n".join([
        "",
        "  CÓMO INSTALAR OLLAMA",
        "  " + "-" * 58,
        "",
        "  Ollama ejecuta modelos de lenguaje en tu propia máquina. Los datos",
        "  que se le envían no salen del equipo.",
        "",
        *pasos,
        "",
        "  3. Descargá un modelo. El más liviano alcanza para esta tarea:",
        "",
        "         ollama pull llama3.2:3b",
        "",
        "  4. Volvé a esta opción del menú para verificar la conexión.",
        "",
        "  Esta aplicación no descarga ni ejecuta instaladores. Una herramienta",
        "  de análisis de seguridad que baja binarios de Internet y los ejecuta",
        "  introduce un riesgo que no corresponde asumir.",
        "",
    ])




# ======================================================================
#  DIAGNÓSTICO POR ETAPAS
#
#  Estar instalado y estar en ejecución son cosas distintas, con
#  soluciones distintas. Tratarlas como un único problema produce
#  mensajes que no le sirven a nadie.
# ======================================================================
def binario_instalado() -> tuple[bool, str]:
    """¿Está el programa ollama en el sistema?"""
    ruta = shutil.which("ollama")
    return (True, ruta) if ruta else (False, "")


def sistema() -> str:
    """Sistema operativo, para dar las instrucciones que corresponden."""
    return platform.system()


COMANDOS = {
    "Darwin": {
        "instalar": ["brew install ollama"],
        "instalar_alt": "O descargalo desde  https://ollama.com/download",
        "arrancar": ["ollama serve"],
        "arrancar_nota": ("También podés abrir la aplicación Ollama desde la "
                          "carpeta Aplicaciones: queda corriendo en segundo plano."),
    },
    "Linux": {
        "instalar": ["curl -fsSL https://ollama.com/install.sh -o ollama.sh",
                     "less ollama.sh          # revisá el script antes de ejecutarlo",
                     "sh ollama.sh"],
        "instalar_alt": "",
        "arrancar": ["ollama serve"],
        "arrancar_nota": "Para que arranque solo:  sudo systemctl enable --now ollama",
    },
    "Windows": {
        "instalar": ["winget install Ollama.Ollama"],
        "instalar_alt": "O descargalo desde  https://ollama.com/download",
        "arrancar": ["ollama serve"],
        "arrancar_nota": "También podés abrir Ollama desde el menú Inicio.",
    },
}


# ----------------------------------------------------------------------
# Detección del gestor de paquetes
#
#   Saber el sistema operativo no alcanza. 'brew install ollama' falla si
#   Homebrew no está instalado, y 'winget' no existe en las versiones de
#   Windows 10 anteriores a la 1809 ni en algunas imágenes corporativas.
#   Mostrar un comando que el usuario no puede ejecutar es peor que no
#   mostrar ninguno: lo deja trabado y sin explicación de por qué.
#
#   Esto se detecta, no se pregunta. El equipo ya tiene la respuesta, y un
#   dato declarado por el usuario puede ser incorrecto; uno leído del
#   sistema, no.
# ----------------------------------------------------------------------
DESCARGA = "https://ollama.com/download"

# (binario a buscar, nombre legible, comando de instalación)
GESTORES = {
    "Darwin":  [("brew", "Homebrew", "brew install ollama")],
    "Windows": [("winget", "winget", "winget install Ollama.Ollama")],
    "Linux":   [],   # en Linux el camino oficial es el script, en toda distro
}


def gestor_de_paquetes(sistema_op: str = "") -> tuple[str, str]:
    """¿Hay un gestor de paquetes usable en este equipo?

    Devuelve (nombre legible, comando). Si no hay ninguno devuelve dos
    cadenas vacías y la guía cae a la descarga directa, que funciona
    siempre y no depende de nada previo.
    """
    sistema_op = sistema_op or sistema()
    for binario, nombre, comando in GESTORES.get(sistema_op, []):
        if shutil.which(binario):
            return nombre, comando
    return "", ""


def distro_linux() -> str:
    """Nombre de la distribución, solo para dar contexto en la guía.

    No cambia los comandos: el script oficial de Ollama funciona en
    cualquier distribución. Sirve para que el usuario reconozca su equipo
    en la pantalla y confíe en que la guía es la suya.
    """
    try:
        with open("/etc/os-release", encoding="utf-8") as f:
            for linea in f:
                if linea.startswith("PRETTY_NAME="):
                    return linea.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return ""


def comandos_del_sistema(sistema_op: str = "", detectar: bool = True) -> dict:
    """Comandos para un sistema, ajustados a lo que hay realmente instalado.

    Con `detectar=False` devuelve la guía genérica, sin mirar este equipo.
    Es lo que corresponde cuando se preparan instrucciones para la máquina
    de otra persona: lo que haya acá no dice nada sobre lo que hay allá.
    """
    sistema_op = sistema_op or sistema()
    base = dict(COMANDOS.get(sistema_op, COMANDOS["Linux"]))

    # Instrucciones para otro equipo: no se puede afirmar nada sobre él
    if not detectar or sistema_op != sistema():
        if sistema_op in ("Darwin", "Windows"):
            gestor = GESTORES[sistema_op][0]
            base["instalar"] = [gestor[2]]
            base["instalar_alt"] = (f"Si esa máquina no tiene {gestor[1]}, "
                                    f"descargalo desde  {DESCARGA}")
        return base

    if sistema_op in ("Darwin", "Windows"):
        nombre, comando = gestor_de_paquetes(sistema_op)
        if nombre:
            base["instalar"] = [comando]
            base["instalar_alt"] = (f"Se detectó {nombre} en este equipo. "
                                    f"Como alternativa:  {DESCARGA}")
        else:
            base["instalar"] = [f"Descargá el instalador desde  {DESCARGA}"]
            gestor = GESTORES[sistema_op][0]
            base["instalar_alt"] = (f"No se encontró {gestor[1]} en este equipo, "
                                    "así que la descarga directa es el camino "
                                    "más corto.")
    else:
        d = distro_linux()
        base["instalar_alt"] = ((f"Distribución detectada: {d}. " if d else "") +
                                "El script oficial funciona en cualquier "
                                "distribución.")
    return base


def modelo_presente(nombre: str, instalados: list) -> bool:
    """¿El modelo elegido está entre los que hay descargados en el equipo?

    Ollama nombra los modelos como 'familia:etiqueta' y, cuando la etiqueta se
    omite, asume 'latest'. Es decir: 'llama3.2' y 'llama3.2:latest' son el
    mismo modelo. Comparar los textos tal cual daría por ausente un modelo que
    sí está, y la aplicación avisaría de un problema inexistente.
    """
    def normalizar(n: str) -> str:
        n = (n or "").strip()
        return n if ":" in n else f"{n}:latest"

    objetivo = normalizar(nombre)
    return any(normalizar(m) == objetivo for m in instalados)


# ----------------------------------------------------------------------
# Sondeo del estado, con memoria
#
#   El panel del menú principal se vuelve a dibujar cada vez que se regresa
#   de una opción. Preguntarle a Ollama en cada redibujado es trabajo al
#   pedo y, si el servicio no responde, agrega una espera perceptible.
#
#   Por eso el resultado se recuerda. Se vuelve a consultar únicamente
#   cuando algo pudo haber cambiado: al abrir la pantalla de redacción
#   asistida, que es donde el usuario instala, arranca o descarga cosas.
# ----------------------------------------------------------------------
_ESTADO_RECORDADO = None


def olvidar_estado() -> None:
    """Descarta el estado recordado: la próxima consulta vuelve a sondear."""
    global _ESTADO_RECORDADO
    _ESTADO_RECORDADO = None


def _sondear(refrescar: bool = False) -> tuple:
    """Devuelve (instalado, corriendo, modelos), consultando si hace falta.

    El servicio se consulta aunque el programa no aparezca en el PATH: en
    macOS la aplicación de Ollama puede estar corriendo sin que el comando
    'ollama' sea accesible desde la terminal.
    """
    global _ESTADO_RECORDADO
    if _ESTADO_RECORDADO is None or refrescar:
        instalado, _ruta = binario_instalado()
        corriendo, _motivo = disponible()
        modelos = modelos_instalados() if corriendo else []
        _ESTADO_RECORDADO = (instalado, corriendo, modelos)
    return _ESTADO_RECORDADO


def resumen_breve(modelo_config: str = "") -> str:
    """Estado de la redacción asistida en una línea, para el menú principal.

    Es el pre-chequeo: el usuario tiene que saber si esto está listo o no
    ANTES de entrar a la opción, no después. Mostrar solo el nombre del
    modelo configurado puede mentir, porque ese modelo pudo haberse borrado
    o el servicio puede estar apagado.
    """
    instalado, corriendo, modelos = _sondear()
    elegido = (modelo_config or "").strip()

    if elegido:
        if not corriendo:
            return f"{elegido} configurado · Ollama no responde (opción 12)"
        if not modelo_presente(elegido, modelos):
            return f"{elegido} configurado · ese modelo ya no está (opción 12)"
        return f"asistida con {elegido}"

    if corriendo and modelos:
        return "determinista · Ollama listo, falta elegir modelo (opción 12)"
    if corriendo:
        return "determinista · Ollama activo, sin modelos (opción 12)"
    if instalado:
        return "determinista · Ollama instalado pero detenido (opción 12)"
    return "determinista (opción 12 para asistirla)"


def etapas(modelo_config: str = "") -> list:
    """Evalúa las cuatro condiciones necesarias, en orden.

    Devuelve una lista de (nombre, cumplida, detalle). El asistente se detiene
    en la primera que falta: no tiene sentido pedir un modelo si el servicio
    no está corriendo.

    La cuarta etapa es la integración con la aplicación. Sin ella las tres
    primeras pueden estar en verde y la redacción asistida seguir sin usarse,
    que era exactamente lo que no se veía antes.

    Cada llamada vuelve a sondear: esta pantalla es el diagnóstico, y un
    diagnóstico que muestra datos viejos no sirve para nada.
    """
    resultado = []

    instalado, corriendo, modelos = _sondear(refrescar=True)
    _, ruta = binario_instalado()

    resultado.append(("Ollama instalado en el sistema", instalado,
                      ruta if instalado else "no se encontró el programa 'ollama'"))

    resultado.append(("Servicio en ejecución", corriendo,
                      SERVIDOR if corriendo else "no responde en " + SERVIDOR))

    resultado.append(("Al menos un modelo descargado", bool(modelos),
                      ", ".join(modelos) if modelos else "ninguno"))

    elegido = (modelo_config or "").strip()
    if not elegido:
        cuarta = (False, "ninguno elegido todavía")
    elif not corriendo:
        cuarta = (False, f"'{elegido}' elegido, no se puede comprobar sin el servicio")
    elif modelo_presente(elegido, modelos):
        cuarta = (True, elegido)
    else:
        cuarta = (False, f"'{elegido}' elegido, pero ya no está descargado")
    resultado.append(("Modelo integrado a la aplicación", cuarta[0], cuarta[1]))

    return resultado


# ----------------------------------------------------------------------
# Generación
# ----------------------------------------------------------------------
# Un identificador de ATT&CK: T seguido de cuatro dígitos, con subtécnica
# opcional. El modelo no los recibe, así que su aparición en la salida es
# siempre memoria del modelo y nunca un dato del análisis.
PATRON_TECNICA = re.compile(r"\bT\d{4}(?:\.\d{3})?\b")

# ----------------------------------------------------------------------
# Los dos encargos del modelo
#
#   Hasta la versión 0.14.5 el modelo reescribía en prosa el resumen
#   ejecutivo, que ya estaba impreso en la página anterior con las mismas
#   seis cifras. Era correcto, verificable y redundante: no aportaba nada.
#
#   Ahora tiene dos trabajos que la prosa hace mejor que una tabla:
#
#   NARRATIVA - contar la secuencia como una historia. Una tabla ordenada
#   por fecha muestra los eventos; una narración muestra el encadenamiento.
#
#   IMPACTO - traducir los hechos a consecuencia para la organización, sin
#   vocabulario técnico. Es lo que lee la conducción, y es lo que el informe
#   no tenía en ninguna parte. Como no maneja cifras nuevas, la verificación
#   numérica se vuelve casi trivial.
# ----------------------------------------------------------------------
INSTRUCCION = """Sos un asistente de redacción para informes de seguridad informática.

Tu única tarea es reescribir los hechos que se te entregan en un párrafo claro,
en español rioplatense, con registro profesional y sobrio.

REGLAS ESTRICTAS:
- No agregues información que no esté en los hechos.
- No inventes cifras, fechas, nombres ni conclusiones.
- No menciones técnicas ni identificadores de MITRE ATT&CK. No los tenés y
  escribirlos de memoria produce descripciones falsas.
- No comentes sobre lo que falta ni sobre lo que no se te informó. Redactá
  con lo que hay; un informe que dice "no se proporcionan detalles" se lee
  como si el análisis no supiera lo que sí sabe.
- No especules sobre intenciones, atribución ni origen del ataque.
- No uses adjetivos alarmistas.
- Escribí un solo párrafo, de entre tres y seis oraciones.
- No uses viñetas, títulos ni formato Markdown.
- Respondé únicamente con el párrafo, sin preámbulo.

HECHOS:
{hechos}

PÁRRAFO:"""


# INSTRUCCION_NARRATIVA se retiró en la versión 0.16.0 junto con la sección
# "Relato de los hechos" del informe. El motivo está documentado en
# informe.py, en la función _narrativa_asistida: el relato enunciaba las
# cifras en palabras y por eso atravesaba sin control la verificación de
# cifras inventadas, que busca dígitos. Se quita la instrucción y no solo su
# uso, para que no quede disponible un encargo que la verificación no cubre.


INSTRUCCION_IMPACTO = """Sos un asistente de redacción para informes de seguridad informática.

Tu tarea es explicarle a la conducción de la organización -personas sin
formación técnica- qué significan estos hechos para el negocio.

REGLAS ESTRICTAS:
- Escribí SIN NINGUNA CIFRA. Ni números, ni cantidades, ni fechas, ni horas.
  Los números ya están en las tablas del informe; acá sobran.
- No uses vocabulario técnico: nada de "autenticación", "credenciales",
  "direcciones IP" ni nombres de archivo.
- No inventes consecuencias legales concretas ni plazos regulatorios.
- No especules sobre quién lo hizo ni sobre sus intenciones.
- No propongas acciones: eso está en otra sección del informe.
- Escribí en español rioplatense, con registro sobrio, sin alarmismo.
- Un solo párrafo, de entre tres y cinco oraciones.
- Sin viñetas, títulos ni formato Markdown. Respondé solo con el párrafo.

HECHOS:
{hechos}

PÁRRAFO PARA LA CONDUCCIÓN:"""


def _numeros(texto: str) -> set:
    """Extrae todos los números presentes en un texto."""
    return set(re.findall(r"\d+", texto))


def verificar(generado: str, hechos: str) -> tuple[bool, str]:
    """Comprueba que el texto generado sea utilizable.

    Dos controles, y conviene tener claro qué cubre cada uno.

    CIFRAS. Si el modelo introdujo un número que no figura entre los hechos,
    el texto se descarta.

    IDENTIFICADORES DE ATT&CK. El modelo no los recibe, así que no tiene
    ningún motivo legítimo para escribirlos. Si aparece uno, lo sacó de su
    propia memoria, y ahí es donde en la versión 0.13.1 inventó tres
    descripciones falsas seguidas.

    LO QUE ESTOS CONTROLES NO CUBREN. No detectan que un texto se contradiga
    consigo mismo ni que afirme algo cualitativo que nadie le dijo. Eso hoy
    solo lo ve una persona leyendo. Por eso la sección va marcada como
    generada por modelo y el contenido factual del informe no depende de ella.
    """
    if not generado.strip():
        return False, "el modelo devolvió una respuesta vacía"

    inventados = _numeros(generado) - _numeros(hechos)
    if inventados:
        return False, f"contiene cifras que no están en los datos: {', '.join(sorted(inventados))}"

    tecnicas = PATRON_TECNICA.findall(generado)
    if tecnicas:
        return False, ("menciona identificadores de ATT&CK que no se le "
                       f"suministraron: {', '.join(sorted(set(tecnicas)))}")

    if len(generado) > 2500:
        return False, "la respuesta excede la extensión razonable para un resumen"

    return True, ""


def redactar(hechos: str, modelo: str, instruccion: str = "") -> tuple[str, str]:
    """Pide al modelo que reescriba los hechos en prosa.

    Devuelve (texto, error). Si hay error, el texto viene vacío y quien llama
    debe usar la redacción determinista.
    """
    datos, error = _pedir(
        "/api/generate",
        {
            "model": modelo,
            "prompt": (instruccion or INSTRUCCION).format(hechos=hechos),
            "stream": False,
            "options": {
                "temperature": 0.2,   # baja: preferimos texto previsible
                "num_predict": 400,
            },
        },
        espera=TIEMPO_ESPERA,
    )

    if error:
        return "", error

    texto = (datos or {}).get("response", "").strip()

    valido, motivo = verificar(texto, hechos)
    if not valido:
        return "", f"texto descartado por verificación: {motivo}"

    return texto, ""


# ----------------------------------------------------------------------
# Preparación de los hechos
# ----------------------------------------------------------------------
def hechos_del_analisis(dataset: dict, alertas: list, incidentes: list) -> str:
    """Arma la lista de hechos que se le entrega al modelo.

    Solo datos ya calculados. El modelo no recibe los registros originales:
    ni los necesita, ni corresponde exponerlos más de lo necesario.
    """
    if not incidentes:
        return "El análisis no identificó actividad que cumpliera los criterios de detección."

    usuarios = sorted({u for i in incidentes for u in i["usuarios"]})
    graves = [i for i in incidentes if i["severidad"] == "alta"]
    confidenciales = [a for a in alertas if a["regla"].startswith("R2")]
    descargas = [a for a in confidenciales if a["severidad"] == "alta"]
    inicio = min(i["inicio"] for i in incidentes)
    fin = max(i["fin"] for i in incidentes)

    lineas = [
        f"- Eventos de autenticación analizados: {len(dataset['auth'])}",
        f"- Eventos de acceso a archivos analizados: {len(dataset['archivos'])}",
        f"- Período de la actividad detectada: del {inicio:%d/%m/%Y} al {fin:%d/%m/%Y}",
        f"- Incidentes identificados: {len(incidentes)}",
        f"- Incidentes de severidad alta: {len(graves)}",
        f"- Alertas generadas: {len(alertas)}",
        f"- Cuentas de usuario afectadas: {len(usuarios)} ({', '.join(usuarios)})",
    ]

    if confidenciales:
        lineas.append(f"- Accesos a archivos confidenciales fuera de horario: {len(confidenciales)}")
        lineas.append(f"- De ellos, descargas: {len(descargas)}")

    # DELIBERADAMENTE NO SE LE PASAN LAS TÉCNICAS DE ATT&CK.
    #
    #   En la versión 0.13.1 el modelo recibía la lista de identificadores y
    #   los "explicaba" de memoria: escribió que T1110.001 era explotación de
    #   vulnerabilidades, que T1078 era enumeración de protocolos y que T1039
    #   era búsqueda de credenciales robadas. Las tres descripciones eran
    #   falsas, y el informe se contradecía consigo mismo, porque la tabla de
    #   criterios —que no pasa por el modelo— decía lo correcto.
    #
    #   La verificación de cifras no lo detectó: los números de "T1110.001"
    #   sí estaban entre los datos. Lo falsificado fueron las palabras.
    #
    #   Los identificadores figuran en las tablas del informe, que se arman
    #   con los datos del análisis y con el catálogo oficial de `mitre.py`.
    #   El modelo no los necesita para redactar una síntesis, y si no los
    #   tiene no puede equivocarse con ellos.

    return "\n".join(lineas)


def estado(modelo: str | None) -> str:
    """Resumen de la situación de la redacción asistida."""
    hay, error = disponible()

    lineas = ["", "  REDACCIÓN ASISTIDA (OLLAMA)", "  " + "─" * 58, ""]

    if not hay:
        lineas += [
            f"     Estado ......... no disponible",
            f"     Motivo ......... {error}",
            "",
            "  La aplicación funciona igual sin esto. La redacción asistida",
            "  solo mejora la prosa del resumen; los datos del informe son",
            "  los mismos en ambos casos.",
            "",
        ]
        return "\n".join(lineas)

    instalados = modelos_instalados()
    lineas += [
        f"     Estado ......... disponible en {SERVIDOR}",
        f"     Modelos ........ {', '.join(instalados) if instalados else 'ninguno descargado'}",
        f"     En uso ......... {modelo or 'no seleccionado'}",
        "",
    ]

    if not instalados:
        lineas += [
            "  No hay ningún modelo descargado. Descargá uno con:",
            "",
            "         ollama pull llama3.2:3b",
            "",
        ]

    return "\n".join(lineas)
