"""
autotest.py — Verificación de la instalación
=============================================

Ejecuta una batería de comprobaciones y dice si la aplicación está en
condiciones de usarse. Está pensado para que no haga falta saber programar
para saber si algo anda mal.

Hay dos clases de prueba:

  A) Pruebas de ENTORNO Y DATOS
     Verifican que estén las dependencias, los archivos, y que el dataset
     se lea sin errores y sea coherente.

  B) Pruebas de LÓGICA
     Construyen datasets pequeños en memoria donde YA SABEMOS cuál es el
     resultado correcto, y verifican que cada regla lo encuentre.
     Esto comprueba que las reglas estén bien escritas, con independencia
     de qué datos se carguen después.
"""

from __future__ import annotations

import sys
import ipaddress
from datetime import datetime, timedelta
from pathlib import Path
from pathlib import Path as pathlib_Path


# ----------------------------------------------------------------------
# Registro de resultados
# ----------------------------------------------------------------------
class Resultado:
    def __init__(self):
        self.pruebas = []   # (nombre, estado, detalle)

    def ok(self, nombre, detalle=""):
        self.pruebas.append((nombre, "OK", detalle))

    def fallo(self, nombre, detalle=""):
        self.pruebas.append((nombre, "FALLO", detalle))

    def aviso(self, nombre, detalle=""):
        self.pruebas.append((nombre, "AVISO", detalle))

    @property
    def hay_fallos(self):
        return any(e == "FALLO" for _, e, _ in self.pruebas)

    @property
    def conteo(self):
        c = {"OK": 0, "FALLO": 0, "AVISO": 0}
        for _, e, _ in self.pruebas:
            c[e] += 1
        return c


# ======================================================================
#  A) PRUEBAS DE ENTORNO Y DATOS
# ======================================================================
def probar_entorno(r: Resultado):
    """Versión de la aplicación, Python y lector de YAML."""
    try:
        import soc
        r.ok("Versión de la aplicación", f"{soc.VERSION} ({soc.FECHA_VERSION})")

        # La versión del programa y la del registro de cambios deben coincidir:
        # si no, el registro quedó desactualizado y nadie se entera.
        cambios = Path("CHANGELOG.md")
        if cambios.exists():
            texto = cambios.read_text(encoding="utf-8")
            if f"[{soc.VERSION}]" in texto:
                r.ok("Registro de cambios", f"documenta la versión {soc.VERSION}")
            else:
                r.fallo("Registro de cambios",
                        f"CHANGELOG.md no documenta la versión {soc.VERSION}")
        else:
            r.aviso("Registro de cambios", "falta CHANGELOG.md")
    except Exception:
        r.aviso("Versión de la aplicación", "no se pudo determinar")

    v = sys.version_info
    if v >= (3, 7):
        r.ok("Versión de Python", f"{v.major}.{v.minor}.{v.micro}")
    else:
        r.fallo("Versión de Python", f"{v.major}.{v.minor} — se necesita 3.7 o superior")

    import lector_yaml
    r.ok("Lector de YAML", f"{lector_yaml.motor()} (sin dependencias obligatorias)")

    # El lector propio debe interpretar correctamente el formato que usamos
    muestra = """
clave_texto: hola
clave_num: 42
clave_bool: true
lista:
  - uno    # con comentario
  - dos
lista_linea: [0, 1, 2]
seccion:
  interna: valor
"""
    esperado = {
        "clave_texto": "hola", "clave_num": 42, "clave_bool": True,
        "lista": ["uno", "dos"], "lista_linea": [0, 1, 2],
        "seccion": {"interna": "valor"},
    }
    guardado = lector_yaml.HAY_PYYAML
    lector_yaml.HAY_PYYAML = False          # forzamos el lector propio
    try:
        obtenido = lector_yaml.cargar(muestra)
        (r.ok if obtenido == esperado else r.fallo)(
            "Lector interno de YAML",
            "interpreta correctamente el formato" if obtenido == esperado
            else f"resultado inesperado: {obtenido}")
    finally:
        lector_yaml.HAY_PYYAML = guardado


def probar_credenciales_presentes(r: Resultado):
    """Informa si hay claves cargadas. No es un fallo no tenerlas: la
    aplicación funciona igual, solo omite el enriquecimiento. Pero conviene
    saberlo antes de intentar usarlo."""
    import credenciales
    valores = credenciales.cargar()
    configuradas = sum(1 for d in credenciales.CLAVES if valores.get(d["variable"]))
    total = len(credenciales.CLAVES)

    if not credenciales.ubicacion().exists():
        r.aviso("Claves de API", "sin claves cargadas — el enriquecimiento se omitirá")
    elif configuradas == 0:
        r.aviso("Claves de API", "archivo .env presente pero sin claves cargadas")
    else:
        donde = ("personal" if credenciales.ubicacion() == credenciales.ENV_PERSONAL
                 else "del proyecto")
        r.ok("Claves de API", f"{configuradas} de {total} configuradas (ubicación {donde})")


def probar_archivos(r: Resultado, carpeta: str):
    """Presencia y legibilidad de los archivos de entrada."""
    base = Path(carpeta)
    esperados = ["auth_events.csv", "file_access.json", "whitelist_corporativo.yaml"]

    if not base.is_dir():
        r.fallo("Carpeta de datos", f"no existe: {base.resolve()}")
        return

    r.ok("Carpeta de datos", str(base.resolve()))

    for nombre in esperados:
        ruta = base / nombre
        if not ruta.exists():
            r.fallo(f"Archivo {nombre}", "no encontrado")
        elif ruta.stat().st_size == 0:
            r.fallo(f"Archivo {nombre}", "está vacío")
        else:
            r.ok(f"Archivo {nombre}", f"{ruta.stat().st_size} bytes")


def probar_ingesta(r: Resultado, carpeta: str):
    """Lectura del dataset y coherencia básica de los datos."""
    import ingesta

    try:
        ds = ingesta.cargar_dataset(carpeta)
    except Exception as e:
        r.fallo("Lectura del dataset", str(e).split("\n")[0])
        return None

    r.ok("Lectura del dataset",
         f"{len(ds['auth'])} eventos de login, {len(ds['archivos'])} de archivos")

    # --- coherencia: valores del campo 'result' ---
    validos = {"login_success", "login_failed"}
    raros = {e["result"] for e in ds["auth"]} - validos
    if raros:
        r.aviso("Valores de 'result'", f"valores no reconocidos: {', '.join(raros)}")
    else:
        r.ok("Valores de 'result'", "todos válidos")

    # --- coherencia: direcciones IP bien formadas ---
    malas = []
    for e in ds["auth"]:
        try:
            ipaddress.ip_address(e["source_ip"])
        except ValueError:
            malas.append(e["source_ip"])
    if malas:
        r.fallo("Direcciones IP", f"mal formadas: {', '.join(sorted(set(malas))[:3])}")
    else:
        r.ok("Direcciones IP", "todas bien formadas")

    # --- coherencia: clasificaciones conocidas ---
    conocidas = {"public", "internal", "confidential"}
    otras = {e["classification"] for e in ds["archivos"]} - conocidas
    if otras:
        r.aviso("Clasificaciones", f"valores no estándar: {', '.join(otras)}")
    else:
        r.ok("Clasificaciones", "public / internal / confidential")

    # --- coherencia: orden cronológico tras la carga ---
    fechas = [e["timestamp"] for e in ds["auth"]]
    if fechas == sorted(fechas):
        r.ok("Orden cronológico", "eventos ordenados correctamente")
    else:
        r.fallo("Orden cronológico", "los eventos no quedaron ordenados")

    # --- aviso: eventos con fecha futura ---
    futuros = [e for e in ds["auth"] if e["timestamp"] > datetime.now()]
    if futuros:
        r.aviso("Fechas futuras",
                f"{len(futuros)} eventos posteriores a hoy (normal en datasets de prueba)")

    return ds


def probar_configuracion(r: Resultado):
    """Carga de la configuración y sensatez de los valores."""
    import config

    try:
        cfg = config.cargar()
    except Exception as e:
        r.fallo("Carga de configuración", str(e))
        return None

    r.ok("Carga de configuración", "config.yaml leído")

    d = cfg["deteccion"]
    problemas = []
    if d["fuerza_bruta_min_fallos"] < 1:
        problemas.append("fuerza_bruta_min_fallos debe ser 1 o más")
    if d["fuerza_bruta_ventana_min"] < 1:
        problemas.append("fuerza_bruta_ventana_min debe ser 1 o más")
    if not 0 <= d["horario_inicio"] < 24:
        problemas.append("horario_inicio fuera de rango 0–23")
    if not 0 < d["horario_fin"] <= 24:
        problemas.append("horario_fin fuera de rango 1–24")
    if d["horario_inicio"] >= d["horario_fin"]:
        problemas.append("horario_inicio debe ser menor que horario_fin")
    if not all(0 <= x <= 6 for x in d["dias_habiles"]):
        problemas.append("dias_habiles debe contener valores entre 0 y 6")

    if problemas:
        r.fallo("Valores de configuración", "; ".join(problemas))
    else:
        r.ok("Valores de configuración", "dentro de rangos válidos")

    return cfg


# ======================================================================
#  B) PRUEBAS DE LÓGICA
#     Datasets pequeños construidos a mano, con resultado conocido.
# ======================================================================
def _evento_auth(fecha, usuario, ip, exito):
    return {"timestamp": fecha, "username": usuario, "source_ip": ip,
            "result": "login_success" if exito else "login_failed", "exito": exito}


def _evento_archivo(fecha, usuario, archivo, clasificacion, accion):
    return {"timestamp": fecha, "username": usuario, "file_name": archivo,
            "classification": clasificacion, "action": accion,
            "es_confidencial": clasificacion == "confidential",
            "es_descarga": accion == "download"}


def _dataset_falso(auth=None, archivos=None, redes=None, servicio=None):
    return {
        "auth": sorted(auth or [], key=lambda e: e["timestamp"]),
        "archivos": sorted(archivos or [], key=lambda e: e["timestamp"]),
        "whitelist": {
            "redes": [ipaddress.ip_network(x) for x in (redes or ["10.0.0.0/8"])],
            "dominios": [],
            "cuentas_servicio": servicio or [],
        },
    }


CFG_PRUEBA = {
    "deteccion": {
        "fuerza_bruta_min_fallos": 5,
        "fuerza_bruta_ventana_min": 10,
        "horario_inicio": 8,
        "horario_fin": 20,
        "dias_habiles": [0, 1, 2, 3, 4],
        "excluir_cuentas_servicio": True,
    }
}


