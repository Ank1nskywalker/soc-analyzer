"""
yaral.py — Traducción de la regla de detección al lenguaje de Google SecOps
===========================================================================

PROBLEMA QUE RESUELVE

    Este proyecto nació porque un SIEM no detectó un compromiso de
    credenciales que sí encontró un analista revisando los registros a mano.
    Detectarlo de nuevo con esta herramienta cierra la mitad del circuito;
    la otra mitad es que el SIEM lo detecte solo la próxima vez.

    Este módulo traduce la regla R1 —fuerza bruta con acceso exitoso— al
    lenguaje YARA-L 2.0 de Google SecOps, de modo que pueda incorporarse al
    SIEM como detección permanente.

POR QUÉ R1 Y NO OTRA

    Es la que identificó el compromiso, y es la única de las tres que
    ejercita la correlación entre eventos: dos variables de evento, una
    ventana temporal y un conteo. Las otras dos son reglas de evento único y
    no muestran lo que hace interesante a YARA-L.

DE DÓNDE SALEN LOS VALORES

    El umbral de fallos y la ventana temporal se leen de `config.yaml`, no
    están escritos acá. Si la regla dijera 5 fallos mientras la aplicación
    está configurada en 4, el informe afirmaría que la regla desplegada
    reproduce la detección de este análisis, y sería falso.

QUÉ NO HACE ESTE MÓDULO

    No despliega nada. Escribe un archivo de texto. El despliegue en el SIEM,
    la validación en modo prueba sobre datos históricos y el ajuste de
    umbrales según el volumen de falsos positivos del entorno corresponden al
    equipo de Detection Engineering, y así figura en el informe.

REFERENCIA DEL LENGUAJE

    https://cloud.google.com/chronicle/docs/detection/yara-l-2-0-syntax
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import mitre

# Nombre del archivo y de la regla. Sin barras, espacios ni acentos: es un
# nombre de archivo y también un identificador dentro del SIEM, y ninguno de
# los dos admite lo que admite un título.
ARCHIVO_R1 = "R1_fuerza_bruta.yaral"
NOMBRE_REGLA_R1 = "soc_analyzer_r1_fuerza_bruta_con_acceso_exitoso"


def _severidad_secops(severidad: str) -> str:
    """Severidad de la aplicación en la escala de Google SecOps."""
    return {"critica": "CRITICAL", "alta": "HIGH",
            "media": "MEDIUM", "baja": "LOW"}.get(severidad, "MEDIUM")


def hay_evidencia(alertas: list) -> bool:
    """¿El análisis produjo alertas de R1?

    Sin alertas de fuerza bruta no hay nada que trasladar al SIEM: la regla
    se generaría igual, pero el informe no podría decir cuántas veces habría
    alertado, que es lo que la hace defendible ante quien tiene que
    desplegarla.
    """
    return any(a.get("regla", "").startswith("R1") for a in alertas)


def _encabezado(cfg: dict, alertas: list, version_app: str) -> list:
    """Explicación de la estructura, como comentarios del propio archivo.

    Va adentro del `.yaral` y no en un documento aparte a propósito: el
    archivo sigue siendo YARA-L válido y se pega directo en el editor de
    reglas de SecOps sin editar nada. La documentación viaja pegada a la
    regla, que es la única forma de que no se separen.
    """
    d = cfg["deteccion"]
    fallos = d["fuerza_bruta_min_fallos"]
    ventana = d["fuerza_bruta_ventana_min"]
    n_r1 = sum(1 for a in alertas if a.get("regla", "").startswith("R1"))
    ident = cfg.get("identificador_informe", "") or "—"
    zona_nombre = (cfg.get("zona_horaria_nombre", "") or "").strip() or "la zona declarada"

    return [
        "// " + "=" * 74,
        "//  R1 — Fuerza bruta con acceso exitoso",
        "//  Regla de detección para Google SecOps (Chronicle) · YARA-L 2.0",
        "// " + "=" * 74,
        "//",
        "//  ORIGEN",
        "//",
        f"//    Traducción de la regla R1 de SOC Analyzer {version_app}, aplicada en el",
        f"//    informe de incidente {ident}. Sobre el período analizado en ese",
        f"//    informe, esta regla habría generado {n_r1} alerta"
        f"{'' if n_r1 == 1 else 's'}.",
        "//",
        "//  QUÉ DETECTA",
        "//",
        f"//    {fallos} o más autenticaciones fallidas desde una misma dirección de",
        f"//    origen dentro de una ventana de {ventana} minutos, seguidas de una",
        "//    autenticación exitosa desde esa misma dirección.",
        "//",
        "//    Es la firma de la adivinación de contraseñas con resultado positivo.",
        "//    Lo que la distingue de un simple pico de fallos es el éxito posterior:",
        "//    sin él hay un intento; con él hay un compromiso consumado.",
        "//",
        "//  ESTRUCTURA DE LA REGLA",
        "//",
        "//    Una regla de YARA-L se organiza en secciones con nombre. Esta usa",
        "//    cinco, en el orden en que el lenguaje las exige:",
        "//",
        "//    meta       Pares clave-valor que describen la regla: autor, propósito,",
        "//               severidad y mapeo contra MITRE ATT&CK. No participa de la",
        "//               detección, pero es obligatoria en reglas y es lo que hace",
        "//               que una biblioteca de detecciones sea navegable.",
        "//",
        "//    events     Qué eventos son candidatos y cómo se relacionan entre sí.",
        "//               Acá se declaran DOS variables de evento —$fallo y $exito—",
        "//               y se las une por una tercera variable, $origen, que es un",
        "//               marcador: al asignarle el mismo campo en ambos eventos, se",
        "//               exige que la dirección de origen sea la misma. Es el",
        "//               mecanismo de correlación del lenguaje.",
        "//",
        "//    match      Agrupa los eventos y define la ventana temporal. Acá",
        f"//               agrupa por dirección de origen sobre {ventana} minutos: solo se",
        "//               evalúan juntos los eventos que comparten origen y caen",
        "//               dentro de esa ventana. Sin esta sección la regla evaluaría",
        "//               un evento por vez y no podría contar nada.",
        "//",
        "//    outcome    Datos que se adjuntan a cada detección para el analista que",
        "//               la reciba. No filtran: enriquecen. Lo que no se declara acá",
        "//               no aparece en la detección.",
        "//",
        "//    condition  La condición que dispara. El prefijo # cuenta ocurrencias de",
        f"//               una variable de evento: `#fallo >= {fallos}` exige al menos {fallos}",
        "//               eventos fallidos en el grupo, y `$exito` exige que además",
        "//               exista el acceso exitoso.",
        "//",
        "//  POR QUÉ LA COMPARACIÓN DE MARCAS TEMPORALES",
        "//",
        "//    La ventana de `match` agrupa eventos cercanos, pero no impone orden:",
        "//    sin la comparación explícita, un acceso exitoso seguido de fallos",
        "//    —que es el patrón de alguien que se equivoca al tipear DESPUÉS de",
        "//    entrar bien— dispararía la regla igual. La línea que compara los",
        "//    segundos de ambos eventos es la que exige que los fallos vengan antes.",
        "//",
        "//  ANTES DE ACTIVARLA",
        "//",
        "//    1. Verificar que el parser de la fuente de autenticación mapee la",
        "//       dirección de origen a principal.ip y el resultado a",
        "//       security_result.action. Un parser que deje el origen en otro campo",
        "//       hace que la regla no dispare nunca, sin error visible.",
        "//    2. Ejecutarla en modo prueba sobre datos históricos y medir el volumen",
        f"//       de falsos positivos. Un umbral de {fallos} fallos es razonable como punto",
        "//       de partida, no como valor definitivo: depende de la política de",
        "//       contraseñas y del comportamiento real de los usuarios del entorno.",
        "//    3. Considerar excluir cuentas de servicio y escáneres de seguridad",
        "//       autorizados, que producen este patrón de forma legítima.",
        "//",
        "//  ZONA HORARIA",
        "//",
        "//    SecOps evalúa las marcas temporales en UTC. Esta regla no depende de",
        "//    la hora del día —solo mide distancia entre eventos— de modo que la",
        "//    zona no la afecta. Sí importa al leer la detección: el informe de",
        f"//    origen expresa sus horas en {zona_nombre}.",
        "//",
        "//  LÍMITE CONOCIDO",
        "//",
        "//    Esta regla solo alerta cuando el acceso fue exitoso. Los intentos que",
        "//    no prosperan no generan detección. Es correcto para lo que busca",
        "//    —compromiso consumado— pero deja fuera el reconocimiento previo, que",
        "//    requiere una regla propia.",
        "//",
        "// " + "=" * 74,
        "",
    ]


def generar_r1(cfg: dict, alertas: list, version_app: str = "") -> str:
    """Devuelve el texto completo del archivo .yaral para la regla R1."""
    d = cfg["deteccion"]
    fallos = int(d["fuerza_bruta_min_fallos"])
    ventana = int(d["fuerza_bruta_ventana_min"])

    autor = (cfg.get("analista", "") or "").strip()
    cargo = (cfg.get("cargo_analista", "") or "").strip()
    firma = f"{autor} - {cargo}" if autor and cargo else (autor or "SOC Analyzer")
    ident = cfg.get("identificador_informe", "") or ""

    # La severidad no se elige acá: es la que la propia regla asigna a sus
    # alertas en la aplicación, traducida a la escala de SecOps.
    severidad = _severidad_secops("alta")

    lineas = _encabezado(cfg, alertas, version_app or "")

    lineas += [
        f"rule {NOMBRE_REGLA_R1} {{",
        "",
        "  meta:",
        f'    author                 = "{firma}"',
        '    description            = "Autenticaciones fallidas sucesivas desde una '
        f'misma direccion de origen en {ventana} minutos, seguidas de un acceso exitoso '
        'desde esa misma direccion"',
        '    rule_id                = "SOC-ANALYZER-R1"',
        f'    reference              = "{ident}"' if ident else '    reference              = ""',
        f'    severity               = "{severidad}"',
        f'    priority               = "{severidad}"',
        '    mitre_attack_tactic    = "Credential Access"',
        '    mitre_attack_technique = "Brute Force: Password Guessing"',
        '    mitre_attack_id        = "T1110.001"',
        '    mitre_attack_url       = "https://attack.mitre.org/techniques/T1110/001/"',
        f'    mitre_attack_version   = "v{mitre.VERSION_ATTACK}"',
        f'    created                = "{datetime.now():%Y-%m-%d}"',
        '    version                = "1.0"',
        '    type                   = "alert"',
        '    data_source            = "registros de autenticacion"',
        "",
        "  events:",
        "    // --- Intentos fallidos ------------------------------------------",
        '    $fallo.metadata.event_type    = "USER_LOGIN"',
        '    $fallo.security_result.action = "BLOCK"',
        "    $fallo.principal.ip           = $origen",
        "",
        "    // --- Acceso exitoso desde la MISMA direccion ---------------------",
        "    // $origen es un marcador: al asignarle el mismo campo en los dos",
        "    // eventos, el lenguaje exige que coincidan. Es la correlacion.",
        '    $exito.metadata.event_type    = "USER_LOGIN"',
        '    $exito.security_result.action = "ALLOW"',
        "    $exito.principal.ip           = $origen",
        "    $exito.target.user.userid     = $cuenta",
        "",
        "    // --- Los fallos tienen que venir ANTES del exito -----------------",
        "    // La ventana de match agrupa, pero no ordena. Sin esta linea, un",
        "    // acceso correcto seguido de errores de tipeo dispararia la regla.",
        "    $fallo.metadata.event_timestamp.seconds <= "
        "$exito.metadata.event_timestamp.seconds",
        "",
        "  match:",
        f"    $origen over {ventana}m",
        "",
        "  outcome:",
        "    $intentos_fallidos   = count($fallo.metadata.id)",
        "    $cuenta_comprometida = array_distinct($cuenta)",
        "    $risk_score          = 85",
        "",
        "  condition:",
        f"    #fallo >= {fallos} and $exito",
        "}",
        "",
    ]

    return "\n".join(lineas)


def guardar(cfg: dict, alertas: list, carpeta: str = "output",
            version_app: str = "") -> Path:
    """Escribe la regla en disco y devuelve la ruta."""
    destino = Path(carpeta) / "reglas"
    destino.mkdir(parents=True, exist_ok=True)
    ruta = destino / ARCHIVO_R1
    ruta.write_text(generar_r1(cfg, alertas, version_app), encoding="utf-8")
    return ruta


def resumen(alertas: list) -> dict:
    """Datos de la regla generada, para que el informe la declare.

    El informe no vuelve a calcular nada: recibe esto y lo imprime. Si el
    conteo se recalculara allá, dos partes del sistema podrían discrepar
    sobre cuántas alertas produjo la misma regla.
    """
    return {
        "regla": "R1 — Fuerza bruta con acceso exitoso",
        "archivo": ARCHIVO_R1,
        "nombre_regla": NOMBRE_REGLA_R1,
        "alertas": sum(1 for a in alertas if a.get("regla", "").startswith("R1")),
        "tecnica": "T1110.001",
        "formato": "YARA-L 2.0 (Google SecOps)",
    }
