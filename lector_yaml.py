"""
lector_yaml.py — Lectura de archivos YAML sin dependencias externas
====================================================================

POR QUÉ EXISTE ESTE MÓDULO

    La aplicación necesita leer dos archivos YAML muy simples: la whitelist
    corporativa y su propia configuración. Depender de una biblioteca externa
    para eso obliga a cada usuario a instalarla, y en muchos sistemas modernos
    (macOS con Homebrew, Debian, Ubuntu) la instalación falla con el error
    'externally-managed-environment' definido en PEP 668.

    Este módulo lee el subconjunto de YAML que la aplicación realmente usa,
    empleando solo la biblioteca estándar de Python. Resultado: la aplicación
    se ejecuta sin instalar nada.

CÓMO SE COMPORTA

    Si PyYAML está disponible en el sistema, se usa esa biblioteca, que es más
    completa. Si no está, se usa el lector de este módulo. En ambos casos la
    aplicación funciona igual.

QUÉ FORMATO SOPORTA EL LECTOR PROPIO

    clave: valor                 -> texto, número o booleano
    clave:                       -> lista
      - elemento
      - otro elemento
    clave: [1, 2, 3]             -> lista en una línea
    seccion:                     -> sección anidada
      subclave: valor
    # comentario                 -> se ignora
    valor  # comentario al final -> se ignora la parte del comentario

    Es el formato que usan los archivos de esta aplicación. Para YAML más
    complejo, instalá PyYAML y el módulo lo detecta automáticamente.
"""

from __future__ import annotations


# ----------------------------------------------------------------------
# Detección de PyYAML
# ----------------------------------------------------------------------
try:
    import yaml as _pyyaml
    HAY_PYYAML = True
except ImportError:
    _pyyaml = None
    HAY_PYYAML = False


class ErrorYAML(Exception):
    """Error al interpretar un archivo YAML."""
    pass


# ----------------------------------------------------------------------
# Conversión de valores sueltos
# ----------------------------------------------------------------------
def _convertir(texto: str):
    """Convierte el texto de un valor al tipo de Python que corresponda.

    'true'  -> True          '42'    -> 42
    'false' -> False         '3.14'  -> 3.14
    'null'  -> None          'hola'  -> 'hola'
    """
    t = texto.strip()

    # Texto entre comillas: se devuelve tal cual, sin interpretar
    if len(t) >= 2 and t[0] == t[-1] and t[0] in ("'", '"'):
        return t[1:-1]

    bajo = t.lower()
    if bajo in ("true", "yes", "on"):
        return True
    if bajo in ("false", "no", "off"):
        return False
    if bajo in ("null", "none", "~", ""):
        return None

    try:
        return int(t)
    except ValueError:
        pass
    try:
        return float(t)
    except ValueError:
        pass

    return t


def _quitar_comentario(linea: str) -> str:
    """Elimina el comentario del final de una línea, respetando las comillas.

    'ip: 10.0.0.0/8   # red interna'  ->  'ip: 10.0.0.0/8'
    "nombre: 'a # b'"                 ->  "nombre: 'a # b'"
    """
    resultado = []
    comilla = None

    for caracter in linea:
        if comilla:
            if caracter == comilla:
                comilla = None
            resultado.append(caracter)
        elif caracter in ("'", '"'):
            comilla = caracter
            resultado.append(caracter)
        elif caracter == "#":
            break
        else:
            resultado.append(caracter)

    return "".join(resultado).rstrip()


def _lista_en_linea(texto: str) -> list:
    """Interpreta una lista escrita en una sola línea: [1, 2, 3]"""
    interior = texto.strip()[1:-1].strip()
    if not interior:
        return []
    return [_convertir(p) for p in interior.split(",")]