def probar_logica_reglas(r: Resultado):
    """Casos con resultado conocido de antemano."""
    import deteccion

    # ---- lunes 27 de julio de 2026, 10:00 (día hábil, horario laboral) ----
    habil = datetime(2026, 7, 27, 10, 0, 0)
    # ---- sábado 25 de julio de 2026, 02:00 (fin de semana, madrugada) ----
    finde = datetime(2026, 7, 25, 2, 0, 0)

    # ============ REGLA 1 ============
    # Caso 1.1 — 5 fallos + 1 éxito en 5 minutos  ->  DEBE alertar
    ds = _dataset_falso(auth=[
        *[_evento_auth(habil + timedelta(minutes=i), "u1", "203.0.113.1", False) for i in range(5)],
        _evento_auth(habil + timedelta(minutes=5), "u1", "203.0.113.1", True),
    ])
    n = len(deteccion.regla_fuerza_bruta(ds, CFG_PRUEBA))
    (r.ok if n == 1 else r.fallo)("R1 · 5 fallos + éxito", f"esperado 1 alerta, obtenido {n}")

    # Caso 1.2 — 4 fallos + 1 éxito  ->  NO debe alertar (umbral es 5)
    ds = _dataset_falso(auth=[
        *[_evento_auth(habil + timedelta(minutes=i), "u1", "203.0.113.1", False) for i in range(4)],
        _evento_auth(habil + timedelta(minutes=4), "u1", "203.0.113.1", True),
    ])
    n = len(deteccion.regla_fuerza_bruta(ds, CFG_PRUEBA))
    (r.ok if n == 0 else r.fallo)("R1 · 4 fallos (bajo umbral)", f"esperado 0 alertas, obtenido {n}")

    # Caso 1.3 — 5 fallos SIN éxito posterior  ->  NO debe alertar
    ds = _dataset_falso(auth=[
        _evento_auth(habil + timedelta(minutes=i), "u1", "203.0.113.1", False) for i in range(5)
    ])
    n = len(deteccion.regla_fuerza_bruta(ds, CFG_PRUEBA))
    (r.ok if n == 0 else r.fallo)("R1 · fallos sin éxito", f"esperado 0 alertas, obtenido {n}")

    # Caso 1.4 — 5 fallos pero repartidos en 60 min  ->  NO debe alertar (fuera de ventana)
    ds = _dataset_falso(auth=[
        *[_evento_auth(habil + timedelta(minutes=i * 12), "u1", "203.0.113.1", False) for i in range(5)],
        _evento_auth(habil + timedelta(minutes=61), "u1", "203.0.113.1", True),
    ])
    n = len(deteccion.regla_fuerza_bruta(ds, CFG_PRUEBA))
    (r.ok if n == 0 else r.fallo)("R1 · fallos fuera de ventana", f"esperado 0 alertas, obtenido {n}")

    # Caso 1.5 — fallos repartidos entre DOS IPs distintas  ->  NO debe alertar
    ds = _dataset_falso(auth=[
        *[_evento_auth(habil + timedelta(minutes=i), "u1", "203.0.113.1", False) for i in range(3)],
        *[_evento_auth(habil + timedelta(minutes=3 + i), "u1", "203.0.113.2", False) for i in range(3)],
        _evento_auth(habil + timedelta(minutes=7), "u1", "203.0.113.1", True),
    ])
    n = len(deteccion.regla_fuerza_bruta(ds, CFG_PRUEBA))
    (r.ok if n == 0 else r.fallo)("R1 · fallos de distintas IPs", f"esperado 0 alertas, obtenido {n}")

    # ============ REGLA 2 ============
    # Caso 2.1 — confidencial un sábado a las 02:00  ->  DEBE alertar
    ds = _dataset_falso(archivos=[_evento_archivo(finde, "u1", "x.csv", "confidential", "download")])
    a = deteccion.regla_fuera_de_horario(ds, CFG_PRUEBA)
    ok = len(a) == 1 and a[0]["severidad"] == "alta"
    (r.ok if ok else r.fallo)("R2 · confidencial fin de semana",
                              f"esperado 1 alerta severidad alta, obtenido {len(a)}")

    # Caso 2.2 — confidencial en horario laboral  ->  NO debe alertar
    ds = _dataset_falso(archivos=[_evento_archivo(habil, "u1", "x.csv", "confidential", "read")])
    n = len(deteccion.regla_fuera_de_horario(ds, CFG_PRUEBA))
    (r.ok if n == 0 else r.fallo)("R2 · confidencial en horario", f"esperado 0 alertas, obtenido {n}")

    # Caso 2.3 — archivo interno fuera de horario  ->  NO debe alertar (no es confidencial)
    ds = _dataset_falso(archivos=[_evento_archivo(finde, "u1", "x.docx", "internal", "download")])
    n = len(deteccion.regla_fuera_de_horario(ds, CFG_PRUEBA))
    (r.ok if n == 0 else r.fallo)("R2 · archivo interno", f"esperado 0 alertas, obtenido {n}")

    # Caso 2.4 — lectura vs descarga: la severidad debe diferenciarlas
    ds = _dataset_falso(archivos=[_evento_archivo(finde, "u1", "x.csv", "confidential", "read")])
    a = deteccion.regla_fuera_de_horario(ds, CFG_PRUEBA)
    ok = len(a) == 1 and a[0]["severidad"] == "media"
    (r.ok if ok else r.fallo)("R2 · lectura es severidad media",
                              f"obtenido {a[0]['severidad'] if a else 'sin alerta'}")

    # ============ REGLA 3 ============
    # Caso 3.1 — éxito desde IP fuera de whitelist  ->  DEBE alertar
    ds = _dataset_falso(auth=[_evento_auth(habil, "u1", "203.0.113.1", True)],
                        redes=["10.0.0.0/8"])
    n = len(deteccion.regla_origen_no_habitual(ds, CFG_PRUEBA))
    (r.ok if n == 1 else r.fallo)("R3 · IP fuera de whitelist", f"esperado 1 alerta, obtenido {n}")

    # Caso 3.2 — éxito desde IP DENTRO de whitelist  ->  NO debe alertar
    ds = _dataset_falso(auth=[_evento_auth(habil, "u1", "10.10.5.14", True)],
                        redes=["10.0.0.0/8"])
    n = len(deteccion.regla_origen_no_habitual(ds, CFG_PRUEBA))
    (r.ok if n == 0 else r.fallo)("R3 · IP dentro de whitelist", f"esperado 0 alertas, obtenido {n}")

    # Caso 3.3 — fallo desde IP externa  ->  NO debe alertar (la regla pide éxito)
    ds = _dataset_falso(auth=[_evento_auth(habil, "u1", "203.0.113.1", False)],
                        redes=["10.0.0.0/8"])
    n = len(deteccion.regla_origen_no_habitual(ds, CFG_PRUEBA))
    (r.ok if n == 0 else r.fallo)("R3 · intento fallido externo", f"esperado 0 alertas, obtenido {n}")

    # Caso 3.4 — cuenta de servicio excluida  ->  NO debe alertar
    ds = _dataset_falso(auth=[_evento_auth(habil, "svc_backup", "203.0.113.1", True)],
                        redes=["10.0.0.0/8"], servicio=["svc_backup"])
    n = len(deteccion.regla_origen_no_habitual(ds, CFG_PRUEBA))
    (r.ok if n == 0 else r.fallo)("R3 · cuenta de servicio excluida", f"esperado 0 alertas, obtenido {n}")

    # ============ THREAT INTELLIGENCE ============
    import inteligencia

    # TI.1 — Rangos reservados: NO deben consultarse
    reservadas = [
        ("203.0.113.77", "TEST-NET-3"), ("198.51.100.23", "TEST-NET-2"),
        ("192.0.2.1", "TEST-NET-1"),    ("10.10.5.14", "privada"),
        ("127.0.0.1", "loopback"),      ("169.254.1.1", "enlace local"),
    ]
    fallos = [ip for ip, _ in reservadas if inteligencia.clasificar(ip)[0]]
    (r.ok if not fallos else r.fallo)("TI · descarta rangos reservados",
        f"{len(reservadas)} rangos identificados" if not fallos
        else f"consultaría por error: {fallos}")

    # TI.2 — Direcciones públicas: SÍ deben consultarse
    publicas = ["173.244.60.241", "8.8.8.8", "94.154.43.181"]
    fallos = [ip for ip in publicas if not inteligencia.clasificar(ip)[0]]
    (r.ok if not fallos else r.fallo)("TI · admite direcciones públicas",
        "correcto" if not fallos else f"omitiría por error: {fallos}")

    # TI.3 — El motivo del descarte debe citar el RFC
    _, motivo = inteligencia.clasificar("203.0.113.77")
    ok = "5737" in motivo
    (r.ok if ok else r.fallo)("TI · explica por qué omite",
                              f"'{motivo}'" if ok else "no cita la norma")

    # TI.4 — El consenso se calcula sobre las fuentes que respondieron
    def sim(fuente, ip):
        return {"abuseipdb": dict(ok=True, adversa=True),
                "ipinfo":    dict(ok=True, adversa=None),
                "criminalip":dict(ok=True, adversa=False)}[fuente]
    res = inteligencia.enriquecer(["8.8.8.8"], {"ABUSEIPDB_KEY":"x","IPINFO_TOKEN":"x",
                                                "CRIMINALIP_KEY":"x"},
                                  usar_cache=False, simulador=sim)
    d = res["8.8.8.8"]
    ok = d["consultadas"] == 3 and d["adversas"] == 1
    (r.ok if ok else r.fallo)("TI · cálculo del consenso",
        "1 adversa de 3 consultadas" if ok else f"obtenido {d['adversas']}/{d['consultadas']}")

    # TI.5 — Sin claves configuradas no se consulta ninguna fuente
    res = inteligencia.enriquecer(["8.8.8.8"], {}, usar_cache=False, simulador=sim)
    ok = res["8.8.8.8"]["consultadas"] == 0
    (r.ok if ok else r.fallo)("TI · sin claves no consulta",
                              "correcto" if ok else "consultó sin credenciales")

    # TI.6 — La caché evita repetir consultas
    import tempfile
    llamadas = {"n": 0}
    def sim_contador(fuente, ip):
        llamadas["n"] += 1
        return dict(ok=True, adversa=True)
    with tempfile.TemporaryDirectory() as tmp:
        ruta = str(pathlib_Path(tmp) / "cache.json")
        claves_ti = {"ABUSEIPDB_KEY": "x"}
        inteligencia.enriquecer(["8.8.8.8"], claves_ti, ruta_cache=ruta, simulador=sim_contador)
        primera = llamadas["n"]
        inteligencia.enriquecer(["8.8.8.8"], claves_ti, ruta_cache=ruta, simulador=sim_contador)
        segunda = llamadas["n"]
    ok = primera == 1 and segunda == 1
    (r.ok if ok else r.fallo)("TI · la caché evita repetir",
        "segunda consulta servida de caché" if ok else f"llamadas: {primera} y luego {segunda}")

    # TI.7 — El diagnóstico debe distinguir bloqueo de proveedor de clave inválida
    casos = [
        (403, "error code: 1010", "protección antibots"),
        (403, '{"message":"Invalid API Key"}', "rechazada"),
        (403, "please upgrade your plan", "plan no incluye"),
        (429, "", "límite"),
        (200, "", "funciona"),
    ]
    fallos = [c for c, cuerpo, esperado in casos
              if esperado not in inteligencia._interpretar(c, cuerpo, "")]
    (r.ok if not fallos else r.fallo)("TI · interpreta los errores de API",
        f"{len(casos)} situaciones distinguidas" if not fallos
        else f"no distingue: {fallos}")

    # TI.8 — Las consultas deben identificarse con el nombre de la aplicación
    ok = "SOC-Analyzer" in inteligencia.CABECERAS_BASE.get("User-Agent", "")
    (r.ok if ok else r.fallo)("TI · se identifica ante las APIs",
        inteligencia.CABECERAS_BASE.get("User-Agent", "")[:40] if ok
        else "no envía identificación")

    # TI.9 — El parseo de Criminal IP debe leer la estructura real de su API
    import json as _json
    respuesta = _json.loads('{"issue":["Cloud Service","Hosting"],'
        '"ip_scoring":{"inbound":"Critical","outbound":"Dangerous","is_malicious":true},'
        '"current_open_ports":{"TCP":[{"port":22,"has_vulnerability":true}],"UDP":[]},'
        '"summary":{"connection":{"ip_address_owner":"Ejemplo SA","hostname":"host.ejemplo"},'
        '"detection":{"proxy_ip":false,"vpn_ip":true,"tor_ip":false,"hosting_ip":true,'
        '"mobile_ip":false,"scanner_ip":false},'
        '"security":{"abuse_record":500,"vulnerabilities":4}}}')
    original_http = inteligencia._consultar_http
    inteligencia._consultar_http = lambda u, c: (respuesta, "")
    try:
        res = inteligencia.consultar_criminalip("1.2.3.4", "clave")
    finally:
        inteligencia._consultar_http = original_http

    esperado = {"adversa": True, "entrante": "Critical", "es_vpn": True,
                "es_hosting": True, "registros_abuso": 500, "vulnerabilidades": 4,
                "puertos_abiertos": ["22!"], "propietario": "Ejemplo SA"}
    difieren = [k for k, v in esperado.items() if res.get(k) != v]
    (r.ok if not difieren else r.fallo)("TI · parseo de Criminal IP",
        "lee los ocho campos de su estructura" if not difieren
        else f"campos mal leídos: {difieren}")

    # ============ CREDENCIALES ============
    import credenciales, tempfile, os, stat as _stat, hashlib as _hash

    # Huella del archivo REAL de claves antes de tocar nada. Al terminar el
    # bloque se compara: si cambió, alguna comprobación escribió sobre las
    # credenciales del usuario. Ocurrió —la prueba de guardado creía estar
    # aislada y no lo estaba, y destruía las claves en cada ejecución— y por eso
    # esta verificación es permanente.
    _real = credenciales.ENV_PERSONAL
    _huella_antes = (_hash.md5(_real.read_bytes()).hexdigest()
                     if _real.exists() else None)
    # La ubicación se FUERZA, no se sugiere. Redirigir ENV_PROYECTO no alcanzaba:
    # como el archivo temporal aún no existía, ubicacion() devolvía la ubicación
    # personal y esta prueba sobreescribía las claves reales del usuario.
    with tempfile.TemporaryDirectory() as tmp:
        ruta_aislada = pathlib_Path(tmp) / ".env"
        credenciales.forzar_ubicacion(ruta_aislada)
        try:
            # Salvaguarda: si por cualquier motivo la ubicación no quedó
            # aislada, no se escribe nada. Vale más una comprobación que no
            # corre que una que destruye credenciales.
            if credenciales.ubicacion() != ruta_aislada:
                raise RuntimeError("no se pudo aislar la ubicación de claves")
            prueba = {"ABUSEIPDB_KEY": "clave_de_prueba_123456", "IPINFO_TOKEN": "token_prueba_7890"}
            credenciales.guardar(prueba)
            recuperado = credenciales.cargar()
            ok = all(recuperado.get(k) == v for k, v in prueba.items())
            (r.ok if ok else r.fallo)("Claves · guardar y recuperar",
                                      "sin pérdida" if ok else "los valores no coinciden")

            modo = credenciales.ubicacion().stat().st_mode
            seguro = not (modo & (_stat.S_IRGRP | _stat.S_IROTH))
            (r.ok if seguro else r.fallo)("Claves · permisos del archivo",
                                          "600, ilegible para otros usuarios" if seguro
                                          else "el archivo es legible por otros")

            enmascarada = credenciales.enmascarar("clave_de_prueba_123456")
            oculta = "clave_de_prueba_123456" not in enmascarada
            (r.ok if oculta else r.fallo)("Claves · enmascaramiento",
                                          f"muestra '{enmascarada}'" if oculta
                                          else "LA CLAVE SE MUESTRA COMPLETA")
        except RuntimeError as e:
            r.fallo("Claves · aislamiento de la prueba", str(e))
        finally:
            credenciales.forzar_ubicacion(None)

    _huella_despues = (_hash.md5(_real.read_bytes()).hexdigest()
                       if _real.exists() else None)
    intacto = _huella_antes == _huella_despues
    (r.ok if intacto else r.fallo)("Claves · el archivo real queda intacto",
        "la verificación no escribe sobre las credenciales del usuario" if intacto
        else "LA VERIFICACIÓN MODIFICÓ TUS CLAVES REALES: restaurá desde .env.anterior")

    # ============ CORRELACIÓN ============
    import correlacion
    CFG_CORR = {"deteccion": {**CFG_PRUEBA["deteccion"], "ventana_correlacion_min": 60}}

    def _alerta(minuto, usuario, ip, regla="R1", sev="alta"):
        return {"timestamp": habil + timedelta(minutes=minuto), "regla": f"{regla} — prueba",
                "usuario": usuario, "ip_origen": ip, "tecnica": "T1110.001",
                "tecnica_nom": "prueba", "severidad": sev, "descripcion": "prueba",
                "evidencia": []}

    # C.1 — mismo usuario, dentro de ventana  ->  1 incidente
    inc = correlacion.correlacionar([_alerta(0, "u1", "1.1.1.1"), _alerta(5, "u1", "2.2.2.2")], CFG_CORR)
    (r.ok if len(inc) == 1 else r.fallo)("Correlación · mismo usuario", f"esperado 1, obtenido {len(inc)}")

    # C.2 — misma IP, distinto usuario, dentro de ventana  ->  1 incidente
    inc = correlacion.correlacionar([_alerta(0, "u1", "1.1.1.1"), _alerta(5, "u2", "1.1.1.1")], CFG_CORR)
    (r.ok if len(inc) == 1 else r.fallo)("Correlación · misma IP", f"esperado 1, obtenido {len(inc)}")

    # C.3 — mismo usuario pero FUERA de ventana  ->  2 incidentes
    inc = correlacion.correlacionar([_alerta(0, "u1", "1.1.1.1"), _alerta(120, "u1", "1.1.1.1")], CFG_CORR)
    (r.ok if len(inc) == 2 else r.fallo)("Correlación · fuera de ventana", f"esperado 2, obtenido {len(inc)}")

    # C.4 — sin nada en común  ->  2 incidentes
    inc = correlacion.correlacionar([_alerta(0, "u1", "1.1.1.1"), _alerta(5, "u2", "2.2.2.2")], CFG_CORR)
    (r.ok if len(inc) == 2 else r.fallo)("Correlación · sin relación", f"esperado 2, obtenido {len(inc)}")

    # C.5 — transitividad: A-B por usuario, B-C por IP  ->  1 incidente
    inc = correlacion.correlacionar([
        _alerta(0,  "u1", "1.1.1.1"),
        _alerta(10, "u1", "9.9.9.9"),
        _alerta(20, "u3", "9.9.9.9"),
    ], CFG_CORR)
    (r.ok if len(inc) == 1 else r.fallo)("Correlación · transitividad", f"esperado 1, obtenido {len(inc)}")

    # C.6 — la severidad del incidente es la máxima de sus alertas
    inc = correlacion.correlacionar([
        _alerta(0, "u1", "1.1.1.1", sev="media"),
        _alerta(5, "u1", "1.1.1.1", sev="alta"),
    ], CFG_CORR)
    ok = len(inc) == 1 and inc[0]["severidad"] == "alta"
    (r.ok if ok else r.fallo)("Correlación · severidad máxima",
                              "correcta" if ok else f"obtenido {inc[0]['severidad'] if inc else 'nada'}")

    # ============ INFORME ============
    import informe as _informe

    ds_inf = _dataset_falso(
        auth=[*[_evento_auth(habil + timedelta(minutes=i), "u1", "203.0.113.1", False)
                for i in range(5)],
              _evento_auth(habil + timedelta(minutes=5), "u1", "203.0.113.1", True)],
        archivos=[_evento_archivo(finde, "u1", "datos.csv", "confidential", "download")],
    )
    al_inf = deteccion.ejecutar_todas(ds_inf, CFG_CORR)
    inc_inf = correlacion.correlacionar(al_inf, CFG_CORR)
    texto = _informe.generar(ds_inf, al_inf, inc_inf, None, CFG_CORR)

    # I.1 — Debe contener las secciones que responden las tres preguntas clave
    secciones = ["## Resumen", "## Cómo se detectó", "## Incidentes identificados",
                 "## Alcance y limitaciones", "## Recomendaciones"]
    faltan = [x for x in secciones if x not in texto]
    (r.ok if not faltan else r.fallo)("Informe · secciones completas",
        f"{len(secciones)} secciones presentes" if not faltan else f"faltan: {faltan}")

    # I.2 — Los datos del análisis deben aparecer en el texto
    datos = ["u1", "203.0.113.1", "datos.csv", "T1110.001"]
    ausentes = [d for d in datos if d not in texto]
    (r.ok if not ausentes else r.fallo)("Informe · refleja los datos reales",
        "usuario, origen, archivo y técnica presentes" if not ausentes
        else f"no aparecen: {ausentes}")

    # I.3 — Sin incidentes, el informe debe decirlo y no romperse
    vacio = _informe.generar(_dataset_falso(), [], [], None, CFG_CORR)
    ok = "no identificó actividad" in vacio
    (r.ok if ok else r.fallo)("Informe · caso sin hallazgos",
        "lo declara explícitamente" if ok else "no contempla el caso vacío")

    # ============ REDACCIÓN ASISTIDA ============
    import asistente as _asist

    # A.1 — La verificación debe rechazar cifras que no están en los datos
    hechos_prueba = "- Incidentes: 5\n- Cuentas: 3\n- Alertas: 12"
    casos_ok = [
        ("Se detectaron 5 incidentes en 3 cuentas, con 12 alertas.", True),
        ("Se detectaron 5 incidentes y 47 alertas.", False),
        ("Se comprometieron 8 servidores.", False),
        ("", False),
    ]
    fallos = [t for t, esperado in casos_ok
              if _asist.verificar(t, hechos_prueba)[0] != esperado]
    (r.ok if not fallos else r.fallo)("Asistente · rechaza cifras inventadas",
        f"{len(casos_ok)} casos verificados" if not fallos
        else f"no detectó: {len(fallos)} casos")

    # A.2 — Sin Ollama, la detección no debe romper la aplicación
    try:
        hay, motivo = _asist.disponible()
        r.ok("Asistente · detección de Ollama",
             "disponible" if hay else f"no disponible ({motivo[:40]})")
    except Exception as e:
        r.fallo("Asistente · detección de Ollama", f"lanzó excepción: {e}")

    # A.3 — Los hechos que se envían al modelo no incluyen registros originales
    ds_a = _dataset_falso(auth=[_evento_auth(habil, "u1", "203.0.113.1", True)])
    al_a = deteccion.ejecutar_todas(ds_a, CFG_CORR)
    inc_a = correlacion.correlacionar(al_a, CFG_CORR)
    hechos = _asist.hechos_del_analisis(ds_a, al_a, inc_a)
    ok = "203.0.113.1" not in hechos and "Incidentes identificados" in hechos
    (r.ok if ok else r.fallo)("Asistente · envía solo datos agregados",
        "sin registros originales" if ok else "incluye datos que no corresponde enviar")

    # A.4 — Sin modelo configurado, el informe no incluye sección asistida
    cfg_sin = {"deteccion": CFG_CORR["deteccion"], "modelo_asistente": ""}
    texto_sin = _informe.generar(ds_a, al_a, inc_a, None, cfg_sin)
    ok = "### Síntesis" not in texto_sin
    (r.ok if ok else r.fallo)("Asistente · desactivado por defecto",
        "el informe no incluye sección asistida" if ok else "aparece sin estar configurado")

    # A.5 — El asistente evalúa las cuatro etapas sin romperse
    try:
        etapas_a = _asist.etapas()
        ok = len(etapas_a) == 4 and all(len(e) == 3 for e in etapas_a)
        (r.ok if ok else r.fallo)("Asistente · diagnóstico por etapas",
            f"{len(etapas_a)} etapas evaluadas" if ok else "estructura inesperada")
    except Exception as e:
        r.fallo("Asistente · diagnóstico por etapas", f"lanzó excepción: {e}")

    # A.5b — La cuarta etapa distingue integrado / sin elegir / ausente, y no
    # confunde 'llama3.2' con 'llama3.2:latest', que son el mismo modelo.
    casos_modelo = [
        ("llama3.2", ["llama3.2:latest"], True,  "etiqueta implícita"),
        ("llama3.2:latest", ["llama3.2"],  True,  "etiqueta explícita"),
        ("llama3.2", ["mistral:latest"],   False, "modelo ausente"),
        ("",         ["llama3.2:latest"],  False, "ninguno elegido"),
    ]
    malos = [nombre for elegido, instalados, esperado, nombre in casos_modelo
             if _asist.modelo_presente(elegido, instalados) != esperado]
    (r.ok if not malos else r.fallo)("Asistente · modelo configurado presente",
        f"{len(casos_modelo)} casos verificados" if not malos else f"fallan: {malos}")

    # A.5c — El resumen del menú informa el estado sin necesidad de entrar.
    #        Con Ollama apagado debe reconocerse que algo falta, tanto si hay
    #        modelo anotado como si no.
    try:
        _asist.olvidar_estado()
        sin_modelo = _asist.resumen_breve("")
        con_modelo = _asist.resumen_breve("llama3.2")
        ok = (isinstance(sin_modelo, str) and isinstance(con_modelo, str)
              and sin_modelo and con_modelo and "\n" not in sin_modelo + con_modelo)
        (r.ok if ok else r.fallo)("Asistente · resumen para el menú",
            "una línea en ambos casos" if ok else "formato inesperado")
        _asist.olvidar_estado()
    except Exception as e:
        r.fallo("Asistente · resumen para el menú", f"lanzó excepción: {e}")

    # A.17 — El gráfico de la cronología se genera y llega al documento
    try:
        import documento as _doc
        marcas = _informe._cronologia(al_a, inc_a)
        texto_marcas = "\n".join(marcas)
        html_g = _doc.markdown_a_html(texto_marcas)
        ok = ("<!--HTML-->" in texto_marcas          # el informe emite el bloque
              and "<svg" in html_g                    # el conversor lo deja pasar
              and "<circle" in html_g                 # con marcas dibujadas
              and "<!--HTML-->" not in html_g)         # y sin dejar la marca cruda
        (r.ok if ok else r.fallo)("Informe · gráfico de cronología",
            "SVG generado e incorporado al documento" if ok else "no llegó al HTML")
    except Exception as e:
        r.fallo("Informe · gráfico de cronología", f"lanzó excepción: {e}")

    # A.18 — El anexo cita nombre de técnica y táctica, no solo el identificador
    try:
        alerta_ejemplo = [{"timestamp": habil, "regla": "R1 — prueba", "usuario": "u",
                           "ip_origen": "203.0.113.1", "tecnica": "T1110.001",
                           "tecnica_nom": "", "severidad": "alta",
                           "descripcion": "prueba", "evidencia": []}]
        anexo = "\n".join(_informe._anexo(alerta_ejemplo))
        # La táctica debe citarse con su código y aparecer ANTES que la técnica:
        # es el orden del marco —objetivo primero, medio después—.
        ok = ("Password Guessing" in anexo and "Credential Access (TA0006)" in anexo
              and "T1110.001" in anexo
              and anexo.index("| Táctica |") < anexo.index("Técnica |"))
        (r.ok if ok else r.fallo)("Informe · anexo con técnica y táctica",
            "identificador, nombre y táctica" if ok else "falta nombre o táctica")
    except Exception as e:
        r.fallo("Informe · anexo con técnica y táctica", f"lanzó excepción: {e}")

    # A.19 — El anexo B explica cada técnica con la evidencia que la sostiene
    try:
        ejemplo = [{"timestamp": habil, "regla": "R1 — prueba", "usuario": "u",
                    "ip_origen": "203.0.113.1", "tecnica": "T1110.001",
                    "tecnica_nom": "", "severidad": "alta",
                    "descripcion": "prueba de evidencia", "evidencia": []}]
        inc_ej = [{"id": "INC-001", "alertas": ejemplo}]
        b = "\n".join(_informe._anexo_mitre(ejemplo, inc_ej))
        ok = ("Anexo B" in b and "Credential Access (TA0006)" in b
              and "Conducta observada" in b and "prueba de evidencia" in b
              and "attack.mitre.org" in b)
        (r.ok if ok else r.fallo)("Informe · anexo B de ATT&CK",
            "táctica, conducta y evidencia" if ok else "faltan elementos")
    except Exception as e:
        r.fallo("Informe · anexo B de ATT&CK", f"lanzó excepción: {e}")

    # A.20 — Escalada a critica: acceso valido sin fallos previos
    try:
        import correlacion as _corr
        solo_r3 = [{"timestamp": habil, "regla": "R3 — origen no habitual",
                    "usuario": "u", "ip_origen": "203.0.113.9", "tecnica": "T1078",
                    "tecnica_nom": "", "severidad": "media", "descripcion": "x",
                    "evidencia": []}]
        inc = _corr.correlacionar(solo_r3, CFG_CORR)[0]
        ok = inc["severidad"] == "critica" and len(inc.get("escalada", [])) == 1
        (r.ok if ok else r.fallo)("Correlación · escalada sin fallos previos",
            "elevado a crítica con motivo" if ok else f"quedó en {inc['severidad']}")
    except Exception as e:
        r.fallo("Correlación · escalada sin fallos previos", f"lanzó excepción: {e}")

    # A.21 — Escalada a critica: descarga de informacion confidencial
    try:
        con_descarga = [
            {"timestamp": habil, "regla": "R1 — fuerza bruta", "usuario": "u",
             "ip_origen": "203.0.113.9", "tecnica": "T1110.001", "tecnica_nom": "",
             "severidad": "alta", "descripcion": "x", "evidencia": []},
            {"timestamp": habil + timedelta(minutes=2), "regla": "R2 — fuera de horario",
             "usuario": "u", "ip_origen": "", "tecnica": "T1039", "tecnica_nom": "",
             "severidad": "alta", "descripcion": "Descarga de 'x.csv'", "evidencia": []},
        ]
        inc = _corr.correlacionar(con_descarga, CFG_CORR)[0]
        ok = inc["severidad"] == "critica"
        (r.ok if ok else r.fallo)("Correlación · escalada por descarga",
            "elevado a crítica" if ok else f"quedó en {inc['severidad']}")
    except Exception as e:
        r.fallo("Correlación · escalada por descarga", f"lanzó excepción: {e}")

    # A.22 — Un compromiso sin descarga NO debe escalar: la escalada tiene que
    #        distinguir, no elevarlo todo.
    try:
        sin_escalada = [
            {"timestamp": habil, "regla": "R1 — fuerza bruta", "usuario": "u",
             "ip_origen": "203.0.113.9", "tecnica": "T1110.001", "tecnica_nom": "",
             "severidad": "alta", "descripcion": "x", "evidencia": []},
            {"timestamp": habil, "regla": "R3 — origen no habitual", "usuario": "u",
             "ip_origen": "203.0.113.9", "tecnica": "T1078", "tecnica_nom": "",
             "severidad": "media", "descripcion": "x", "evidencia": []},
        ]
        inc = _corr.correlacionar(sin_escalada, CFG_CORR)[0]
        ok = inc["severidad"] == "alta" and not inc.get("escalada")
        (r.ok if ok else r.fallo)("Correlación · no escala sin motivo",
            "queda en alta, como corresponde" if ok else f"escaló a {inc['severidad']}")
    except Exception as e:
        r.fallo("Correlación · no escala sin motivo", f"lanzó excepción: {e}")

    # A.23 — La duracion refleja el inicio real de la actividad, no solo la
    #        marca del acceso exitoso.
    try:
        t0 = habil
        al_dur = [{"timestamp": t0 + timedelta(minutes=5), "inicio_actividad": t0,
                   "regla": "R1 — fuerza bruta", "usuario": "u",
                   "ip_origen": "203.0.113.9", "tecnica": "T1110.001",
                   "tecnica_nom": "", "severidad": "alta", "descripcion": "x",
                   "evidencia": []}]
        inc = _corr.correlacionar(al_dur, CFG_CORR)[0]
        ok = inc["duracion_real_s"] == 300 and inc["duracion_s"] == 0
        (r.ok if ok else r.fallo)("Correlación · duración real del incidente",
            "cuenta desde el primer intento" if ok
            else f"real={inc.get('duracion_real_s')}s")
    except Exception as e:
        r.fallo("Correlación · duración real del incidente", f"lanzó excepción: {e}")

    # A.24 — Los indicadores se exportan en CSV y en STIX 2.1 valido
    try:
        import salidas as _sal, json as _json, tempfile as _tf
        tmpdir = _tf.mkdtemp()
        al_ioc = [{"timestamp": habil, "regla": "R2 — x", "usuario": "jperez",
                   "ip_origen": "203.0.113.9", "tecnica": "T1039", "tecnica_nom": "",
                   "severidad": "alta", "descripcion": "Descarga de 'datos.csv'",
                   "evidencia": []}]
        rcsv = _sal.guardar_iocs_csv(al_ioc, tmpdir)
        rstix = _sal.guardar_iocs_stix(al_ioc, tmpdir, "IR-2026-0001")
        filas = rcsv.read_text(encoding="utf-8").strip().splitlines()
        bundle = _json.loads(rstix.read_text(encoding="utf-8"))
        ok = (len(filas) == 4                      # cabecera + IP + cuenta + archivo
              and bundle.get("type") == "bundle"
              and len(bundle["objects"]) == 3
              and all(o["spec_version"] == "2.1" and o["pattern_type"] == "stix"
                      for o in bundle["objects"]))
        (r.ok if ok else r.fallo)("Salidas · indicadores en CSV y STIX",
            "3 indicadores en ambos formatos" if ok else "formato inesperado")
    except Exception as e:
        r.fallo("Salidas · indicadores en CSV y STIX", f"lanzó excepción: {e}")

    # A.25 — El impacto clasifica los archivos segun el tipo de informacion
    try:
        tipos = [_informe._clasificar_archivo(n)[0] for n in
                 ("customer_database_export.csv", "M&A_due_diligence.pdf",
                  "salary_review_2026.xlsx", "otra_cosa.txt")]
        ok = (len(set(tipos)) == 4
              and "clientes" in tipos[0]
              and "no pública" in tipos[1])
        (r.ok if ok else r.fallo)("Informe · clasificación de la información",
            "distingue cuatro tipos" if ok else f"obtenido: {tipos}")
    except Exception as e:
        r.fallo("Informe · clasificación de la información", f"lanzó excepción: {e}")

    # A.26 — El parrafo de impacto se descarta si trae cifras: se le pide
    #        expresamente que no las use porque ya estan en las tablas.
    #
    #        Desde la version 0.16.0 es el UNICO encargo que se le hace al
    #        modelo. La narrativa cronologica se retiro porque enunciaba las
    #        cifras en palabras y esquivaba entera la verificacion. Esta
    #        comprobacion vigila que no vuelva a aparecer un encargo cuya
    #        salida la verificacion no pueda controlar.
    try:
        import asistente as _as2
        ok = ("SIN NINGUNA CIFRA" in _as2.INSTRUCCION_IMPACTO
              and not hasattr(_as2, "INSTRUCCION_NARRATIVA"))
        (r.ok if ok else r.fallo)("Asistente · un único encargo verificable",
            "solo el párrafo de impacto, sin cifras" if ok
            else "hay un encargo cuya salida no se verifica")
    except Exception as e:
        r.fallo("Asistente · un único encargo verificable", f"lanzó excepción: {e}")

    # A.15 — La configuración vieja se completa sin perder lo que el usuario puso
    try:
        import tempfile as _tf, os as _os, importlib
        dir_tmp = _tf.mkdtemp()
        prev = _os.getcwd()
        _os.chdir(dir_tmp)
        try:
            open("config.yaml", "w", encoding="utf-8").write(
                "carpeta_datos: data\ncarpeta_salida: output\n"
                "modelo_asistente: llama3.1:8b\n"
                "deteccion:\n  fuerza_bruta_min_fallos: 7\n")
            import config as _cfgmod
            importlib.reload(_cfgmod)
            c = _cfgmod.cargar()
            ok = (c["modelo_asistente"] == "llama3.1:8b"
                  and c["deteccion"]["fuerza_bruta_min_fallos"] == 7
                  and "organizacion" in c and "identificador_informe" in c
                  and "organizacion" in open("config.yaml", encoding="utf-8").read())
        finally:
            _os.chdir(prev)
            importlib.reload(_cfgmod)
        (r.ok if ok else r.fallo)("Configuración · completa campos nuevos",
            "conserva los valores del usuario" if ok else "perdió valores o no migró")
    except Exception as e:
        r.fallo("Configuración · completa campos nuevos", f"lanzó excepción: {e}")

    # A.16 — La ruta del .env del proyecto no depende del directorio de trabajo
    try:
        import credenciales as _cr
        ok = _cr.ENV_PROYECTO.is_absolute()
        (r.ok if ok else r.fallo)("Claves · ruta independiente del directorio",
            "ruta absoluta anclada al proyecto" if ok else "sigue siendo relativa")
    except Exception as e:
        r.fallo("Claves · ruta independiente del directorio", f"lanzó excepción: {e}")

    # A.13 — La caché NO debe archivar consultas fallidas. Archivarlas hacía
    #        que la app devolviera el mismo fallo aun después de corregir la
    #        clave, sin que nada indicara que no se había consultado.
    try:
        import inteligencia as _int, tempfile, os as _os
        ruta_tmp = _os.path.join(tempfile.mkdtemp(), "cache.json")

        def _falla(cid, ip):
            return {"ok": False, "error": "clave rechazada (401/403)"}

        def _anda(cid, ip):
            return {"ok": True, "adversa": False, "organizacion": "ExampleNet"}

        claves_falsas = {c["variable"]: "x" for c in __import__("credenciales").CLAVES}
        _int.enriquecer(["8.8.8.8"], claves_falsas, True, ruta_tmp, _falla)
        tras_fallo = _os.path.exists(ruta_tmp) and "8.8.8.8" in _int._leer_cache(ruta_tmp)
        _int.enriquecer(["8.8.8.8"], claves_falsas, True, ruta_tmp, _anda)
        tras_exito = "8.8.8.8" in _int._leer_cache(ruta_tmp)

        ok = (not tras_fallo) and tras_exito
        (r.ok if ok else r.fallo)("Inteligencia · no archiva fallos",
            "solo se cachean consultas con respuesta" if ok
            else f"fallo cacheado={tras_fallo}, éxito cacheado={tras_exito}")
    except Exception as e:
        r.fallo("Inteligencia · no archiva fallos", f"lanzó excepción: {e}")

    # A.14 — La validación de claves avisa sin rechazar
    try:
        import credenciales as _cred
        corta = _cred.revisar_formato("ABUSEIPDB_KEY", "a" * 22)
        buena = _cred.revisar_formato("ABUSEIPDB_KEY", "a" * 80)
        vacia = _cred.revisar_formato("ABUSEIPDB_KEY", "")
        ok = bool(corta) and not buena and not vacia
        (r.ok if ok else r.fallo)("Claves · aviso de formato",
            "detecta clave truncada, acepta la correcta" if ok else "comportamiento inesperado")
    except Exception as e:
        r.fallo("Claves · aviso de formato", f"lanzó excepción: {e}")

    # A.9 — Toda técnica citada por las reglas debe estar en el catálogo.
    #       Si se agrega una regla con una técnica nueva y no se regenera
    #       mitre.py, esto falla acá y no en el informe.
    try:
        import mitre as _mitre, re as _re
        fuente = Path("deteccion.py").read_text(encoding="utf-8")
        usadas = set(_re.findall(r"\bT\d{4}(?:\.\d{3})?\b", fuente))
        faltan_cat = sorted(t for t in usadas if not _mitre.conocida(t))
        obsoletas = sorted(t for t in usadas if _mitre.obsoleta(t))
        if faltan_cat:
            r.fallo("MITRE · catálogo completo",
                    f"sin registrar: {', '.join(faltan_cat)} — corré herramientas/actualizar_mitre.py")
        elif obsoletas:
            r.aviso("MITRE · catálogo completo",
                    f"técnicas obsoletas en ATT&CK: {', '.join(obsoletas)}")
        else:
            r.ok("MITRE · catálogo completo",
                 f"{len(usadas)} técnicas verificadas contra {_mitre.referencia()}")
    except Exception as e:
        r.fallo("MITRE · catálogo completo", f"lanzó excepción: {e}")

    # A.10 — El catálogo no inventa nombres para técnicas que no conoce
    try:
        import mitre as _mitre
        ok = (_mitre.nombre("T9999") == "T9999"
              and _mitre.etiqueta("T9999") == "T9999"
              and _mitre.tacticas("T9999") == []
              and not _mitre.conocida("T9999"))
        (r.ok if ok else r.fallo)("MITRE · técnica desconocida",
            "devuelve el identificador, no inventa" if ok else "comportamiento inesperado")
    except Exception as e:
        r.fallo("MITRE · técnica desconocida", f"lanzó excepción: {e}")

    # A.11 — El modelo no debe recibir identificadores de ATT&CK. Ese fue el
    #        origen de tres descripciones falsas en la versión 0.13.1.
    try:
        import re as _re
        hechos = _asist.hechos_del_analisis(ds_a, al_a, inc_a)
        ok = not _re.search(r"\bT\d{4}(?:\.\d{3})?\b", hechos)
        (r.ok if ok else r.fallo)("Asistente · no recibe técnicas ATT&CK",
            "los hechos no contienen identificadores" if ok else "aún se le pasan")
    except Exception as e:
        r.fallo("Asistente · no recibe técnicas ATT&CK", f"lanzó excepción: {e}")

    # A.12 — Y si aun así los escribe de memoria, el texto se descarta
    casos_tec = [
        ("El compromiso usó T1110.001 para adivinar contraseñas.", False),
        ("Se detectaron accesos no autorizados a tres archivos.", True),
        ("La técnica T1078 fue observada.", False),
    ]
    hechos_min = "Se detectaron accesos no autorizados a tres archivos."
    malos = [txt for txt, esperado in casos_tec
             if _asist.verificar(txt, hechos_min)[0] != esperado]
    (r.ok if not malos else r.fallo)("Asistente · descarta técnicas inventadas",
        f"{len(casos_tec)} casos verificados" if not malos else f"fallan: {len(malos)}")

    # A.6 — Hay instrucciones de instalación para los tres sistemas
    faltan = [s for s in ("Darwin", "Linux", "Windows")
              if not _asist.COMANDOS.get(s, {}).get("instalar")]
    (r.ok if not faltan else r.fallo)("Asistente · guía por sistema operativo",
        "macOS, Linux y Windows contemplados" if not faltan else f"faltan: {faltan}")

    # A.7 — La detección del gestor de paquetes devuelve siempre un par de
    #       cadenas, y para un sistema desconocido no inventa nada.
    try:
        par = _asist.gestor_de_paquetes("SistemaInexistente")
        propio = _asist.gestor_de_paquetes()
        ok = (par == ("", "")
              and isinstance(propio, tuple) and len(propio) == 2
              and all(isinstance(x, str) for x in propio))
        (r.ok if ok else r.fallo)("Asistente · gestor de paquetes",
            "detecta o cae a descarga directa" if ok else "resultado inesperado")
    except Exception as e:
        r.fallo("Asistente · gestor de paquetes", f"lanzó excepción: {e}")

    # A.8 — La guía para otro equipo no debe afirmar nada sobre este: con
    #       detectar=False tiene que dar comandos para los tres sistemas,
    #       corra donde corra la verificación.
    try:
        malos = []
        for s in ("Darwin", "Windows", "Linux"):
            c = _asist.comandos_del_sistema(s, detectar=False)
            if not c.get("instalar") or not c.get("arrancar"):
                malos.append(s)
        (r.ok if not malos else r.fallo)("Asistente · guía para otro sistema",
            "los tres sistemas, sin detección local" if not malos else f"faltan: {malos}")
    except Exception as e:
        r.fallo("Asistente · guía para otro sistema", f"lanzó excepción: {e}")

    # Y.1 — El lector interno debe coincidir con PyYAML en los casos límite
    import lector_yaml, tempfile
    guardado = lector_yaml.HAY_PYYAML
    lector_yaml.HAY_PYYAML = False
    try:
        casos_yaml = [
            ("clave vacía seguida de bloque", "a: 1\nvacio:\n\nbloque:\n  x: 2\n",
             {"a": 1, "vacio": None, "bloque": {"x": 2}}),
            ("clave vacía al final", "a: 1\nvacio:\n", {"a": 1, "vacio": None}),
            ("bloque anidado", "a: 1\nb:\n  x: 2\n", {"a": 1, "b": {"x": 2}}),
            ("lista tras clave", "l:\n  - uno\n  - dos\n", {"l": ["uno", "dos"]}),
            ("vacías consecutivas", "a:\nb:\nc: 3\n", {"a": None, "b": None, "c": 3}),
        ]
        malos = [n for n, texto, esperado in casos_yaml
                 if lector_yaml.cargar(texto) != esperado]
        (r.ok if not malos else r.fallo)("Lector YAML · casos límite",
            f"{len(casos_yaml)} casos correctos" if not malos
            else f"falla en: {malos}")
    finally:
        lector_yaml.HAY_PYYAML = guardado

    # Y.2 — Un valor de tipo inesperado no debe llegar a la configuración
    import config as _cfg
    guardado_arch = _cfg.ARCHIVO_CONFIG
    with tempfile.TemporaryDirectory() as tmp:
        _cfg.ARCHIVO_CONFIG = pathlib_Path(tmp) / "config.yaml"
        _cfg.ARCHIVO_CONFIG.write_text(
            "carpeta_datos: data\nmodelo_asistente:\n\ndeteccion:\n  horario_inicio: 8\n",
            encoding="utf-8")
        try:
            cargado = _cfg.cargar()
            ok = isinstance(cargado.get("modelo_asistente", ""), str)
            (r.ok if ok else r.fallo)("Configuración · tipos correctos",
                "los valores mantienen su tipo" if ok
                else f"modelo_asistente quedó como {type(cargado.get('modelo_asistente'))}")
        finally:
            _cfg.ARCHIVO_CONFIG = guardado_arch

    # ============ PORTABILIDAD ============
    import platform as _plat, documento as _d0

    # P.1 — Debe haber rutas de navegador contempladas para los tres sistemas
    faltan = [x for x in ("Darwin", "Windows", "Linux")
              if not _d0.RUTAS_POR_SISTEMA.get(x)]
    (r.ok if not faltan else r.fallo)("Portabilidad · navegadores por sistema",
        "macOS, Windows y Linux contemplados" if not faltan else f"faltan: {faltan}")

    # P.2 — Las rutas de Windows deben usar su propio separador
    win = _d0.RUTAS_POR_SISTEMA.get("Windows", [])
    ok = all("\\" in x for x in win)
    (r.ok if ok else r.fallo)("Portabilidad · rutas de Windows",
        f"{len(win)} rutas con separador correcto" if ok
        else "usan separador de Unix")

    # P.3 — La interfaz debe funcionar en terminales sin Unicode
    import soc as _soc
    claves_marco = {"esq_si", "esq_sd", "esq_ii", "esq_id", "hor", "ver", "linea", "punto"}
    ok = claves_marco <= set(_soc.MARCO) and all(
        len(v) == 1 for v in _soc.MARCO.values())
    (r.ok if ok else r.fallo)("Portabilidad · caracteres de interfaz",
        f"{'Unicode' if _soc.UNICODE else 'ASCII'} según el terminal" if ok
        else "el juego de caracteres está incompleto")

    # P.4 — La protección de credenciales debe existir para cada sistema
    import credenciales as _cred
    ok = callable(getattr(_cred, "_restringir", None))
    (r.ok if ok else r.fallo)("Portabilidad · protección de claves",
        f"chmod en Unix, icacls en Windows" if ok else "no está implementada")

    # ============ DOCUMENTO MAQUETADO ============
    import documento as _doc

    # D.1 — La conversión de Markdown a HTML respeta la estructura
    prueba_md = """## Titulo

Un parrafo con **negrita** y `codigo`.

| Col A | Col B |
|---|---|
| uno | dos |

- item uno
- item dos

> una nota destacada
"""
    salida = _doc.markdown_a_html(prueba_md)
    esperados = ["<h2>", "<strong>", "<code>", "<table>", "<th>", "<td>",
                 "<ul>", "<li>", 'class="nota"']
    faltan = [e for e in esperados if e not in salida]
    (r.ok if not faltan else r.fallo)("Documento · conversión a HTML",
        f"{len(esperados)} elementos generados" if not faltan
        else f"no genera: {faltan}")

    # D.2 — El HTML completo incluye portada, estilos y marca de clasificación
    completo = _doc.generar_html("## Seccion\n\nTexto.", "Organizacion X")
    partes = ["<!DOCTYPE html>", "class=\"portada\"", "@page", "TLP:AMBER",
              "Organizacion X", "counter(page)"]
    faltan = [x for x in partes if x not in completo]
    (r.ok if not faltan else r.fallo)("Documento · plantilla completa",
        "portada, estilos de impresión y clasificación" if not faltan
        else f"faltan: {faltan}")

    # D.3 — El contenido del informe debe llegar al HTML sin perderse
    ds_d = _dataset_falso(auth=[
        *[_evento_auth(habil + timedelta(minutes=i), "u1", "203.0.113.1", False)
          for i in range(5)],
        _evento_auth(habil + timedelta(minutes=5), "u1", "203.0.113.1", True)])
    al_d = deteccion.ejecutar_todas(ds_d, CFG_CORR)
    inc_d = correlacion.correlacionar(al_d, CFG_CORR)
    md_d = _informe.generar(ds_d, al_d, inc_d, None, CFG_CORR)
    html_d = _doc.generar_html(md_d, "Prueba")
    ok = "u1" in html_d and "203.0.113.1" in html_d and "T1110.001" in html_d
    (r.ok if ok else r.fallo)("Documento · conserva los datos",
        "usuario, origen y técnica presentes" if ok else "se perdió contenido")

    # D.4 — Debe informar qué conversores hay, sin fallar si no hay ninguno
    try:
        conv = _doc.conversores_disponibles()
        r.ok("Documento · conversores a PDF",
             ", ".join(n for _, n in conv) if conv
             else "ninguno en este equipo (se genera el HTML igual)")
    except Exception as e:
        r.fallo("Documento · conversores a PDF", f"lanzó excepción: {e}")

    # ============ PERSISTENCIA ============
    # Guardar y volver a leer debe devolver exactamente lo mismo
    import salidas, tempfile
    ds = _dataset_falso(auth=[
        *[_evento_auth(habil + timedelta(minutes=i), "u1", "203.0.113.1", False) for i in range(5)],
        _evento_auth(habil + timedelta(minutes=5), "u1", "203.0.113.1", True),
    ])
    originales = deteccion.regla_fuerza_bruta(ds, CFG_PRUEBA)
    with tempfile.TemporaryDirectory() as tmp:
        salidas.guardar_json(originales, tmp)
        salidas.guardar_csv(originales, tmp)
        recuperadas = salidas.cargar_json(tmp)

    ok = (len(recuperadas) == len(originales)
          and recuperadas[0]["timestamp"] == originales[0]["timestamp"]
          and recuperadas[0]["evidencia"] == originales[0]["evidencia"])
    (r.ok if ok else r.fallo)("Guardar y recuperar alertas",
                              "sin pérdida de datos" if ok else "los datos no coinciden")

    # ============ FUNCIÓN AUXILIAR ============
    # La comparación de IP debe entender rangos, no comparar texto
    redes = [ipaddress.ip_network("10.10.0.0/16")]
    casos = [("10.10.5.14", True), ("10.11.5.14", False), ("no-es-una-ip", False)]
    fallos = [ip for ip, esperado in casos if deteccion.ip_en_whitelist(ip, redes) != esperado]
    (r.ok if not fallos else r.fallo)("Comparación de rangos de IP",
                                      "correcta" if not fallos else f"falló con {fallos}")


