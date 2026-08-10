"""
actualizar_mitre.py — Regenera el catálogo local de MITRE ATT&CK
=================================================================

QUÉ HACE

    Descarga el paquete oficial de ATT&CK Enterprise en formato STIX 2.1,
    busca las técnicas que las reglas de detección realmente usan, y
    reescribe `mitre.py` con sus nombres y tácticas oficiales.

POR QUÉ EXISTE

    El informe de incidente cita identificadores de ATT&CK. Si esos
    identificadores se escriben a mano, tarde o temprano alguno queda con
    el nombre equivocado y el informe afirma algo falso sobre una fuente
    pública que cualquiera puede verificar.

    Este script hace que el nombre de cada técnica venga de MITRE y no de
    la memoria de nadie.

POR QUÉ NO LO HACE LA APLICACIÓN SOLA

    Porque un informe de incidente tiene que ser reproducible. Si el mapeo
    dependiera de una consulta en vivo, el mismo conjunto de datos podría
    producir dos informes distintos según el día, o ninguno si MITRE está
    caído o hay un proxy de por medio. El paquete pesa más de 50 MB: bajarlo
    en cada análisis para consultar tres técnicas no tiene sentido.

    Por eso el catálogo se genera acá, queda guardado en el repositorio, y
    la aplicación se limita a leerlo. Quien clona el proyecto no necesita
    ejecutar este script ni tener conexión.

CUÁNDO SE EJECUTA

    Cuando MITRE publica una versión nueva de ATT&CK, o cuando se agrega
    una regla de detección con una técnica que todavía no está en el
    catálogo. En ese segundo caso la verificación automática avisa sola.

CÓMO SE EJECUTA

    python3 herramientas/actualizar_mitre.py

    No requiere instalar nada: usa únicamente la biblioteca estándar de
    Python. Si no hay conexión, avisa y no modifica el catálogo existente.
"""

from __future__ import annotations

import json
import re
import sys
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

# Fuente oficial. Es el repositorio que la propia documentación de MITRE
# señala como fuente de verdad del contenido de ATT&CK.
URL_STIX = ("https://raw.githubusercontent.com/mitre-attack/attack-stix-data/"
            "master/enterprise-attack/enterprise-attack.json")

RAIZ = Path(__file__).resolve().parent.parent
ARCHIVO_REGLAS = RAIZ / "deteccion.py"
ARCHIVO_SALIDA = RAIZ / "mitre.py"

# Un identificador de técnica: T seguido de cuatro dígitos, y opcionalmente
# un punto y tres más para la subtécnica.
PATRON_TECNICA = re.compile(r"\bT\d{4}(?:\.\d{3})?\b")


def tecnicas_en_uso() -> set:
    """Qué técnicas cita el módulo de detección.

    Se leen del código en lugar de mantener una lista aparte: una lista
    aparte se desactualiza en silencio la primera vez que alguien agrega
    una regla y se olvida de tocarla.
    """
    if not ARCHIVO_REGLAS.exists():
        print(f"  No encuentro {ARCHIVO_REGLAS}")
        sys.exit(1)
    texto = ARCHIVO_REGLAS.read_text(encoding="utf-8")
    return set(PATRON_TECNICA.findall(texto))


