"""
deteccion.py — Reglas de detección
===================================

Tres reglas de detección, cada una documentada
con qué busca, por qué eso es sospechoso, y a qué técnica de MITRE ATT&CK
corresponde.

Cada regla devuelve una lista de ALERTAS. Una alerta es un diccionario con:
    timestamp   -> cuándo ocurrió
    regla       -> qué regla la generó
    usuario     -> a quién afecta
    ip_origen   -> desde dónde
    tecnica     -> ID de MITRE ATT&CK
    tecnica_nom -> nombre legible de la técnica
    severidad   -> baja / media / alta
    descripcion -> explicación en una línea
    evidencia   -> los eventos concretos que la sostienen
"""

from __future__ import annotations

import ipaddress
from datetime import timedelta


# ----------------------------------------------------------------------
# Utilidades compartidas
# ----------------------------------------------------------------------
def ip_en_whitelist(ip_texto: str, redes: list) -> bool:
    """¿Esta IP pertenece a alguno de los rangos corporativos?

    Usamos objetos de red en lugar de comparar texto: '10.10.5.14' está
    dentro de '10.10.0.0/16' aunque las cadenas no se parezcan.
    """
    try:
        ip = ipaddress.ip_address(ip_texto)
    except ValueError:
        return False
    return any(ip in red for red in redes)


def es_horario_laboral(momento, cfg_det: dict) -> bool:
    """¿Este momento cae dentro del horario laboral declarado?

    Requiere dos condiciones: día hábil Y franja horaria.
    Un sábado a las 10 de la mañana NO es horario laboral.
    """
    if momento.weekday() not in cfg_det["dias_habiles"]:
        return False
    return cfg_det["horario_inicio"] <= momento.hour < cfg_det["horario_fin"]


def _nueva_alerta(momento, regla, usuario, ip, tecnica, tecnica_nom,
                  severidad, descripcion, evidencia, inicio_actividad=None,
                  tactica="", tactica_nom=""):
    """Construye una alerta con formato uniforme.

    `inicio_actividad` es cuándo empezó lo que la alerta describe, que no
    siempre coincide con `timestamp`. En la fuerza bruta, la marca temporal
    apunta al acceso exitoso mientras que la actividad arrancó con el primer
    intento fallido, minutos antes. Sin ese dato, la duración del incidente
    queda subestimada y llega a declararse "simultáneo" un episodio del que
    la propia evidencia dice que duró varios minutos.

    `tecnica` puede quedar vacía. Una regla que identifica correctamente la
    TÁCTICA del adversario pero no puede determinar la técnica concreta con
    la telemetría disponible declara solo la táctica. Es preferible a elegir
    una subtécnica plausible: el mapeo dejaría de describir lo observado para
    describir lo supuesto, y un revisor que abra la ficha de MITRE encuentra
    una definición que los registros no sostienen. Por eso `tactica` viaja en
    la alerta y no se deduce después a partir de la técnica.
    """
    return {
        "timestamp":   momento,
        "inicio_actividad": inicio_actividad or momento,
        "regla":       regla,
        "usuario":     usuario,
        "ip_origen":   ip,
        "tecnica":     tecnica,
        "tecnica_nom": tecnica_nom,
        "tactica":     tactica,
        "tactica_nom": tactica_nom,
        "severidad":   severidad,
        "descripcion": descripcion,
        "evidencia":   evidencia,
    }


# ======================================================================
#  REGLA 1 — FUERZA BRUTA CON RESULTADO POSITIVO
# ======================================================================
def regla_fuerza_bruta(dataset: dict, cfg: dict) -> list[dict]:
    """
    QUÉ BUSCA
        N o más intentos fallidos desde la misma IP dentro de una ventana
        de tiempo, seguidos de un login exitoso desde esa misma IP.

    POR QUÉ ES SOSPECHOSO
        Es la firma de la adivinación de contraseñas con resultado positivo.
        Un usuario legítimo que se equivoca al tipear rara vez acumula esa
        cantidad de fallos consecutivos en pocos minutos, y menos aún seguidos
        de un acceso exitoso desde la misma dirección.

    MITRE ATT&CK
        T1110.001 — Brute Force: Password Guessing

    SEVERIDAD: alta
        Porque no marca un intento, marca un compromiso consumado.
    """
    d = cfg["deteccion"]
    min_fallos = d["fuerza_bruta_min_fallos"]
    ventana = timedelta(minutes=d["fuerza_bruta_ventana_min"])

    # Agrupamos los eventos por IP de origen
    por_ip = {}
    for ev in dataset["auth"]:
        por_ip.setdefault(ev["source_ip"], []).append(ev)

    alertas = []

    for ip, eventos in por_ip.items():
        eventos.sort(key=lambda e: e["timestamp"])

        for i, ev in enumerate(eventos):
            if not ev["exito"]:
                continue  # solo nos interesan los éxitos como disparador

            # Buscamos hacia atrás los fallos dentro de la ventana
            limite = ev["timestamp"] - ventana
            fallos = [
                anterior for anterior in eventos[:i]
                if not anterior["exito"] and anterior["timestamp"] >= limite
            ]

            if len(fallos) >= min_fallos:
                duracion = (ev["timestamp"] - fallos[0]["timestamp"]).total_seconds()
                alertas.append(_nueva_alerta(
                    momento=ev["timestamp"],
                    inicio_actividad=fallos[0]["timestamp"],
                    regla="R1 — Fuerza bruta con acceso exitoso",
                    usuario=ev["username"],
                    ip=ip,
                    tecnica="T1110.001",
                    tecnica_nom="Brute Force: Password Guessing",
                    tactica="TA0006",
                    tactica_nom="Credential Access",
                    severidad="alta",
                    descripcion=(
                        f"{len(fallos)} intentos fallidos desde {ip} seguidos de un "
                        f"acceso exitoso a la cuenta '{ev['username']}' "
                        f"en {duracion/60:.1f} minutos"
                    ),
                    evidencia=[
                        f"{f['timestamp']:%Y-%m-%d %H:%M:%S}  fallo   {f['username']}"
                        for f in fallos
                    ] + [
                        f"{ev['timestamp']:%Y-%m-%d %H:%M:%S}  ÉXITO   {ev['username']}"
                    ],
                ))

    return alertas


