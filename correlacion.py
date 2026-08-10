"""
correlacion.py — Agrupación de alertas en incidentes
=====================================================

PROBLEMA QUE RESUELVE

    La detección genera una alerta por cada regla que se dispara. Un mismo
    hecho puede disparar varias: un acceso no autorizado seguido de la
    descarga de tres archivos produce cinco alertas separadas.

    Para quien las tiene que revisar, eso son cinco cosas que mirar cuando en
    realidad es una sola. Y peor: leídas por separado, se pierde la secuencia
    que las conecta, que es justamente lo que revela la gravedad.

CRITERIO DE AGRUPACIÓN

    Dos alertas pertenecen al mismo incidente si comparten usuario o
    dirección IP y ocurren dentro de una ventana de tiempo configurable.

    La relación es transitiva: si A se relaciona con B y B con C, las tres
    forman un mismo incidente aunque A y C no se toquen directamente. Eso
    permite seguir una cadena completa aunque los extremos estén separados
    por más tiempo que la ventana.
"""

from __future__ import annotations

from datetime import timedelta


# ----------------------------------------------------------------------
# Agrupación
# ----------------------------------------------------------------------
def _estan_relacionadas(a: dict, b: dict, ventana: timedelta) -> bool:
    """¿Estas dos alertas pertenecen al mismo hecho?

    Requiere DOS condiciones simultáneas:
      1. Coincidir en usuario o en dirección IP
      2. Estar dentro de la ventana de tiempo

    Sin la condición temporal, todas las alertas de un mismo usuario a lo
    largo de meses quedarían en un único incidente gigante e inútil.
    """
    if abs((a["timestamp"] - b["timestamp"]).total_seconds()) > ventana.total_seconds():
        return False

    if a["usuario"] == b["usuario"]:
        return True

    # Las alertas de acceso a archivos no registran IP de origen; en ese caso
    # solo puede compararse el usuario, que ya se evaluó arriba.
    if a["ip_origen"] and b["ip_origen"] and a["ip_origen"] == b["ip_origen"]:
        return True

    return False


def _agrupar(alertas: list, ventana: timedelta) -> list:
    """Agrupa las alertas en listas, aplicando relación transitiva.

    Se usa el algoritmo de conjuntos disjuntos: cada alerta empieza sola y
    se van uniendo los grupos que tienen alguna alerta en común.
    """
    n = len(alertas)
    padre = list(range(n))

    def raiz(i):
        while padre[i] != i:
            padre[i] = padre[padre[i]]      # compresión de camino
            i = padre[i]
        return i

    def unir(i, j):
        ri, rj = raiz(i), raiz(j)
        if ri != rj:
            padre[rj] = ri

    for i in range(n):
        for j in range(i + 1, n):
            if _estan_relacionadas(alertas[i], alertas[j], ventana):
                unir(i, j)

    grupos = {}
    for i in range(n):
        grupos.setdefault(raiz(i), []).append(alertas[i])

    resultado = list(grupos.values())
    for g in resultado:
        g.sort(key=lambda a: a["timestamp"])
    resultado.sort(key=lambda g: g[0]["timestamp"])
    return resultado


# ----------------------------------------------------------------------
# Descripción automática
# ----------------------------------------------------------------------
ORDEN_SEVERIDAD = {"critica": 4, "alta": 3, "media": 2, "baja": 1}


