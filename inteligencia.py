"""
inteligencia.py — Enriquecimiento con Threat Intelligence
==========================================================

Consulta fuentes públicas de reputación para cada dirección IP involucrada
en un incidente, y agrega ese contexto a los resultados.

CRITERIO: VARIAS FUENTES, NO UNA
    Ninguna plataforma de reputación clasifica correctamente todas las
    direcciones. Una puede subestimar una dirección con miles de reportes;
    otra puede marcar como normal una que está documentada como hostil.
    Por eso se consultan varias en paralelo y se muestra qué dijo cada una,
    en lugar de reducirlo todo a un único puntaje.

ANTES DE CONSULTAR: DESCARTAR LO QUE NO TIENE SENTIDO CONSULTAR
    Las direcciones de rangos reservados —privados, de documentación,
    loopback— no tienen reputación posible. Consultarlas gasta cuota y
    devuelve resultados engañosos. Se detectan y se omiten.

SIN DEPENDENCIAS EXTERNAS
    Las consultas usan urllib, de la biblioteca estándar. No hace falta
    instalar nada.
"""

from __future__ import annotations

import ipaddress
import json
import socket
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

TIEMPO_ESPERA = 12          # segundos por consulta
# La caché vive en la carpeta personal, no en la del proyecto. Actualizar la
# aplicación implica reemplazar la carpeta del proyecto, y con ella se perdía
# la caché: el mismo criterio que ya se aplica a las claves de API.
ARCHIVO_CACHE = str(Path.home() / ".soc-analyzer" / "cache_inteligencia.json")

# Identificación de la aplicación ante los servicios consultados.
#
# Sin esto, urllib se anuncia como 'Python-urllib/3.x'. Varios servicios que
# usan protección contra bots rechazan esa cadena de forma preventiva, antes
# incluso de validar la clave de API. Identificarse con el nombre real de la
# aplicación es además la práctica correcta: permite al proveedor saber quién
# consulta y contactar si hay un problema.
AGENTE = "SOC-Analyzer/0.6.2 (herramienta de analisis de incidentes)"

CABECERAS_BASE = {
    "User-Agent": AGENTE,
    "Accept": "application/json",
}


def _con_base(cabeceras: dict) -> dict:
    """Combina las cabeceras propias de cada API con las comunes."""
    return {**CABECERAS_BASE, **cabeceras}


# ======================================================================
#  1. ¿VALE LA PENA CONSULTAR ESTA DIRECCIÓN?
# ======================================================================
RANGOS_ESPECIALES = [
    ("10.0.0.0/8",       "red privada (RFC 1918)"),
    ("172.16.0.0/12",    "red privada (RFC 1918)"),
    ("192.168.0.0/16",   "red privada (RFC 1918)"),
    ("127.0.0.0/8",      "loopback (RFC 1122)"),
    ("169.254.0.0/16",   "enlace local (RFC 3927)"),
    ("192.0.2.0/24",     "documentación TEST-NET-1 (RFC 5737)"),
    ("198.51.100.0/24",  "documentación TEST-NET-2 (RFC 5737)"),
    ("203.0.113.0/24",   "documentación TEST-NET-3 (RFC 5737)"),
    ("100.64.0.0/10",    "espacio compartido de operador (RFC 6598)"),
    ("224.0.0.0/4",      "multidifusión (RFC 5771)"),
    ("240.0.0.0/4",      "reservado para uso futuro (RFC 1112)"),
]

_REDES_ESPECIALES = [(ipaddress.ip_network(r), m) for r, m in RANGOS_ESPECIALES]


def clasificar(ip_texto: str) -> tuple[bool, str]:
    """¿Esta dirección admite consulta de reputación?

    Devuelve (consultable, motivo). Si no es consultable, el motivo explica
    por qué, citando el RFC correspondiente. Ese motivo se muestra en los
    resultados: un resultado nulo bien explicado también es información.
    """
    try:
        ip = ipaddress.ip_address(ip_texto)
    except ValueError:
        return False, "dirección mal formada"

    for red, motivo in _REDES_ESPECIALES:
        if ip in red:
            return False, motivo

    if not ip.is_global:
        return False, "dirección no enrutable en Internet"

    return True, ""


