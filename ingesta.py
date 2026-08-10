"""
ingesta.py — Lectura y validación del dataset
==============================================

Este módulo se encarga de UNA sola cosa: leer los tres archivos de entrada
y dejarlos en memoria de forma ordenada para que el resto de la aplicación
los use.

Por qué está separado del resto:
  Si la lectura falla, todo lo demás falla. Al aislarla podemos verificar
  que funciona antes de construir nada encima.

Archivos que lee:
  - auth_events.csv            -> eventos de autenticación (login)
  - file_access.json           -> eventos de acceso a archivos
  - whitelist_corporativo.yaml -> rangos de IP y cuentas confiables
"""

from __future__ import annotations

import csv
import json
import ipaddress
from datetime import datetime
from pathlib import Path

import lector_yaml


# ----------------------------------------------------------------------
# Excepción propia
# ----------------------------------------------------------------------
class ErrorDeIngesta(Exception):
    """Se lanza cuando un archivo falta, está vacío o mal formado.

    Usamos una excepción propia para poder mostrarle al usuario un mensaje
    claro en castellano, en vez del error técnico de Python.
    """
    pass


# ----------------------------------------------------------------------
# Utilidades internas
# ----------------------------------------------------------------------
def _verificar_archivo(ruta: Path, nombre_amigable: str) -> None:
    """Comprueba que el archivo exista y no esté vacío, antes de leerlo."""
    if not ruta.exists():
        raise ErrorDeIngesta(
            f"No encuentro el archivo de {nombre_amigable}.\n"
            f"   Lo busqué en: {ruta}\n"
            f"   Verificá que esté en la carpeta 'data/' y que el nombre coincida."
        )
    if ruta.stat().st_size == 0:
        raise ErrorDeIngesta(f"El archivo de {nombre_amigable} está vacío: {ruta}")


def _parsear_fecha(texto: str, contexto: str) -> datetime:
    """Convierte '2026-06-27 02:04:50' en un objeto de fecha real.

    Lo hacemos apenas leemos el archivo y no después, porque comparar fechas
    como texto da resultados incorrectos.
    """
    try:
        return datetime.strptime(texto.strip(), "%Y-%m-%d %H:%M:%S")
    except (ValueError, AttributeError):
        raise ErrorDeIngesta(
            f"Fecha con formato inválido en {contexto}: '{texto}'\n"
            f"   Formato esperado: AAAA-MM-DD HH:MM:SS"
        )


# ----------------------------------------------------------------------
# Lectura de eventos de autenticación
# ----------------------------------------------------------------------
def leer_eventos_auth(ruta: Path) -> list[dict]:
    """Lee auth_events.csv y devuelve una lista de eventos.

    Cada evento queda así:
        {
          'timestamp': datetime(2026, 6, 27, 2, 4, 50),
          'username' : 'jsmith',
          'source_ip': '203.0.113.77',
          'result'   : 'login_success',
          'exito'    : True
        }

    El campo 'exito' es un agregado nuestro: convertir el texto a verdadero/falso
    ahora nos evita repetir la misma comparación en cada regla de detección.
    """
    _verificar_archivo(ruta, "eventos de autenticación")

    columnas_esperadas = {"timestamp", "username", "source_ip", "result"}
    eventos = []

    with open(ruta, encoding="utf-8") as f:
        lector = csv.DictReader(f)

        faltantes = columnas_esperadas - set(lector.fieldnames or [])
        if faltantes:
            raise ErrorDeIngesta(
                f"Al CSV de autenticación le faltan columnas: {', '.join(sorted(faltantes))}\n"
                f"   Columnas encontradas: {', '.join(lector.fieldnames or [])}"
            )

        for numero_fila, fila in enumerate(lector, start=2):  # 2 = primera fila con datos
            if not any(fila.values()):
                continue  # saltamos filas en blanco

            eventos.append({
                "timestamp": _parsear_fecha(fila["timestamp"], f"auth_events.csv fila {numero_fila}"),
                "username":  fila["username"].strip(),
                "source_ip": fila["source_ip"].strip(),
                "result":    fila["result"].strip(),
                "exito":     fila["result"].strip() == "login_success",
            })

    if not eventos:
        raise ErrorDeIngesta("El CSV de autenticación no contiene ningún evento.")

    eventos.sort(key=lambda e: e["timestamp"])
    return eventos


# ----------------------------------------------------------------------
# Lectura de eventos de acceso a archivos
# ----------------------------------------------------------------------
def leer_eventos_archivos(ruta: Path) -> list[dict]:
    """Lee file_access.json y devuelve una lista de eventos.

    Agregamos dos campos calculados:
      'es_confidencial' -> True si classification == 'confidential'
      'es_descarga'     -> True si action == 'download'

    Mismo criterio que arriba: calcularlo una vez acá en lugar de repetirlo
    en cada regla.
    """
    _verificar_archivo(ruta, "acceso a archivos")

    try:
        with open(ruta, encoding="utf-8") as f:
            crudo = json.load(f)
    except json.JSONDecodeError as e:
        raise ErrorDeIngesta(
            f"El JSON de acceso a archivos está mal formado.\n"
            f"   Detalle: {e}"
        )

    if not isinstance(crudo, list):
        raise ErrorDeIngesta(
            "Esperaba una lista de eventos en el JSON y encontré otra cosa."
        )

    campos_esperados = {"timestamp", "username", "file_name", "classification", "action"}
    eventos = []

    for i, registro in enumerate(crudo, start=1):
        faltantes = campos_esperados - set(registro.keys())
        if faltantes:
            raise ErrorDeIngesta(
                f"Al registro #{i} del JSON le faltan campos: {', '.join(sorted(faltantes))}"
            )

        eventos.append({
            "timestamp":       _parsear_fecha(registro["timestamp"], f"file_access.json registro {i}"),
            "username":        registro["username"].strip(),
            "file_name":       registro["file_name"].strip(),
            "classification":  registro["classification"].strip(),
            "action":          registro["action"].strip(),
            "es_confidencial": registro["classification"].strip() == "confidential",
            "es_descarga":     registro["action"].strip() == "download",
        })

    if not eventos:
        raise ErrorDeIngesta("El JSON de acceso a archivos no contiene ningún evento.")

    eventos.sort(key=lambda e: e["timestamp"])
    return eventos


