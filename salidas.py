"""
salidas.py — Persistencia de alertas
=====================================

Guarda las alertas generadas en archivos, para que puedan consultarse después
sin volver a ejecutar el análisis y para que otras herramientas las consuman.

DOS FORMATOS, DOS PROPÓSITOS

  JSON  Formato principal. Conserva la estructura completa, incluida la lista
        de eventos de evidencia de cada alerta. Es lo que leen las etapas
        posteriores de la aplicación y lo que ingesta un SIEM sin conversión.

  CSV   Formato secundario. Una fila por alerta, sin la evidencia detallada.
        Sirve para abrir en una planilla de cálculo y compartir con quien
        no va a leer un JSON.
"""

from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path


def _preparar_carpeta(carpeta: str) -> Path:
    """Crea la carpeta de salida si no existe."""
    ruta = Path(carpeta)
    ruta.mkdir(parents=True, exist_ok=True)
    return ruta


def _alerta_a_diccionario(alerta: dict) -> dict:
    """Convierte una alerta a un diccionario apto para JSON.

    El único ajuste necesario es la fecha: JSON no tiene tipo fecha, así que
    la escribimos en formato ISO 8601, que es estándar y ordenable.
    """
    return {
        "timestamp":   alerta["timestamp"].isoformat(sep=" "),
        "regla":       alerta["regla"],
        "usuario":     alerta["usuario"],
        "ip_origen":   alerta["ip_origen"],
        "tecnica":     alerta["tecnica"],
        "tecnica_nom": alerta["tecnica_nom"],
        "tactica":     alerta.get("tactica", ""),
        "tactica_nom": alerta.get("tactica_nom", ""),
        "severidad":   alerta["severidad"],
        "descripcion": alerta["descripcion"],
        "evidencia":   alerta["evidencia"],
    }


def guardar_json(alertas: list, carpeta: str = "output") -> Path:
    """Escribe todas las alertas en un archivo JSON.

    Además de las alertas, se guarda un bloque de metadatos con la fecha de
    generación y los totales, para que el archivo se explique solo.
    """
    ruta = _preparar_carpeta(carpeta) / "alertas.json"

    conteo = {"alta": 0, "media": 0, "baja": 0}
    for a in alertas:
        conteo[a["severidad"]] += 1

    documento = {
        "generado": datetime.now().isoformat(sep=" ", timespec="seconds"),
        "total_alertas": len(alertas),
        "por_severidad": conteo,
        "usuarios_afectados": sorted({a["usuario"] for a in alertas}),
        "tecnicas_attack": sorted({a["tecnica"] for a in alertas if a.get("tecnica")}),
        "tacticas_attack": sorted({a.get("tactica", "") for a in alertas if a.get("tactica")}),
        "alertas": [_alerta_a_diccionario(a) for a in alertas],
    }

    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(documento, f, indent=2, ensure_ascii=False)

    return ruta


def guardar_csv(alertas: list, carpeta: str = "output") -> Path:
    """Escribe las alertas en CSV, una fila por alerta.

    La evidencia detallada no entra: en una planilla resulta ilegible.
    Para el detalle completo está el JSON.
    """
    ruta = _preparar_carpeta(carpeta) / "alertas.csv"

    columnas = ["timestamp", "severidad", "regla", "usuario",
                "ip_origen", "tactica", "tecnica", "tecnica_nom", "descripcion"]

    with open(ruta, "w", encoding="utf-8", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=columnas)
        escritor.writeheader()
        for a in alertas:
            escritor.writerow({
                "timestamp":   f"{a['timestamp']:%Y-%m-%d %H:%M:%S}",
                "severidad":   a["severidad"],
                "regla":       a["regla"],
                "usuario":     a["usuario"],
                "ip_origen":   a["ip_origen"] or "",
                "tactica":     a.get("tactica", ""),
                "tecnica":     a["tecnica"],
                "tecnica_nom": a["tecnica_nom"],
                "descripcion": a["descripcion"],
            })

    return ruta


def guardar_incidentes(incidentes: list, carpeta: str = "output") -> Path:
    """Escribe los incidentes correlacionados en un archivo JSON."""
    ruta = _preparar_carpeta(carpeta) / "incidentes.json"

    documento = {
        "generado": datetime.now().isoformat(sep=" ", timespec="seconds"),
        "total_incidentes": len(incidentes),
        "incidentes": [{
            "id":          inc["id"],
            "inicio":      inc["inicio"].isoformat(sep=" "),
            "fin":         inc["fin"].isoformat(sep=" "),
            "duracion_s":  inc["duracion_s"],
            "severidad":   inc["severidad"],
            "usuarios":    inc["usuarios"],
            "ips":         inc["ips"],
            "tecnicas":    inc["tecnicas"],
            "reglas":      inc["reglas"],
            "n_alertas":   inc["n_alertas"],
            "descripcion": inc["descripcion"],
            "alertas":     [_alerta_a_diccionario(a) for a in inc["alertas"]],
        } for inc in incidentes],
    }

    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(documento, f, indent=2, ensure_ascii=False)

    return ruta


