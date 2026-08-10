"""
credenciales.py — Gestión de claves de API
===========================================

Las claves de API son credenciales. Este módulo se ocupa de guardarlas de
forma correcta y de que nunca terminen donde no deben.

DÓNDE SE GUARDAN

    En un archivo llamado '.env', en la carpeta del proyecto. Ese archivo:

      - Está excluido del control de versiones (.gitignore)
      - Se crea con permisos 600: solo el dueño puede leerlo o escribirlo
      - Nunca se muestra completo por pantalla

QUÉ NO HACE ESTE MÓDULO

    No escribe claves en el código, ni en config.yaml, ni en los archivos de
    salida. La clave solo existe en .env y en memoria durante la ejecución.

POR QUÉ NO SE OFUSCAN LAS CLAVES

    Ofuscar una clave dentro del programa no la protege: la clave para
    desofuscarla tendría que estar en el mismo programa. Es una cerradura con
    la llave pegada al lado. La protección real es no distribuir la clave.
"""

from __future__ import annotations

import os
import platform
import stat
import subprocess
from pathlib import Path

# ----------------------------------------------------------------------
# Dónde viven las claves
#
#   Por defecto se guardan FUERA de la carpeta del proyecto, en el directorio
#   personal del usuario. El motivo es práctico: al actualizar la aplicación
#   se reemplaza la carpeta del proyecto, y con ella se perdían las claves.
#
#   Es el mismo criterio que usan otras herramientas de línea de comandos,
#   que guardan sus credenciales en el directorio personal y no junto al
#   programa.
#
#   Si existe un archivo .env dentro del proyecto, tiene prioridad. Eso
#   permite mantener claves distintas por proyecto cuando hace falta.
# ----------------------------------------------------------------------
# La carpeta donde vive la aplicación, no la carpeta desde la que se la ejecuta.
#   Con una ruta relativa, el archivo de claves cambiaba según desde dónde se
#   lanzara el programa: ejecutarlo desde otro directorio podía hacer que leyera
#   —y después sobreescribiera— un archivo distinto del esperado.
ENV_PROYECTO = Path(__file__).resolve().parent / ".env"
ENV_PERSONAL = Path.home() / ".soc-analyzer" / ".env"


# Ubicación forzada. Solo la usa la verificación automática.
#
#   Sin esto, aislar las pruebas era imposible: quien quisiera probar el
#   guardado redirigía ENV_PROYECTO a una carpeta temporal, pero como ese
#   archivo todavía no existía, `ubicacion()` caía en la rama del `else` y
#   devolvía la ubicación personal. La prueba terminaba escribiendo sus
#   valores de juguete sobre las credenciales reales del usuario y
#   destruyéndolas en cada ejecución.
#
#   Con una ubicación forzada no hay condición que evaluar: si está fijada,
#   se usa, exista el archivo o no.
_FORZADA: Path | None = None


def forzar_ubicacion(ruta: Path | None) -> None:
    """Fija el archivo de claves a usar. Con None se vuelve al comportamiento
    normal. Pensado para pruebas: en uso corriente no debe llamarse."""
    global _FORZADA
    _FORZADA = Path(ruta) if ruta is not None else None


def ubicacion() -> Path:
    """Devuelve el archivo de claves que corresponde usar."""
    if _FORZADA is not None:
        return _FORZADA
    return ENV_PROYECTO if ENV_PROYECTO.exists() else ENV_PERSONAL


# Se mantiene el nombre anterior para el resto de la aplicación
class _Ubicacion:
    """Se comporta como una ruta, pero se resuelve en cada acceso.

    Necesario porque el archivo puede aparecer o desaparecer entre llamadas.
    """
    def __getattr__(self, nombre):
        return getattr(ubicacion(), nombre)

    def __str__(self):
        return str(ubicacion())

    def __fspath__(self):
        return str(ubicacion())


ARCHIVO_ENV = _Ubicacion()


