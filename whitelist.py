"""
whitelist.py — Edición de la whitelist corporativa
===================================================

PROBLEMA QUE RESUELVE

    La whitelist ya era configurable por archivo. Pero configurable por
    archivo significa, en la práctica, que hay que saber que el archivo
    existe, dónde está, qué sangría lleva el YAML, y que después de editarlo
    hay que volver a cargar el dataset para que tome efecto.

    Quien nunca usó la aplicación no sabe nada de eso. Una configuración que
    solo puede tocar quien ya la conoce no es configurable: es editable.

    Este módulo permite agregar y quitar rangos y cuentas desde el menú,
    validando lo que se escribe antes de guardarlo.

QUÉ CONSERVA

    El archivo se reescribe entero al guardar, de modo que hay que conservar
    a mano lo que el lector de YAML descarta: la descripción que acompaña a
    cada rango. Sin ella, `10.10.0.0/16` es un número; con ella es «la red
    interna de oficinas», que es lo que permite decidir seis meses después si
    todavía corresponde.

    Por eso este módulo trae su propio lector, línea por línea. El análisis
    sigue usando el de `ingesta.py`, que no cambia.

QUÉ VIGILA

    Un rango demasiado amplio en la whitelist no produce un error: produce
    silencio. Agregar `0.0.0.0/0` desactiva la regla de origen no habitual por
    completo, y la aplicación seguiría informando cero alertas como si todo
    estuviera en orden. Es la forma más fácil de romper una detección sin
    darse cuenta, así que se avisa antes de aceptarlo.
"""

from __future__ import annotations

import ipaddress
import re
from pathlib import Path

ARCHIVO = "whitelist_corporativo.yaml"

# Claves del archivo, en el orden en que se escriben.
SECCIONES = ("rangos_ip_confiables", "dominios_confiables", "cuentas_de_servicio")

# A partir de acá un rango se considera amplio y merece una advertencia.
# /16 son 65.536 direcciones: una red interna entera. Más que eso, en un
# rango público, difícilmente sea infraestructura de una sola organización.
PREFIJO_AMPLIO_V4 = 16


# ----------------------------------------------------------------------
# Lectura
# ----------------------------------------------------------------------
def ruta(carpeta_datos: str = "data") -> Path:
    return Path(carpeta_datos) / ARCHIVO


def leer(carpeta_datos: str = "data") -> dict:
    """Lee el archivo conservando la descripción de cada elemento.

    Devuelve {seccion: [(valor, descripcion), ...]}. La descripción es el
    comentario que sigue al valor en la misma línea, o cadena vacía.
    """
    datos = {s: [] for s in SECCIONES}
    archivo = ruta(carpeta_datos)
    if not archivo.exists():
        return datos

    seccion = None
    for linea in archivo.read_text(encoding="utf-8").splitlines():
        if not linea.strip() or linea.lstrip().startswith("#"):
            continue

        clave = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*:\s*$", linea)
        if clave:
            seccion = clave.group(1) if clave.group(1) in SECCIONES else None
            continue

        elemento = re.match(r"^\s*-\s*(.+)$", linea)
        if elemento and seccion:
            resto = elemento.group(1)
            valor, _, comentario = resto.partition("#")
            datos[seccion].append((valor.strip(), comentario.strip()))

    return datos


# ----------------------------------------------------------------------
# Validación
# ----------------------------------------------------------------------
def validar_rango(texto: str) -> tuple[bool, str]:
    """¿Es un rango CIDR o una dirección válida? Devuelve (válido, mensaje).

    Acepta una dirección suelta y la convierte a /32, porque escribir
    `203.0.113.5` es lo que hace todo el mundo y rechazarlo por no llevar
    máscara es pedantería que no protege de nada.
    """
    texto = (texto or "").strip()
    if not texto:
        return False, "no escribiste nada"
    try:
        red = ipaddress.ip_network(texto, strict=False)
    except ValueError:
        return False, ("no es una dirección ni un rango válido. Ejemplos: "
                       "10.10.0.0/16, 198.51.100.0/24, 203.0.113.5")
    return True, str(red)


def normalizar_rango(texto: str) -> str:
    """El rango en su forma canónica: '10.10.0.5/16' se guarda '10.10.0.0/16'."""
    return str(ipaddress.ip_network(texto.strip(), strict=False))


def advertencia_rango(texto: str) -> str:
    """Riesgos de agregar este rango. Cadena vacía si no hay ninguno.

    NO IMPIDE NADA. Puede haber motivos legítimos para un rango amplio, y una
    herramienta que se niega a aceptar lo que el usuario sabe que corresponde
    termina usada por afuera. Advierte y deja decidir.
    """
    try:
        red = ipaddress.ip_network(texto.strip(), strict=False)
    except ValueError:
        return ""

    avisos = []
    if red.prefixlen == 0:
        avisos.append("abarca TODAS las direcciones: agregarlo desactiva por "
                      "completo la regla de origen no habitual, y la aplicación "
                      "seguiría informando cero alertas como si todo estuviera "
                      "en orden")
    elif red.version == 4 and red.prefixlen < PREFIJO_AMPLIO_V4:
        avisos.append(f"abarca {red.num_addresses:,} direcciones".replace(",", ".")
                      + "; un rango tan amplio puede ocultar actividad adversa "
                        "que provenga de él")

    if red.is_global and red.prefixlen < 24 and red.version == 4:
        avisos.append("es un rango público: verificá que la organización sea "
                      "efectivamente dueña de todas esas direcciones")

    return " · ".join(avisos)