# ----------------------------------------------------------------------
# Escalada a severidad crítica
#
#   Hasta ahora la severidad del incidente HEREDABA de la alerta más grave
#   que contenía. Eso es mecánico y en algunos casos contradice el criterio
#   analítico: INC-002 del conjunto de ejemplo quedaba en "media" porque su
#   única alerta era de origen no habitual, cuando en realidad es el caso
#   más preocupante de todos —el atacante ya tenía la credencial—.
#
#   Estas dos condiciones elevan un incidente por encima de sus alertas.
#   Son criterio, no aritmética, y por eso quedan escritas y justificadas
#   acá y no repartidas por el código.
# ----------------------------------------------------------------------
def _escaladas(grupo: list) -> list:
    """Motivos por los que este incidente merece severidad crítica."""
    reglas = {a["regla"][:2] for a in grupo}
    motivos = []

    # 1. Acceso con credencial válida sin intentos fallidos previos.
    #    No hubo adivinación: la credencial ya estaba comprometida antes de
    #    este episodio, por una vía que estos registros no muestran. Y no
    #    deja rastro que ninguna regla basada en contar fallos pueda ver.
    if "R3" in reglas and "R1" not in reglas:
        motivos.append("acceso con credencial válida sin intentos fallidos previos: "
                       "la credencial ya estaba comprometida y el patrón no deja "
                       "rastro detectable por reglas basadas en contar fallos")

    # 2. Compromiso seguido de descarga de información confidencial.
    #    Deja de ser un acceso indebido y pasa a ser una extracción.
    descargas = [a for a in grupo
                 if a["regla"].startswith("R2") and a["severidad"] == "alta"]
    if descargas:
        motivos.append(f"descarga de {len(descargas)} archivo"
                       f"{'s' if len(descargas) > 1 else ''} de clasificación "
                       "confidencial: hubo extracción de información, no solo acceso")

    return motivos


def _describir(grupo: list) -> str:
    """Redacta en una frase qué ocurrió en este incidente.

    Se construye a partir de qué reglas se dispararon, no de un texto fijo:
    así la descripción refleja lo que realmente pasó en cada caso.
    """
    reglas = {a["regla"][:2] for a in grupo}          # R1, R2, R3
    usuario = grupo[0]["usuario"]

    hubo_fuerza_bruta = "R1" in reglas
    hubo_confidencial = "R2" in reglas
    hubo_origen_raro  = "R3" in reglas

    descargas = sum(1 for a in grupo
                    if a["regla"].startswith("R2") and a["severidad"] == "alta")
    lecturas = sum(1 for a in grupo if a["regla"].startswith("R2")) - descargas

    partes = []

    if hubo_fuerza_bruta:
        partes.append(f"la cuenta '{usuario}' fue comprometida mediante intentos "
                      f"sucesivos de adivinación de contraseña")
    elif hubo_origen_raro:
        partes.append(f"se registró un acceso exitoso a la cuenta '{usuario}' desde "
                      f"una dirección no habitual, sin intentos fallidos previos")

    if hubo_confidencial:
        detalle = []
        if descargas:
            detalle.append(f"{descargas} descarga{'s' if descargas > 1 else ''}")
        if lecturas:
            detalle.append(f"{lecturas} lectura{'s' if lecturas > 1 else ''}")
        partes.append("a continuación se accedió a información clasificada como "
                      f"confidencial ({' y '.join(detalle)})")
    elif hubo_fuerza_bruta:
        partes.append("no se registró actividad posterior en las fuentes disponibles")

    if not partes:
        partes.append(f"actividad anómala asociada a la cuenta '{usuario}'")

    return "; ".join(partes).capitalize() + "."


def _construir_incidente(numero: int, grupo: list) -> dict:
    """Arma la ficha de un incidente a partir de su grupo de alertas."""
    inicio = grupo[0]["timestamp"]
    fin = grupo[-1]["timestamp"]

    # La duración medida solo entre marcas de alerta subestima el incidente:
    # la alerta de fuerza bruta lleva la marca del acceso exitoso, no la del
    # primer intento fallido. Un incidente cuya evidencia habla de "5 fallos
    # en 4.2 minutos" no puede declararse "simultáneo".
    inicio_real = inicio
    for a in grupo:
        previo = a.get("inicio_actividad")
        if previo and previo < inicio_real:
            inicio_real = previo

    severidad = max((a["severidad"] for a in grupo),
                    key=lambda s: ORDEN_SEVERIDAD[s])
    motivos = _escaladas(grupo)
    if motivos:
        severidad = "critica"

    return {
        "inicio_actividad": inicio_real,
        "duracion_real_s": int((fin - inicio_real).total_seconds()),
        "escalada": motivos,
        "id":          f"INC-{numero:03d}",
        "inicio":      inicio,
        "fin":         fin,
        "duracion_s":  int((fin - inicio).total_seconds()),
        "usuarios":    sorted({a["usuario"] for a in grupo}),
        "ips":         sorted({a["ip_origen"] for a in grupo if a["ip_origen"]}),
        "severidad":   severidad,
        "n_alertas":   len(grupo),
        "reglas":      sorted({a["regla"] for a in grupo}),
        # Las alertas sin técnica asignada no aportan un identificador al
        # conjunto. Incluir la cadena vacía dejaba un elemento fantasma que
        # después se imprimía como una coma suelta en la lista de técnicas.
        "tecnicas":    sorted({a["tecnica"] for a in grupo if a.get("tecnica")}),
        "tacticas":    sorted({(a.get("tactica", ""), a.get("tactica_nom", ""))
                               for a in grupo if a.get("tactica")}),
        "descripcion": _describir(grupo),
        "alertas":     grupo,
    }