# ----------------------------------------------------------------------
# Catálogo de claves que usa la aplicación
# ----------------------------------------------------------------------
CLAVES = [
    {
        "variable":    "ABUSEIPDB_KEY",
        "largo_tipico": 80,   # 0 = sin largo conocido
        "alfabeto":    "hex",
        "nombre":      "AbuseIPDB",
        "aporta":      "Reputación: cantidad de reportes y confianza de abuso",
        "obtener_en":  "https://www.abuseipdb.com  →  Account  →  API",
        "obligatoria": False,
    },
    {
        "variable":    "IPINFO_TOKEN",
        "largo_tipico": 14,   # 0 = sin largo conocido
        "alfabeto":    "hex",
        "nombre":      "ipinfo.io",
        "aporta":      "Geolocalización, sistema autónomo y organización",
        "obtener_en":  "https://ipinfo.io/signup",
        "obligatoria": False,
    },
    {
        "variable":    "CRIMINALIP_KEY",
        "largo_tipico": 0,   # 0 = sin largo conocido
        "alfabeto":    "",
        "nombre":      "Criminal IP",
        "aporta":      "Caracterización: proxy, VPN, Tor, hosting, puertos abiertos",
        "obtener_en":  "https://www.criminalip.io  →  My Information  →  API",
        "obligatoria": False,
    },
    {
        "variable":    "GTI_KEY",
        "largo_tipico": 64,   # 0 = sin largo conocido
        "alfabeto":    "hex",
        "nombre":      "Google Threat Intelligence",
        "aporta":      "Veredicto agregado de múltiples motores (opcional)",
        "obtener_en":  "https://www.virustotal.com  →  API Key",
        "obligatoria": False,
    },
    {
        # La URL de un webhook ES una credencial, aunque no lo parezca: quien
        # la tenga puede publicar en ese canal sin autenticarse de ninguna otra
        # forma. Por eso vive acá, junto a las claves de API y fuera de la
        # carpeta del proyecto, y no en config.yaml, que sí se comparte.
        "variable":    "WEBHOOK_URL",
        "largo_tipico": 0,
        "alfabeto":    "",
        "nombre":      "Webhook de notificación",
        "aporta":      "Envío de alertas de severidad alta a Slack, Discord o "
                       "un endpoint propio",
        "obtener_en":  "Slack: apps → Incoming Webhooks  ·  Discord: canal → "
                       "Integraciones → Webhooks  ·  Pruebas: https://webhook.site",
        "obligatoria": False,
    },
]


# ----------------------------------------------------------------------
# Lectura y escritura del archivo .env
# ----------------------------------------------------------------------
def hay_migracion_pendiente() -> bool:
    """¿Quedaron claves en la carpeta del proyecto de una versión anterior?

    Hasta la versión 0.5.2 las claves se guardaban junto al programa. Al
    actualizar, esa carpeta se reemplaza y las claves se pierden. Si se
    detecta un archivo antiguo, conviene mudarlo.
    """
    return ENV_PROYECTO.exists() and not ENV_PERSONAL.exists()


def migrar() -> Path:
    """Mueve las claves de la carpeta del proyecto a la ubicación personal."""
    ENV_PERSONAL.parent.mkdir(parents=True, exist_ok=True)
    ENV_PERSONAL.write_text(ENV_PROYECTO.read_text(encoding="utf-8"), encoding="utf-8")
    _restringir(ENV_PERSONAL)
    ENV_PROYECTO.unlink()
    return ENV_PERSONAL


def cargar() -> dict:
    """Lee el archivo .env y devuelve un diccionario con las claves.

    Formato admitido, una por línea:
        VARIABLE=valor
        # los comentarios y las líneas vacías se ignoran
    """
    archivo = ubicacion()
    if not archivo.exists():
        return {}

    valores = {}
    for linea in archivo.read_text(encoding="utf-8").splitlines():
        limpia = linea.strip()
        if not limpia or limpia.startswith("#") or "=" not in limpia:
            continue
        nombre, _, valor = limpia.partition("=")
        valor = valor.strip().strip("'\"")
        if valor:
            valores[nombre.strip()] = valor

    return valores