# ======================================================================
#  REGLA 2 — ACCESO A INFORMACIÓN CONFIDENCIAL FUERA DE HORARIO
# ======================================================================
def regla_fuera_de_horario(dataset: dict, cfg: dict) -> list[dict]:
    """
    QUÉ BUSCA
        Accesos a archivos con clasificación 'confidential' fuera de la
        franja horaria laboral o en día no hábil.

    POR QUÉ ES SOSPECHOSO
        La organización declara su horario de trabajo. El acceso a la
        información de máxima clasificación fuera de esa franja no tiene
        justificación operativa documentada y debe explicarse.

    MITRE ATT&CK
        Táctica: Collection (TA0009). Sin técnica asignada.

        Hasta la versión 0.15.0 esta regla declaraba T1039 — Data from Network
        Shared Drive. No corresponde: el registro de acceso a archivos trae
        marca temporal, usuario, nombre de archivo, clasificación y acción, y
        NINGÚN campo que indique dónde reside el archivo. T1039 afirma que el
        dato estaba en un recurso compartido de red, que es infraestructura
        que estos registros no describen.

        No se reemplazó por otra técnica porque no la hay: en la táctica
        Collection todas las técnicas especifican el origen del dato —sistema
        local, recurso compartido, repositorio de información, almacenamiento
        en la nube, medio removible— y elegir cualquiera sería cambiar una
        afirmación no sostenida por otra. La táctica sí se sostiene: lo que se
        observa es recolección de información, cualquiera sea el medio.

        Determinar la técnica exige telemetría que identifique el sistema de
        archivos o el protocolo de acceso, y figura entre las limitaciones
        declaradas del informe.

    SEVERIDAD: alta si es descarga, media si es solo lectura
        La descarga distingue la consulta de la extracción. Leer un archivo
        deja el dato donde estaba; descargarlo produce una copia fuera del
        alcance de los controles del servidor, y esa copia ya no se recupera
        ni se audita.

    WHITELIST
        Se excluyen las cuentas de servicio declaradas. Una cuenta automatizada
        de respaldo que toca archivos confidenciales de madrugada es
        exactamente el falso positivo que la whitelist existe para evitar: el
        horario no es anómalo para ella, es su horario.

        Hasta la versión 0.19.1 esta regla no consultaba la whitelist, de modo
        que la exclusión de cuentas de servicio solo aplicaba a la regla de
        origen no habitual.
    """
    d = cfg["deteccion"]
    cuentas_servicio = set(dataset.get("whitelist", {}).get("cuentas_servicio", []))
    alertas = []

    for ev in dataset["archivos"]:
        if not ev["es_confidencial"]:
            continue
        if es_horario_laboral(ev["timestamp"], d):
            continue
        if d.get("excluir_cuentas_servicio") and ev["username"] in cuentas_servicio:
            continue

        dia = ["lunes", "martes", "miércoles", "jueves",
               "viernes", "sábado", "domingo"][ev["timestamp"].weekday()]

        alertas.append(_nueva_alerta(
            momento=ev["timestamp"],
            regla="R2 — Acceso a información confidencial fuera de horario",
            usuario=ev["username"],
            ip=None,  # el log de archivos no registra IP de origen
            tecnica="",
            tecnica_nom="",
            tactica="TA0009",
            tactica_nom="Collection",
            severidad="alta" if ev["es_descarga"] else "media",
            descripcion=(
                f"{'Descarga' if ev['es_descarga'] else 'Lectura'} del archivo "
                f"confidencial '{ev['file_name']}' por '{ev['username']}' "
                f"un {dia} a las {ev['timestamp']:%H:%M}"
            ),
            evidencia=[
                f"{ev['timestamp']:%Y-%m-%d %H:%M:%S}  {ev['action'].upper():8s} "
                f"{ev['file_name']}  [{ev['classification']}]"
            ],
        ))

    return alertas