# ----------------------------------------------------------------------
# Función principal
# ----------------------------------------------------------------------
def correlacionar(alertas: list, cfg: dict) -> list:
    """Convierte una lista de alertas en una lista de incidentes."""
    if not alertas:
        return []

    minutos = cfg["deteccion"].get("ventana_correlacion_min", 60)
    grupos = _agrupar(alertas, timedelta(minutes=minutos))
    return [_construir_incidente(i, g) for i, g in enumerate(grupos, start=1)]


# ----------------------------------------------------------------------
# Presentación
# ----------------------------------------------------------------------
def _formato_duracion(segundos: int) -> str:
    if segundos == 0:
        return "instantáneo"
    if segundos < 60:
        return f"{segundos} s"
    minutos, resto = divmod(segundos, 60)
    if minutos < 60:
        return f"{minutos} min {resto} s" if resto else f"{minutos} min"
    horas, minutos = divmod(minutos, 60)
    return f"{horas} h {minutos} min"


def resumir(incidentes: list, total_alertas: int) -> str:
    """Resumen breve, para mostrar después de correlacionar."""
    if not incidentes:
        return "\n  No se generaron incidentes.\n"

    por_sev = {"critica": 0, "alta": 0, "media": 0, "baja": 0}
    for inc in incidentes:
        por_sev[inc["severidad"]] += 1

    lineas = [
        "",
        f"  CORRELACIÓN COMPLETADA",
        "  " + "─" * 56,
        "",
        f"  {total_alertas} alertas agrupadas en {len(incidentes)} incidentes",
        "",
        f"     severidad crítica .. {por_sev['critica']}",
        f"     severidad alta ..... {por_sev['alta']}",
        f"     severidad media .... {por_sev['media']}",
        f"     severidad baja ..... {por_sev['baja']}",
        "",
    ]
    return "\n".join(lineas)


def detalle(incidentes: list) -> str:
    """Listado completo de incidentes con su cronología interna."""
    if not incidentes:
        return "\n  No hay incidentes para mostrar.\n"

    iconos = {"critica": "[CRIT] ", "alta": "[ALTA] ",
              "media": "[MEDIA]", "baja": "[BAJA] "}
    bloques = [""]

    for inc in incidentes:
        bloques.append("  " + "═" * 60)
        bloques.append(f"  {inc['id']}   {iconos[inc['severidad']]}   "
                       f"{inc['n_alertas']} alerta{'s' if inc['n_alertas'] > 1 else ''}")
        bloques.append("  " + "─" * 60)
        bloques.append(f"  Período   : {inc['inicio']:%d/%m/%Y %H:%M:%S}"
                       f"  a  {inc['fin']:%H:%M:%S}"
                       f"   ({_formato_duracion(inc['duracion_s'])})")
        bloques.append(f"  Usuarios  : {', '.join(inc['usuarios'])}")
        bloques.append(f"  Orígenes  : {', '.join(inc['ips']) if inc['ips'] else 'no registrado'}")
        attck = ", ".join(inc["tecnicas"]) if inc["tecnicas"] else ""
        tacs = ", ".join(f"{n} ({i})" for i, n in inc.get("tacticas", []))
        if not attck:
            attck = f"sin técnica asignada — táctica {tacs}" if tacs else "no mapeado"
        bloques.append(f"  ATT&CK    : {attck}")
        bloques.append("")
        bloques.append(f"  {inc['descripcion']}")
        bloques.append("")
        bloques.append("  Secuencia:")
        for a in inc["alertas"]:
            bloques.append(f"     {a['timestamp']:%H:%M:%S}  {a['severidad']:5s}  "
                           f"{a['regla'][:2]}  {a['descripcion'][:64]}")
        bloques.append("")

    return "\n".join(bloques)