def cargar_json(carpeta: str = "output") -> list:
    """Vuelve a leer las alertas guardadas previamente.

    Permite retomar el trabajo sin repetir el análisis. Las fechas se
    reconvierten a objetos de fecha para que el resto de la aplicación las
    trate igual que si vinieran del análisis.
    """
    ruta = Path(carpeta) / "alertas.json"
    if not ruta.exists():
        return []

    with open(ruta, encoding="utf-8") as f:
        documento = json.load(f)

    alertas = []
    for a in documento.get("alertas", []):
        copia = dict(a)
        copia["timestamp"] = datetime.strptime(a["timestamp"], "%Y-%m-%d %H:%M:%S")
        alertas.append(copia)

    return alertas


def resumir(rutas: list) -> str:
    """Mensaje de confirmación con las rutas absolutas de lo guardado."""
    lineas = ["", "  ARCHIVOS GENERADOS", "  " + "─" * 56, ""]
    for ruta in rutas:
        tam = ruta.stat().st_size
        lineas.append(f"     {ruta.name}")
        lineas.append(f"        {ruta.resolve()}")
        lineas.append(f"        {tam:,} bytes".replace(",", "."))
        lineas.append("")
    return "\n".join(lineas)

# ----------------------------------------------------------------------
# Indicadores de compromiso
#
#   Se exportan en dos formatos con propósitos distintos. El CSV es para
#   operar: se abre en una planilla y se pega en cualquier herramienta. El
#   STIX 2.1 es para compartir: es el estándar de intercambio de inteligencia
#   de amenazas, el mismo que usa el paquete de MITRE ATT&CK, y permite que
#   otro equipo lo ingiera sin transcribir nada.
#
#   Es JSON puro, así que no incorpora ninguna dependencia.
# ----------------------------------------------------------------------
def _nombre_archivo_en(descripcion: str) -> str:
    import re
    m = re.search(r"'([^']+\.[A-Za-z0-9]{1,5})'", descripcion or "")
    return m.group(1) if m else ""


def _reunir_iocs(alertas: list) -> list:
    """Devuelve [(tipo, valor, contexto)] sin repetidos."""
    vistos, salida = set(), []

    def agregar(tipo, valor, contexto):
        clave = (tipo, valor)
        if valor and clave not in vistos:
            vistos.add(clave)
            salida.append((tipo, valor, contexto))

    for a in sorted(alertas, key=lambda x: x["timestamp"]):
        agregar("ipv4-addr", a.get("ip_origen", ""), a.get("regla", "")[:2])
        agregar("user-account", a.get("usuario", ""), a.get("regla", "")[:2])
        agregar("file", _nombre_archivo_en(a.get("descripcion", "")),
                a.get("regla", "")[:2])
    return salida


def guardar_iocs_csv(alertas: list, carpeta: str = "output") -> Path:
    """Indicadores en CSV, para pegarlos en una herramienta."""
    ruta = _preparar_carpeta(carpeta) / "iocs.csv"
    with ruta.open("w", newline="", encoding="utf-8") as f:
        escritor = csv.writer(f)
        escritor.writerow(["tipo", "valor", "detectado_por"])
        for tipo, valor, contexto in _reunir_iocs(alertas):
            escritor.writerow([tipo, valor, contexto])
    return ruta


def guardar_iocs_stix(alertas: list, carpeta: str = "output",
                      identificador: str = "") -> Path:
    """Indicadores en STIX 2.1, para compartirlos con otro equipo."""
    from datetime import datetime, timezone
    import uuid as _uuid

    ahora = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    objetos = []

    for tipo, valor, _ctx in _reunir_iocs(alertas):
        if tipo == "ipv4-addr":
            patron = f"[ipv4-addr:value = '{valor}']"
        elif tipo == "user-account":
            patron = f"[user-account:account_login = '{valor}']"
        else:
            patron = f"[file:name = '{valor}']"

        objetos.append({
            "type": "indicator",
            "spec_version": "2.1",
            "id": f"indicator--{_uuid.uuid4()}",
            "created": ahora,
            "modified": ahora,
            "name": f"{tipo}: {valor}",
            "description": (f"Observado durante el incidente "
                            f"{identificador or 'analizado'}."),
            "indicator_types": ["compromised"],
            "pattern": patron,
            "pattern_type": "stix",
            "valid_from": ahora,
        })

    bundle = {"type": "bundle", "id": f"bundle--{_uuid.uuid4()}", "objects": objetos}
    ruta = _preparar_carpeta(carpeta) / "iocs.json"
    ruta.write_text(json.dumps(bundle, indent=2, ensure_ascii=False),
                    encoding="utf-8")
    return ruta
