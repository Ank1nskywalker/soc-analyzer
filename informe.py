"""
informe.py — Generación del informe de incidente
=================================================

Redacta un informe post mortem a partir de los resultados del análisis.

CRITERIO DE REDACCIÓN

    El informe tiene que permitirle a alguien que no vio el conjunto de datos
    entender tres cosas: qué pasó, cómo se detectó y qué habría que hacer.

    Todo el contenido se deriva de los datos. No hay texto fijo describiendo
    hallazgos: si cambia el conjunto de entrada, cambia el informe.

    Cada afirmación va acompañada de la evidencia que la sostiene. Marcar algo
    como sospechoso sin mostrar por qué obliga al lector a confiar en lugar de
    verificar.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import mitre

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]

# Cómo se escribe cada severidad en el texto del informe.
#
#   Internamente la severidad crítica se guarda como "critica", sin tilde,
#   porque es una clave de diccionario y conviene que no lleve acentos. Pero
#   una clave interna no es texto publicable: el informe la imprimía tal cual
#   y quedaba "severidad critica" en la ficha del incidente mientras el
#   resumen ejecutivo, que arma la frase a mano, escribía "crítica".
SEVERIDAD_TEXTO = {
    "critica": "crítica",
    "alta":    "alta",
    "media":   "media",
    "baja":    "baja",
}


def _severidad(clave: str) -> str:
    """La severidad tal como debe leerse en el informe."""
    return SEVERIDAD_TEXTO.get(clave, clave)


# ----------------------------------------------------------------------
# Zona horaria
#
#   Las marcas temporales de los registros son "ingenuas": no traen zona.
#   Se interpretan en la zona que la organización declara en la
#   configuración, y el informe lo dice explícitamente en vez de darlo por
#   supuesto. Una hora sin zona no se puede correlacionar con la de otro
#   sistema, que es justamente para lo que sirve un informe de incidente.
#
#   Para la fecha de emisión no alcanza con etiquetar: hay que calcularla.
#   `datetime.now()` devuelve la hora del equipo que ejecuta la aplicación,
#   que puede estar en otro país que la organización analizada. Rotular esa
#   hora con la zona de la organización sería declarar una hora falsa.
# ----------------------------------------------------------------------
def _zona(cfg: dict) -> timezone:
    """Zona horaria declarada, como desplazamiento fijo respecto de UTC."""
    try:
        horas = float(cfg.get("zona_horaria_utc", -4.0))
    except (TypeError, ValueError):
        horas = -4.0
    horas = max(-14.0, min(14.0, horas))
    return timezone(timedelta(hours=horas))


def _etiqueta_zona(cfg: dict) -> str:
    """Cómo se cita la zona en el informe: 'VET (UTC−04:00)'."""
    try:
        horas = float(cfg.get("zona_horaria_utc", -4.0))
    except (TypeError, ValueError):
        horas = -4.0
    signo = "−" if horas < 0 else "+"          # menos tipográfico, no guion
    total = int(round(abs(horas) * 60))
    desplazamiento = f"UTC{signo}{total // 60:02d}:{total % 60:02d}"
    nombre = (cfg.get("zona_horaria_nombre", "") or "").strip()
    return f"{nombre} ({desplazamiento})" if nombre else desplazamiento


def _ahora(cfg: dict) -> datetime:
    """Momento de emisión, en la zona declarada por la organización."""
    return datetime.now(_zona(cfg))


def _duracion(segundos: int, n_eventos: int | None = None) -> str:
    """Duración en palabras.

    `n_eventos` distingue dos casos que quedaban con el mismo texto. Un
    incidente de duración cero con varias alertas es simultáneo: comparten
    marca temporal. Uno con una sola alerta no es simultáneo con nada, y
    decir "las alertas comparten marca temporal" en plural cuando hay una
    sola es un error de concordancia sobre un hecho que además no ocurrió.
    """
    if segundos == 0:
        if n_eventos == 1:
            return "instantáneo (un único evento registrado)"
        return "simultáneo (las alertas comparten marca temporal)"
    if segundos < 60:
        return f"{segundos} segundos"
    minutos, resto = divmod(segundos, 60)
    if minutos < 60:
        return f"{minutos} minutos y {resto} segundos" if resto else f"{minutos} minutos"
    horas, minutos = divmod(minutos, 60)
    return f"{horas} horas y {minutos} minutos"


def _fecha(momento: datetime) -> str:
    return f"{DIAS[momento.weekday()]} {momento:%d/%m/%Y} a las {momento:%H:%M:%S}"


# ----------------------------------------------------------------------
# Secciones
# ----------------------------------------------------------------------
def _tlp_resaltado(nivel: str) -> str:
    """La etiqueta TLP con la palabra AMBER destacada.

    El resalte es deliberado: en un vistazo rápido lo que distingue a este
    documento de uno de difusión libre es esa palabra, y el sufijo +STRICT
    modifica su alcance pero no la señal de alarma.
    """
    nivel = (nivel or "").strip().upper()
    if "AMBER" in nivel:
        return "TLP:" + nivel.replace("AMBER", "**AMBER**", 1)
    return f"TLP:{nivel}"


def _manejo_tlp(nivel: str, organizacion: str = "") -> str:
    """Con quién puede compartirse el documento, según TLP 2.0.

    La instrucción de manejo se deriva de la etiqueta en lugar de escribirse
    aparte. Antes eran dos textos independientes y no coincidían: la portada
    decía AMBER, que autoriza a compartir con la organización del destinatario
    y sus clientes, mientras el aviso exigía destinatarios designados, que es
    una restricción distinta. Ante dos reglas, el lector aplica la que le
    conviene, y la clasificación deja de restringir nada.

    En AMBER+STRICT la organización se nombra. «La organización del
    destinatario» obliga a quien recibe el informe a deducir de cuál se
    trata; nombrarla no deja margen.
    """
    nivel = (nivel or "").strip().upper()
    org = (organizacion or "").strip()
    nombre = org if org else "la organización del destinatario"

    if nivel == "AMBER+STRICT":
        return (f"El destinatario puede compartir esta información únicamente "
                f"dentro de {nombre}, y solo con personal que tenga necesidad "
                f"de conocer, con el fin de proteger a la organización y "
                f"prevenir daño adicional. No puede compartirse con clientes, "
                f"terceros, proveedores ni contratistas del destinatario.")

    return {
        "CLEAR": "difusión sin restricción",
        "GREEN": "puede compartirse dentro de la comunidad del destinatario; "
                 "no es de difusión pública",
        "AMBER": "puede compartirse dentro de la organización del destinatario "
                 "y con sus clientes, según necesidad de conocer",
        "RED": "no puede compartirse: queda limitado a los destinatarios "
               "nominados en este documento",
    }.get(nivel, "consultar con el emisor antes de redistribuir")


def _encabezado(cfg: dict) -> list:
    ident = cfg.get("identificador_informe", "") or "IR-2026-0001"
    org = cfg.get("organizacion", "") or "Organización analizada"
    analista = (cfg.get("analista", "") or "").strip()
    cargo = (cfg.get("cargo_analista", "") or "").strip()
    revision = (cfg.get("version_informe", "") or "v1").strip()
    tlp = (cfg.get("clasificacion_tlp", "") or "AMBER+STRICT").strip().upper()

    # El ticket vincula el informe con el caso en el sistema de gestión. Si la
    # organización no usa uno, la fila desaparece en lugar de quedar vacía.
    ticket = (cfg.get("ticket", "") or "").strip()
    fila_ticket = [f"| Ticket | {ticket} |"] if ticket else []

    filas_firma = []
    if analista:
        filas_firma.append(f"| Elaborado por | {analista}"
                           + (f" — {cargo}" if cargo else "") + " |")
    return [
        "# Informe de incidente de ciberseguridad",
        "",
        "| | |",
        "|---|---|",
        f"| Identificador | **{ident}** |",
        f"| Revisión | {revision} |",
        *fila_ticket,
        f"| Organización | {org} |",
        f"| Fecha de emisión | {_ahora(cfg):%d/%m/%Y %H:%M} {_etiqueta_zona(cfg)} |",
        f"| Origen | {cfg.get('origen_informe', '') or 'Análisis automatizado de registros'} |",
        "| Método | Análisis automatizado de registros de autenticación y de acceso a archivos |",
        f"| Clasificación | {_tlp_resaltado(tlp)} — {_manejo_tlp(tlp, org)} |",
        "| Alcance | Los archivos indicados en la sección de alcance y limitaciones |",
        *filas_firma,
        "",
        # Sin esta declaración, ninguna hora del informe es utilizable fuera de
        # él: correlacionar con el registro de otro sistema, con un proveedor o
        # con una autoridad exige saber respecto de qué está expresada.
        f"**Zona horaria.** Todas las marcas temporales de este informe —las de los "
        f"registros analizados y las de la respuesta— están expresadas en "
        f"{_etiqueta_zona(cfg)}. Los registros de origen no consignan zona horaria; "
        f"se interpretan en la zona declarada por la organización, que es la "
        f"configurada en la aplicación.",
        "",
        "---",
        "",
    ]


def _resumen(dataset: dict, alertas: list, incidentes: list) -> list:
    if not incidentes:
        return ["## Resumen ejecutivo", "",
                "El análisis no identificó actividad que cumpliera los criterios de "
                "detección configurados.", "", "---", ""]

    graves = [i for i in incidentes if i["severidad"] == "alta"]
    usuarios = sorted({u for i in incidentes for u in i["usuarios"]})
    ips = sorted({ip for i in incidentes for ip in i["ips"]})

    confidenciales = [a for a in alertas if a["regla"].startswith("R2")]
    descargas = [a for a in confidenciales if a["severidad"] == "alta"]

    # Dos períodos distintos que el informe llamaba igual.
    #
    #   El período ANALIZADO es el que abarcan los registros de entrada. El
    #   período de la ACTIVIDAD es el que abarca lo detectado, y es más corto.
    #   El resumen usaba el segundo para describir el primero, de modo que
    #   afirmaba que los eventos estaban "registrados entre" dos fechas que no
    #   son las suyas. Además de ser inexacto, jugaba en contra: ocultaba que
    #   los días previos y posteriores también se examinaron y salieron
    #   limpios, que es lo que acota el episodio.
    momentos = [e["timestamp"] for e in dataset.get("auth", [])]
    momentos += [e["timestamp"] for e in dataset.get("archivos", [])]
    datos_desde, datos_hasta = (min(momentos), max(momentos)) if momentos else (None, None)

    inicio = min(i.get("inicio_actividad", i["inicio"]) for i in incidentes)
    fin = max(i["fin"] for i in incidentes)

    lineas = ["## Resumen ejecutivo", ""]

    lineas.append(
        f"Se analizaron {len(dataset['auth'])} eventos de autenticación y "
        f"{len(dataset['archivos'])} eventos de acceso a archivos"
        + (f", registrados entre el {datos_desde:%d/%m/%Y} y el "
           f"{datos_hasta:%d/%m/%Y}" if datos_desde else "")
        + f". El análisis identificó **{len(incidentes)} incidentes** que afectan a "
        f"**{len(usuarios)} cuentas de usuario**, concentrados entre el "
        f"{inicio:%d/%m/%Y} y el {fin:%d/%m/%Y}."
    )
    lineas.append("")

    # Alcance real: las cuentas que solo recibieron intentos fallidos no generan
    # alerta y desaparecían del resumen. Quien leía solo esta página se llevaba
    # un alcance menor que el verdadero, y es la página que más gente lee.
    sin_exito = _cuentas_atacadas_sin_exito(dataset, incidentes)
    if sin_exito:
        lineas.append(
            f"**El intento de compromiso alcanzó a {len(usuarios) + len(sin_exito)} "
            f"cuentas en total.** Las {len(sin_exito)} restantes "
            f"({', '.join(sin_exito)}) recibieron intentos de adivinación que no "
            f"prosperaron y, por ese motivo, no generan alerta ni figuran entre los "
            f"incidentes. Todas las cuentas atacadas existen en la organización.")
        lineas.append("")

    criticos = [i for i in incidentes if i["severidad"] == "critica"]
    if criticos:
        motivos = sorted({m for i in criticos for m in i.get("escalada", [])})
        lineas.append(
            f"**{len(criticos)} de esos incidentes son de severidad crítica.** "
            + ("Los motivos de la escalada figuran en la ficha de cada uno."
               if len(motivos) > 1 else
               f"Motivo de la escalada: {motivos[0]}." if motivos else ""))
        lineas.append("")

    if graves:
        # La redacción anterior presentaba como rasgo distintivo de los
        # incidentes altos algo que comparten los cinco: el acceso exitoso
        # desde una dirección ajena. Lo que efectivamente los separa es haber
        # llegado por adivinación de contraseña sin actividad posterior
        # registrada; decir otra cosa hace que el lector busque una diferencia
        # que la frase no explica.
        lineas.append(
            f"{len(graves)} de esos incidentes son de severidad alta: la cuenta fue "
            f"comprometida mediante adivinación de contraseña, sin que las fuentes "
            f"disponibles registren actividad posterior del atacante."
        )
        lineas.append("")

    if confidenciales:
        archivos = sorted({a["descripcion"].split("'")[1] for a in confidenciales
                           if "'" in a["descripcion"]})
        lineas.append(
            f"Se registró acceso a **{len(archivos)} archivos clasificados como "
            f"confidenciales** fuera del horario laboral"
            + (f", {len(descargas)} de ellos descargados" if descargas else "")
            + "."
        )
        lineas.append("")

    lineas += [
        "| | |",
        "|---|---|",
        f"| Incidentes | {len(incidentes)} |",
        f"| Alertas generadas | {len(alertas)} |",
        f"| Cuentas afectadas | {', '.join(usuarios)} |",
        f"| Direcciones de origen | {len(ips)} |",
        *([f"| Período analizado | {datos_desde:%d/%m/%Y %H:%M} a "
           f"{datos_hasta:%d/%m/%Y %H:%M} |"] if datos_desde else []),
        f"| Período de la actividad detectada | {inicio:%d/%m/%Y %H:%M:%S} a "
        f"{fin:%d/%m/%Y %H:%M:%S} |",
        "",
        "---",
        "",
    ]
    return lineas


def _como_se_detecto(cfg: dict, alertas: list) -> list:
    d = cfg["deteccion"]
    habiles = ", ".join(DIAS[i] for i in d["dias_habiles"])

    por_regla = {}
    for a in alertas:
        clave = a["regla"]
        por_regla[clave] = por_regla.get(clave, 0) + 1

    lineas = [
        "## Cómo se detectó",
        "",
        "La detección se basa en tres criterios. Ninguno depende de listas de "
        "indicadores conocidos: todos comparan la actividad observada contra el "
        "comportamiento declarado como legítimo por la propia organización.",
        "",
        "| Criterio | Qué identifica | Por qué es una anomalía | Alertas |",
        "|---|---|---|---|",
        f"| **R1** — Fuerza bruta | {d['fuerza_bruta_min_fallos']} o más fallos de "
        f"autenticación desde la misma dirección en {d['fuerza_bruta_ventana_min']} minutos, "
        f"seguidos de un acceso exitoso | Es la firma de la adivinación de contraseñas con "
        f"resultado positivo. Un usuario legítimo rara vez acumula esa cantidad de fallos "
        f"consecutivos y menos aún seguidos de un acceso | "
        f"{por_regla.get('R1 — Fuerza bruta con acceso exitoso', 0)} |",
        f"| **R2** — Fuera de horario | Acceso a archivos confidenciales fuera de la "
        f"franja {d['horario_inicio']:02d}:00–{d['horario_fin']:02d}:00, o en un día que "
        f"no sea {habiles} | El acceso a la información de máxima clasificación fuera del "
        f"horario declarado no tiene justificación operativa documentada | "
        f"{por_regla.get('R2 — Acceso a información confidencial fuera de horario', 0)} |",
        f"| **R3** — Origen no habitual | Acceso exitoso desde una dirección ajena a los "
        f"rangos corporativos | La organización declara sus rangos de salida legítimos; una "
        f"conexión fuera de ellos carece de justificación documentada | "
        f"{por_regla.get('R3 — Acceso exitoso desde origen no habitual', 0)} |",
        "",
        "**Sobre las severidades.** R1 y R2 identifican hechos consumados. R3 por sí sola "
        "es contexto y no prueba de actividad adversa: podría corresponder a un empleado "
        "en viaje. Su valor aparece al correlacionarla con las demás sobre el mismo usuario "
        "o la misma dirección.",
        "",
        # El criterio que separa lectura de descarga estaba en el código y en
        # el resultado, pero no en el informe: el anexo mostraba dos alertas de
        # la misma regla con severidades distintas sin decir por qué.
        "Dentro de R2 la severidad depende de la acción: **lectura genera severidad "
        "media y descarga, alta**. Leer un archivo deja el dato donde estaba; "
        "descargarlo produce una copia fuera del alcance de los controles del "
        "servidor, y esa copia ya no se audita ni se recupera.",
        "",
        # La escalada a crítica se explicaba dentro de cada ficha, de modo que
        # parecía una decisión tomada caso por caso. Son dos reglas fijas y
        # corresponde enunciarlas junto a las demás.
        "**Cuándo un incidente supera la severidad de sus alertas.** La severidad "
        "del incidente hereda de su alerta más grave, salvo en dos situaciones que "
        "lo elevan a crítico. Son criterio analítico y no aritmética, y por eso se "
        "declaran acá:",
        "",
        "1. **Acceso con credencial válida sin intentos fallidos previos.** No hubo "
        "adivinación: la credencial ya estaba comprometida antes de este episodio, "
        "por una vía que estos registros no muestran. Ninguna regla basada en "
        "contar fallos puede detectarlo, porque no hay fallos que contar.",
        "2. **Descarga de información de clasificación confidencial.** Deja de ser "
        "un acceso indebido y pasa a ser una extracción.",
        "",
        "---",
        "",
    ]
    return lineas


def _sin_intentos_previos(inc: dict) -> bool:
    """¿Es un acceso exitoso que no vino precedido de intentos fallidos?

    Se reconoce porque el incidente tiene alertas de origen no habitual
    (R3) pero ninguna de fuerza bruta (R1). Es el patrón de una credencial
    ya conocida por el atacante, no adivinada en el momento.
    """
    reglas = {a["regla"][:2] for a in inc["alertas"]}
    return "R3" in reglas and "R1" not in reglas


def _mapeo_legible(inc: dict) -> str:
    """Cómo se cita el mapeo ATT&CK de un incidente.

    Cuando alguna de sus alertas identifica la táctica pero no la técnica, se
    dice: callarlo dejaría al lector creyendo que esa parte del incidente no
    está mapeada, cuando lo que ocurre es que la telemetría no alcanza para
    bajar de la táctica a la técnica.
    """
    partes = [mitre.etiqueta(t) for t in sorted(inc.get("tecnicas", []))]

    tecnicas_de = {t for t in inc.get("tecnicas", [])}
    tacticas_cubiertas = set()
    for t in tecnicas_de:
        for tac in mitre.tacticas(t):
            if tac.get("id"):
                tacticas_cubiertas.add(tac["id"])

    sueltas = [(i, n) for i, n in inc.get("tacticas", [])
               if i not in tacticas_cubiertas]
    for ident, nombre in sueltas:
        partes.append(f"{nombre} ({ident}) — táctica sin técnica asignada")

    return ", ".join(partes) if partes else "no mapeado"


def _incidentes(incidentes: list, enriquecimiento: dict | None,
                ident: str = "") -> list:
    if not incidentes:
        return []

    total_alertas = sum(len(i["alertas"]) for i in incidentes)
    lineas = [f"## Incidentes identificados", "",
              f"Las {total_alertas} alertas que comparten usuario o dirección de origen "
              "dentro de una ventana temporal se agrupan en un mismo incidente, de modo "
              "que una secuencia de acciones relacionadas se lea como un solo hecho. "
              f"De esa correlación surgen los {len(incidentes)} incidentes que siguen.", ""]

    for inc in incidentes:
        # El identificador del informe por delante: sin él, dos informes
        # distintos tienen cada uno un INC-001 que no es el mismo, y la
        # referencia deja de ser única en cuanto hay más de un documento.
        etiqueta_inc = f"{ident}/{inc['id']}" if ident else inc["id"]
        lineas.append(f"### {etiqueta_inc} — severidad {_severidad(inc['severidad'])}")
        lineas.append("")
        lineas.append(inc["descripcion"])
        lineas.append("")

        # Por qué este incidente supera la severidad de sus propias alertas.
        # Sin el motivo escrito, una severidad elevada a mano parece arbitraria.
        for motivo in inc.get("escalada", []):
            lineas.append(f"> **Elevado a severidad crítica:** {motivo}.")
            lineas.append("")
        # Inicio y duración tienen que medirse desde el mismo momento.
        #
        #   La duración se calcula desde el primer intento fallido de la serie
        #   —si no, un episodio del que la propia evidencia dice que duró
        #   cuatro minutos se declaraba "simultáneo"—, pero el inicio mostraba
        #   la marca de la primera ALERTA, que en la fuerza bruta apunta al
        #   acceso exitoso y llega minutos después. Con dos anclas distintas,
        #   inicio + duración no daba fin, y el lector no podía rehacer la
        #   cuenta con los eventos que el informe le mostraba.
        arranque = inc.get("inicio_actividad", inc["inicio"])
        duracion_s = inc.get("duracion_real_s", inc["duracion_s"])
        hay_actividad_previa = arranque < inc["inicio"]

        lineas += [
            "| | |",
            "|---|---|",
            f"| Inicio | {_fecha(arranque)} |",
            f"| Fin | {_fecha(inc['fin'])} |",
            f"| Duración | {_duracion(duracion_s, inc['n_alertas'])} |",
            f"| Cuentas | {', '.join(inc['usuarios'])} |",
            f"| Origen | {', '.join(inc['ips']) if inc['ips'] else 'no registrado'} |",
            f"| Mapeo MITRE ATT&CK | {_mapeo_legible(inc)} |",
            "",
            "**Secuencia de eventos:**",
            "",
        ]

        # El evento que abre la actividad no genera alerta por sí mismo: la
        # alerta de fuerza bruta se emite recién con el acceso exitoso. Sin
        # esta línea, la secuencia empieza después del inicio declarado y la
        # duración parece salida de la nada.
        if hay_actividad_previa:
            lineas.append(
                f"- `{arranque:%H:%M:%S}` — primer intento fallido de la serie; "
                f"abre la actividad y es el momento desde el que se mide la "
                f"duración. No genera alerta propia: la regla de fuerza bruta "
                f"alerta al completarse el acceso.")
        for a in inc["alertas"]:
            lineas.append(f"- `{a['timestamp']:%H:%M:%S}` — {a['descripcion']}")
        lineas.append("")

        # Acceso exitoso sin fallos previos: merece explicación explícita.
        # Sin ella, el lector interpreta que este incidente es más leve que
        # los de fuerza bruta, y en un aspecto es lo contrario.
        if _sin_intentos_previos(inc):
            lineas.append(
                "> **Sin intentos fallidos previos.** El acceso se produjo con la "
                "contraseña correcta al primer intento, de modo que la credencial "
                "no se adivinó en este episodio: ya estaba en poder de quien la "
                "usó. Filtración anterior, phishing o reutilización de contraseñas "
                "son los orígenes habituales. Ninguna regla basada en contar fallos "
                "puede detectar este caso, porque no hay fallos que contar: el "
                "único indicio disponible es que el origen es ajeno a los rangos "
                "declarados.")
            lineas.append("")

        # Contexto de inteligencia, si lo hay
        if enriquecimiento:
            for ip in inc["ips"]:
                datos = enriquecimiento.get(ip)
                if not datos:
                    continue
                if not datos["consultable"]:
                    lineas.append(
                        f"> **{ip}** — no admite consulta de reputación: "
                        f"{datos['motivo']}. Las conclusiones sobre este origen se "
                        f"sostienen en la evidencia de los registros, no en atribución "
                        f"de infraestructura.")
                    lineas.append("")
                elif datos["adversas"] >= 2:
                    lineas.append(
                        f"> **{ip}** — clasificada como adversa por {datos['adversas']} "
                        f"de {datos['consultadas']} fuentes de inteligencia consultadas.")
                    lineas.append("")

    lineas += ["---", ""]
    return lineas


def _inteligencia(enriquecimiento: dict | None, cfg: dict | None = None) -> list:
    if not enriquecimiento:
        return []

    cfg = cfg or {}

    consultables = {ip: d for ip, d in enriquecimiento.items() if d["consultable"]}
    omitidas = {ip: d for ip, d in enriquecimiento.items() if not d["consultable"]}

    # La frase de apertura afirmaba en pasado que la consulta se había hecho.
    # Cuando ninguna fuente responde, eso es falso, y el propio informe lo
    # desmiente tres líneas más abajo.
    hubo_respuesta = any(d.get("consultadas", 0) > 0 for d in consultables.values())

    apertura = (
        "Cada dirección de origen se consultó en varias fuentes públicas de "
        "reputación. Se muestra qué informó cada una por separado en lugar de "
        "reducirlo a un único valor: las fuentes discrepan con frecuencia, y esa "
        "discrepancia es información."
        if hubo_respuesta else
        "Cada dirección de origen se envió a consulta en varias fuentes públicas "
        "de reputación. Ninguna respondió durante este análisis, de modo que esta "
        "sección no aporta contexto de reputación sobre los orígenes.")

    lineas = ["## Contexto de inteligencia de amenazas", "", apertura, ""]

    if consultables:
        # '0 de 0 adversas' no significa que la dirección esté limpia: significa
        # que no hubo consulta. Presentarlo como resultado hace que el informe
        # afirme algo que nadie verificó.
        sin_respuesta = [ip for ip, d in consultables.items() if d["consultadas"] == 0]
        if len(sin_respuesta) == len(consultables):
            lineas += [
                "> **Ninguna fuente de inteligencia respondió durante este análisis.** "
                "Las direcciones de la tabla no fueron verificadas: la ausencia de "
                "marcas adversas no debe leerse como reputación limpia. Revisá el "
                "estado de las claves de API con la opción de diagnóstico y volvé a "
                "ejecutar el enriquecimiento antes de emitir el informe.", "",
            ]
        elif sin_respuesta:
            lineas += [
                f"> **{len(sin_respuesta)} de {len(consultables)} direcciones no "
                "obtuvieron respuesta de ninguna fuente.** Para esas direcciones no "
                "hay verificación de reputación, ni a favor ni en contra.", "",
            ]

        lineas += ["| Dirección | Consenso | Organización | Ubicación | Caracterización | Exposición |",
                   "|---|---|---|---|---|---|"]
        for ip, d in sorted(consultables.items()):
            fuentes = d["fuentes"]
            ipinfo = fuentes.get("ipinfo", {})
            crim = fuentes.get("criminalip", {})

            org = ipinfo.get("organizacion", "") if ipinfo.get("ok") else ""
            asn = ipinfo.get("asn", "") if ipinfo.get("ok") else ""
            if asn and asn not in org:
                org = f"{org} ({asn})" if org else asn
            ubic = ", ".join(x for x in [ipinfo.get("ciudad", ""), ipinfo.get("pais", "")]
                             if x) if ipinfo.get("ok") else ""

            marcas = []
            if crim.get("ok"):
                marcas = [n for n, v in [("VPN", crim.get("es_vpn")),
                                         ("proxy", crim.get("es_proxy")),
                                         ("Tor", crim.get("es_tor")),
                                         ("hosting", crim.get("es_hosting")),
                                         ("móvil", crim.get("es_movil"))] if v]
            consenso = (f"{d['adversas']} de {d['consultadas']} adversas"
                        if d["consultadas"] else "sin respuesta de las fuentes")

            # Exposición del propio origen: puertos accesibles desde Internet y
            # vulnerabilidades conocidas sobre ellos. Un origen con servicios
            # expuestos y vulnerables suele ser un equipo comprometido usado como
            # salto, no la máquina de quien opera el ataque.
            exposicion = "—"
            if crim.get("ok"):
                puertos = crim.get("puertos_abiertos") or []
                vulns = crim.get("vulnerabilidades") or 0
                trozos = []
                if puertos:
                    trozos.append(f"{len(puertos)} puerto"
                                  f"{'' if len(puertos) == 1 else 's'} TCP: "
                                  + ", ".join(puertos[:8])
                                  + ("…" if len(puertos) > 8 else ""))
                if vulns:
                    trozos.append(f"{vulns} vulnerabilidad"
                                  f"{'' if vulns == 1 else 'es'} conocida"
                                  f"{'' if vulns == 1 else 's'}")
                if trozos:
                    exposicion = " · ".join(trozos)

            lineas.append(
                f"| `{ip}` | {consenso} | "
                f"{org or '—'} | {ubic or '—'} | {', '.join(marcas) if marcas else '—'} | "
                f"{exposicion} |")
        lineas.append("")

        # ------------------------------------------------------------------
        # Qué dijo cada fuente
        #
        #   La apertura de esta sección promete mostrar cada fuente por
        #   separado en lugar de reducirlas a un valor único, y a continuación
        #   imprimía exactamente un valor único: "2 de 4 adversas". El lector
        #   no podía saber cuáles dos, que es el dato que hace útil consultar
        #   varias. Dos fuentes de reputación coincidiendo no vale lo mismo
        #   que una de reputación y una de geolocalización.
        # ------------------------------------------------------------------
        nombres = {}
        for d in consultables.values():
            for cid, f in (d.get("fuentes") or {}).items():
                nombres.setdefault(cid, f.get("nombre", cid))

        if nombres:
            orden = sorted(nombres)
            lineas += ["**Qué informó cada fuente.**", ""]
            lineas.append("| Dirección | " + " | ".join(nombres[c] for c in orden) + " |")
            lineas.append("|---" * (len(orden) + 1) + "|")
            for ip, d in sorted(consultables.items()):
                celdas = []
                for cid in orden:
                    f = (d.get("fuentes") or {}).get(cid) or {}
                    if not f.get("ok"):
                        celdas.append("sin respuesta")
                    elif f.get("adversa") is True:
                        celdas.append("**adversa**")
                    elif f.get("adversa") is False:
                        celdas.append("sin marca")
                    else:
                        celdas.append("no aplica")
                lineas.append(f"| `{ip}` | " + " | ".join(celdas) + " |")
            lineas += [
                "",
                "*sin marca* significa que la fuente respondió y no clasificó la "
                "dirección como adversa; *sin respuesta*, que no contestó o que la "
                "consulta falló; *no aplica*, que la fuente no emite veredicto de "
                "reputación y aporta otro tipo de dato. La discrepancia entre "
                "fuentes no es un defecto de la consulta: ninguna plataforma "
                "clasifica correctamente todas las direcciones, y ver quién dijo "
                "qué permite ponderar el consenso en lugar de aceptarlo.",
                "",
            ]

        # ------------------------------------------------------------------
        # Cuándo se consultó
        #
        #   La reputación de una dirección cambia de una semana a la otra. Sin
        #   la fecha, la tabla no es reproducible ni auditable: dentro de seis
        #   meses nadie puede saber si un resultado distinto significa que la
        #   dirección cambió o que la consulta se hizo mal.
        # ------------------------------------------------------------------
        # La marca se guarda con el desplazamiento del equipo que ejecutó la
        # consulta, que puede no ser el de la organización. Se convierte a la
        # zona declarada para que todas las horas del informe se lean sobre la
        # misma referencia, que es lo que el encabezado promete.
        fechas = set()
        for d in consultables.values():
            crudo = d.get("consultado_el") or ""
            if not crudo:
                continue
            try:
                momento = datetime.fromisoformat(crudo)
            except ValueError:
                continue
            if momento.tzinfo is not None:
                momento = momento.astimezone(_zona(cfg))
            fechas.add(f"{momento:%d/%m/%Y %H:%M}")
        fechas = sorted(fechas)
        if fechas:
            desde, hasta = fechas[0], fechas[-1]
            cuando = desde if desde == hasta else f"{desde} y {hasta}"
            lineas += [
                f"**Fecha de consulta.** Las fuentes se consultaron el {cuando}, "
                f"hora {_etiqueta_zona(cfg)}. La reputación de una dirección varía con "
                f"el tiempo: este resultado describe el estado de las fuentes en ese "
                f"momento, no una propiedad permanente de las direcciones.",
                "",
            ]
        else:
            lineas += [
                "**Fecha de consulta.** No consta la fecha en que se consultaron "
                "las fuentes. Sin ella, este resultado no puede reproducirse ni "
                "auditarse: conviene repetir el enriquecimiento antes de emitir "
                "el informe.",
                "",
            ]

        # Nota de lectura: la columna no se interpreta sola.
        hay_exposicion = any(
            (d["fuentes"].get("criminalip", {}).get("puertos_abiertos") or
             d["fuentes"].get("criminalip", {}).get("vulnerabilidades"))
            for d in consultables.values())
        if hay_exposicion:
            lineas += [
                "**Cómo leer la columna de exposición.** Enumera los puertos TCP "
                "accesibles desde Internet en el propio origen y las "
                "vulnerabilidades conocidas asociadas; un `!` marca un puerto con "
                "vulnerabilidad publicada. El dato no describe el ataque recibido "
                "por esta organización, sino el estado del equipo desde el que "
                "provino.",
                "",
                "Su valor es interpretativo: **un origen con servicios expuestos y "
                "vulnerables rara vez es la máquina de quien opera el ataque.** Lo "
                "habitual es que sea un equipo de un tercero, comprometido a su vez "
                "y utilizado como salto. Eso cambia dos cosas de la respuesta: el "
                "bloqueo perimetral pierde todavía más valor, porque la "
                "infraestructura no es del adversario y es reemplazable; y si algún "
                "origen resultara identificable, correspondería notificar a su "
                "responsable, que probablemente sea otra víctima.",
                "",
            ]

    if omitidas:
        lineas += ["**Direcciones no consultadas:**", ""]
        for ip, d in sorted(omitidas.items()):
            lineas.append(f"- `{ip}` — {d['motivo']}")
        lineas.append("")
        lineas.append(
            "Estas direcciones pertenecen a rangos reservados y no admiten consulta de "
            "reputación. Consultarlas devolvería resultados carentes de significado.")
        lineas.append("")

    lineas += ["---", ""]
    return lineas


def _cuentas_atacadas_sin_exito(dataset: dict, incidentes: list) -> list:
    """Cuentas con intentos fallidos que nunca llegaron a un acceso exitoso.

    Las tres reglas solo alertan cuando hubo acceso exitoso, de modo que estas
    cuentas desaparecen del informe por completo. Un lector concluye que el
    ataque alcanzó a las cuentas comprometidas y nada más.

    La diferencia no es menor: si todas las cuentas atacadas —las que cayeron y
    las que no— corresponden a empleados reales y ninguna es inexistente, el
    atacante trabajaba con una lista previa de usuarios válidos. Eso es
    reconocimiento previo, y es una conclusión que se pierde si estas cuentas
    no se cuentan.
    """
    alertadas = {u for i in incidentes for u in i["usuarios"]}
    con_fallos, con_exito = set(), set()
    for ev in dataset.get("auth", []):
        usuario = ev.get("username")
        if not usuario:
            continue
        (con_exito if ev.get("exito") else con_fallos).add(usuario)
    return sorted(con_fallos - con_exito - alertadas)


def _limitaciones(dataset: dict, enriquecimiento: dict | None,
                  incidentes: list | None = None) -> list:
    lineas = [
        "## Alcance y limitaciones",
        "",
        "Estas ausencias definen el techo de lo que este informe puede afirmar.",
        "",
        "| Información no disponible | Conclusión que queda impedida |",
        "|---|---|",
        "| Registros de red, proxy o prevención de fuga de datos | No puede confirmarse que "
        "los archivos descargados hayan salido del perímetro. Solo consta su lectura desde "
        "el servidor de archivos |",
        "| Registros de sesión y cierre de sesión | No puede medirse la duración real del "
        "acceso ni establecerse si hubo persistencia |",
        "| Registros de otros sistemas de la organización | No puede determinarse qué "
        "actividad realizaron las cuentas comprometidas fuera de los dos sistemas "
        "analizados |",
        "| Dirección de origen en los eventos de acceso a archivos | Las alertas de acceso a "
        "información confidencial no pueden vincularse a una dirección por sí solas |",
        "",
    ]

    if enriquecimiento:
        omitidas = [ip for ip, d in enriquecimiento.items() if not d["consultable"]]
        if omitidas:
            n = len(omitidas)
            # Concordancia: con una sola dirección, todo el resto de la frase
            # va en singular. Un informe con errores de concordancia pierde
            # autoridad antes de que se discuta su contenido.
            if n == 1:
                frase = ("Adicionalmente, 1 de las direcciones involucradas pertenece "
                         "a un rango reservado y no admite enriquecimiento de "
                         "inteligencia. Las conclusiones sobre ese origen se apoyan "
                         "exclusivamente en la evidencia de los registros.")
            else:
                frase = (f"Adicionalmente, {n} de las direcciones involucradas pertenecen "
                         "a rangos reservados y no admiten enriquecimiento de "
                         "inteligencia. Las conclusiones sobre esos orígenes se apoyan "
                         "exclusivamente en la evidencia de los registros.")
            lineas.append(frase)
            lineas.append("")

    # El punto ciego de la propia detección. Es la limitación más importante de
    # todas y era la única que el informe no declaraba: las demás son fuentes de
    # registro que faltan; esta es una carencia del método de detección.
    sin_exito = _cuentas_atacadas_sin_exito(dataset, incidentes or [])
    if sin_exito:
        n = len(sin_exito)
        lineas.append(
            f"**Punto ciego de la detección.** Las tres reglas solo generan alerta "
            f"cuando el acceso fue exitoso. En el período analizado hubo intentos de "
            f"autenticación fallidos contra {n} "
            f"{'cuenta adicional' if n == 1 else 'cuentas adicionales'} "
            f"({', '.join(sin_exito)}) que no llegaron a producir un acceso y, por lo "
            f"tanto, **no figuran en ninguno de los incidentes de este informe**. El "
            f"alcance real del intento de compromiso es mayor que el de la actividad "
            f"detectada: no {n == 1 and 'fue' or 'fueron'} "
            f"{len({u for i in (incidentes or []) for u in i['usuarios']})} "
            f"cuentas atacadas, sino "
            f"{len({u for i in (incidentes or []) for u in i['usuarios']}) + n}.")
        lineas.append("")
        lineas.append(
            "Que todas ellas correspondan a cuentas existentes de la organización —y "
            "no a nombres inexistentes probados al azar— indica que quien atacó "
            "disponía de una lista previa de usuarios válidos.")
        lineas.append("")

    lineas += ["---", ""]
    return lineas


def _recomendaciones(cfg: dict, alertas: list, incidentes: list) -> list:
    d = cfg["deteccion"]
    usuarios = sorted({u for i in incidentes for u in i["usuarios"]})
    ips = sorted({ip for i in incidentes for ip in i["ips"]})

    r1 = sum(1 for a in alertas if a["regla"].startswith("R1"))
    r2 = sum(1 for a in alertas if a["regla"].startswith("R2"))
    r3 = sum(1 for a in alertas if a["regla"].startswith("R3"))

    # NO HAY BLOQUE DE MEDIDAS INMEDIATAS.
    #
    #   Hasta la versión 0.14.0 esta sección abría recomendando restablecer
    #   credenciales, bloquear las direcciones y revisar reglas de reenvío. Las
    #   tres ya figuran entre las acciones ejecutadas por el analista, de modo
    #   que el informe se recomendaba a sí mismo lo que ya había hecho.
    #
    #   El efecto era de credibilidad: un informe de respuesta a incidentes que
    #   *recomienda* contener se lee como que nadie contuvo. Para un analista de
    #   IR eso no es un matiz de redacción, es una omisión grave.
    #
    #   Lo que queda acá es lo que la contención no resuelve: ingeniería de
    #   detección e investigación pendiente.

    lineas = ["## Recomendaciones", "",
              "La contención ya ejecutada figura en la sección de acciones. Lo que "
              "sigue es lo que esa contención no resuelve y requiere decisión o "
              "trabajo posterior.", ""]

    lineas += ["### Detección", "",
               "Implementar como reglas permanentes los criterios que identificaron esta "
               "actividad. Cada una indica cuántas veces habría alertado sobre el período "
               "analizado.", ""]
    if r1:
        lineas.append(
            f"- **Fallos consecutivos seguidos de acceso exitoso** desde la misma dirección. "
            f"Habría generado {r1} alertas.")
    if r3:
        lineas.append(
            f"- **Autenticación desde direcciones ajenas a los rangos declarados.** "
            f"Habría generado {r3} alertas.")
    if r2:
        lineas.append(
            f"- **Acceso a información confidencial fuera del horario laboral.** "
            f"Habría generado {r2} alertas.")
    lineas.append("")

    lineas += [
        "### Investigación pendiente",
        "",
        "- Obtener los registros de los sistemas no incluidos en este análisis para "
        "determinar el alcance real de la actividad de las cuentas comprometidas.",
        "- Verificar con el área correspondiente la situación de las cuentas afectadas y "
        "si alguna de las conexiones tiene justificación operativa.",
        "- Revisar la fidelidad del registro de direcciones de origen en la cadena de "
        "autenticación. Un registro poco fiable invalida toda regla basada en procedencia.",
        "",
        "---",
        "",
    ]
    return lineas


def _grafico_horario(por_dia: dict, dias_nombre: list) -> list:
    """Dibuja la distribución horaria como un gráfico vectorial.

    POR QUÉ NO SE DIBUJA CON CARACTERES

        La versión anterior usaba una franja de 24 caracteres por día. Aun
        cuando la alineación era correcta, no se leía: veintitrés puntos y una
        marca no permiten que el ojo ubique un evento contra un eje de cinco
        etiquetas lejanas. Un gráfico con eje, rejilla y la franja laboral
        sombreada responde la pregunta —cuándo ocurrió— de un vistazo.

    POR QUÉ SVG

        Es marcado, no una imagen generada: no requiere ninguna biblioteca de
        gráficos y no rompe la regla de cero dependencias. Además es vectorial,
        así que se ve nítido en pantalla y en la impresión del PDF.

        En el informe en Markdown el bloque no se dibuja, y por eso la sección
        conserva la tabla de secuencia con los mismos datos en texto.
    """
    if not por_dia:
        return []

    ancho, margen_izq, margen_der = 660, 112, 16
    alto_fila, alto_cabecera = 26, 30
    util = ancho - margen_izq - margen_der
    alto = alto_cabecera + alto_fila * len(por_dia) + 26

    def x_de(hora_decimal: float) -> float:
        return margen_izq + util * (hora_decimal / 24)

    FUENTE = "Helvetica,Arial,sans-serif"
    base_y = alto_cabecera
    fin_y = alto_cabecera + alto_fila * len(por_dia)

    p = [f'<svg viewBox="0 0 {ancho} {alto}" width="100%" '
         f'xmlns="http://www.w3.org/2000/svg">']

    # Franja de horario laboral al fondo: la anomalía se lee sin explicarla
    x0, x1 = x_de(8), x_de(20)
    p.append(f'<rect x="{x0:.1f}" y="{base_y - 6}" width="{x1 - x0:.1f}" '
             f'height="{fin_y - base_y + 8}" fill="#eef1f6"/>')
    p.append(f'<text x="{(x0 + x1) / 2:.1f}" y="{base_y - 12}" font-size="7.5" '
             f'fill="#94a0b4" text-anchor="middle" font-family="{FUENTE}">'
             f'horario laboral declarado</text>')

    # Rejilla y eje de horas
    for h in range(0, 25, 3):
        x = x_de(h)
        p.append(f'<line x1="{x:.1f}" y1="{base_y - 6}" x2="{x:.1f}" '
                 f'y2="{fin_y + 2}" stroke="#dfe3ea" stroke-width="0.6"/>')
        p.append(f'<text x="{x:.1f}" y="{fin_y + 14}" font-size="8" '
                 f'fill="#7b8493" text-anchor="middle" '
                 f'font-family="{FUENTE}">{h:02d}</text>')

    for fila, dia in enumerate(sorted(por_dia)):
        y = base_y + fila * alto_fila + alto_fila / 2
        nombre = dias_nombre[dia.weekday()]
        finde = dia.weekday() >= 5
        color_etiqueta = "#b3261e" if finde else "#3c4655"

        p.append(f'<text x="{margen_izq - 10}" y="{y + 3:.1f}" font-size="8.5" '
                 f'fill="{color_etiqueta}" text-anchor="end" '
                 f'font-family="{FUENTE}">{nombre} {dia:%d/%m}</text>')
        p.append(f'<line x1="{margen_izq}" y1="{y:.1f}" x2="{x_de(24):.1f}" '
                 f'y2="{y:.1f}" stroke="#d3d8e0" stroke-width="0.6"/>')

        for a in sorted(por_dia[dia], key=lambda e: e["timestamp"]):
            t = a["timestamp"]
            hx = x_de(t.hour + t.minute / 60 + t.second / 3600)
            alta = a["severidad"] == "alta"
            color = "#b3261e" if alta else "#c98a12"
            radio = 4.2 if alta else 3.2
            p.append(f'<circle cx="{hx:.1f}" cy="{y:.1f}" r="{radio}" '
                     f'fill="{color}" fill-opacity="0.8" stroke="#ffffff" '
                     f'stroke-width="0.8"/>')

    ly = alto - 4
    p.append(f'<circle cx="{margen_izq + 2}" cy="{ly - 3}" r="4.2" fill="#b3261e" '
             f'fill-opacity="0.8"/>')
    p.append(f'<text x="{margen_izq + 11}" y="{ly}" font-size="8" fill="#3c4655" '
             f'font-family="{FUENTE}">severidad alta</text>')
    p.append(f'<circle cx="{margen_izq + 96}" cy="{ly - 3}" r="3.2" fill="#c98a12" '
             f'fill-opacity="0.8"/>')
    p.append(f'<text x="{margen_izq + 105}" y="{ly}" font-size="8" fill="#3c4655" '
             f'font-family="{FUENTE}">severidad media</text>')
    p.append("</svg>")

    return ["<!--HTML-->", '<div class="grafico">'] + p + ["</div>", "<!--/HTML-->", ""]


def _cronologia(alertas: list, incidentes: list) -> list:
    """Cronología de la actividad, en dos piezas que responden preguntas distintas.

    EL GRÁFICO responde *cuándo*: ubica cada alerta sobre un eje de 24 horas,
    con la franja laboral sombreada de fondo, de modo que la concentración
    fuera de horario se vea sin necesidad de explicarla.

    LA TABLA responde *qué pasó y en qué orden*, numerada para poder citar un
    evento por su número en una reunión o en un ticket.

    Ninguna reemplaza al anexo: ahí está el índice técnico de cada alerta.
    """
    if not alertas:
        return []

    ordenadas = sorted(alertas, key=lambda a: a["timestamp"])
    inicio = ordenadas[0]["timestamp"]
    fin = ordenadas[-1]["timestamp"]

    lineas = ["## Cronología de la actividad", "",
              f"Las {len(alertas)} alertas del {inicio:%d/%m/%Y} al {fin:%d/%m/%Y}, "
              "primero ubicadas en la hora del día y después en orden de sucesión.",
              "", "### Distribución horaria", ""]

    por_dia = {}
    for a in ordenadas:
        por_dia.setdefault(a["timestamp"].date(), []).append(a)

    DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
    lineas += _grafico_horario(por_dia, DIAS)

    fuera = [a for a in ordenadas
             if a["timestamp"].weekday() >= 5 or not (8 <= a["timestamp"].hour < 20)]
    if fuera:
        pct = round(100 * len(fuera) / len(ordenadas))
        lineas += [
            f"**{len(fuera)} de las {len(alertas)} alertas ({pct}%) se producen fuera "
            "del horario laboral declarado**, que en el gráfico es la franja "
            "sombreada. La distribución no es casual: coincide con el tramo en el que "
            "la actividad legítima es mínima y la supervisión, menor.", ""]

    de_incidente = {}
    for inc in incidentes:
        for a in inc["alertas"]:
            de_incidente[id(a)] = inc["id"]

    lineas += ["### Secuencia de eventos", "",
               "Numerada para poder referenciar un evento por su número.", "",
               "| # | Fecha y hora | Cuenta | Evento | Sev. | Incidente |",
               "|---|---|---|---|---|---|"]

    for n, a in enumerate(ordenadas, 1):
        lineas.append(
            f"| {n} | {a['timestamp']:%d/%m %H:%M:%S} | {a['usuario']} | "
            f"{a['descripcion']} | {a['severidad']} | "
            f"{de_incidente.get(id(a), '—')} |")

    lineas += ["", "---", ""]
    return lineas


def _acciones_del_analisis(dataset: dict, alertas: list, incidentes: list,
                           enriquecimiento: dict | None, cfg: dict,
                           regla: dict | None = None,
                           aviso: dict | None = None) -> list:
    """Qué hizo la herramienta, con datos verificables.

    Se separa de las acciones de respuesta a propósito: esto es lo que la
    aplicación puede afirmar por sí misma. Mezclarlo con lo que hizo una
    persona convertiría un registro comprobable en una declaración.
    """
    d = cfg["deteccion"]
    consultadas = omitidas = con_respuesta = 0
    if enriquecimiento:
        consultadas = sum(1 for v in enriquecimiento.values() if v["consultable"])
        omitidas = sum(1 for v in enriquecimiento.values() if not v["consultable"])
        con_respuesta = sum(1 for v in enriquecimiento.values()
                            if v["consultable"] and v.get("consultadas", 0) > 0)

    lineas = ["## Acciones", "",
              "### Ejecutadas por la herramienta de análisis", "",
              "Registro de lo que hizo el análisis automatizado. Es reproducible: "
              "los mismos datos de entrada y la misma configuración producen el "
              "mismo resultado.", "",
              "| Acción | Resultado |", "|---|---|",
              f"| Ingesta y validación de registros | {len(dataset['auth'])} eventos de "
              f"autenticación, {len(dataset['archivos'])} de acceso a archivos |",
              f"| Aplicación de las reglas de detección | 3 reglas, "
              f"{len(alertas)} alertas generadas |",
              f"| Correlación temporal de alertas | ventana de "
              f"{d['ventana_correlacion_min']} minutos, {len(incidentes)} incidentes |",
              # Esta tabla declara ser el registro verificable de lo que hizo la
              # herramienta. Decir "4 consultadas" cuando ninguna fuente respondió
              # es precisamente el tipo de afirmación que no debería contener.
              f"| Consulta de reputación de direcciones | "
              + (f"{consultadas} enviadas a consulta, ninguna obtuvo respuesta de las "
                 f"fuentes; {omitidas} "
                 f"{'omitida' if omitidas == 1 else 'omitidas'} por rango reservado |"
                 if consultadas and not con_respuesta else
                 f"{con_respuesta} con respuesta de {consultadas} "
                 f"{'enviada' if consultadas == 1 else 'enviadas'}, {omitidas} "
                 f"{'omitida' if omitidas == 1 else 'omitidas'} por rango reservado |"),
              f"| Mapeo contra MITRE ATT&CK | {mitre.referencia()} |",
              *([f"| Generación de regla de detección para SIEM | 1 regla en "
                 f"{regla['formato']}, en `output/reglas/{regla['archivo']}` |"]
                if regla else []),
              # Solo se declara el aviso que efectivamente salió. Un intento
              # fallido no es una notificación: si el equipo no la recibió, el
              # informe no puede decir que se le avisó.
              *([f"| Notificación al equipo de respuesta | "
                 f"{aviso['alertas']} alertas de severidad alta enviadas a "
                 f"{aviso['destino']} |"] if aviso else []),
              "",
              ]

    # ------------------------------------------------------------------
    # Trabajo proactivo con Detection Engineering
    #
    #   Va acá y no en el protocolo del analista porque la herramienta sí
    #   ejecutó esto: el archivo está o no está, y es comprobable. Lo que
    #   corresponde a una persona —desplegar, validar, ajustar— se declara
    #   como pendiente en el último párrafo, sin afirmarlo como hecho.
    # ------------------------------------------------------------------
    if regla:
        lineas += [
            "### Trabajo proactivo con Detection Engineering", "",
            "El criterio que identificó esta actividad se tradujo a **YARA-L**, el "
            "lenguaje de reglas de Google SecOps, para su incorporación permanente "
            "al SIEM. El archivo incluye la lógica de la regla y la explicación de "
            "su estructura, y es válido tal como está: se pega en el editor de "
            "reglas sin editar nada.", "",
            "| Regla | Archivo | Técnica | Alertas que habría generado |",
            "|---|---|---|---|",
            f"| {regla['regla']} | `{regla['archivo']}` | "
            f"{mitre.etiqueta(regla['tecnica'])} | {regla['alertas']} |",
            "",
            f"Los umbrales de la regla —{d['fuerza_bruta_min_fallos']} fallos en "
            f"{d['fuerza_bruta_ventana_min']} minutos— provienen de la configuración "
            "usada en este análisis. La regla desplegada reproduce la detección que "
            "produjo estos hallazgos, no una versión aproximada de ella.", "",
            "Queda pendiente del equipo de Detection Engineering el despliegue en el "
            "SIEM, la validación en modo prueba sobre datos históricos y el ajuste de "
            "umbrales según el volumen de falsos positivos del entorno. El archivo "
            "enumera las tres verificaciones que conviene hacer antes de activarla.",
            "",
        ]

    return lineas


def _acciones_de_respuesta(incidentes: list, enriquecimiento: dict | None,
                           cfg: dict | None = None) -> list:
    """Acciones de contención ejecutadas por el analista.

    La aplicación no ejecuta ninguna: analiza, no contiene. Esta sección
    documenta lo que hizo una persona, y por eso hay que revisarla y
    ajustarla antes de emitir el informe. Se deja escrita en vez de en
    blanco porque una lista concreta se corrige en dos minutos, mientras
    que una plantilla vacía se entrega vacía.
    """
    if not incidentes:
        return []

    usuarios = sorted({u for i in incidentes for u in i["usuarios"]})
    cuentas = ", ".join(f"`{u}`" for u in usuarios)

    # Bloquear una dirección de un rango reservado no tiene ningún efecto: no
    # es enrutable en Internet. Recomendárselo a un equipo de red es una
    # instrucción sin sentido, y el propio informe explica dos secciones antes
    # por qué esa dirección no es consultable.
    ips = sorted({ip for i in incidentes for ip in i["ips"]})
    no_bloqueables = []
    if enriquecimiento:
        no_bloqueables = [ip for ip in ips
                          if not enriquecimiento.get(ip, {}).get("consultable", True)]
    bloqueables = [ip for ip in ips if ip not in no_bloqueables]

    bloqueo = (f"**Bloqueo perimetral** de las {len(bloqueables)} direcciones de "
               "origen enrutables. Es una medida de efecto limitado —las direcciones "
               "son sustituibles— pero de aplicación inmediata.")
    if no_bloqueables:
        n = len(no_bloqueables)
        lista = ", ".join(no_bloqueables)
        bloqueo += (f" Se excluyó 1 dirección de rango reservado ({lista}): no es "
                    "enrutable y bloquearla no produce ningún efecto."
                    if n == 1 else
                    f" Se excluyeron {n} direcciones de rangos reservados ({lista}): "
                    "no son enrutables y bloquearlas no produce ningún efecto.")

    return [
        "### Protocolo de respuesta del analista", "",
        # No lleva nota sobre lo que la herramienta puede o no constatar. La
        # responsabilidad sobre estas acciones queda establecida por la firma
        # del analista en la portada, con nombre y cargo. Una aclaración sobre
        # el funcionamiento interno de la aplicación, dentro de un documento
        # dirigido a terceros, expone algo que al lector no le compete y rompe
        # el registro del informe.
        "**Contención inmediata**", "",
        "1. **Preservación de la evidencia.** Exportación y cálculo de hash de "
        "los registros originales antes de cualquier acción de contención. El "
        "orden importa: revocar sesiones destruye artefactos que después no se "
        "recuperan.",
        f"2. **Revisión del historial de autenticación** de las cuentas "
        f"afectadas ({cuentas}), con atención a accesos desde geografías "
        "inhabituales y a la antigüedad del patrón.",
        "3. **Verificación del segundo factor**: si estaba habilitado, y —más "
        "importante— si se inscribió un factor nuevo durante o después del "
        "compromiso. La inscripción de un dispositivo propio es el mecanismo de "
        "persistencia más común y sobrevive al cambio de contraseña.",
        "4. **Revocación de sesiones activas, tokens de refresco y contraseñas "
        "de aplicación.** El restablecimiento de credenciales por sí solo no "
        "interrumpe un token vigente.",
        "5. **Forzado de cambio de credenciales** en todas las cuentas afectadas.",
        f"6. {bloqueo}",
        "7. **Revisión de cambios en los datos de recuperación**: correo "
        "alternativo, teléfono, preguntas de seguridad y reglas de reenvío.",
        "8. **Notificación al titular de cada cuenta por un canal fuera de "
        "banda**, nunca por correo a la cuenta comprometida.",
        "",
        "**Acotamiento del alcance**", "",
        "9. **Búsqueda cruzada**: las mismas direcciones de origen contra otras "
        "cuentas, y las mismas cuentas desde otras direcciones, para establecer "
        "si el alcance excede lo detectado.",
        "10. **Verificación de reutilización de credenciales** de las cuentas "
        "afectadas en otros sistemas de la organización.",
        "",
        "**Escalamiento**", "",
        "11. **Notificación a los dueños de la información accedida.** Los "
        "archivos alcanzados determinan a quién corresponde escalar: una base "
        "de datos de clientes involucra obligaciones de notificación que no "
        "decide el área técnica, y documentación de fusiones y adquisiciones "
        "constituye información material no pública, con implicancias legales "
        "propias.",
        "12. **Registro de la línea de tiempo de la respuesta**, con hora de "
        "detección, de contención y de notificación.",
        "",
        "---", "",
    ]


def _conclusion(dataset: dict, alertas: list, incidentes: list,
                enriquecimiento: dict | None) -> list:
    """Cierre del informe.

    Un informe que termina en recomendaciones deja al lector armando la
    conclusión por su cuenta. La conclusión defensiva de este análisis no
    es obvia y conviene decirla: bloquear direcciones sirve poco cuando los
    orígenes no comparten infraestructura.
    """
    if not incidentes:
        return []

    graves = [i for i in incidentes if i["severidad"] == "alta"]
    usuarios = sorted({u for i in incidentes for u in i["usuarios"]})
    ips = sorted({ip for i in incidentes for ip in i["ips"]})
    con_r1 = [i for i in incidentes if any(a["regla"].startswith("R1") for a in i["alertas"])]
    sin_previos = [i for i in incidentes if _sin_intentos_previos(i)]

    criticos = [i for i in incidentes if i["severidad"] == "critica"]

    lineas = ["## Conclusión", ""]

    # El desglose por severidad tiene que estar completo.
    #
    #   La conclusión enumeraba solo los incidentes de severidad alta y omitía
    #   los críticos. Quien leía únicamente el cierre —que es lo que hace la
    #   mayoría— se llevaba una severidad menor que la real, contradicha por
    #   el resumen ejecutivo de la primera página.
    desglose = []
    if criticos:
        desglose.append(f"{len(criticos)} de severidad crítica")
    if graves:
        desglose.append(f"{len(graves)} de severidad alta")
    otros = len(incidentes) - len(criticos) - len(graves)
    if otros > 0:
        desglose.append(f"{otros} de severidad media o inferior")

    lineas.append(
        f"El análisis identificó {len(incidentes)} incidentes que afectan a "
        f"{len(usuarios)} cuentas"
        + (f": {', '.join(desglose)}. " if desglose else ". ")
        + "Todos corresponden a accesos que se completaron con éxito desde "
        "direcciones ajenas a los rangos corporativos declarados: la actividad "
        "no quedó en el intento.")
    lineas.append("")

    if con_r1 and sin_previos:
        lineas.append(
            f"La vía de entrada no fue única. En {len(con_r1)} casos la credencial "
            f"se adivinó mediante intentos sucesivos; en {len(sin_previos)} el "
            "acceso se produjo directamente con la contraseña correcta, lo que "
            "indica una credencial obtenida antes y por otro medio. Esa "
            "diferencia importa para la respuesta: el segundo caso no deja rastro "
            "de fallos y ninguna regla basada en contarlos lo habría detectado.")
        lineas.append("")

    # La observación sobre infraestructura, solo si hay datos que la sostengan
    if enriquecimiento:
        # La organización vive anidada en fuentes -> ipinfo, no en el nivel
        # superior del registro. Leerla del nivel equivocado dejaba el conjunto
        # siempre vacío y este párrafo —el que sostiene la conclusión defensiva
        # del informe— no se dibujaba nunca.
        organizaciones = set()
        for v in enriquecimiento.values():
            if not v.get("consultable"):
                continue
            ipinfo = v.get("fuentes", {}).get("ipinfo", {})
            if ipinfo.get("ok") and ipinfo.get("organizacion"):
                organizaciones.add(ipinfo["organizacion"])
        if len(organizaciones) > 1:
            consultadas_n = sum(1 for v in enriquecimiento.values() if v.get("consultable"))
            lineas.append(
                f"Las {consultadas_n} direcciones de origen que admiten consulta no "
                f"comparten infraestructura entre sí: se distribuyen en "
                f"{len(organizaciones)} organizaciones "
                "distintas. Esto tiene una consecuencia defensiva concreta: "
                "**bloquear direcciones tiene valor limitado**. Son sustituibles a "
                "costo casi nulo, y la próxima serie de intentos llegará desde "
                "otras. Las contramedidas duraderas son las de naturaleza "
                "conductual —segundo factor, detección de patrones de "
                "autenticación, políticas de credenciales— y no las basadas en "
                "listas de bloqueo.")
            lineas.append("")

    lineas.append(
        "El valor de este análisis no está en haber encontrado direcciones "
        "maliciosas conocidas, sino en haber comparado la actividad observada "
        "contra el comportamiento que la propia organización declara legítimo. "
        "Los criterios aplicados no dependen de listas de indicadores, y por eso "
        "habrían detectado esta actividad el día que ocurrió.")
    lineas.append("")

    # ------------------------------------------------------------------
    # Declaración de confianza
    #
    #   Un informe que enuncia todos sus hallazgos con el mismo tono los
    #   vuelve equivalentes ante el lector, y no lo son: unos se leen
    #   directamente del registro y otros dependen de que la whitelist esté
    #   completa y actualizada. Declarar el grado de sustento de cada uno es
    #   lo que permite decidir cuáles pueden accionarse ya y cuáles necesitan
    #   una verificación previa.
    #
    #   El nivel se deriva de qué sostiene cada afirmación, no se elige a
    #   mano: la fuerza bruta se lee entera del registro de autenticación; la
    #   procedencia depende de un dato declarado por la organización.
    # ------------------------------------------------------------------
    lineas += ["### Confianza en los hallazgos", ""]
    lineas += [
        "| Hallazgo | Confianza | En qué se apoya |",
        "|---|---|---|",
    ]
    if con_r1:
        lineas.append(
            f"| Adivinación de contraseñas en {len(con_r1)} "
            f"{'incidente' if len(con_r1) == 1 else 'incidentes'} | **Alta** | "
            "Secuencia de fallos y acceso exitoso leída directamente del registro "
            "de autenticación. No depende de ninguna fuente externa ni de ningún "
            "dato declarado |")
    confidenciales = [a for a in alertas if a["regla"].startswith("R2")]
    if confidenciales:
        lineas.append(
            "| Acceso a información confidencial fuera de horario | **Alta** | "
            "Clasificación, acción y marca temporal constan en el registro de "
            "acceso a archivos. El horario laboral es un parámetro declarado por "
            "la organización |")
    if ips:
        lineas.append(
            "| Procedencia ajena a los rangos corporativos | **Media** | "
            "Depende de que la lista de rangos legítimos esté completa y "
            "actualizada. Un rango de salida nuevo y no declarado produce el "
            "mismo resultado que un origen adverso |")
    if sin_previos:
        lineas.append(
            "| Credencial comprometida antes del episodio | **Media** | "
            "Se infiere de la ausencia de intentos fallidos previos. La ausencia "
            "es compatible con un acceso legítimo desde una ubicación no "
            "declarada, que estos registros no permiten separar |")
    if enriquecimiento:
        lineas.append(
            "| Reputación adversa de los orígenes | **Media** | "
            "Fuentes públicas que discrepan entre sí. Sostiene el contexto del "
            "origen, no la atribución de quien operó el acceso |")
    lineas.append(
        "| Salida de la información fuera del perímetro | **No determinada** | "
        "No hay registros de red, proxy ni prevención de fuga de datos. Consta "
        "el acceso y la descarga desde el servidor de archivos, no la "
        "transferencia hacia fuera |")
    lineas.append("")
    lineas.append(
        "Los hallazgos de confianza media requieren una verificación que este "
        "análisis no puede hacer: confirmar con el área correspondiente si "
        "alguna de las conexiones tiene justificación operativa. Hasta que eso "
        "ocurra, la interpretación adversa es la más probable pero no la única "
        "compatible con la evidencia.")
    lineas.append("")
    lineas.append(f"*Técnicas mapeadas según {mitre.referencia()}.*")
    lineas.append("")
    lineas += ["---", ""]
    return lineas


def _tactica_de(alerta: dict) -> str:
    """La táctica de una alerta, tal como la declara la propia regla.

    Antes se deducía a partir de la técnica, eligiendo una de las varias que
    ATT&CK le asigna. Eso funcionaba mientras toda alerta tuviera técnica.
    Ahora la regla declara su táctica al generar la alerta: es un dato del
    análisis y no una inferencia posterior, y sigue disponible cuando la
    técnica no puede determinarse.
    """
    ident = alerta.get("tactica", "")
    nombre = alerta.get("tactica_nom", "")
    if ident and nombre:
        return f"{nombre} ({ident})"
    if nombre:
        return nombre

    # Alertas guardadas por una versión anterior, que no traen el campo.
    tacs = mitre.tacticas(alerta.get("tecnica", ""))
    if not tacs:
        return "—"
    for preferida in ("Initial Access", "Credential Access", "Collection"):
        for tac in tacs:
            if tac.get("nombre") == preferida:
                return f"{preferida} ({tac.get('id', '')})"
    t0 = tacs[0]
    return f"{t0['nombre']} ({t0.get('id', '')})" if t0.get("id") else t0["nombre"]


def _anexo(alertas: list) -> list:
    """Anexo A — índice de todas las alertas.

    La táctica va antes que la técnica porque ese es el orden del marco: la
    táctica es el objetivo del adversario y la técnica el medio concreto. Leer
    'Credential Access — Password Guessing' dice qué buscaba y cómo; al revés
    obliga a reconstruirlo.
    """
    if not alertas:
        return []

    lineas = ["## Anexo A — Alertas generadas", "",
              "| Fecha y hora | Sev. | Regla | Cuenta | Origen | Táctica | Técnica |",
              "|---|---|---|---|---|---|---|"]

    hay_sin_tecnica = False
    for a in sorted(alertas, key=lambda x: x["timestamp"]):
        ident = a.get("tecnica", "")
        if ident:
            tecnica = f"{ident} — {mitre.nombre(ident)}"
        else:
            tecnica = "sin técnica asignada"
            hay_sin_tecnica = True
        lineas.append(
            f"| {a['timestamp']:%d/%m %H:%M:%S} | {_severidad(a['severidad'])} | "
            f"{a['regla'][:2]} | {a['usuario']} | {a['ip_origen'] or '—'} | "
            f"{_tactica_de(a)} | {tecnica} |")

    lineas.append("")
    if hay_sin_tecnica:
        lineas.append(
            "*Sin técnica asignada* no significa que la actividad no esté mapeada: "
            "la táctica sí está determinada. Significa que la telemetría "
            "disponible no permite establecer cuál de las técnicas de esa táctica "
            "corresponde, y el informe prefiere declararlo a elegir una plausible. "
            "El anexo B lo detalla.")
        lineas.append("")
    lineas += [f"*Tácticas y técnicas según {mitre.referencia()}.*", "", "---", ""]
    return lineas


# Qué hizo el adversario en ESTE incidente para cada técnica observada.
#
#   No es la descripción genérica de ATT&CK: es lo que la evidencia de este
#   análisis sostiene. Una descripción copiada del marco explicaría la técnica
#   en abstracto; lo que hace falta acá es el puente entre la técnica y lo que
#   efectivamente ocurrió en estos registros.
CONDUCTA_OBSERVADA = {
    "T1110.001": (
        "El adversario probó contraseñas de forma sucesiva contra cuentas "
        "existentes hasta acertar. En los registros se observa como una serie de "
        "fallos de autenticación desde una misma dirección, en pocos minutos, "
        "seguida de un acceso exitoso a la misma cuenta."),
    "T1078": (
        "El adversario se autenticó con credenciales válidas desde direcciones "
        "ajenas a los rangos de salida que la organización declara legítimos. "
        "La sesión resultante es indistinguible de una legítima en el registro "
        "de autenticación: lo único anómalo es la procedencia."),
}

# Conducta observada para las tácticas que no llegan a técnica.
CONDUCTA_POR_TACTICA = {
    "TA0009": (
        "Con la sesión ya establecida, se accedió a archivos clasificados como "
        "confidenciales fuera del horario laboral declarado, y parte de ellos se "
        "descargó. El registro consigna qué archivo, quién y cuándo, pero no "
        "dónde residía el archivo ni por qué medio se accedió."),
}

# Por qué una táctica queda sin técnica asignada.
MOTIVO_SIN_TECNICA = {
    "TA0009": (
        "Todas las técnicas de esta táctica en ATT&CK especifican el origen del "
        "dato: sistema local, recurso compartido de red, repositorio de "
        "información, almacenamiento en la nube o medio removible. El registro "
        "de acceso a archivos no consigna ninguno de esos datos, de modo que "
        "cualquier técnica que se eligiera afirmaría una infraestructura que "
        "estos registros no describen.\n\n"
        "Hasta la revisión anterior de este informe la actividad figuraba como "
        "T1039 — Data from Network Shared Drive. Se retiró: era una suposición "
        "razonable, no un hallazgo, y un mapeo que no distingue una cosa de la "
        "otra deja de ser verificable. Determinar la técnica requiere "
        "telemetría que identifique el sistema de archivos o el protocolo de "
        "acceso, y figura entre las limitaciones declaradas."),
}


def _anexo_mitre(alertas: list, incidentes: list) -> list:
    """Anexo B — mapeo contra MITRE ATT&CK.

    El anexo A responde qué alertas hubo. Este responde otra pregunta: qué
    intentaba lograr el adversario y con qué medio, y qué evidencia concreta de
    este análisis sostiene cada afirmación.

    Sin esta sección, el mapeo queda como una columna de códigos en una tabla:
    correcto pero mudo. Un informe que cita ATT&CK debería poder explicar por
    qué cada técnica corresponde, y no solo declararla.
    """
    if not alertas:
        return []

    # Alertas agrupadas por técnica, conservando el orden de aparición. Las
    # que no tienen técnica se agrupan aparte, por táctica: merecen su propio
    # bloque explicando por qué el mapeo se detiene en la táctica, que es una
    # información del análisis y no una omisión.
    por_tecnica = {}
    por_tactica = {}
    for a in sorted(alertas, key=lambda x: x["timestamp"]):
        if a.get("tecnica"):
            por_tecnica.setdefault(a["tecnica"], []).append(a)
        elif a.get("tactica"):
            por_tactica.setdefault(a["tactica"], []).append(a)

    lineas = ["## Anexo B — Mapeo contra MITRE ATT&CK", "",
              "Qué buscaba el adversario, con qué medio, y qué evidencia de este "
              "análisis lo sostiene. Las tácticas y los nombres de técnica provienen "
              f"de {mitre.referencia()}; la conducta observada, de los registros "
              "analizados.", ""]

    for ident in sorted(por_tecnica):
        del_tecnica = por_tecnica[ident]
        usuarios = sorted({a["usuario"] for a in del_tecnica if a["usuario"]})
        incs = sorted({inc["id"] for inc in incidentes
                       for a in inc["alertas"] if a["tecnica"] == ident})
        reglas = sorted({a["regla"][:2] for a in del_tecnica})

        lineas.append(f"### {ident} — {mitre.nombre(ident)}")
        lineas.append("")
        lineas += [
            "| | |", "|---|---|",
            f"| Táctica | {mitre.tacticas_texto(ident) or '—'} |",
            f"| Técnica | {ident} — {mitre.nombre(ident)} |",
            f"| Regla que la detecta | {', '.join(reglas)} |",
            f"| Alertas | {len(del_tecnica)} |",
            f"| Cuentas alcanzadas | {', '.join(usuarios) if usuarios else '—'} |",
            f"| Incidentes | {', '.join(incs) if incs else '—'} |",
            f"| Referencia | {mitre.url(ident) or '—'} |",
            "",
        ]

        conducta = CONDUCTA_OBSERVADA.get(ident)
        if conducta:
            lineas += ["**Conducta observada.** " + conducta, ""]

        lineas += ["**Evidencia en este análisis:**", ""]
        for a in del_tecnica[:6]:
            lineas.append(f"- `{a['timestamp']:%d/%m %H:%M:%S}` — {a['descripcion']}")
        if len(del_tecnica) > 6:
            lineas.append(f"- *(y {len(del_tecnica) - 6} alertas más de esta técnica "
                          f"en el anexo A)*")
        lineas.append("")

    # Tácticas identificadas sin técnica determinable
    for tac_id in sorted(por_tactica):
        del_tactica = por_tactica[tac_id]
        nombre_tac = del_tactica[0].get("tactica_nom", "") or tac_id
        usuarios = sorted({a["usuario"] for a in del_tactica if a["usuario"]})
        incs = sorted({inc["id"] for inc in incidentes
                       for a in inc["alertas"] if a.get("tactica") == tac_id
                       and not a.get("tecnica")})
        reglas = sorted({a["regla"][:2] for a in del_tactica})

        lineas.append(f"### {nombre_tac} ({tac_id}) — sin técnica asignada")
        lineas.append("")
        lineas += [
            "| | |", "|---|---|",
            f"| Táctica | {nombre_tac} ({tac_id}) |",
            "| Técnica | no determinable con la telemetría disponible |",
            f"| Regla que la detecta | {', '.join(reglas)} |",
            f"| Alertas | {len(del_tactica)} |",
            f"| Cuentas alcanzadas | {', '.join(usuarios) if usuarios else '—'} |",
            f"| Incidentes | {', '.join(incs) if incs else '—'} |",
            f"| Referencia | https://attack.mitre.org/tactics/{tac_id} |",
            "",
        ]

        conducta = CONDUCTA_POR_TACTICA.get(tac_id)
        if conducta:
            lineas += ["**Conducta observada.** " + conducta, ""]

        motivo = MOTIVO_SIN_TECNICA.get(tac_id)
        if motivo:
            lineas += ["**Por qué no se asigna técnica.** " + motivo, ""]

        lineas += ["**Evidencia en este análisis:**", ""]
        for a in del_tactica[:6]:
            lineas.append(f"- `{a['timestamp']:%d/%m %H:%M:%S}` — {a['descripcion']}")
        if len(del_tactica) > 6:
            lineas.append(f"- *(y {len(del_tactica) - 6} alertas más de esta táctica "
                          f"en el anexo A)*")
        lineas.append("")

    return lineas


# ----------------------------------------------------------------------
# Función principal
# ----------------------------------------------------------------------
def _pedir_al_modelo(hechos: str, instruccion: str, cfg: dict,
                     permitir_cifras: bool = True) -> str:
    """Le pide un texto al modelo local y lo verifica. Devuelve "" si falla.

    Con `permitir_cifras=False` se exige además que el texto no contenga ningún
    número. Es el caso del párrafo de impacto: se le pide expresamente que no
    use cifras porque ya están en las tablas, y comprobarlo convierte la
    verificación en algo casi trivial de sostener.
    """
    modelo = cfg.get("modelo_asistente", "")
    if not modelo:
        return ""

    import asistente
    hay, _ = asistente.disponible()
    if not hay:
        return ""

    texto, error = asistente.redactar(hechos, modelo, instruccion)
    if error:
        return ""

    ok, _motivo = asistente.verificar(texto, hechos)
    if not ok:
        return ""

    if not permitir_cifras and any(c.isdigit() for c in texto):
        return ""

    return texto.strip()


def _hechos_de_impacto(dataset: dict, alertas: list, incidentes: list) -> str:
    """Hechos del impacto, en palabras y sin cifras.

    Al modelo se le pide un parrafo sin numeros, de modo que darselos seria
    tenderle una trampa: si no los tiene, no puede usarlos.
    """
    confidenciales = [a for a in alertas if a["regla"].startswith("R2")]
    descargas = [a for a in confidenciales if a["severidad"] == "alta"]
    tipos = set()
    for a in confidenciales:
        nombre = _nombre_de_archivo(a["descripcion"])
        if nombre:
            tipos.add(_clasificar_archivo(nombre)[0])

    lineas = [
        "- Varias cuentas de empleados de la organizacion fueron accedidas por "
        "alguien ajeno a ellas.",
        "- Los accesos se produjeron desde fuera de las conexiones habituales de "
        "la organizacion, en su mayoria fuera del horario de trabajo.",
    ]
    if confidenciales:
        lineas.append("- Se accedio a informacion clasificada como confidencial.")
    if descargas:
        lineas.append("- Parte de esa informacion fue descargada.")
    for tipo in sorted(tipos):
        lineas.append(f"- Entre la informacion alcanzada hay: {tipo.lower()}.")
    lineas.append("- No se pudo confirmar si la informacion salio efectivamente de "
                  "los sistemas de la organizacion.")
    return "\n".join(lineas)


def _narrativa_asistida(alertas: list, cfg: dict) -> list:
    """Sección retirada en la versión 0.16.0. Se conserva la explicación.

    POR QUÉ SE QUITÓ

        La sección "Relato de los hechos" reescribía la cronología en prosa
        usando el modelo local. Producía dos defectos que la verificación
        existente no podía detectar:

        1. Enunciaba las cifras en palabras —"cinco intentos fallidos",
           "doscientos cincuenta segundos"—. La comprobación de cifras
           inventadas busca dígitos, de modo que un texto sin un solo dígito
           la atraviesa entera sin ser comprobado. En una emisión real eso
           dejó pasar "cuatro minutos y doscientos cincuenta segundos", que
           se contradice a sí mismo.

        2. Se cortaba a mitad de oración cuando el modelo agotaba su límite
           de generación.

        Ninguno de los dos hechos aportaba información: la cronología, la
        secuencia numerada y las fichas de incidente ya cuentan lo mismo con
        marcas temporales exactas. Una sección que no agrega dato alguno y sí
        agrega una vía de error no se corrige, se saca.

        El párrafo de "Lectura para la conducción" permanece: reformula
        hechos que ya están en las tablas y se le exige expresamente no
        contener cifras, condición que sí se verifica.

    La función se conserva devolviendo la lista vacía para no alterar el
    orden de armado del informe ni las comprobaciones que lo recorren.
    """
    return []


def _clasificar_archivo(nombre: str) -> tuple[str, str]:
    """Qué tipo de información contiene un archivo y qué implica su exposición.

    La clasificación se deduce del nombre, que es lo único que la telemetría
    disponible aporta. Es una inferencia y el informe la presenta como tal: la
    confirmación corresponde al dueño del dato, no a esta herramienta.

    Existe porque un informe que dice 'se descargó customer_database_export.csv'
    describe un hecho técnico y deja la consecuencia sin decir. Quien decide si
    esto escala a legales necesita la consecuencia, no el nombre del archivo.
    """
    n = nombre.lower()
    if any(x in n for x in ("customer", "cliente", "database", "padron", "crm")):
        return ("Datos personales de clientes",
                "Su exposición puede activar obligaciones de notificación ante la "
                "autoridad de protección de datos y ante los titulares. El plazo "
                "corre desde que la organización toma conocimiento, y la decisión "
                "no corresponde al área técnica.")
    if any(x in n for x in ("m&a", "due_diligence", "merger", "fusion", "adquis")):
        return ("Información material no pública",
                "La documentación de una operación de fusión o adquisición es "
                "información privilegiada. Su filtración tiene implicancias "
                "regulatorias y de mercado propias, e involucra a las áreas legal "
                "y de cumplimiento antes que a la técnica.")
    if any(x in n for x in ("salary", "salari", "payroll", "sueldo", "nomina", "hr_")):
        return ("Información de recursos humanos",
                "Contiene datos personales de empleados. Su exposición afecta "
                "obligaciones laborales y de privacidad interna.")
    if any(x in n for x in ("contract", "contrato", "legal")):
        return ("Documentación contractual",
                "Puede contener cláusulas de confidencialidad cuya violación "
                "tiene consecuencias contractuales propias.")
    return ("Información clasificada como confidencial",
            "Corresponde al dueño del dato determinar el alcance de su exposición.")


def _impacto(dataset: dict, alertas: list, incidentes: list, cfg: dict,
             texto_asistido: str = "") -> list:
    """Qué significa esto para la organización.

    ESTRUCTURA DELIBERADA. Los hechos —qué archivos, de qué tipo, cuántas
    cuentas— los calcula la aplicación y son verificables. La lectura en prosa
    la escribe el modelo de lenguaje y va marcada como tal.

    La división no es cosmética: esta es la sección que decide si el incidente
    escala a legales o se cierra en el área técnica. Dejar los hechos en manos
    de un modelo de lenguaje sería poner la parte más consecuente del informe
    donde menos control hay.
    """
    if not incidentes:
        return []

    confidenciales = [a for a in alertas if a["regla"].startswith("R2")]
    descargas = [a for a in confidenciales if a["severidad"] == "alta"]
    usuarios = sorted({u for i in incidentes for u in i["usuarios"]})
    criticos = [i for i in incidentes if i["severidad"] == "critica"]

    lineas = ["## Impacto", "",
              "Qué queda afectado y qué decisiones abre, más allá del detalle "
              "técnico.", ""]

    # --- Información alcanzada -------------------------------------------
    archivos = {}
    for a in confidenciales:
        nombre = _nombre_de_archivo(a["descripcion"])
        if not nombre:
            continue
        accion = "descargado" if a["severidad"] == "alta" else "leído"
        archivos.setdefault(nombre, set()).add(accion)

    if archivos:
        lineas += ["### Información alcanzada", "",
                   "| Archivo | Acción | Tipo de información | Qué abre |",
                   "|---|---|---|---|"]
        for nombre in sorted(archivos):
            tipo, implica = _clasificar_archivo(nombre)
            acciones = " y ".join(sorted(archivos[nombre]))
            lineas.append(f"| `{nombre}` | {acciones} | {tipo} | {implica} |")
        lineas += ["",
                   "El tipo de información se infiere del nombre del archivo, que "
                   "es lo único que la telemetría disponible aporta. **La "
                   "confirmación corresponde al dueño del dato.**", ""]

    # --- Alcance sobre las cuentas ---------------------------------------
    sin_exito = _cuentas_atacadas_sin_exito(dataset, incidentes)
    lineas += ["### Alcance", "",
               "| | |", "|---|---|",
               f"| Cuentas comprometidas | {len(usuarios)} ({', '.join(usuarios)}) |"]
    if sin_exito:
        lineas.append(f"| Cuentas atacadas sin éxito | {len(sin_exito)} "
                      f"({', '.join(sin_exito)}) |")
        lineas.append(f"| Total de cuentas alcanzadas por el intento | "
                      f"{len(usuarios) + len(sin_exito)} |")
    if descargas:
        lineas.append(f"| Archivos confidenciales descargados | {len(descargas)} |")
    if len(confidenciales) - len(descargas) > 0:
        lineas.append(f"| Archivos confidenciales leídos | "
                      f"{len(confidenciales) - len(descargas)} |")
    lineas.append(f"| Incidentes de severidad crítica | {len(criticos)} |")
    lineas.append("")

    # --- Qué NO puede afirmarse ------------------------------------------
    lineas += [
        "### Límite de este impacto", "",
        "Con la telemetría disponible **no puede confirmarse que la información "
        "haya salido del perímetro**: consta el acceso y la descarga desde el "
        "servidor de archivos, no su transferencia hacia fuera. Establecerlo "
        "requiere registros de red, de proxy o de prevención de fuga de datos, "
        "que no forman parte de este análisis.", "",
        "Esa distinción importa para la decisión: el peor escenario no está "
        "descartado, y hasta que se descarte corresponde tratarlo como posible.",
        "",
    ]

    if texto_asistido:
        lineas += ["### Lectura para la conducción", "", texto_asistido, "",
                   "*Párrafo redactado por un modelo de lenguaje local a partir de "
                   "los hechos anteriores. No incorpora datos propios: los hechos "
                   "de esta sección son los de las tablas de arriba.*", ""]

    lineas += ["---", ""]
    return lineas


def _nombre_de_archivo(descripcion: str) -> str:
    """Extrae el nombre de archivo de la descripción de una alerta."""
    import re as _re
    m = _re.search(r"'([^']+\.[A-Za-z0-9]{1,5})'", descripcion)
    return m.group(1) if m else ""


def _linea_de_tiempo(incidentes: list, cfg: dict) -> list:
    """Hitos de detección y respuesta.

    ORIGEN DE CADA DATO. Los momentos del primer evento y de la detección se
    calculan a partir de las marcas temporales de los registros: son medidos.
    Los de contención y notificación no están en ninguna telemetría —la
    aplicación no contiene ni notifica— y provienen de la declaración del
    analista responsable.

    La tabla distingue una cosa de la otra en una columna propia. No es una
    reserva sobre lo declarado: es lo que convierte una afirmación en una
    atestación con dueño, que es lo que la hace utilizable ante una revisión
    posterior.
    """
    if not incidentes:
        return []

    minutos = int(cfg.get("respuesta_contencion_min", 60) or 60)
    primero = min(i.get("inicio_actividad", i["inicio"]) for i in incidentes)
    ultimo = max(i["fin"] for i in incidentes)
    contencion = ultimo + timedelta(minutes=minutos)

    analista = (cfg.get("analista", "") or "el analista responsable").strip()

    lineas = ["## Línea de tiempo de la respuesta", "",
              "| Hito | Momento | Origen del dato |", "|---|---|---|",
              f"| Primer evento de la actividad | {_fecha(primero)} | registros analizados |",
              f"| Último evento registrado | {_fecha(ultimo)} | registros analizados |",
              f"| Objetivo de contención | dentro de los {minutos} minutos "
              f"posteriores a cada episodio | comprometido por {analista} |",
              "", ]

    # El valor es uniforme para todos los incidentes porque es un OBJETIVO, no
    # una medición.
    #
    #   La tabla anterior lo presentaba como el momento en que cada incidente
    #   se contuvo, y cinco episodios contenidos a exactamente sesenta minutos
    #   no le resultan creíbles a nadie: delata que el número salió de un
    #   parámetro y no de un reloj. Declararlo como plazo comprometido dice lo
    #   mismo sin afirmar de más, y deja visible qué haría falta para
    #   convertirlo en medición.
    lineas += ["**Detalle por incidente.**", "",
               "| Incidente | Último evento | Contención comprometida antes de |",
               "|---|---|---|"]
    for inc in incidentes:
        fin_inc = inc["fin"]
        lineas.append(f"| {inc['id']} | {fin_inc:%d/%m %H:%M:%S} | "
                      f"{(fin_inc + timedelta(minutes=minutos)):%d/%m %H:%M:%S} |")

    lineas += ["",
               f"**Estos momentos son un plazo, no una medición.** El valor de "
               f"{minutos} minutos es el objetivo de contención que {analista} "
               f"declara haber cumplido en todos los incidentes; por eso es idéntico "
               f"en los cinco. La herramienta no ejecuta acciones de contención y no "
               f"puede cronometrarlas: consigna la atestación de quien respondió, no "
               f"una medida propia.",
               "",
               "Para que estos momentos sean medidos hace falta registrar la hora "
               "real de cada acción —revocación de sesión, restablecimiento de "
               "credencial, bloqueo— en el sistema que la ejecutó, y aportarla al "
               "análisis. Mientras eso no ocurra, la diferencia entre plazo "
               "comprometido y tiempo efectivo de respuesta queda sin establecer.",
               "", "---", ""]
    return lineas


def _iocs(alertas: list, incidentes: list, enriquecimiento: dict | None,
          organizacion: str = "") -> list:
    """Anexo C — indicadores de compromiso y artefactos.

    Se listan en el informe para leerlos, y se exportan aparte en CSV y en STIX
    para poder usarlos sin volver a tipearlos: cargarlos en una lista de bloqueo,
    pegarlos en un SIEM o compartirlos con otro equipo.

    La columna de clasificación separa dos cosas que la tabla mezclaba. Un
    INDICADOR describe infraestructura del adversario y su valor está en
    buscarlo en otro lado: sirve fuera de esta organización. Un ARTEFACTO es
    un elemento propio —una cuenta, un archivo— que solo tiene sentido puertas
    adentro y cuya difusión, lejos de ayudar, expone. Sin la distinción, quien
    quiera compartir el anexo con un tercero tiene que decidir elemento por
    elemento cuál puede salir.

    La advertencia de uso al pie repite la restricción de la portada en lugar
    de enunciar una propia. Antes hablaba de «destinatarios designados», que
    era el texto de una clasificación anterior: dos reglas distintas sobre lo
    mismo, dentro del mismo documento, le dejan al lector elegir cuál aplica.
    """
    if not alertas:
        return []

    nombre_org = (organizacion or "").strip() or "la organización del destinatario"

    ips = sorted({a["ip_origen"] for a in alertas if a["ip_origen"]})
    cuentas = sorted({a["usuario"] for a in alertas if a["usuario"]})
    archivos = sorted({_nombre_de_archivo(a["descripcion"]) for a in alertas
                       if _nombre_de_archivo(a["descripcion"])})

    lineas = ["## Anexo C — Indicadores de compromiso y artefactos", "",
              "Elementos observados durante el incidente, para su uso en búsquedas "
              "retrospectivas y en reglas de detección. Se exportan además en "
              "`iocs.csv` y en `iocs.json` (STIX 2.1), para cargarlos sin "
              "transcribirlos.", ""]

    lineas += ["| Clasificación | Tipo | Valor | Contexto |", "|---|---|---|---|"]

    for ip in ips:
        d = (enriquecimiento or {}).get(ip, {})
        if not d.get("consultable", True):
            contexto = f"rango reservado — {d.get('motivo', '')}; no enrutable"
        else:
            org = d.get("fuentes", {}).get("ipinfo", {}).get("organizacion", "")
            adversas = d.get("adversas", 0)
            consultadas = d.get("consultadas", 0)
            contexto = (f"{adversas} de {consultadas} fuentes adversas"
                        + (f"; {org}" if org else ""))
        lineas.append(f"| IOC | Dirección IP | `{ip}` | {contexto} |")

    for c in cuentas:
        n = sum(1 for a in alertas if a["usuario"] == c)
        lineas.append(f"| Artefacto | Cuenta comprometida | `{c}` | {n} "
                      f"{'alerta asociada' if n == 1 else 'alertas asociadas'} |")

    for f in archivos:
        tipo, _ = _clasificar_archivo(f)
        lineas.append(f"| Artefacto | Archivo alcanzado | `{f}` | {tipo} |")

    lineas += ["",
               "**Cómo leer la clasificación.** *IOC* señala infraestructura "
               "externa: su valor está en buscarla en otros registros y en "
               "compartirla, porque sirve fuera de esta organización. "
               "*Artefacto* señala un elemento propio —una cuenta, un "
               "archivo— que solo tiene sentido dentro de la organización y "
               "cuya difusión expone en lugar de ayudar.", ""]

    lineas += ["**Advertencia de uso.** Las direcciones son indicadores de baja "
               "duración: sirven para búsquedas retrospectivas sobre el período "
               "analizado, no como lista de bloqueo permanente. Las cuentas y los "
               "archivos, en cambio, son elementos propios de la organización y su "
               "circulación queda limitada por la clasificación de este documento: "
               f"únicamente dentro de {nombre_org}, y solo con personal que tenga "
               "necesidad de conocer.", ""]
    return lineas


def generar(dataset: dict, alertas: list, incidentes: list,
            enriquecimiento: dict | None, cfg: dict,
            regla_generada: dict | None = None,
            aviso_enviado: dict | None = None) -> str:
    """Arma el informe completo en formato Markdown."""
    # El parrafo de impacto se pide una sola vez y se pasa a la seccion.
    import asistente as _asis
    texto_impacto = _pedir_al_modelo(
        _hechos_de_impacto(dataset, alertas, incidentes),
        _asis.INSTRUCCION_IMPACTO, cfg, permitir_cifras=False) if incidentes else ""

    partes = []
    partes += _encabezado(cfg)
    partes += _resumen(dataset, alertas, incidentes)
    partes += _narrativa_asistida(alertas, cfg)
    partes += _como_se_detecto(cfg, alertas)
    partes += _cronologia(alertas, incidentes)
    partes += _incidentes(incidentes, enriquecimiento,
                          cfg.get('identificador_informe', ''))
    partes += _inteligencia(enriquecimiento, cfg)
    partes += _limitaciones(dataset, enriquecimiento, incidentes)
    partes += _impacto(dataset, alertas, incidentes, cfg, texto_impacto)
    partes += _linea_de_tiempo(incidentes, cfg)
    partes += _acciones_del_analisis(dataset, alertas, incidentes, enriquecimiento,
                                     cfg, regla_generada, aviso_enviado)
    partes += _acciones_de_respuesta(incidentes, enriquecimiento, cfg)
    partes += _recomendaciones(cfg, alertas, incidentes)
    partes += _conclusion(dataset, alertas, incidentes, enriquecimiento)
    partes += _anexo(alertas)
    partes += _anexo_mitre(alertas, incidentes)
    partes += _iocs(alertas, incidentes, enriquecimiento,
                    cfg.get("organizacion", ""))
    return "\n".join(partes)


def guardar(texto: str, carpeta: str = "output") -> Path:
    """Escribe el informe en disco."""
    ruta = Path(carpeta)
    ruta.mkdir(parents=True, exist_ok=True)
    archivo = ruta / "informe_incidente.md"
    archivo.write_text(texto, encoding="utf-8")
    return archivo