# ======================================================================
#  2. CONSULTA HTTP
# ======================================================================
def consultar_http_diagnostico(url: str, cabeceras: dict) -> dict:
    """Igual que _consultar_http pero devuelve el detalle completo.

    Se usa en la opción de diagnóstico: muestra el código HTTP y el comienzo
    de la respuesta, que es lo que permite distinguir una clave inválida de
    un endpoint no incluido en el plan contratado.
    """
    peticion = urllib.request.Request(url, headers=_con_base(cabeceras))
    try:
        with urllib.request.urlopen(peticion, timeout=TIEMPO_ESPERA) as respuesta:
            cuerpo = respuesta.read().decode("utf-8", errors="replace")
            return {"codigo": respuesta.status, "cuerpo": cuerpo, "error": ""}
    except urllib.error.HTTPError as e:
        try:
            cuerpo = e.read().decode("utf-8", errors="replace")
        except Exception:
            cuerpo = ""
        return {"codigo": e.code, "cuerpo": cuerpo, "error": f"HTTP {e.code}"}
    except urllib.error.URLError as e:
        return {"codigo": 0, "cuerpo": "", "error": f"sin conexión: {e.reason}"}
    except Exception as e:
        return {"codigo": 0, "cuerpo": "", "error": f"{type(e).__name__}"}


def _consultar_http(url: str, cabeceras: dict) -> tuple[dict | None, str]:
    """Hace una consulta GET y devuelve (datos, error).

    Nunca lanza excepción: los problemas de red se devuelven como texto
    para poder mostrarlos junto al resultado en lugar de interrumpir todo
    el proceso.
    """
    peticion = urllib.request.Request(url, headers=_con_base(cabeceras))
    try:
        with urllib.request.urlopen(peticion, timeout=TIEMPO_ESPERA) as respuesta:
            return json.loads(respuesta.read().decode("utf-8")), ""
    except urllib.error.HTTPError as e:
        if e.code == 401 or e.code == 403:
            return None, "clave rechazada (401/403)"
        if e.code == 429:
            return None, "límite de consultas alcanzado (429)"
        return None, f"error HTTP {e.code}"
    except urllib.error.URLError as e:
        return None, f"sin conexión: {e.reason}"
    except socket.timeout:
        return None, "tiempo de espera agotado"
    except json.JSONDecodeError:
        return None, "respuesta no válida"
    except Exception as e:                       # red de seguridad
        return None, f"error inesperado: {type(e).__name__}"


# ======================================================================
#  3. UNA FUNCIÓN POR FUENTE
#     Cada una devuelve un diccionario con formato uniforme, para que el
#     resto de la aplicación no tenga que conocer la forma de cada API.
# ======================================================================
def consultar_abuseipdb(ip: str, clave: str) -> dict:
    """Reputación: cuántos operadores reportaron esta dirección."""
    datos, error = _consultar_http(
        f"https://api.abuseipdb.com/api/v2/check?ipAddress={ip}&maxAgeInDays=365",
        {"Key": clave, "Accept": "application/json"},
    )
    if error:
        return {"ok": False, "error": error}

    d = (datos or {}).get("data", {})
    confianza = d.get("abuseConfidenceScore", 0)
    return {
        "ok": True,
        "adversa": confianza >= 25,
        "confianza": confianza,
        "reportes": d.get("totalReports", 0),
        "fuentes_distintas": d.get("numDistinctUsers", 0),
        "pais": d.get("countryCode") or "",
        "tipo_uso": d.get("usageType") or "",
        "isp": d.get("isp") or "",
        "ultimo_reporte": (d.get("lastReportedAt") or "")[:10],
    }


def consultar_ipinfo(ip: str, token: str) -> dict:
    """Geolocalización, sistema autónomo y organización."""
    datos, error = _consultar_http(f"https://ipinfo.io/{ip}/json?token={token}", {})
    if error:
        return {"ok": False, "error": error}

    d = datos or {}
    org = d.get("org", "")
    asn = org.split()[0] if org.startswith("AS") else ""
    return {
        "ok": True,
        "adversa": None,                 # esta fuente no emite veredicto
        "pais": d.get("country") or "",
        "ciudad": d.get("city") or "",
        "region": d.get("region") or "",
        "asn": asn,
        "organizacion": org[len(asn):].strip() if asn else org,
        "hostname": d.get("hostname") or "",
    }