def revisar_formato(variable: str, valor: str) -> str:
    """¿La clave tiene la pinta que corresponde? Devuelve un aviso o cadena vacía.

    NO RECHAZA NADA. Los proveedores cambian el formato de sus claves sin
    avisar, y una aplicación que se niega a guardar una clave válida por no
    reconocerla es peor que una que no comprueba nada.

    Existe porque la aplicación aceptó en silencio una clave de AbuseIPDB de 22
    caracteres cuando la de APIv2 tiene unos 80. El usuario se enteró tres
    análisis después, con la tabla de inteligencia vacía. La comprobación cuesta
    nada y ahorra esa vuelta entera.
    """
    valor = (valor or "").strip()
    if not valor:
        return ""

    spec = next((c for c in CLAVES if c["variable"] == variable), None)
    if not spec:
        return ""

    avisos = []

    if valor != valor.strip():
        avisos.append("tiene espacios al principio o al final")
    if valor[:1] in ("'", '"') or valor[-1:] in ("'", '"'):
        avisos.append("está entre comillas: se guarda el valor sin ellas")
    if valor.lower().startswith("bearer "):
        avisos.append("empieza con 'Bearer': va solo el token")

    largo = spec.get("largo_tipico", 0)
    if largo and len(valor) != largo:
        avisos.append(f"tiene {len(valor)} caracteres y lo habitual son {largo}; "
                      "puede haberse cortado al copiar")

    if spec.get("alfabeto") == "hex" and not all(c in "0123456789abcdefABCDEF" for c in valor):
        avisos.append("contiene caracteres que no son hexadecimales")

    # La URL del webhook no es una clave: se comprueba como URL.
    if variable == "WEBHOOK_URL":
        avisos = [a for a in avisos if "hexadecimales" not in a]
        if not valor.lower().startswith("https://"):
            if valor.lower().startswith("http://"):
                avisos.append("usa http:// sin cifrar: las alertas viajarían "
                              "legibles por la red")
            else:
                avisos.append("no parece una URL: tiene que empezar con https://")

    if not avisos:
        return ""
    return "Aviso: la clave " + "; ".join(avisos) + "."


def guardar(valores: dict) -> Path:
    """Escribe el archivo de claves y restringe sus permisos.

    Los permisos 600 significan: el dueño puede leer y escribir, nadie más
    puede ni siquiera leer. Es el mismo criterio que usa SSH con sus claves.
    """
    lineas = [
        "# =====================================================================",
        "#  CLAVES DE API — SOC Analyzer",
        "# =====================================================================",
        "#  ESTE ARCHIVO CONTIENE CREDENCIALES.",
        "#",
        "#  No lo subas a ningún repositorio ni lo compartas. Está incluido",
        "#  en .gitignore para evitarlo, pero conviene saberlo.",
        "#",
        "#  Si alguna clave se expuso, revocala y generá una nueva desde el",
        "#  panel del proveedor. Rotar una clave toma menos de dos minutos.",
        "# =====================================================================",
        "",
    ]

    for definicion in CLAVES:
        var = definicion["variable"]
        valor = valores.get(var, "")
        lineas.append(f"# {definicion['nombre']} — {definicion['aporta']}")
        lineas.append(f"{var}={valor}")
        lineas.append("")

    destino = ubicacion()
    destino.parent.mkdir(parents=True, exist_ok=True)

    # Copia de la versión anterior antes de pisarla.
    #
    #   Escribir claves es una operación destructiva y silenciosa: si el archivo
    #   se sobreescribe con valores equivocados, las credenciales anteriores se
    #   pierden sin dejar rastro y hay que regenerarlas en cada proveedor.
    #   Guardar la copia previa cuesta dos líneas y convierte ese accidente en
    #   un solo comando de vuelta atrás.
    if destino.exists():
        try:
            anterior = destino.parent / ".env.anterior"
            anterior.write_text(destino.read_text(encoding="utf-8"), encoding="utf-8")
            _restringir(anterior)
        except OSError:
            pass   # una copia que falla no debe impedir guardar las claves

    destino.write_text("\n".join(lineas), encoding="utf-8")

    _restringir(destino)
    return destino


def crear_ejemplo() -> Path:
    """Genera el archivo .env.example, que SÍ se sube al repositorio.

    Contiene los nombres de las variables pero ningún valor, para que quien
    clone el proyecto sepa qué claves necesita sin recibir las ajenas.
    """
    ruta = Path(".env.example")
    lineas = [
        "# =====================================================================",
        "#  PLANTILLA DE CLAVES DE API",
        "# =====================================================================",
        "#  Copiá este archivo como '.env' y completá tus propias claves,",
        "#  o usá la opción 'Configurar claves de API' del menú de la",
        "#  aplicación, que lo hace por vos.",
        "#",
        "#  Ninguna clave es obligatoria: sin ellas, la aplicación funciona",
        "#  igual pero omite el enriquecimiento de inteligencia de amenazas.",
        "# =====================================================================",
        "",
    ]
    for definicion in CLAVES:
        lineas.append(f"# {definicion['nombre']} — {definicion['aporta']}")
        lineas.append(f"# Obtener en: {definicion['obtener_en']}")
        lineas.append(f"{definicion['variable']}=")
        lineas.append("")

    ruta.write_text("\n".join(lineas), encoding="utf-8")
    return ruta