# ----------------------------------------------------------------------
# Lectura de la whitelist
# ----------------------------------------------------------------------
def leer_whitelist(ruta: Path) -> dict:
    """Lee whitelist_corporativo.yaml.

    Devuelve:
        {
          'redes':             [IPv4Network('10.10.0.0/16'), ...],
          'dominios':          ['ejemplo.com', 'otro.com'],
          'cuentas_servicio':  ['admin_svc']
        }

    Los rangos se convierten a objetos de red de Python. Eso permite preguntar
    después "¿esta IP está adentro de este rango?" sin comparar texto, que es
    justamente donde se cometen los errores.
    """
    _verificar_archivo(ruta, "whitelist corporativa")

    try:
        crudo = lector_yaml.cargar(ruta.read_text(encoding="utf-8")) or {}
    except lector_yaml.ErrorYAML as e:
        raise ErrorDeIngesta(f"El YAML de whitelist está mal formado.\n   Detalle: {e}")

    redes = []
    for texto in crudo.get("rangos_ip_confiables", []) or []:
        # El YAML trae comentarios al final de la línea; nos quedamos con el rango
        limpio = str(texto).split("#")[0].strip()
        try:
            redes.append(ipaddress.ip_network(limpio, strict=False))
        except ValueError:
            raise ErrorDeIngesta(f"Rango de IP inválido en la whitelist: '{limpio}'")

    return {
        "redes":            redes,
        "dominios":         [str(d).strip() for d in (crudo.get("dominios_confiables") or [])],
        "cuentas_servicio": [str(c).strip() for c in (crudo.get("cuentas_de_servicio") or [])],
    }


# ----------------------------------------------------------------------
# Función principal del módulo
# ----------------------------------------------------------------------
def cargar_dataset(carpeta_datos: str = "data") -> dict:
    """Carga los tres archivos de una vez.

    Es la única función que el resto de la aplicación necesita llamar.
    Devuelve un diccionario con todo adentro.
    """
    base = Path(carpeta_datos)

    return {
        "auth":      leer_eventos_auth(base / "auth_events.csv"),
        "archivos":  leer_eventos_archivos(base / "file_access.json"),
        "whitelist": leer_whitelist(base / "whitelist_corporativo.yaml"),
    }


# ----------------------------------------------------------------------
# Resumen para mostrar por pantalla
# ----------------------------------------------------------------------
def resumir(dataset: dict) -> str:
    """Arma un resumen legible de lo que se cargó, para confirmar visualmente
    que la lectura fue correcta."""
    auth = dataset["auth"]
    arch = dataset["archivos"]
    wl   = dataset["whitelist"]

    usuarios_auth = sorted({e["username"] for e in auth})
    ips           = sorted({e["source_ip"] for e in auth})
    exitosos      = sum(1 for e in auth if e["exito"])

    lineas = [
        "",
        "  DATASET CARGADO",
        "  " + "─" * 56,
        "",
        f"  Eventos de autenticación .... {len(auth)}",
        f"     exitosos ................. {exitosos}",
        f"     fallidos ................. {len(auth) - exitosos}",
        f"     usuarios distintos ....... {len(usuarios_auth)}",
        f"     IPs de origen distintas .. {len(ips)}",
        f"     período .................. {auth[0]['timestamp']:%d/%m/%Y} a {auth[-1]['timestamp']:%d/%m/%Y}",
        "",
        f"  Eventos de acceso a archivos  {len(arch)}",
        f"     confidenciales ........... {sum(1 for e in arch if e['es_confidencial'])}",
        f"     descargas ................ {sum(1 for e in arch if e['es_descarga'])}",
        f"     archivos distintos ....... {len({e['file_name'] for e in arch})}",
        "",
        f"  Whitelist corporativa",
        f"     rangos de IP confiables .. {len(wl['redes'])}  ({', '.join(str(r) for r in wl['redes'])})",
        f"     dominios confiables ...... {len(wl['dominios'])}  ({', '.join(wl['dominios'])})",
        f"     cuentas de servicio ...... {len(wl['cuentas_servicio'])}  ({', '.join(wl['cuentas_servicio'])})",
        "",
    ]
    return "\n".join(lineas)


# ----------------------------------------------------------------------
# Permite ejecutar este módulo solo, para probarlo
#   python3 ingesta.py
# ----------------------------------------------------------------------
if __name__ == "__main__":
    try:
        datos = cargar_dataset()
        print(resumir(datos))
        print("  Lectura correcta.\n")
    except ErrorDeIngesta as e:
        print(f"\n  ERROR: {e}\n")