def descargar(url: str) -> dict | None:
    """Baja el paquete STIX. Devuelve None si no se pudo."""
    print(f"  Descargando el paquete oficial de ATT&CK...")
    print(f"  {url}")
    print("  Son unos 50 MB: puede tardar un rato según la conexión.")
    try:
        peticion = urllib.request.Request(
            url, headers={"User-Agent": "SOC-Analyzer (actualizador de catalogo)"})
        with urllib.request.urlopen(peticion, timeout=300) as respuesta:
            return json.loads(respuesta.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        print(f"\n  El servidor respondió {e.code}. No se modificó el catálogo.")
    except urllib.error.URLError as e:
        print(f"\n  No se pudo conectar: {e.reason}")
        print("  Si estás detrás de un proxy corporativo, puede ser eso.")
        print("  No se modificó el catálogo.")
    except json.JSONDecodeError:
        print("\n  Lo descargado no es un JSON válido. No se modificó el catálogo.")
    return None


def version_attack(objetos: list) -> str:
    """Versión de ATT&CK del paquete, para dejarla asentada en el informe."""
    for o in objetos:
        if o.get("type") == "x-mitre-collection":
            return str(o.get("x_mitre_version", "desconocida"))
    return "desconocida"


def mapa_de_tacticas(objetos: list) -> dict:
    """Nombre, identificador y URL de cada táctica, tomados del propio paquete.

    Se lee de los datos en vez de escribirlo a mano porque MITRE cambia las
    tácticas entre versiones: la v19 introdujo 'Stealth' y 'Defense Impairment',
    que antes no existían con esos nombres.

    El identificador (TA####) importa: una táctica citada solo por su nombre no
    se puede verificar contra la fuente tan directamente como una citada por su
    código.
    """
    mapa = {}
    for o in objetos:
        if o.get("type") != "x-mitre-tactic" or not o.get("x_mitre_shortname"):
            continue
        ident, url = "", ""
        for ref in o.get("external_references", []):
            if ref.get("source_name") == "mitre-attack":
                ident = ref.get("external_id", "")
                url = ref.get("url", "")
                break
        mapa[o["x_mitre_shortname"]] = {
            "nombre": o.get("name", ""), "id": ident, "url": url}
    return mapa


def extraer(objetos: list, buscadas: set, tacticas: dict) -> tuple[dict, list]:
    """Busca las técnicas pedidas. Devuelve (encontradas, no encontradas)."""
    hallazgos = {}

    for o in objetos:
        if o.get("type") != "attack-pattern":
            continue
        for ref in o.get("external_references", []):
            if ref.get("source_name") != "mitre-attack":
                continue
            ident = ref.get("external_id")
            if ident not in buscadas:
                continue

            fases = []
            for p in o.get("kill_chain_phases", []):
                if not p.get("kill_chain_name", "").startswith("mitre"):
                    continue
                d = tacticas.get(p["phase_name"])
                fases.append(d if d else {"nombre": p["phase_name"], "id": "", "url": ""})

            hallazgos[ident] = {
                "nombre":   o.get("name", ""),
                "tacticas": fases,
                "url":      ref.get("url", ""),
                # Una técnica retirada o desaconsejada sigue apareciendo en el
                # paquete. Conviene saberlo: significa que la regla que la usa
                # necesita revisión, no que el catálogo esté mal.
                "obsoleta": bool(o.get("revoked") or o.get("x_mitre_deprecated")),
            }

    return hallazgos, sorted(buscadas - set(hallazgos))


PLANTILLA = '''"""
mitre.py — Catálogo local de MITRE ATT&CK
==========================================

ARCHIVO GENERADO AUTOMÁTICAMENTE. No editar a mano.

Lo produce `herramientas/actualizar_mitre.py` a partir del paquete oficial
de ATT&CK Enterprise en formato STIX 2.1. Para regenerarlo:

    python3 herramientas/actualizar_mitre.py

POR QUÉ ESTE ARCHIVO EXISTE

    El informe de incidente cita identificadores de ATT&CK, y un informe
    que le pone a T1110.001 un nombre que no es el suyo se cae ante
    cualquier revisor que abra la página de MITRE. Con este catálogo, el
    nombre de cada técnica viene de la fuente y no de la memoria de nadie.

    Está guardado en el repositorio a propósito: la aplicación no consulta
    Internet para armar el informe. Quien clona el proyecto lo tiene listo,
    sin conexión y sin instalar nada.

CÓMO SE USA

    mitre.nombre("T1110.001")     -> "Password Guessing"
    mitre.tacticas("T1110.001")   -> ["Credential Access"]
    mitre.url("T1110.001")        -> "https://attack.mitre.org/techniques/T1110/001"
    mitre.referencia()            -> "MITRE ATT&CK v{version} (Enterprise)"
"""

from __future__ import annotations

# Versión de ATT&CK de la que salió este catálogo. Se imprime en el informe:
# un informe que cita ATT&CK sin decir qué versión usó es un informe al que
# se le puede discutir el mapeo.
VERSION_ATTACK = "{version}"
FECHA_ACTUALIZACION = "{fecha}"
FUENTE = "{fuente}"

TECNICAS = {{
{entradas}}}


def _dato(ident: str, campo: str, defecto):
    return TECNICAS.get(ident, {{}}).get(campo, defecto)


def conocida(ident: str) -> bool:
    """¿Está esta técnica en el catálogo?"""
    return ident in TECNICAS


def nombre(ident: str) -> str:
    """Nombre oficial. Si no está en el catálogo, devuelve el identificador.

    Nunca inventa un nombre: es preferible mostrar 'T9999' pelado a mostrar
    una descripción incorrecta, que es justamente el error que este archivo
    viene a evitar.
    """
    return _dato(ident, "nombre", ident)


def tacticas(ident: str) -> list:
    """Tácticas de la técnica: lista de dicts con nombre, id y url."""
    return list(_dato(ident, "tacticas", []))


def tacticas_texto(ident: str) -> str:
    """Tácticas como texto citable: 'Credential Access (TA0006)'."""
    partes = []
    for t in tacticas(ident):
        partes.append(f"{{t['nombre']}} ({{t['id']}})" if t.get("id") else t["nombre"])
    return ", ".join(partes) if partes else ""


def url(ident: str) -> str:
    """Página de la técnica en attack.mitre.org."""
    return _dato(ident, "url", "")


def obsoleta(ident: str) -> bool:
    """¿MITRE retiró o desaconsejó esta técnica?"""
    return bool(_dato(ident, "obsoleta", False))


def etiqueta(ident: str) -> str:
    """Identificador y nombre juntos, como se citan en el informe."""
    return f"{{ident}} — {{nombre(ident)}}" if conocida(ident) else ident


def referencia() -> str:
    """Versión del catálogo, para citarla al pie del informe."""
    return f"MITRE ATT&CK v{{VERSION_ATTACK}} (Enterprise)"
'''


def escribir(hallazgos: dict, version: str) -> None:
    """Genera mitre.py."""
    entradas = []
    for ident in sorted(hallazgos):
        d = hallazgos[ident]
        # Llaves simples: esta cadena se pasa como valor a .format(), de modo
        # que no vuelve a interpretarse y no hay que escaparlas.
        tacticas_txt = ", ".join(
            '{"nombre": "%s", "id": "%s", "url": "%s"}'
            % (x["nombre"], x["id"], x["url"]) for x in d["tacticas"])
        entradas.append(
            f'    "{ident}": {{\n'
            f'        "nombre":   "{d["nombre"]}",\n'
            f'        "tacticas": [{tacticas_txt}],\n'
            f'        "url":      "{d["url"]}",\n'
            f'        "obsoleta": {d["obsoleta"]},\n'
            f'    }},\n'
        )

    ARCHIVO_SALIDA.write_text(
        PLANTILLA.format(
            version=version,
            fecha=date.today().isoformat(),
            fuente=URL_STIX,
            entradas="".join(entradas),
        ),
        encoding="utf-8",
    )


def main() -> int:
    print()
    print("  ACTUALIZAR CATÁLOGO DE MITRE ATT&CK")
    print("  " + "-" * 58)
    print()

    buscadas = tecnicas_en_uso()
    if not buscadas:
        print("  Las reglas de detección no citan ninguna técnica. Nada que hacer.")
        return 0

    print(f"  Técnicas usadas por las reglas: {', '.join(sorted(buscadas))}")
    print()

    paquete = descargar(URL_STIX)
    if paquete is None:
        return 1

    objetos = paquete.get("objects", [])
    version = version_attack(objetos)
    tacticas = mapa_de_tacticas(objetos)
    hallazgos, faltantes = extraer(objetos, buscadas, tacticas)

    print()
    print(f"  Paquete leído: {len(objetos)} objetos · ATT&CK v{version}")
    print()

    for ident in sorted(hallazgos):
        d = hallazgos[ident]
        aviso = "   [OBSOLETA EN ATT&CK]" if d["obsoleta"] else ""
        print(f"     {ident:12} {d['nombre']}{aviso}")
        print(f"     {'':12} "
              + ", ".join(f"{x['nombre']} ({x['id']})" for x in d["tacticas"]))

    if faltantes:
        print()
        print(f"  NO ENCONTRADAS: {', '.join(faltantes)}")
        print("  Revisá que el identificador esté bien escrito en deteccion.py.")
        print("  No se modificó el catálogo.")
        return 1

    escribir(hallazgos, version)
    print()
    print(f"  Catálogo escrito en {ARCHIVO_SALIDA}")
    print("  Verificá con:  python3 autotest.py")
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
