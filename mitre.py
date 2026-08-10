"""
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
    mitre.referencia()            -> "MITRE ATT&CK v19.2 (Enterprise)"
"""

from __future__ import annotations

# Versión de ATT&CK de la que salió este catálogo. Se imprime en el informe:
# un informe que cita ATT&CK sin decir qué versión usó es un informe al que
# se le puede discutir el mapeo.
VERSION_ATTACK = "19.2"
FECHA_ACTUALIZACION = "2026-08-10"
FUENTE = "https://raw.githubusercontent.com/mitre-attack/attack-stix-data/master/enterprise-attack/enterprise-attack.json"

TECNICAS = {
    "T1039": {
        "nombre":   "Data from Network Shared Drive",
        "tacticas": [{"nombre": "Collection", "id": "TA0009", "url": "https://attack.mitre.org/tactics/TA0009"}],
        "url":      "https://attack.mitre.org/techniques/T1039",
        "obsoleta": False,
    },
    "T1078": {
        "nombre":   "Valid Accounts",
        "tacticas": [{"nombre": "Stealth", "id": "TA0005", "url": "https://attack.mitre.org/tactics/TA0005"}, {"nombre": "Persistence", "id": "TA0003", "url": "https://attack.mitre.org/tactics/TA0003"}, {"nombre": "Privilege Escalation", "id": "TA0004", "url": "https://attack.mitre.org/tactics/TA0004"}, {"nombre": "Initial Access", "id": "TA0001", "url": "https://attack.mitre.org/tactics/TA0001"}],
        "url":      "https://attack.mitre.org/techniques/T1078",
        "obsoleta": False,
    },
    "T1110.001": {
        "nombre":   "Password Guessing",
        "tacticas": [{"nombre": "Credential Access", "id": "TA0006", "url": "https://attack.mitre.org/tactics/TA0006"}],
        "url":      "https://attack.mitre.org/techniques/T1110/001",
        "obsoleta": False,
    },
}


def _dato(ident: str, campo: str, defecto):
    return TECNICAS.get(ident, {}).get(campo, defecto)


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
        partes.append(f"{t['nombre']} ({t['id']})" if t.get("id") else t["nombre"])
    return ", ".join(partes) if partes else ""


def url(ident: str) -> str:
    """Página de la técnica en attack.mitre.org."""
    return _dato(ident, "url", "")


def obsoleta(ident: str) -> bool:
    """¿MITRE retiró o desaconsejó esta técnica?"""
    return bool(_dato(ident, "obsoleta", False))


def etiqueta(ident: str) -> str:
    """Identificador y nombre juntos, como se citan en el informe."""
    return f"{ident} — {nombre(ident)}" if conocida(ident) else ident


def referencia() -> str:
    """Versión del catálogo, para citarla al pie del informe."""
    return f"MITRE ATT&CK v{VERSION_ATTACK} (Enterprise)"