# ----------------------------------------------------------------------
# Lector propio
# ----------------------------------------------------------------------
def _leer_bloque(lineas: list, inicio: int, sangria: int):
    """Lee un bloque de líneas con la misma sangría.

    Devuelve (contenido, siguiente_indice). El contenido puede ser un
    diccionario (si las líneas son 'clave: valor') o una lista (si empiezan
    con guion).
    """
    resultado = None
    i = inicio

    while i < len(lineas):
        numero, cruda = lineas[i]
        limpia = _quitar_comentario(cruda)

        if not limpia.strip():
            i += 1
            continue

        sangria_actual = len(limpia) - len(limpia.lstrip())

        if sangria_actual < sangria:
            break                      # terminó el bloque

        if sangria_actual > sangria:
            raise ErrorYAML(f"Sangría inesperada en la línea {numero}: '{cruda.strip()}'")

        contenido = limpia.strip()

        # ---- elemento de lista ----
        if contenido.startswith("- "):
            if resultado is None:
                resultado = []
            elif not isinstance(resultado, list):
                raise ErrorYAML(f"Línea {numero}: se mezcla lista con diccionario")
            resultado.append(_convertir(contenido[2:]))
            i += 1
            continue

        # ---- clave: valor ----
        if ":" not in contenido:
            raise ErrorYAML(f"Línea {numero}: falta ':' en '{contenido}'")

        clave, _, valor = contenido.partition(":")
        clave = clave.strip()
        valor = valor.strip()

        if resultado is None:
            resultado = {}
        elif not isinstance(resultado, dict):
            raise ErrorYAML(f"Línea {numero}: se mezcla diccionario con lista")

        if valor.startswith("[") and valor.endswith("]"):
            resultado[clave] = _lista_en_linea(valor)
            i += 1
        elif valor:
            resultado[clave] = _convertir(valor)
            i += 1
        else:
            # Sin valor en la misma línea. Puede ser una clave vacía o el
            # comienzo de un bloque anidado. Se distingue por la sangría de
            # la línea siguiente: si no es mayor que la actual, la clave está
            # vacía y lo que sigue son claves hermanas, no su contenido.
            sangria_hijo = _sangria_siguiente(lineas, i + 1, sangria)
            if sangria_hijo <= sangria_actual:
                resultado[clave] = None
                i += 1
            else:
                hijo, i = _leer_bloque(lineas, i + 1, sangria_hijo)
                resultado[clave] = hijo

    return resultado, i


def _sangria_siguiente(lineas: list, desde: int, sangria_padre: int) -> int:
    """Sangría de la próxima línea con contenido.

    Se usa para decidir si una clave sin valor abre un bloque anidado o
    simplemente está vacía. Si no quedan líneas, se considera vacía.
    """
    for j in range(desde, len(lineas)):
        limpia = _quitar_comentario(lineas[j][1])
        if not limpia.strip():
            continue
        return len(limpia) - len(limpia.lstrip())
    return sangria_padre


def _parsear(texto: str) -> dict:
    """Convierte el contenido de un archivo YAML en un diccionario."""
    lineas = [(n, l) for n, l in enumerate(texto.splitlines(), start=1)]
    resultado, _ = _leer_bloque(lineas, 0, 0)
    return resultado if resultado is not None else {}


# ----------------------------------------------------------------------
# Función pública
# ----------------------------------------------------------------------
def cargar(texto: str) -> dict:
    """Interpreta un texto en formato YAML.

    Usa PyYAML si está instalado; si no, el lector propio de este módulo.
    """
    if HAY_PYYAML:
        try:
            return _pyyaml.safe_load(texto) or {}
        except Exception as e:
            raise ErrorYAML(str(e))

    try:
        return _parsear(texto)
    except ErrorYAML:
        raise
    except Exception as e:
        raise ErrorYAML(f"No pude interpretar el archivo: {e}")


def motor() -> str:
    """Indica qué lector se está usando, para mostrarlo en la verificación."""
    return "PyYAML" if HAY_PYYAML else "lector interno"