# Criminal IP expone varios endpoints y no todos están disponibles en todos
# los planes. Se prueban en orden hasta que alguno responda.
ENDPOINTS_CRIMINALIP = [
    "https://api.criminalip.io/v1/asset/ip/report/summary?ip={ip}",
    "https://api.criminalip.io/v1/feature/ip/malicious-info?ip={ip}",
    "https://api.criminalip.io/v1/feature/ip/privacy-threat?ip={ip}",
    "https://api.criminalip.io/v2/feature/ip/malicious-info?ip={ip}",
]


def consultar_criminalip(ip: str, clave: str) -> dict:
    """Caracterización de infraestructura: proxy, VPN, Tor, hosting, puertos.

    Estructura de la respuesta del endpoint de resumen:

        ip_scoring.inbound / .outbound / .is_malicious
        summary.detection.{proxy_ip, vpn_ip, tor_ip, hosting_ip,
                           mobile_ip, cdn_ip, scanner_ip}
        summary.security.{abuse_record, vulnerabilities, open_ports,
                          policy_violation}
        summary.connection.{ip_address_owner, hostname, country}
        current_open_ports.TCP / .UDP
        issue  -> etiquetas generales, por ejemplo "Cloud Service", "Hosting"
    """
    datos, error = None, ""
    for plantilla in ENDPOINTS_CRIMINALIP:
        datos, error = _consultar_http(plantilla.format(ip=ip), {"x-api-key": clave})
        if not error:
            break

    if error:
        return {"ok": False, "error": error}

    d = datos or {}
    puntajes = d.get("ip_scoring") or {}
    resumen = d.get("summary") or {}
    deteccion = resumen.get("detection") or {}
    seguridad = resumen.get("security") or {}
    conexion = resumen.get("connection") or {}

    entrante = str(puntajes.get("inbound", "") or "")
    saliente = str(puntajes.get("outbound", "") or "")
    graves = ("critical", "dangerous")

    # Puertos TCP abiertos, señalando los que tienen vulnerabilidades conocidas
    puertos = []
    for entrada in (d.get("current_open_ports") or {}).get("TCP", []) or []:
        numero = entrada.get("port")
        if numero is None:
            continue
        puertos.append(f"{numero}!" if entrada.get("has_vulnerability") else str(numero))

    return {
        "ok": True,
        # La plataforma emite un veredicto propio; si no está, se deduce del
        # puntaje de tráfico entrante o saliente.
        "adversa": bool(puntajes.get("is_malicious")) or
                   entrante.lower() in graves or saliente.lower() in graves,
        "entrante": entrante,
        "saliente": saliente,
        "es_vpn": bool(deteccion.get("vpn_ip")),
        "es_proxy": bool(deteccion.get("proxy_ip")),
        "es_tor": bool(deteccion.get("tor_ip")),
        "es_hosting": bool(deteccion.get("hosting_ip")),
        "es_scanner": bool(deteccion.get("scanner_ip")),
        "es_movil": bool(deteccion.get("mobile_ip")),
        "registros_abuso": seguridad.get("abuse_record", 0),
        "vulnerabilidades": seguridad.get("vulnerabilities", 0),
        "puertos_abiertos": puertos,
        "propietario": conexion.get("ip_address_owner") or "",
        "hostname": conexion.get("hostname") or "",
        "etiquetas": d.get("issue") or [],
    }