# ======================================================================
#  COMPROBACIONES DE LA REVISIÓN 0.16.0
#
#  Cubren las correcciones de consistencia del informe. Cada una vigila un
#  defecto concreto que se detectó en un informe ya emitido: no son pruebas
#  genéricas, son la garantía de que ese defecto no vuelve.
# ======================================================================
def probar_consistencia_informe(r: Resultado) -> None:
    from datetime import datetime, timedelta

    # B.01 — La fecha de emisión se calcula en la zona declarada por la
    #        organización, no en la del equipo que ejecuta la aplicación.
    #        Rotular la hora local del equipo con la zona de la organización
    #        es declarar una hora falsa en cuanto están en husos distintos.
    try:
        import informe as _inf
        real = datetime.now(_inf._zona({"zona_horaria_utc": -4.0}))
        propia = _inf._ahora({"zona_horaria_utc": -4.0})
        coincide = abs((propia - real).total_seconds()) < 5
        etiqueta = _inf._etiqueta_zona({"zona_horaria_utc": -4.0,
                                        "zona_horaria_nombre": "VET"})
        ok = coincide and etiqueta == "VET (UTC−04:00)"
        (r.ok if ok else r.fallo)("Informe · zona horaria declarada",
            f"{etiqueta}, calculada en esa zona" if ok
            else f"obtenido: {etiqueta}, coincide={coincide}")
    except Exception as e:
        r.fallo("Informe · zona horaria declarada", f"lanzó excepción: {e}")

    # B.02 — R2 no afirma una técnica que la telemetría no sostiene. El
    #        registro de acceso a archivos no dice dónde reside el archivo,
    #        de modo que la regla declara la táctica y ninguna técnica.
    try:
        import deteccion as _det
        base = datetime(2026, 6, 27, 2, 7, 15)      # sábado, fuera de horario
        ds = {"archivos": [{"timestamp": base, "username": "u",
                            "file_name": "x.csv", "classification": "confidential",
                            "action": "download", "es_confidencial": True,
                            "es_descarga": True}]}
        cfg = {"deteccion": {"horario_inicio": 8, "horario_fin": 20,
                             "dias_habiles": [0, 1, 2, 3, 4]}}
        a = _det.regla_fuera_de_horario(ds, cfg)[0]
        ok = (a["tecnica"] == "" and a["tactica"] == "TA0009"
              and a["tactica_nom"] == "Collection")
        (r.ok if ok else r.fallo)("Detección · R2 sin técnica afirmada",
            "táctica Collection (TA0009), sin técnica" if ok
            else f"obtenido: tecnica={a['tecnica']!r} tactica={a.get('tactica')!r}")
    except Exception as e:
        r.fallo("Detección · R2 sin técnica afirmada", f"lanzó excepción: {e}")

    # B.03 — Inicio, duración y fin de cada incidente se miden desde el mismo
    #        momento. Con dos anclas distintas, inicio + duración no daba fin
    #        y el lector no podía rehacer la cuenta.
    try:
        import correlacion as _cor
        t0 = datetime(2026, 6, 24, 22, 10, 11)
        t1 = datetime(2026, 6, 24, 22, 14, 20)
        alertas = [
            {"timestamp": t1, "inicio_actividad": t0, "regla": "R1 — x",
             "usuario": "u", "ip_origen": "1.2.3.4", "tecnica": "T1110.001",
             "tactica": "TA0006", "tactica_nom": "Credential Access",
             "severidad": "alta", "descripcion": "d", "evidencia": []},
            {"timestamp": t1, "inicio_actividad": t1, "regla": "R3 — x",
             "usuario": "u", "ip_origen": "1.2.3.4", "tecnica": "T1078",
             "tactica": "TA0001", "tactica_nom": "Initial Access",
             "severidad": "media", "descripcion": "d", "evidencia": []},
        ]
        inc = _cor.correlacionar(alertas, {"deteccion": {"ventana_correlacion_min": 60}})[0]
        arranque = inc["inicio_actividad"]
        cuadra = arranque + timedelta(seconds=inc["duracion_real_s"]) == inc["fin"]
        (r.ok if cuadra else r.fallo)("Informe · inicio + duración = fin",
            f"{inc['duracion_real_s']} s desde el primer intento fallido" if cuadra
            else f"no cierra: {arranque} + {inc['duracion_real_s']}s ≠ {inc['fin']}")
    except Exception as e:
        r.fallo("Informe · inicio + duración = fin", f"lanzó excepción: {e}")

    # B.04 — Un incidente de una sola alerta no se describe en plural. Decir
    #        "las alertas comparten marca temporal" cuando hay una sola es un
    #        error sobre un hecho que además no ocurrió.
    try:
        import informe as _inf
        uno = _inf._duracion(0, 1)
        varias = _inf._duracion(0, 3)
        ok = ("alertas" not in uno) and ("alertas" in varias)
        (r.ok if ok else r.fallo)("Informe · concordancia en la duración",
            "distingue un evento de varios" if ok else f"obtenido: {uno!r}")
    except Exception as e:
        r.fallo("Informe · concordancia en la duración", f"lanzó excepción: {e}")

    # B.05 — La conclusión declara TODAS las severidades. Enumeraba solo las
    #        altas y omitía las críticas: quien leía únicamente el cierre se
    #        llevaba una severidad menor que la real.
    try:
        import informe as _inf
        base = datetime(2026, 6, 27, 2, 0, 0)
        def _a(sev, regla, tec, tac, tacn):
            return {"timestamp": base, "inicio_actividad": base, "regla": regla,
                    "usuario": "u", "ip_origen": "1.2.3.4", "tecnica": tec,
                    "tactica": tac, "tactica_nom": tacn, "severidad": sev,
                    "descripcion": "d", "evidencia": []}
        incs = [
            {"id": "INC-001", "severidad": "critica", "usuarios": ["u"],
             "ips": ["1.2.3.4"], "alertas": [_a("media", "R3 — x", "T1078",
                                                "TA0001", "Initial Access")]},
            {"id": "INC-002", "severidad": "alta", "usuarios": ["v"],
             "ips": ["5.6.7.8"], "alertas": [_a("alta", "R1 — x", "T1110.001",
                                                "TA0006", "Credential Access")]},
        ]
        texto = "\n".join(_inf._conclusion({"auth": [], "archivos": []},
                                           [i["alertas"][0] for i in incs],
                                           incs, None))
        ok = "1 de severidad crítica" in texto and "1 de severidad alta" in texto
        (r.ok if ok else r.fallo)("Informe · conclusión con todas las severidades",
            "declara críticas y altas" if ok else "omite alguna severidad")
    except Exception as e:
        r.fallo("Informe · conclusión con todas las severidades",
                f"lanzó excepción: {e}")

    # B.06 — Etiqueta TLP e instrucción de manejo no pueden discrepar. Ante
    #        dos reglas distintas el lector aplica la que le conviene, y la
    #        clasificación deja de restringir nada.
    try:
        import documento as _doc
        html = _doc.generar_html("## T\n\nX.", "NovaBank Corp", "A", "C", "AMBER+STRICT")
        ok = ("AMBER</strong>+STRICT" in html
              and "únicamente dentro de NovaBank Corp" in html
              and "destinatarios designados" not in html
              and "__TLP__" not in html)
        (r.ok if ok else r.fallo)("Documento · etiqueta y manejo TLP coinciden",
            "AMBER+STRICT con su instrucción" if ok else "etiqueta e instrucción no coinciden")
    except Exception as e:
        r.fallo("Documento · etiqueta y manejo TLP coinciden", f"lanzó excepción: {e}")

    # B.07 — El período analizado es el de los registros, no el de las
    #        alertas. Usar el segundo para describir el primero afirmaba que
    #        los eventos estaban registrados entre dos fechas que no son las
    #        suyas, y ocultaba que los días limpios también se examinaron.
    try:
        import informe as _inf
        base = datetime(2026, 6, 27, 2, 0, 0)
        ev = lambda dia: {"timestamp": datetime(2026, 6, dia, 9, 0, 0),
                          "username": "u", "exito": True}
        ds = {"auth": [ev(22), ev(29)], "archivos": []}
        alerta = {"timestamp": base, "inicio_actividad": base, "regla": "R1 — x",
                  "usuario": "u", "ip_origen": "1.2.3.4", "tecnica": "T1110.001",
                  "tactica": "TA0006", "tactica_nom": "Credential Access",
                  "severidad": "alta", "descripcion": "d", "evidencia": []}
        incs = [{"id": "INC-001", "severidad": "alta", "usuarios": ["u"],
                 "ips": ["1.2.3.4"], "inicio": base, "fin": base,
                 "inicio_actividad": base, "alertas": [alerta], "escalada": []}]
        texto = "\n".join(_inf._resumen(ds, [alerta], incs))
        ok = ("22/06/2026" in texto and "29/06/2026" in texto
              and "Período analizado" in texto
              and "Período de la actividad detectada" in texto)
        (r.ok if ok else r.fallo)("Informe · separa período analizado de actividad",
            "declara ambos por separado" if ok else "confunde los dos períodos")
    except Exception as e:
        r.fallo("Informe · separa período analizado de actividad",
                f"lanzó excepción: {e}")


    # B.08 — La maquetación se recorre entera, no solo la generación del HTML.
    #        La clasificación viaja desde la configuración hasta el conversor
    #        a PDF, y un eslabón de esa cadena quedó sin recibirla: el HTML se
    #        producía bien y el fallo aparecía recién al convertir. Las
    #        comprobaciones que solo miraban `generar_html` no lo veían.
    try:
        import documento as _doc, tempfile as _tf
        destino = _tf.mkdtemp()
        ruta_html, ruta_pdf, detalle = _doc.guardar(
            "## Título\n\nTexto de prueba.", destino,
            organizacion="Org", analista="A", cargo="C",
            clasificacion="AMBER+STRICT")
        ok = ruta_html.exists() and ruta_html.stat().st_size > 0
        (r.ok if ok else r.fallo)("Documento · maquetación de punta a punta",
            f"HTML generado; PDF: {detalle}" if ok else "no se produjo el HTML")
    except Exception as e:
        r.fallo("Documento · maquetación de punta a punta", f"lanzó excepción: {e}")

    # B.09 — La instrucción de manejo TLP nombra la organización y excluye
    #        expresamente a terceros. «La organización del destinatario»
    #        obliga a deducir de cuál se trata, y una instrucción que hay que
    #        interpretar deja de restringir con precisión.
    try:
        import informe as _inf, documento as _doc
        texto = _inf._manejo_tlp("AMBER+STRICT", "NovaBank Corp")
        html = _doc.manejo_tlp("AMBER+STRICT", "NovaBank Corp")
        ok = all("NovaBank Corp" in x and "necesidad de conocer" in x
                 and "proveedores" in x for x in (texto, html))
        # Sin organización, la frase no puede quedar coja
        generico = _inf._manejo_tlp("AMBER+STRICT", "")
        ok = ok and "la organización del destinatario" in generico
        (r.ok if ok else r.fallo)("Documento · manejo TLP nombra la organización",
            "nombra la organización y excluye terceros" if ok
            else "la instrucción de manejo quedó incompleta")
    except Exception as e:
        r.fallo("Documento · manejo TLP nombra la organización",
                f"lanzó excepción: {e}")

    # B.10 — La palabra AMBER va destacada en la etiqueta, y solo cuando
    #        corresponde: en CLEAR o RED no hay nada que resaltar.
    try:
        import informe as _inf, documento as _doc
        ok = (_inf._tlp_resaltado("AMBER+STRICT") == "TLP:**AMBER**+STRICT"
              and _inf._tlp_resaltado("RED") == "TLP:RED"
              and "<strong>AMBER</strong>" in _doc.etiqueta_tlp("AMBER+STRICT")
              and "<strong>" not in _doc.etiqueta_tlp("CLEAR"))
        (r.ok if ok else r.fallo)("Documento · AMBER destacado en la etiqueta",
            "resaltado solo donde corresponde" if ok else "el resalte no se aplica bien")
    except Exception as e:
        r.fallo("Documento · AMBER destacado en la etiqueta", f"lanzó excepción: {e}")

    # B.11 — El anexo C separa indicadores de artefactos. Un indicador
    #        describe infraestructura externa y sirve compartirlo; un
    #        artefacto es propio de la organización y difundirlo expone.
    try:
        import informe as _inf
        base = datetime(2026, 6, 27, 2, 7, 15)
        alertas = [
            {"timestamp": base, "inicio_actividad": base, "regla": "R3 — x",
             "usuario": "jperez", "ip_origen": "203.0.113.77", "tecnica": "T1078",
             "tactica": "TA0001", "tactica_nom": "Initial Access",
             "severidad": "media", "descripcion": "Acceso exitoso", "evidencia": []},
            {"timestamp": base, "inicio_actividad": base, "regla": "R2 — x",
             "usuario": "jperez", "ip_origen": None, "tecnica": "",
             "tactica": "TA0009", "tactica_nom": "Collection",
             "severidad": "alta", "evidencia": [],
             "descripcion": "Descarga del archivo confidencial 'datos.csv' por 'jperez'"},
        ]
        texto = "\n".join(_inf._iocs(alertas, [], None, "NovaBank Corp"))
        ok = ("Indicadores de compromiso y artefactos" in texto
              and "| Clasificación | Tipo | Valor | Contexto |" in texto
              and "| IOC | Dirección IP |" in texto
              and "| Artefacto | Cuenta comprometida |" in texto
              and "| Artefacto | Archivo alcanzado |" in texto
              # La advertencia al pie repite la restricción de la portada en
              # lugar de enunciar una propia. Dos reglas distintas sobre lo
              # mismo, en un mismo documento, no restringen nada.
              and "únicamente dentro de NovaBank Corp" in texto
              and "destinatarios designados" not in texto)
        (r.ok if ok else r.fallo)("Informe · anexo C separa IOC de artefacto",
            "IP como IOC; cuenta y archivo como artefacto" if ok
            else "la clasificación o la advertencia no coinciden")
    except Exception as e:
        r.fallo("Informe · anexo C separa IOC de artefacto", f"lanzó excepción: {e}")

    # B.12 — La regla YARA-L toma sus umbrales de la configuración, no los
    #        lleva escritos. Si la aplicación se configura con 4 fallos y la
    #        regla sigue diciendo 5, el informe afirma que la regla desplegada
    #        reproduce esta detección y es falso.
    try:
        import yaral as _y
        base = datetime(2026, 6, 24, 22, 14, 20)
        alertas = [{"timestamp": base, "inicio_actividad": base,
                    "regla": "R1 — Fuerza bruta con acceso exitoso",
                    "usuario": "u", "ip_origen": "1.2.3.4", "tecnica": "T1110.001",
                    "tactica": "TA0006", "tactica_nom": "Credential Access",
                    "severidad": "alta", "descripcion": "d", "evidencia": []}]
        cfg_a = {"deteccion": {"fuerza_bruta_min_fallos": 5,
                               "fuerza_bruta_ventana_min": 10},
                 "analista": "A", "cargo_analista": "C",
                 "identificador_informe": "IR-1", "zona_horaria_nombre": "VET"}
        cfg_b = dict(cfg_a, deteccion={"fuerza_bruta_min_fallos": 4,
                                       "fuerza_bruta_ventana_min": 15})
        ra = _y.generar_r1(cfg_a, alertas)
        rb = _y.generar_r1(cfg_b, alertas)
        ok = ("#fallo >= 5" in ra and "over 10m" in ra
              and "#fallo >= 4" in rb and "over 15m" in rb)
        (r.ok if ok else r.fallo)("YARA-L · umbrales desde la configuración",
            "la regla sigue al config, no al revés" if ok
            else "los umbrales están escritos en el código")
    except Exception as e:
        r.fallo("YARA-L · umbrales desde la configuración", f"lanzó excepción: {e}")

    # B.13 — La regla tiene las cinco secciones que el lenguaje exige, en
    #        orden, y la comparación temporal que impone que los fallos
    #        precedan al éxito. Sin esa línea la ventana agrupa pero no
    #        ordena, y un acceso correcto seguido de errores de tipeo
    #        dispararía la detección.
    try:
        import yaral as _y
        base = datetime(2026, 6, 24, 22, 14, 20)
        alertas = [{"timestamp": base, "inicio_actividad": base,
                    "regla": "R1 — Fuerza bruta con acceso exitoso",
                    "usuario": "u", "ip_origen": "1.2.3.4", "tecnica": "T1110.001",
                    "tactica": "TA0006", "tactica_nom": "Credential Access",
                    "severidad": "alta", "descripcion": "d", "evidencia": []}]
        cfg_r = {"deteccion": {"fuerza_bruta_min_fallos": 5,
                               "fuerza_bruta_ventana_min": 10},
                 "analista": "A", "cargo_analista": "C",
                 "identificador_informe": "IR-1", "zona_horaria_nombre": "VET"}
        texto = _y.generar_r1(cfg_r, alertas)
        posiciones = [texto.find(s) for s in
                      ("  meta:", "  events:", "  match:", "  outcome:", "  condition:")]
        en_orden = all(p > 0 for p in posiciones) and posiciones == sorted(posiciones)
        ok = (en_orden
              and "$fallo.metadata.event_timestamp.seconds <= "
                  "$exito.metadata.event_timestamp.seconds" in texto
              and 'security_result.action = "BLOCK"' in texto
              and 'security_result.action = "ALLOW"' in texto
              and texto.count("{") == texto.count("}"))
        (r.ok if ok else r.fallo)("YARA-L · estructura y orden de los eventos",
            "cinco secciones en orden, fallos antes del éxito" if ok
            else "la regla no cumple la estructura del lenguaje")
    except Exception as e:
        r.fallo("YARA-L · estructura y orden de los eventos", f"lanzó excepción: {e}")

    # B.14 — Sin alertas de R1 no se ofrece la regla. Generarla igual daría
    #        un archivo que el informe no puede respaldar con evidencia.
    try:
        import yaral as _y
        con = [{"regla": "R1 — Fuerza bruta con acceso exitoso"}]
        sin = [{"regla": "R3 — Acceso exitoso desde origen no habitual"}]
        ok = _y.hay_evidencia(con) and not _y.hay_evidencia(sin) and not _y.hay_evidencia([])
        (r.ok if ok else r.fallo)("YARA-L · solo se ofrece con evidencia",
            "requiere alertas de R1" if ok else "se ofrecería sin respaldo")
    except Exception as e:
        r.fallo("YARA-L · solo se ofrece con evidencia", f"lanzó excepción: {e}")

    # B.15 — El nombre del archivo es utilizable como nombre de archivo. Un
    #        título con barra crea un directorio o falla, según el sistema.
    try:
        import yaral as _y
        nombre = _y.ARCHIVO_R1
        prohibidos = set('/\\:*?"<>| ')
        ok = (not (set(nombre) & prohibidos) and nombre.endswith(".yaral")
              and nombre.isascii())
        (r.ok if ok else r.fallo)("YARA-L · nombre de archivo portable",
            nombre if ok else f"nombre no portable: {nombre}")
    except Exception as e:
        r.fallo("YARA-L · nombre de archivo portable", f"lanzó excepción: {e}")

    # B.16 — El informe declara la regla entre las acciones de la herramienta
    #        —que son verificables— y no entre las del analista.
    try:
        import informe as _inf, yaral as _y
        base = datetime(2026, 6, 24, 22, 14, 20)
        alertas = [{"timestamp": base, "inicio_actividad": base,
                    "regla": "R1 — Fuerza bruta con acceso exitoso",
                    "usuario": "u", "ip_origen": "1.2.3.4", "tecnica": "T1110.001",
                    "tactica": "TA0006", "tactica_nom": "Credential Access",
                    "severidad": "alta", "descripcion": "d", "evidencia": []}]
        cfg_i = {"deteccion": {"fuerza_bruta_min_fallos": 5,
                               "fuerza_bruta_ventana_min": 10,
                               "ventana_correlacion_min": 60}}
        ds = {"auth": [], "archivos": []}
        con = "\n".join(_inf._acciones_del_analisis(ds, alertas, [], None, cfg_i,
                                                    _y.resumen(alertas)))
        sin = "\n".join(_inf._acciones_del_analisis(ds, alertas, [], None, cfg_i, None))
        ok = ("Detection Engineering" in con and _y.ARCHIVO_R1 in con
              and "Detection Engineering" not in sin)
        (r.ok if ok else r.fallo)("Informe · declara la regla donde corresponde",
            "entre las acciones de la herramienta; se omite si no se generó" if ok
            else "la sección no aparece o aparece cuando no debe")
    except Exception as e:
        r.fallo("Informe · declara la regla donde corresponde", f"lanzó excepción: {e}")

    # B.17 — El encabezado muestra la fecha del día, no la de la versión, y
    #        la calcula en la zona declarada. Con la hora del equipo a secas,
    #        ejecutar desde otro huso haría que la pantalla diga un día y el
    #        informe otro, sin forma de saber cuál rige.
    try:
        import soc as _soc
        from datetime import datetime, timedelta, timezone
        previo = _soc.estado.get("config")
        _soc.estado["config"] = {"zona_horaria_utc": -4.0}
        hoy_vet = _soc.estado and _soc._fecha_de_hoy()
        esperado = f"{datetime.now(timezone(timedelta(hours=-4))):%d-%m-%Y}"
        # Sin configuración cargada tiene que seguir funcionando
        _soc.estado["config"] = None
        hoy_sin_cfg = _soc._fecha_de_hoy()
        _soc.estado["config"] = previo

        formato_ok = (len(hoy_vet) == 10 and hoy_vet[2] == "-" and hoy_vet[5] == "-")
        ok = hoy_vet == esperado and formato_ok and len(hoy_sin_cfg) == 10
        (r.ok if ok else r.fallo)("Interfaz · fecha del día en el encabezado",
            f"{hoy_vet}, en la zona declarada" if ok
            else f"obtenido: {hoy_vet}, esperado {esperado}")
    except Exception as e:
        r.fallo("Interfaz · fecha del día en el encabezado", f"lanzó excepción: {e}")

    # B.18 — El cuerpo del envío es el que espera cada destino. Slack y
    #        Discord usan claves distintas: mandarle a uno el cuerpo del otro
    #        no llega, y no da error visible.
    try:
        import notificacion as _n
        base = datetime(2026, 6, 27, 2, 9, 3)
        alertas = [{"timestamp": base, "severidad": "alta", "regla": "R1 — x",
                    "usuario": "jperez", "ip_origen": "203.0.113.77",
                    "tecnica": "T1110.001", "tactica": "TA0006",
                    "descripcion": "d"}]
        cfg_n = {"identificador_informe": "IR-1", "organizacion": "Org",
                 "zona_horaria_nombre": "VET"}
        slack = _n.componer_cuerpo(alertas, cfg_n,
                                   "https://hooks.slack.com/services/T/B/x")
        disc = _n.componer_cuerpo(alertas, cfg_n,
                                  "https://discord.com/api/webhooks/1/a")
        gen = _n.componer_cuerpo(alertas, cfg_n, "https://siem.interno/ingest")
        ok = (set(slack) == {"text"} and set(disc) == {"content"}
              and "alertas" in gen and gen["total_alertas_altas"] == 1)
        (r.ok if ok else r.fallo)("Webhook · cuerpo según el destino",
            "text en Slack, content en Discord, JSON en propio" if ok
            else f"obtenido: slack={set(slack)} discord={set(disc)}")
    except Exception as e:
        r.fallo("Webhook · cuerpo según el destino", f"lanzó excepción: {e}")

    # B.19 — Discord rechaza el cuerpo entero si supera los 2000 caracteres:
    #        no trunca, no llega nada. El recorte tiene que hacerlo la
    #        aplicación antes de enviar.
    try:
        import notificacion as _n
        base = datetime(2026, 6, 27, 2, 0, 0)
        muchas = [{"timestamp": base, "severidad": "alta",
                   "regla": "R1 — regla de nombre largo",
                   "usuario": f"usuario_de_prueba_{i:03d}",
                   "ip_origen": "203.0.113.77", "descripcion": "d"}
                  for i in range(200)]
        cuerpo = _n.componer_cuerpo(muchas, {"identificador_informe": "IR-1"},
                                    "https://discord.com/api/webhooks/1/a")
        ok = len(cuerpo["content"]) <= _n.LIMITE_DISCORD
        (r.ok if ok else r.fallo)("Webhook · respeta el límite de Discord",
            f"{len(cuerpo['content'])} de {_n.LIMITE_DISCORD} caracteres" if ok
            else f"excede: {len(cuerpo['content'])} caracteres")
    except Exception as e:
        r.fallo("Webhook · respeta el límite de Discord", f"lanzó excepción: {e}")

    # B.20 — Un fallo de envío no interrumpe nada y no se declara como aviso.
    #        Si el equipo no lo recibió, el informe no puede decir que se avisó.
    try:
        import notificacion as _n
        base = datetime(2026, 6, 27, 2, 9, 3)
        alertas = [{"timestamp": base, "severidad": "alta", "regla": "R1 — x",
                    "usuario": "u", "ip_origen": "1.2.3.4", "descripcion": "d"}]
        cfg_n = {"identificador_informe": "IR-1"}
        url = "https://hooks.slack.com/services/T/B/x"

        def rompe(u, cuerpo):
            raise ConnectionError("red caída")

        fallo = _n.enviar(alertas, cfg_n, url, emisor=rompe)
        bien = _n.enviar(alertas, cfg_n, url, emisor=lambda u, c: 200)
        rechazo = _n.enviar(alertas, cfg_n, url, emisor=lambda u, c: 404)

        ok = (not fallo["enviado"] and "red caída" in fallo["error"]
              and bien["enviado"] and rechazo["enviado"] is False
              and _n.resumen_para_informe(fallo) is None
              and _n.resumen_para_informe(rechazo) is None
              and _n.resumen_para_informe(bien) is not None)
        (r.ok if ok else r.fallo)("Webhook · el fallo no rompe ni se declara",
            "captura el error y solo declara lo enviado" if ok
            else "un envío fallido se propaga o se declara")
    except Exception as e:
        r.fallo("Webhook · el fallo no rompe ni se declara", f"lanzó excepción: {e}")

    # B.21 — Se reconocen los servicios públicos de captura, para avisar antes
    #        de mandarles nada: no autentican a quien lee.
    try:
        import notificacion as _n
        publicos = ["https://webhook.site/1a2b", "https://x.requestbin.com/y",
                    "https://eo123.pipedream.net"]
        privados = ["https://hooks.slack.com/services/T/B/x",
                    "https://siem.novabank.com/ingest"]
        ok = (all(_n.es_publico_de_prueba(u) for u in publicos)
              and not any(_n.es_publico_de_prueba(u) for u in privados))
        (r.ok if ok else r.fallo)("Webhook · reconoce endpoints públicos",
            "avisa antes de enviar a un servicio de pruebas" if ok
            else "no distingue público de corporativo")
    except Exception as e:
        r.fallo("Webhook · reconoce endpoints públicos", f"lanzó excepción: {e}")

    # B.22 — La URL es una credencial: vive con las claves de API y se muestra
    #        enmascarada, nunca entera en pantalla.
    try:
        import credenciales as _c, notificacion as _n
        registrada = any(k["variable"] == "WEBHOOK_URL" for k in _c.CLAVES)
        url = "https://hooks.slack.com/services/T0000/B0000/abcdefghijklmnop"
        oculta = _n.enmascarar(url)
        ok = (registrada and "abcdefghij" not in oculta
              and "hooks.slack.com" in oculta)
        (r.ok if ok else r.fallo)("Webhook · la URL se trata como credencial",
            "guardada con las claves y enmascarada al mostrarla" if ok
            else "la URL se expone o no está registrada")
    except Exception as e:
        r.fallo("Webhook · la URL se trata como credencial", f"lanzó excepción: {e}")

    # B.23 — La marca de generación del aviso se calcula en la zona declarada.
    #        La primera versión usaba la hora del equipo: ejecutando desde otro
    #        huso, el mismo JSON declaraba una zona y estampaba otra, y quien
    #        lo recibía no tenía cómo saber cuál regía.
    try:
        import notificacion as _n
        base = datetime(2026, 6, 27, 2, 9, 3)
        alertas = [{"timestamp": base, "severidad": "alta", "regla": "R1 — x",
                    "usuario": "u", "ip_origen": "1.2.3.4", "descripcion": "d"}]
        for horas, sufijo, nombre in ((-4.0, "-04:00", "VET"),
                                      (2.0, "+02:00", "CEST")):
            cfg_z = {"zona_horaria_utc": horas, "zona_horaria_nombre": nombre,
                     "identificador_informe": "IR-1"}
            cuerpo = _n.componer_cuerpo(alertas, cfg_z, "https://propio/hook")
            if not (cuerpo["generado"].endswith(sufijo)
                    and cuerpo["zona_horaria"] == nombre):
                raise AssertionError(f"{cuerpo['generado']} no termina en {sufijo}")
        r.ok("Webhook · la marca usa la zona declarada",
             "el desplazamiento coincide con la zona del mensaje")
    except Exception as e:
        r.fallo("Webhook · la marca usa la zona declarada", f"{e}")

    # B.24 — La edición de la whitelist conserva la descripción de cada
    #        elemento. Sin ella, un rango es un número: con ella se puede
    #        decidir seis meses después si todavía corresponde.
    try:
        import whitelist as _w, tempfile as _tf
        carpeta = _tf.mkdtemp()
        original = {
            "rangos_ip_confiables": [("10.10.0.0/16", "Red interna de oficinas")],
            "cuentas_de_servicio":  [("admin_svc", "Respaldo nocturno")],
            "dominios_confiables":  [],
        }
        _w.guardar(original, carpeta)
        releido = _w.leer(carpeta)
        ok = (releido["rangos_ip_confiables"] == original["rangos_ip_confiables"]
              and releido["cuentas_de_servicio"] == original["cuentas_de_servicio"])
        # Y el archivo escrito tiene que seguir siendo legible por la ingesta
        import ingesta as _ing
        wl = _ing.leer_whitelist(_w.ruta(carpeta))
        ok = ok and str(wl["redes"][0]) == "10.10.0.0/16" \
             and wl["cuentas_servicio"] == ["admin_svc"]
        (r.ok if ok else r.fallo)("Whitelist · guarda y relee sin perder nada",
            "conserva descripciones y la ingesta lo lee" if ok
            else f"obtenido: {releido}")
    except Exception as e:
        r.fallo("Whitelist · guarda y relee sin perder nada", f"lanzó excepción: {e}")

    # B.25 — Un rango demasiado amplio no da error: da silencio. Agregar
    #        0.0.0.0/0 desactiva la regla de origen no habitual entera y la
    #        aplicación seguiría informando cero alertas como si todo
    #        estuviera bien. Tiene que advertirse antes de aceptarlo.
    try:
        import whitelist as _w
        ok = (_w.advertencia_rango("0.0.0.0/0")
              and _w.advertencia_rango("8.0.0.0/8")
              and not _w.advertencia_rango("10.10.0.0/16")
              and not _w.advertencia_rango("198.51.100.0/24"))
        (r.ok if ok else r.fallo)("Whitelist · advierte sobre rangos amplios",
            "avisa en 0.0.0.0/0 y /8, calla en /16 privado" if ok
            else "la advertencia no distingue")
    except Exception as e:
        r.fallo("Whitelist · advierte sobre rangos amplios", f"lanzó excepción: {e}")

    # B.26 — Lo que se escribe se valida antes de guardarse. Un CIDR mal
    #        tipeado que llegue al archivo rompe la carga del dataset entera.
    try:
        import whitelist as _w
        validos = ["10.10.0.0/16", "203.0.113.5", "2001:db8::/32"]
        invalidos = ["", "no-es-ip", "10.10.0.0/99", "999.1.1.1"]
        ok = (all(_w.validar_rango(v)[0] for v in validos)
              and not any(_w.validar_rango(v)[0] for v in invalidos)
              and _w.normalizar_rango("10.10.5.14/16") == "10.10.0.0/16"
              and _w.validar_cuenta("admin_svc")[0]
              and not _w.validar_cuenta("con espacios")[0])
        (r.ok if ok else r.fallo)("Whitelist · valida antes de guardar",
            "rechaza CIDR inválidos y normaliza" if ok
            else "acepta valores que romperían la ingesta")
    except Exception as e:
        r.fallo("Whitelist · valida antes de guardar", f"lanzó excepción: {e}")

    # B.27 — R2 excluye las cuentas de servicio. Una cuenta automatizada de
    #        respaldo tocando archivos confidenciales de madrugada es el falso
    #        positivo que la whitelist existe para evitar: ese ES su horario.
    try:
        import deteccion as _det
        cfg_w = {"deteccion": {"horario_inicio": 8, "horario_fin": 20,
                               "dias_habiles": [0, 1, 2, 3, 4],
                               "excluir_cuentas_servicio": True}}
        def _ds(usuario):
            return {"archivos": [{"timestamp": datetime(2026, 6, 27, 3, 0),
                                  "username": usuario, "file_name": "x.csv",
                                  "classification": "confidential",
                                  "action": "download", "es_confidencial": True,
                                  "es_descarga": True}],
                    "whitelist": {"cuentas_servicio": ["admin_svc"]}}
        cfg_off = {"deteccion": dict(cfg_w["deteccion"],
                                     excluir_cuentas_servicio=False)}
        ok = (len(_det.regla_fuera_de_horario(_ds("jperez"), cfg_w)) == 1
              and len(_det.regla_fuera_de_horario(_ds("admin_svc"), cfg_w)) == 0
              and len(_det.regla_fuera_de_horario(_ds("admin_svc"), cfg_off)) == 1)
        (r.ok if ok else r.fallo)("Whitelist · R2 excluye cuentas de servicio",
            "excluye solo si el interruptor está activado" if ok
            else "la exclusión no aplica o aplica de más")
    except Exception as e:
        r.fallo("Whitelist · R2 excluye cuentas de servicio", f"lanzó excepción: {e}")

    # B.28 — El impacto estimado tiene que coincidir con el real. No se
    #        compara contra un número escrito a mano: se agrega el rango a la
    #        whitelist, se vuelve a detectar, y se cuenta la diferencia.
    #
    #        La primera versión contaba toda alerta con esa dirección de
    #        origen y prometía de más: anunciaba dos alertas evitadas y
    #        desaparecía una, porque R1 no consulta la whitelist. Un número
    #        que promete algo que no ocurre es peor que ninguno.
    try:
        import whitelist as _w, deteccion as _det, ipaddress as _ip
        base = datetime(2026, 6, 24, 22, 14, 20)
        auth = ([{"timestamp": datetime(2026, 6, 24, 22, 10 + i, 0),
                  "username": "u", "source_ip": "203.0.113.9",
                  "result": "login_failed", "exito": False} for i in range(5)]
                + [{"timestamp": base, "username": "u",
                    "source_ip": "203.0.113.9",
                    "result": "login_success", "exito": True}])
        cfg_i = {"deteccion": {"fuerza_bruta_min_fallos": 5,
                               "fuerza_bruta_ventana_min": 10,
                               "horario_inicio": 8, "horario_fin": 20,
                               "dias_habiles": [0, 1, 2, 3, 4],
                               "excluir_cuentas_servicio": True}}

        def _ds(redes):
            return {"auth": auth, "archivos": [],
                    "whitelist": {"redes": redes, "cuentas_servicio": []}}

        antes = _det.ejecutar_todas(_ds([]), cfg_i)
        estimado = _w.alertas_que_evitaria("203.0.113.0/24",
                                           "rangos_ip_confiables", antes)
        despues = _det.ejecutar_todas(
            _ds([_ip.ip_network("203.0.113.0/24")]), cfg_i)
        real = len(antes) - len(despues)

        ok = estimado == real and real > 0
        (r.ok if ok else r.fallo)("Whitelist · el impacto estimado es el real",
            f"estimado {estimado}, real {real}" if ok
            else f"estimado {estimado} pero desaparecen {real}")
    except Exception as e:
        r.fallo("Whitelist · el impacto estimado es el real", f"lanzó excepción: {e}")