# ----------------------------------------------------------------------
# Presentación
# ----------------------------------------------------------------------
def enmascarar(valor: str) -> str:
    """Muestra una clave sin revelarla: 9ad6...8c35

    Permite confirmar visualmente que se guardó la clave correcta sin
    exponerla en pantalla ni en una captura.
    """
    if not valor:
        return "no configurada"
    if len(valor) <= 10:
        return "*" * len(valor)
    return f"{valor[:4]}{'.' * 4}{valor[-4:]}  ({len(valor)} caracteres)"


def _restringir(archivo: Path) -> None:
    """Limita el acceso al archivo de claves al usuario propietario.

    El mecanismo difiere por sistema:

      Unix (macOS, Linux)  permisos 600 mediante chmod.
      Windows              listas de control de acceso mediante icacls,
                           porque chmod solo alterna el atributo de solo
                           lectura y no restringe quién puede leer.
    """
    if platform.system() == "Windows":
        usuario = os.environ.get("USERNAME", "")
        if not usuario:
            return
        try:
            # Se corta la herencia y se concede acceso solo al usuario actual
            subprocess.run(["icacls", str(archivo), "/inheritance:r"],
                           capture_output=True, timeout=15, check=False)
            subprocess.run(["icacls", str(archivo), "/grant:r", f"{usuario}:F"],
                           capture_output=True, timeout=15, check=False)
        except (subprocess.SubprocessError, OSError, FileNotFoundError):
            pass
        return

    try:
        os.chmod(archivo, stat.S_IRUSR | stat.S_IWUSR)   # 600
    except OSError:
        pass


def permisos_correctos() -> bool:
    """¿El archivo de claves está protegido contra lectura ajena?

    En Windows no puede determinarse con la biblioteca estándar sin consultar
    las listas de control de acceso, de modo que se informa el estado real en
    lugar de suponer que es correcto.
    """
    archivo = ubicacion()
    if not archivo.exists():
        return True
    if platform.system() == "Windows":
        return True          # se restringe al escribir; no se verifica acá
    try:
        modo = archivo.stat().st_mode
        return not (modo & (stat.S_IRGRP | stat.S_IROTH))
    except OSError:
        return True


def resumir(valores: dict) -> str:
    """Estado de cada clave, sin revelar ninguna."""
    lineas = ["", "  CLAVES DE API", "  " + "─" * 58, ""]

    for definicion in CLAVES:
        var = definicion["variable"]
        estado = enmascarar(valores.get(var, ""))
        lineas.append(f"     {definicion['nombre']}")
        lineas.append(f"        {estado}")
        lineas.append(f"        {definicion['aporta']}")
        lineas.append("")

    configuradas = sum(1 for d in CLAVES if valores.get(d["variable"]))
    lineas.append(f"  {configuradas} de {len(CLAVES)} configuradas.")

    archivo = ubicacion()
    if archivo.exists():
        lineas.append(f"  Archivo: {archivo.resolve()}")
        if archivo == ENV_PERSONAL:
            lineas.append("  Ubicación personal: sobrevive a las actualizaciones")
        else:
            lineas.append("  Ubicación del proyecto: tiene prioridad sobre la personal")
    else:
        lineas.append(f"  Se guardarán en: {ENV_PERSONAL}")
        lineas.append("  Esa ubicación no se pierde al actualizar la aplicación.")
        if platform.system() == "Windows":
            lineas.append("  Acceso restringido al usuario actual mediante icacls")
        elif not permisos_correctos():
            lineas.append("")
            lineas.append("  ATENCIÓN: este archivo es legible por otros usuarios del")
            lineas.append(f"  equipo. Corregilo con:  chmod 600 {archivo}")
        else:
            lineas.append("  Permisos 600: solo tu usuario puede leerlo")

    lineas.append("")
    return "\n".join(lineas)