def consultar_gti(ip: str, clave: str) -> dict:
    """Veredicto agregado de múltiples motores de análisis."""
    datos, error = _consultar_http(
        f"https://www.virustotal.com/api/v3/ip_addresses/{ip}",
        {"x-apikey": clave, "Accept": "application/json"},
    )
    if error:
        return {"ok": False, "error": error}

    atributos = ((datos or {}).get("data", {}) or {}).get("attributes", {}) or {}
    estadisticas = atributos.get("last_analysis_stats", {}) or {}
    maliciosos = estadisticas.get("malicious", 0)
    sospechosos = estadisticas.get("suspicious", 0)
    total = sum(estadisticas.values()) or 0

    return {
        "ok": True,
        "adversa": (maliciosos + sospechosos) > 0,
        "maliciosos": maliciosos,
        "sospechosos": sospechosos,
        "motores": total,
        "pais": atributos.get("country") or "",
        "propietario_as": atributos.get("as_owner") or "",
    }


FUENTES = [
    ("abuseipdb",  "AbuseIPDB",                  "ABUSEIPDB_KEY",  consultar_abuseipdb),
    ("ipinfo",     "ipinfo.io",                  "IPINFO_TOKEN",   consultar_ipinfo),
    ("criminalip", "Criminal IP",                "CRIMINALIP_KEY", consultar_criminalip),
    ("gti",        "Google Threat Intelligence", "GTI_KEY",        consultar_gti),
]