# ======================================================================
#  REGLA 3 — LOGIN EXITOSO DESDE ORIGEN NO HABITUAL
# ======================================================================
def regla_origen_no_habitual(dataset: dict, cfg: dict) -> list[dict]:
    """
    QUÉ BUSCA
        Accesos exitosos desde direcciones IP que no pertenecen a los
        rangos declarados en la whitelist corporativa.

    POR QUÉ ES SOSPECHOSO
        La organización declara cuáles son sus rangos de salida legítimos.
        Una conexión exitosa desde fuera de ellos carece de justificación
        documentada.

    MITRE ATT&CK
        T1078 — Valid Accounts

    SEVERIDAD: media
        Por sí sola es CONTEXTO, no prueba de actividad adversa: podría ser
        un empleado en viaje. Se vuelve determinante al correlacionar con
        otras reglas sobre el mismo usuario o la misma dirección.
    """
    d = cfg["deteccion"]
    redes = dataset["whitelist"]["redes"]
    cuentas_servicio = set(dataset["whitelist"]["cuentas_servicio"])

    alertas = []

    for ev in dataset["auth"]:
        if not ev["exito"]:
            continue
        if ip_en_whitelist(ev["source_ip"], redes):
            continue
        if d["excluir_cuentas_servicio"] and ev["username"] in cuentas_servicio:
            continue

        alertas.append(_nueva_alerta(
            momento=ev["timestamp"],
            regla="R3 — Acceso exitoso desde origen no habitual",
            usuario=ev["username"],
            ip=ev["source_ip"],
            tecnica="T1078",
            tecnica_nom="Valid Accounts",
            tactica="TA0001",
            tactica_nom="Initial Access",
            severidad="media",
            descripcion=(
                f"Acceso exitoso de '{ev['username']}' desde {ev['source_ip']}, "
                f"dirección ajena a los rangos corporativos declarados"
            ),
            evidencia=[
                f"{ev['timestamp']:%Y-%m-%d %H:%M:%S}  ÉXITO   "
                f"{ev['username']}  desde {ev['source_ip']}"
            ],
        ))

    return alertas


# ======================================================================
#  EJECUCIÓN DE TODAS LAS REGLAS
# ======================================================================
REGLAS = [
    ("R1", "Fuerza bruta con acceso exitoso",              regla_fuerza_bruta),
    ("R2", "Acceso confidencial fuera de horario",         regla_fuera_de_horario),
    ("R3", "Acceso exitoso desde origen no habitual",      regla_origen_no_habitual),
]


def ejecutar_todas(dataset: dict, cfg: dict) -> list[dict]:
    """Corre las tres reglas y devuelve todas las alertas ordenadas por fecha."""
    alertas = []
    for _, _, funcion in REGLAS:
        alertas.extend(funcion(dataset, cfg))
    alertas.sort(key=lambda a: a["timestamp"])
    return alertas


def resumir(alertas: list[dict]) -> str:
    """Resumen por regla y por severidad, para mostrar en pantalla."""
    if not alertas:
        return "\n  No se generaron alertas.\n"

    por_regla = {}
    por_sev = {"alta": 0, "media": 0, "baja": 0}
    for a in alertas:
        por_regla[a["regla"]] = por_regla.get(a["regla"], 0) + 1
        por_sev[a["severidad"]] += 1

    lineas = [
        "",
        f"  DETECCIÓN COMPLETADA — {len(alertas)} alertas",
        "  " + "─" * 56,
        "",
        "  Por regla:",
    ]
    for regla, cantidad in sorted(por_regla.items()):
        lineas.append(f"     {regla:52s} {cantidad}")
    lineas += [
        "",
        "  Por severidad:",
        f"     alta ..... {por_sev['alta']}",
        f"     media .... {por_sev['media']}",
        f"     baja ..... {por_sev['baja']}",
        "",
        "  Usuarios afectados: " + ", ".join(sorted({a["usuario"] for a in alertas})),
        "",
    ]
    return "\n".join(lineas)


def detalle(alertas: list[dict]) -> str:
    """Listado completo de alertas con su evidencia."""
    if not alertas:
        return "\n  No hay alertas para mostrar.\n"

    iconos = {"alta": "[ALTA] ", "media": "[MEDIA]", "baja": "[BAJA] "}
    bloques = [""]

    for n, a in enumerate(alertas, 1):
        bloques.append(f"  {'═' * 60}")
        bloques.append(f"  ALERTA {n:02d}   {iconos[a['severidad']]}   {a['timestamp']:%d/%m/%Y %H:%M:%S}")
        bloques.append(f"  {'─' * 60}")
        bloques.append(f"  Regla     : {a['regla']}")
        bloques.append(f"  Usuario   : {a['usuario']}")
        bloques.append(f"  Origen    : {a['ip_origen'] or 'no registrado en esta fuente'}")
        bloques.append(f"  ATT&CK    : {a['tecnica']} — {a['tecnica_nom']}")
        bloques.append(f"  Detalle   : {a['descripcion']}")
        bloques.append(f"  Evidencia :")
        for linea in a["evidencia"]:
            bloques.append(f"              {linea}")
        bloques.append("")

    return "\n".join(bloques)