# ======================================================================
#  EJECUCIÓN Y PRESENTACIÓN
# ======================================================================
def ejecutar(carpeta_datos: str = "data") -> Resultado:
    r = Resultado()
    probar_entorno(r)
    probar_credenciales_presentes(r)
    probar_archivos(r, carpeta_datos)
    cfg = probar_configuracion(r)
    probar_ingesta(r, carpeta_datos)
    probar_logica_reglas(r)
    probar_consistencia_informe(r)
    return r


def informe(r: Resultado) -> str:
    lineas = ["", "  VERIFICACIÓN DE LA INSTALACIÓN", "  " + "─" * 58, ""]

    for nombre, estado, detalle in r.pruebas:
        marca = {"OK": "  [ OK ]", "FALLO": "  [FALLO]", "AVISO": "  [AVISO]"}[estado]
        lineas.append(f"{marca}  {nombre:<34} {detalle}")

    c = r.conteo
    lineas += ["", "  " + "─" * 58]
    lineas.append(f"  {c['OK']} correctas · {c['FALLO']} fallidas · {c['AVISO']} avisos")
    lineas.append("")

    if r.hay_fallos:
        lineas += [
            "  HAY PROBLEMAS QUE RESOLVER.",
            "  Revisá las líneas marcadas con [FALLO]: cada una indica qué falta.",
            "",
        ]
    else:
        lineas += [
            "  Todo en orden. La aplicación está lista para usarse.",
            "",
        ]
    return "\n".join(lineas)


if __name__ == "__main__":
    resultado = ejecutar()
    print(informe(resultado))
    sys.exit(1 if resultado.hay_fallos else 0)