# ======================================================================
#  4. CACHÉ
#     La misma dirección no se consulta dos veces. Ahorra cuota y permite
#     repetir el análisis sin conexión.
# ======================================================================
def _leer_cache(ruta: str) -> dict:
    archivo = Path(ruta)
    if not archivo.exists():
        return {}
    try:
        return json.loads(archivo.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def _escribir_cache(ruta: str, contenido: dict) -> None:
    archivo = Path(ruta)
    archivo.parent.mkdir(parents=True, exist_ok=True)
    archivo.write_text(json.dumps(contenido, indent=2, ensure_ascii=False), encoding="utf-8")


# ======================================================================
#  5. ORQUESTACIÓN
# ======================================================================
def extraer_ips(incidentes: list) -> list:
    """Reúne las direcciones únicas de todos los incidentes.

    Se trabaja sobre incidentes y no sobre alertas porque varias alertas
    comparten dirección: consultar por alerta multiplicaría las consultas
    sin agregar información.
    """
    ips = set()
    for inc in incidentes:
        ips.update(inc.get("ips", []))
    return sorted(ips)


def enriquecer(ips: list, claves: dict, usar_cache: bool = True,
               ruta_cache: str = ARCHIVO_CACHE, simulador=None) -> dict:
    """Consulta todas las fuentes disponibles para cada dirección.

    El parámetro 'simulador' permite inyectar respuestas de prueba sin salir
    a la red, para verificar la lógica sin consumir cuota.
    """
    cache = _leer_cache(ruta_cache) if usar_cache else {}
    resultados = {}

    activas = [(cid, nom, var, fn) for cid, nom, var, fn in FUENTES if claves.get(var)]

    for ip in ips:
        consultable, motivo = clasificar(ip)

        if not consultable:
            resultados[ip] = {
                "consultable": False,
                "motivo": motivo,
                "fuentes": {},
                "consultadas": 0,
                "adversas": 0,
            }
            continue

        if usar_cache and ip in cache:
            resultados[ip] = cache[ip]
            resultados[ip]["desde_cache"] = True
            continue

        fuentes = {}
        for cid, nombre, variable, funcion in activas:
            if simulador is not None:
                fuentes[cid] = simulador(cid, ip)
            else:
                fuentes[cid] = funcion(ip, claves[variable])
            fuentes[cid]["nombre"] = nombre

        consultadas = sum(1 for f in fuentes.values() if f.get("ok"))
        adversas = sum(1 for f in fuentes.values() if f.get("ok") and f.get("adversa") is True)

        resultados[ip] = {
            "consultable": True,
            "motivo": "",
            "fuentes": fuentes,
            "consultadas": consultadas,
            "adversas": adversas,
            # Con zona horaria explícita. Guardarla sin zona obligaba a quien
            # la mostrara a suponer una, y la suposición es falsa en cuanto el
            # equipo que ejecuta el análisis está en un huso distinto al de la
            # organización analizada. `astimezone()` sin argumentos adjunta el
            # desplazamiento real del equipo, sin necesitar la base de datos de
            # zonas que Windows no trae.
            "consultado_el": datetime.now().astimezone().isoformat(timespec="seconds"),
        }

        # NO SE ARCHIVAN LAS CONSULTAS FALLIDAS.
        #
        #   Un error de credencial o de red no es un resultado. Archivarlo hacía
        #   que la aplicación siguiera devolviendo ese fallo indefinidamente,
        #   incluso después de corregir las claves: el usuario cambiaba la clave,
        #   volvía a ejecutar, y obtenía el mismo "0 de 0" archivado sin que nada
        #   indicara que no se había consultado.
        if usar_cache and consultadas > 0:
            cache[ip] = resultados[ip]

    if usar_cache:
        _escribir_cache(ruta_cache, cache)

    return resultados


def aplicar_a_incidentes(incidentes: list, enriquecimiento: dict) -> None:
    """Adjunta el resultado del enriquecimiento a cada incidente."""
    for inc in incidentes:
        inc["inteligencia"] = {ip: enriquecimiento.get(ip, {}) for ip in inc.get("ips", [])}


# ======================================================================
#  6. PRESENTACIÓN
# ======================================================================
def resumir(enriquecimiento: dict, claves: dict) -> str:
    """Resumen del enriquecimiento realizado."""
    activas = [nom for _, nom, var, _ in FUENTES if claves.get(var)]

    if not activas:
        return ("\n  No hay claves de API configuradas.\n"
                "  Se omite el enriquecimiento. Cargalas desde la opción 7 del menú.\n")

    consultables = [ip for ip, d in enriquecimiento.items() if d["consultable"]]
    omitidas = [ip for ip, d in enriquecimiento.items() if not d["consultable"]]
    adversas = [ip for ip in consultables if enriquecimiento[ip]["adversas"] >= 2]

    lineas = [
        "",
        "  ENRIQUECIMIENTO COMPLETADO",
        "  " + "─" * 58,
        "",
        f"  Fuentes consultadas: {', '.join(activas)}",
        "",
        f"     direcciones analizadas ....... {len(enriquecimiento)}",
        f"     consultadas .................. {len(consultables)}",
        f"     omitidas por rango reservado . {len(omitidas)}",
        f"     adversas en 2+ fuentes ....... {len(adversas)}",
        "",
    ]

    if omitidas:
        lineas.append("  Omitidas:")
        for ip in omitidas:
            lineas.append(f"     {ip:<18} {enriquecimiento[ip]['motivo']}")
        lineas.append("")

    return "\n".join(lineas)


def detalle(enriquecimiento: dict) -> str:
    """Ficha por dirección con lo que dijo cada fuente."""
    if not enriquecimiento:
        return "\n  No hay datos de enriquecimiento.\n"

    bloques = [""]

    for ip, d in sorted(enriquecimiento.items()):
        bloques.append("  " + "═" * 60)
        bloques.append(f"  {ip}")
        bloques.append("  " + "─" * 60)

        if not d["consultable"]:
            bloques.append(f"  No consultable: {d['motivo']}")
            bloques.append("  Las direcciones de rangos reservados no tienen reputación")
            bloques.append("  asociada. La consulta se omitió deliberadamente.")
            bloques.append("")
            continue

        # Con cero fuentes respondiendo, "sin señales adversas" es una
        # afirmación que nadie verificó: se leería como reputación limpia
        # cuando en realidad no hubo consulta.
        if d["consultadas"] == 0:
            bloques.append("  Consenso  : ninguna fuente respondió  —  "
                           "sin verificar")
        else:
            veredicto = ("infraestructura hostil confirmada" if d["adversas"] >= 2
                         else "indicios adversos en una fuente" if d["adversas"] == 1
                         else "sin señales adversas")
            bloques.append(f"  Consenso  : {d['adversas']} de {d['consultadas']} fuentes adversas"
                           f"  —  {veredicto}")
        if d.get("desde_cache"):
            bloques.append("  (resultado recuperado de la caché local)")
        bloques.append("")

        for cid, f in d["fuentes"].items():
            nombre = f.get("nombre", cid)
            if not f.get("ok"):
                bloques.append(f"     {nombre:<28} sin respuesta: {f.get('error', '')}")
                continue

            if cid == "abuseipdb":
                bloques.append(f"     {nombre:<28} confianza de abuso {f['confianza']}%, "
                               f"{f['reportes']} reportes de {f['fuentes_distintas']} fuentes")
                if f.get("tipo_uso"):
                    bloques.append(f"     {'':<28} tipo de uso: {f['tipo_uso']}")
            elif cid == "ipinfo":
                ubic = ", ".join(x for x in [f.get("ciudad"), f.get("pais")] if x)
                bloques.append(f"     {nombre:<28} {f.get('asn','')} {f.get('organizacion','')}")
                if ubic:
                    bloques.append(f"     {'':<28} {ubic}")
            elif cid == "criminalip":
                entrante = f.get("entrante") or ""
                saliente = f.get("saliente") or ""
                if not (entrante or saliente):
                    bloques.append(f"     {nombre:<28} respondió sin datos de caracterización")
                    continue

                bloques.append(f"     {nombre:<28} entrante {entrante}, saliente {saliente}"
                               f"{'  (marcada como maliciosa)' if f.get('adversa') else ''}")

                marcas = [n for n, v in [("VPN", f.get("es_vpn")), ("proxy", f.get("es_proxy")),
                                         ("Tor", f.get("es_tor")), ("hosting", f.get("es_hosting")),
                                         ("móvil", f.get("es_movil")),
                                         ("escáner", f.get("es_scanner"))] if v]
                bloques.append(f"     {'':<28} tipo: "
                               f"{', '.join(marcas) if marcas else 'sin marcas de anonimización'}")

                detalles = []
                if f.get("registros_abuso"):
                    detalles.append(f"{f['registros_abuso']} registros de abuso")
                if f.get("vulnerabilidades"):
                    detalles.append(f"{f['vulnerabilidades']} vulnerabilidades")
                if f.get("puertos_abiertos"):
                    detalles.append("puertos " + ", ".join(f["puertos_abiertos"]))
                if detalles:
                    bloques.append(f"     {'':<28} {' · '.join(detalles)}")
            elif cid == "gti":
                bloques.append(f"     {nombre:<28} {f['maliciosos']} maliciosos y "
                               f"{f['sospechosos']} sospechosos de {f['motores']} motores")

        bloques.append("")

    return "\n".join(bloques)


# ======================================================================
#  7. DIAGNÓSTICO DE CLAVES
#     Prueba cada fuente por separado contra una dirección conocida y
#     muestra la respuesta cruda. Sirve para distinguir una clave inválida
#     de un endpoint no incluido en el plan.
# ======================================================================
IP_DE_PRUEBA = "8.8.8.8"

PRUEBAS = [
    ("abuseipdb",  "AbuseIPDB",  "ABUSEIPDB_KEY",
     lambda k: (f"https://api.abuseipdb.com/api/v2/check?ipAddress={IP_DE_PRUEBA}&maxAgeInDays=90",
                {"Key": k, "Accept": "application/json"})),
    ("ipinfo",     "ipinfo.io",  "IPINFO_TOKEN",
     lambda k: (f"https://ipinfo.io/{IP_DE_PRUEBA}/json?token={k}", {})),
    ("criminalip", "Criminal IP", "CRIMINALIP_KEY",
     lambda k: (f"https://api.criminalip.io/v1/asset/ip/report/summary?ip={IP_DE_PRUEBA}",
                {"x-api-key": k})),
    ("gti", "Google Threat Intelligence", "GTI_KEY",
     lambda k: (f"https://www.virustotal.com/api/v3/ip_addresses/{IP_DE_PRUEBA}",
                {"x-apikey": k, "Accept": "application/json"})),
]


def _interpretar(codigo: int, cuerpo: str, error: str) -> str:
    """Traduce el resultado técnico a una explicación accionable."""
    if error.startswith("sin conexión"):
        return "sin acceso a Internet o el servicio no responde"
    if codigo == 200:
        return "la clave funciona"
    if codigo in (401, 403):
        texto = cuerpo.lower()
        # Cloudflare responde con códigos propios cuando bloquea antes de que
        # la petición llegue al servicio. No son errores de credenciales.
        if "error code: 1010" in texto:
            return ("bloqueado por la protección antibots del proveedor, no por la clave. "
                    "La aplicación ya se identifica con su propio nombre; si persiste, "
                    "contactá al soporte del proveedor")
        if "error code: 1015" in texto:
            return "límite de peticiones del proveedor alcanzado, esperá unos minutos"
        if "error code: 1020" in texto:
            return "bloqueado por una regla de firewall del proveedor"
        if "cloudflare" in texto or "error code:" in texto:
            return "bloqueado por la capa de protección del proveedor, no por la clave"
        if "plan" in texto or "subscription" in texto or "upgrade" in texto:
            return "la clave es válida pero el plan no incluye este endpoint"
        return "la clave fue rechazada: verificá que sea la vigente y esté completa"
    if codigo == 429:
        return "límite de consultas alcanzado, esperá y reintentá"
    if codigo == 404:
        return "el endpoint no existe en esta versión de la API"
    return f"respuesta inesperada (HTTP {codigo})"


def diagnosticar(claves: dict) -> str:
    """Prueba cada clave configurada y explica qué pasó con cada una."""
    lineas = ["", "  DIAGNÓSTICO DE CLAVES DE API", "  " + "-" * 58, "",
              f"  Se consulta la dirección {IP_DE_PRUEBA} en cada fuente.", ""]

    for _, nombre, variable, armar in PRUEBAS:
        clave = claves.get(variable, "")
        if not clave:
            lineas.append(f"  {nombre}")
            lineas.append("     no configurada, se omite")
            lineas.append("")
            continue

        url, cabeceras = armar(clave)
        resultado = consultar_http_diagnostico(url, cabeceras)
        veredicto = _interpretar(resultado["codigo"], resultado["cuerpo"][:400], resultado["error"])

        marca = "OK  " if resultado["codigo"] == 200 else "FALLA"
        lineas.append(f"  [{marca}]  {nombre}")
        lineas.append(f"     Código HTTP : {resultado['codigo'] or 'sin respuesta'}")
        lineas.append(f"     Diagnóstico : {veredicto}")
        if resultado["codigo"] != 200 and resultado["cuerpo"]:
            respuesta = resultado["cuerpo"].replace("\n", " ")[:180]
            lineas.append(f"     Respuesta   : {respuesta}")
        lineas.append("")

    return "\n".join(lineas)


def respuesta_cruda(fuente_id: str, claves: dict, ip: str = IP_DE_PRUEBA) -> str:
    """Devuelve la respuesta completa de una fuente, sin interpretar.

    Sirve para depurar: cuando una API responde correctamente pero los datos
    no aparecen, casi siempre es porque los devuelve con nombres de campo
    distintos a los esperados. Ver la respuesta original permite corregirlo.

    La clave nunca se incluye en la salida.
    """
    entrada = next((p for p in PRUEBAS if p[0] == fuente_id), None)
    if entrada is None:
        return f"Fuente desconocida: {fuente_id}"

    _, nombre, variable, armar = entrada
    clave = claves.get(variable, "")
    if not clave:
        return f"{nombre}: no hay clave configurada."

    url, cabeceras = armar(clave)
    resultado = consultar_http_diagnostico(url, cabeceras)

    # La URL puede llevar la clave como parámetro: se enmascara antes de mostrarla
    url_segura = url.replace(clave, "<CLAVE-OCULTA>")

    lineas = [
        "",
        f"  RESPUESTA COMPLETA — {nombre}",
        "  " + "-" * 58,
        "",
        f"  Dirección consultada : {ip}",
        f"  URL                  : {url_segura}",
        f"  Código HTTP          : {resultado['codigo'] or 'sin respuesta'}",
        "",
        "  Cuerpo de la respuesta:",
        "",
    ]

    cuerpo = resultado["cuerpo"] or "(vacía)"
    try:
        cuerpo = json.dumps(json.loads(cuerpo), indent=2, ensure_ascii=False)
    except Exception:
        pass

    for linea in cuerpo.splitlines()[:120]:
        lineas.append("    " + linea)

    lineas.append("")
    return "\n".join(lineas)