def validar_cuenta(texto: str) -> tuple[bool, str]:
    """¿Es un nombre de cuenta plausible?"""
    texto = (texto or "").strip()
    if not texto:
        return False, "no escribiste nada"
    if " " in texto:
        return False, "un nombre de cuenta no lleva espacios"
    if len(texto) > 64:
        return False, "es demasiado largo para un nombre de cuenta"
    return True, texto


# ----------------------------------------------------------------------
# Impacto
# ----------------------------------------------------------------------
def alertas_que_evitaria(valor: str, seccion: str, alertas: list) -> int:
    """Cuántas alertas del análisis actual dejaría de generar este elemento.

    Es la única forma de que el usuario vea el efecto de lo que está
    agregando antes de guardarlo. Una whitelist se toca para reducir falsos
    positivos: mostrar cuántos reduce convierte una decisión a ciegas en una
    con evidencia.

    SOLO CUENTA LAS REGLAS QUE CONSULTAN LA WHITELIST.

        La primera versión contaba toda alerta que tuviera esa dirección de
        origen, y prometía de más: agregar el rango de una dirección con
        alertas de R1 y R3 anunciaba dos alertas evitadas y desaparecía una
        sola. R1 no consulta la whitelist a propósito —una fuerza bruta desde
        una dirección corporativa sigue siendo una fuerza bruta— de modo que
        su alerta sobrevive.

        Un número que promete algo que después no ocurre es peor que no
        mostrar ninguno: la próxima vez el usuario no le cree, y con razón.

    Qué regla mira qué:

        rangos_ip_confiables   R3, que compara el origen contra los rangos
        cuentas_de_servicio    R2 y R3, que excluyen las cuentas declaradas
    """
    if not alertas:
        return 0

    def _regla(alerta) -> str:
        return (alerta.get("regla", "") or "")[:2]

    if seccion == "cuentas_de_servicio":
        return sum(1 for a in alertas
                   if a.get("usuario") == valor and _regla(a) in ("R2", "R3"))

    if seccion == "rangos_ip_confiables":
        try:
            red = ipaddress.ip_network(valor, strict=False)
        except ValueError:
            return 0
        n = 0
        for a in alertas:
            if _regla(a) != "R3":
                continue
            ip = a.get("ip_origen")
            if not ip:
                continue
            try:
                if ipaddress.ip_address(ip) in red:
                    n += 1
            except ValueError:
                continue
        return n

    return 0


# ----------------------------------------------------------------------
# Escritura
# ----------------------------------------------------------------------
ENCABEZADO = """# =====================================================================
#  WHITELIST CORPORATIVA
# =====================================================================
#  Lo que figure acá se excluye del análisis, para reducir falsos
#  positivos por actividad legítima conocida.
#
#  Se puede editar a mano con cualquier editor de texto, o desde el
#  menú de la aplicación. Después de editarlo hay que volver a cargar
#  el dataset para que los cambios tomen efecto.
# =====================================================================

"""

DESCRIPCION_SECCION = {
    "rangos_ip_confiables":
        "# Rangos de salida legítimos de la organización, en formato CIDR.\n"
        "# Un acceso exitoso desde acá no genera alerta de origen no habitual.",
    "dominios_confiables":
        "# Reservado. Ninguna regla lo consulta todavía: los registros\n"
        "# analizados no traen un campo de dominio contra el cual compararlo.",
    "cuentas_de_servicio":
        "# Cuentas automatizadas cuya actividad es esperable fuera de horario\n"
        "# y desde direcciones internas. Se excluyen si 'excluir_cuentas_servicio'\n"
        "# está activado en config.yaml.",
}


def guardar(datos: dict, carpeta_datos: str = "data") -> Path:
    """Reescribe el archivo conservando descripciones y comentarios de sección."""
    lineas = [ENCABEZADO.rstrip("\n"), ""]

    for seccion in SECCIONES:
        lineas.append(DESCRIPCION_SECCION[seccion])
        lineas.append(f"{seccion}:")
        elementos = datos.get(seccion) or []
        if not elementos:
            lineas.append("  # (vacío)")
        for valor, descripcion in elementos:
            if descripcion:
                lineas.append(f"  - {valor:<20}# {descripcion}")
            else:
                lineas.append(f"  - {valor}")
        lineas.append("")

    archivo = ruta(carpeta_datos)
    archivo.parent.mkdir(parents=True, exist_ok=True)
    archivo.write_text("\n".join(lineas), encoding="utf-8")
    return archivo


def resumir(datos: dict) -> str:
    """La whitelist cargada, para mostrarla en pantalla."""
    lineas = []
    titulos = {
        "rangos_ip_confiables": "Rangos de IP confiables",
        "cuentas_de_servicio":  "Cuentas de servicio",
        "dominios_confiables":  "Dominios confiables  (reservado, sin efecto)",
    }
    for seccion in ("rangos_ip_confiables", "cuentas_de_servicio",
                    "dominios_confiables"):
        elementos = datos.get(seccion) or []
        lineas.append(f"  {titulos[seccion]}  ({len(elementos)})")
        if not elementos:
            lineas.append("     (vacío)")
        for i, (valor, desc) in enumerate(elementos, 1):
            lineas.append(f"     {i}. {valor:<20} {desc}".rstrip())
        lineas.append("")
    return "\n".join(lineas)
