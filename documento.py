"""
documento.py — Generación del informe en PDF
=============================================

Convierte el informe a un documento con formato profesional: portada,
encabezado y pie en cada página, numeración, tablas con estilo y saltos
de página controlados.

CÓMO FUNCIONA

    1. El informe se genera en Markdown (módulo informe.py). Esa es la
       única fuente de contenido.
    2. Este módulo lo convierte a HTML y le aplica una hoja de estilos
       pensada para impresión.
    3. Si el equipo tiene un conversor disponible, produce el PDF
       directamente. Si no, deja el HTML listo para abrir en el navegador
       e imprimir a PDF con dos clics.

POR QUÉ NO SE USA UNA BIBLIOTECA DE PDF

    Las bibliotecas de generación de PDF en Python requieren instalación,
    y en macOS con Homebrew y en Linux reciente esa instalación falla por
    PEP 668. Este enfoque usa lo que ya está en el equipo: el navegador
    sabe imprimir a PDF, y la mayoría de los equipos tienen alguno de los
    conversores que se prueban.

QUÉ NO HACE UN MODELO DE LENGUAJE

    El formato, la tipografía, la numeración de páginas y la estructura
    del documento se definen acá, en la hoja de estilos. Un modelo de
    lenguaje produce texto; no controla la maquetación.
"""

from __future__ import annotations

import html as _html
import os
import platform
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path


# ======================================================================
#  1. CONVERSIÓN DE MARKDOWN A HTML
#     Cubre el subconjunto que genera informe.py, sin dependencias.
# ======================================================================
def _inline(texto: str) -> str:
    """Aplica el formato dentro de una línea: negrita, código, cursiva."""
    t = _html.escape(texto)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", t)
    return t


def _tabla(filas: list) -> str:
    """Convierte un bloque de filas Markdown en una tabla HTML."""
    def celdas(linea):
        partes = [c.strip() for c in linea.strip().strip("|").split("|")]
        return partes

    encabezado = celdas(filas[0])
    cuerpo = [celdas(f) for f in filas[2:]]        # filas[1] es el separador

    # Una tabla de dos columnas sin encabezado real se usa como ficha de datos
    ficha = all(not c for c in encabezado)

    salida = ['<table class="ficha">' if ficha else "<table>"]
    if not ficha:
        salida.append("<thead><tr>")
        for c in encabezado:
            salida.append(f"<th>{_inline(c)}</th>")
        salida.append("</tr></thead>")
    salida.append("<tbody>")
    for fila in cuerpo:
        salida.append("<tr>")
        for i, c in enumerate(fila):
            clase = ' class="etiqueta"' if ficha and i == 0 else ""
            salida.append(f"<td{clase}>{_inline(c)}</td>")
        salida.append("</tr>")
    salida.append("</tbody></table>")
    return "".join(salida)


def markdown_a_html(texto: str) -> str:
    """Convierte el Markdown del informe en el cuerpo HTML."""
    lineas = texto.splitlines()
    salida = []
    i = 0
    lista_abierta = False

    def cerrar_lista():
        nonlocal lista_abierta
        if lista_abierta:
            salida.append("</ul>")
            lista_abierta = False

    while i < len(lineas):
        linea = lineas[i]
        limpia = linea.strip()

        # --- tabla ---
        if limpia.startswith("|") and i + 1 < len(lineas) and \
           set(lineas[i + 1].strip()) <= set("|-: "):
            cerrar_lista()
            bloque = []
            while i < len(lineas) and lineas[i].strip().startswith("|"):
                bloque.append(lineas[i])
                i += 1
            salida.append(_tabla(bloque))
            continue

        # --- bloque de HTML crudo (gráficos SVG) ---
        #
        #   Todo lo que va entre estas marcas pasa tal cual al documento. Es la
        #   vía por la que el informe inserta gráficos: SVG es marcado, no una
        #   imagen generada, así que no hace falta ninguna biblioteca externa y
        #   el resultado es vectorial —se ve nítido a cualquier escala y en la
        #   impresión—. En el Markdown el bloque queda como texto y por eso el
        #   informe incluye además una versión en tabla de los mismos datos.
        if limpia == "<!--HTML-->":
            cerrar_lista()
            i += 1
            bloque = []
            while i < len(lineas) and lineas[i].strip() != "<!--/HTML-->":
                bloque.append(lineas[i])
                i += 1
            i += 1
            salida.append("\n".join(bloque))
            continue

        # --- separador ---
        if limpia == "---":
            cerrar_lista()
            salida.append('<hr class="seccion">')
            i += 1
            continue

        # --- encabezados ---
        if limpia.startswith("### "):
            cerrar_lista()
            salida.append(f"<h3>{_inline(limpia[4:])}</h3>")
            i += 1
            continue
        if limpia.startswith("## "):
            cerrar_lista()
            salida.append(f'<h2>{_inline(limpia[3:])}</h2>')
            i += 1
            continue
        if limpia.startswith("# "):
            cerrar_lista()
            i += 1          # el título va en la portada, no en el cuerpo
            continue

        # --- cita ---
        if limpia.startswith("> "):
            cerrar_lista()
            bloque = []
            while i < len(lineas) and lineas[i].strip().startswith("> "):
                bloque.append(lineas[i].strip()[2:])
                i += 1
            salida.append(f'<div class="nota">{_inline(" ".join(bloque))}</div>')
            continue

        # --- lista ---
        if limpia.startswith("- ") or re.match(r"^\d+\.\s", limpia):
            if not lista_abierta:
                salida.append("<ul>")
                lista_abierta = True
            contenido = limpia[2:] if limpia.startswith("- ") else \
                        re.sub(r"^\d+\.\s", "", limpia)
            salida.append(f"<li>{_inline(contenido)}</li>")
            i += 1
            continue

        # --- línea en blanco ---
        if not limpia:
            cerrar_lista()
            i += 1
            continue

        # --- párrafo ---
        cerrar_lista()
        bloque = []
        while i < len(lineas) and lineas[i].strip() and \
              not lineas[i].strip().startswith(("|", "#", "- ", "> ", "---")):
            bloque.append(lineas[i].strip())
            i += 1
        salida.append(f"<p>{_inline(' '.join(bloque))}</p>")

    cerrar_lista()
    return "\n".join(salida)


# ======================================================================
#  2. HOJA DE ESTILOS
#     Define portada, encabezado, pie, numeración y tipografía.
# ======================================================================
ESTILOS = """
@page {
  size: A4;
  margin: 22mm 18mm 20mm 18mm;
  @top-right { content: "TLP:__TLP__"; font-size: 8pt; color: #C00000; }
  @bottom-center {
    content: "Confidencial · Página " counter(page) " de " counter(pages);
    font-size: 8pt; color: #808080;
  }
}

* { box-sizing: border-box; }

body {
  font-family: "Helvetica Neue", Helvetica, Arial, sans-serif;
  font-size: 10.5pt;
  line-height: 1.5;
  color: #1a1a1a;
  margin: 0;
  padding: 0;
}

/* ---------- Portada ---------- */
.portada {
  height: 235mm;
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: center;
  text-align: center;
  page-break-after: always;
}
.portada .marca {
  font-size: 9pt; font-weight: 700; color: #C00000;
  letter-spacing: 2px; margin-bottom: 45mm;
}
.portada h1 {
  font-size: 26pt; font-weight: 700; color: #1F3864;
  margin: 0 0 6mm 0; line-height: 1.25; border: none; padding: 0;
}
.portada .subtitulo { font-size: 13pt; color: #595959; margin-bottom: 30mm; }
.portada .organizacion {
  font-size: 17pt; font-weight: 700; color: #1a1a1a; margin-bottom: 3mm;
}
.portada .meta { font-size: 10pt; color: #595959; margin-bottom: 45mm; }
.portada .aviso { font-size: 8.5pt; color: #808080; max-width: 110mm; }

/* ---------- Encabezados ---------- */
h2 {
  font-size: 15pt; font-weight: 700; color: #1F3864;
  border-bottom: 1.5pt solid #1F3864;
  padding-bottom: 2mm; margin: 9mm 0 4mm 0;
  page-break-after: avoid;
}
h3 {
  font-size: 11.5pt; font-weight: 700; color: #2E5C8A;
  margin: 6mm 0 2.5mm 0;
  page-break-after: avoid;
}

p { margin: 0 0 3mm 0; text-align: justify; }
ul { margin: 0 0 3mm 0; padding-left: 6mm; }
li { margin-bottom: 1.2mm; text-align: justify; }

code {
  font-family: "SF Mono", Menlo, Consolas, monospace;
  font-size: 9pt; background: #f2f2f2; padding: 0.4mm 1.2mm;
  border-radius: 1mm;
  /* Los espacios consecutivos se conservan. Sin esto, HTML los colapsa y la
     franja horaria de la cronología —donde la posición de cada marca es el
     dato— se convierte en una fila de símbolos pegados, sin significado.
     'pre-wrap' y no 'pre' para que una cadena larga pueda cortarse de línea. */
  white-space: pre-wrap;
}

.portada .firma {
  margin-top: 14mm; padding-top: 4mm; border-top: 0.5pt solid #c9ced8;
  display: inline-block;
}
.portada .firma .nombre { font-size: 11pt; color: #1e2a3a; font-weight: 600; }
.portada .firma .cargo  { font-size: 9pt;  color: #6b7480; margin-top: 1mm; }

/* Contenedor del gráfico de la cronología. El SVG se escala al ancho de la
   caja y no se parte entre páginas. */
.grafico { margin: 4mm 0 6mm 0; page-break-inside: avoid; }
.grafico svg { width: 100%; height: auto; }

hr.seccion { border: none; border-top: 0.5pt solid #d9d9d9; margin: 6mm 0; }

/* ---------- Tablas ---------- */
table {
  width: 100%; border-collapse: collapse;
  margin: 3mm 0 5mm 0; font-size: 9pt;
  page-break-inside: avoid;
}
thead { background: #1F3864; }
th {
  color: #ffffff; font-weight: 700; text-align: left;
  padding: 2mm 2.5mm; border: 0.5pt solid #1F3864;
}
td {
  padding: 1.8mm 2.5mm; border: 0.5pt solid #d9d9d9;
  vertical-align: top; text-align: left;
}
tbody tr:nth-child(even) { background: #f6f7f9; }
table.ficha td.etiqueta {
  font-weight: 600; width: 34%; background: #f2f2f2;
}

/* ---------- Notas destacadas ---------- */
.nota {
  background: #FFF8E1; border-left: 2.5pt solid #BF9000;
  padding: 3mm 4mm; margin: 3mm 0 5mm 0;
  font-size: 9.5pt; text-align: justify;
  page-break-inside: avoid;
}

/* ---------- Cierre ---------- */
.cierre {
  margin-top: 10mm; padding-top: 3mm;
  border-top: 0.5pt solid #d9d9d9;
  text-align: center; font-size: 8.5pt;
  font-weight: 700; color: #C00000;
}

@media screen {
  body { max-width: 200mm; margin: 0 auto; padding: 12mm; background: #fff; }
  .portada { height: auto; padding: 40mm 0; }
}
"""


PLANTILLA = """<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<title>Informe de incidente — {organizacion}</title>
<style>{estilos}</style>
</head>
<body>

<div class="portada">
  <div class="marca">{tlp_resaltado} · CONFIDENCIAL</div>
  <h1>Informe de incidente<br>de ciberseguridad</h1>
  <div class="subtitulo">Análisis post mortem</div>
  <div class="organizacion">{organizacion}</div>
  <div class="meta">{fecha}</div>
  {firma}
  <div class="aviso">
    Documento confidencial. Contiene información sobre un incidente de
    seguridad y detalles de la infraestructura afectada.
    Clasificado {tlp_resaltado}. {manejo}
  </div>
</div>

{cuerpo}

<div class="cierre">{tlp_resaltado} — Documento confidencial</div>

</body>
</html>
"""


# Con quién puede compartirse el documento, según TLP 2.0.
#
#   La portada rotulaba TLP:AMBER y a continuación exigía "destinatarios
#   designados", que es una restricción distinta y más estrecha. Eran dos
#   textos independientes que nadie mantenía sincronizados; ante dos reglas,
#   el lector aplica la que le conviene y la clasificación deja de restringir.
#   Ahora la instrucción se deriva de la etiqueta y no puede discrepar.
MANEJO_TLP = {
    "CLEAR": "difusión sin restricción",
    "GREEN": "puede compartirse dentro de la comunidad del destinatario, "
             "pero no es de difusión pública",
    "AMBER": "puede compartirse dentro de la organización del destinatario y "
             "con sus clientes, según necesidad de conocer",
    "RED": "no puede redistribuirse; queda limitado a los destinatarios "
           "nominados en este documento",
}


def etiqueta_tlp(nivel: str) -> str:
    """La etiqueta con la palabra AMBER destacada.

    En un vistazo rápido a la portada, lo que distingue este documento de uno
    de difusión libre es esa palabra. El sufijo +STRICT acota su alcance pero
    no es la señal de alarma.
    """
    nivel = (nivel or "").strip().upper()
    if "AMBER" in nivel:
        return "TLP:" + nivel.replace("AMBER", "<strong>AMBER</strong>", 1)
    return f"TLP:{_html.escape(nivel)}"


def manejo_tlp(nivel: str, organizacion: str = "") -> str:
    """Con quién puede compartirse el documento, según TLP 2.0.

    En AMBER+STRICT la organización se nombra en lugar de aludirla. «La
    organización del destinatario» obliga a quien recibe el informe a deducir
    de cuál se trata, y una instrucción de manejo que hay que interpretar deja
    de restringir con precisión.
    """
    nivel = (nivel or "").strip().upper()
    org = (organizacion or "").strip()
    nombre = _html.escape(org) if org else "la organización del destinatario"

    if nivel == "AMBER+STRICT":
        return (f"El destinatario puede compartir esta información únicamente "
                f"dentro de {nombre}, y solo con personal que tenga necesidad "
                f"de conocer, con el fin de proteger a la organización y "
                f"prevenir daño adicional. No puede compartirse con clientes, "
                f"terceros, proveedores ni contratistas del destinatario.")

    return MANEJO_TLP.get(nivel, "consultar con el emisor antes de redistribuir")


def generar_html(markdown: str, organizacion: str = "",
                 analista: str = "", cargo: str = "",
                 clasificacion: str = "AMBER+STRICT") -> str:
    """Produce el documento HTML completo, listo para imprimir."""
    tlp = (clasificacion or "AMBER+STRICT").strip().upper()
    # La marca de clasificación se repite en el encabezado de cada página. Si
    # solo cambiara la portada, un documento del que se imprime una hoja suelta
    # viajaría rotulado con una clasificación que no es la suya.
    return PLANTILLA.format(
        estilos=ESTILOS.replace("__TLP__", tlp),
        tlp_resaltado=etiqueta_tlp(tlp),
        manejo=manejo_tlp(tlp, organizacion),
        organizacion=_html.escape(organizacion or "Organización analizada"),
        firma=(f'<div class="firma"><div class="nombre">{_html.escape(analista)}</div>'
               f'<div class="cargo">{_html.escape(cargo)}</div></div>'
               if analista else ""),
        fecha=datetime.now().strftime("%d de %B de %Y").replace(
            "January", "enero").replace("February", "febrero").replace(
            "March", "marzo").replace("April", "abril").replace(
            "May", "mayo").replace("June", "junio").replace(
            "July", "julio").replace("August", "agosto").replace(
            "September", "septiembre").replace("October", "octubre").replace(
            "November", "noviembre").replace("December", "diciembre"),
        cuerpo=markdown_a_html(markdown),
    )


# ======================================================================
#  3. CONVERSIÓN A PDF
#     Se prueban los conversores habituales, en orden de calidad.
# ======================================================================
# Nombres de ejecutable que se buscan en el PATH, válidos en cualquier
# sistema. Se prueban primero porque no dependen de rutas de instalación.
EJECUTABLES = [
    "google-chrome", "google-chrome-stable", "chrome",
    "chromium", "chromium-browser",
    "microsoft-edge", "msedge", "brave-browser",
]

# Rutas habituales de instalación, por sistema operativo. Se usan cuando el
# ejecutable no está en el PATH, que es lo normal en macOS y en Windows.
RUTAS_POR_SISTEMA = {
    "Darwin": [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
    ],
    "Windows": [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
    ],
    "Linux": [
        "/usr/bin/google-chrome", "/usr/bin/chromium",
        "/usr/bin/chromium-browser", "/snap/bin/chromium",
        "/opt/google/chrome/chrome",
    ],
}


def _buscar_navegador() -> str:
    """Busca un navegador basado en Chromium, que sabe imprimir a PDF.

    Se prueba primero el PATH, que funciona igual en los tres sistemas, y
    después las rutas de instalación propias de cada uno. En Windows se
    consulta además la carpeta de datos del usuario, donde Chrome se instala
    cuando no se dispone de permisos de administrador.
    """
    for nombre in EJECUTABLES:
        ruta = shutil.which(nombre)
        if ruta:
            return ruta

    sistema = platform.system()
    candidatos = list(RUTAS_POR_SISTEMA.get(sistema, []))

    if sistema == "Windows":
        local = os.environ.get("LOCALAPPDATA", "")
        if local:
            candidatos.append(str(Path(local) / "Google" / "Chrome" /
                                  "Application" / "chrome.exe"))
            candidatos.append(str(Path(local) / "Microsoft" / "Edge" /
                                  "Application" / "msedge.exe"))

    for candidato in candidatos:
        if Path(candidato).exists():
            return candidato

    return ""


def conversores_disponibles() -> list:
    """Lista los conversores presentes en el equipo."""
    encontrados = []
    navegador = _buscar_navegador()
    if navegador:
        encontrados.append(("navegador", Path(navegador).name))
    if shutil.which("wkhtmltopdf"):
        encontrados.append(("wkhtmltopdf", "wkhtmltopdf"))
    if shutil.which("soffice") or shutil.which("libreoffice"):
        encontrados.append(("libreoffice", "LibreOffice"))
    return encontrados


def a_pdf(ruta_html: Path, ruta_pdf: Path,
          clasificacion: str = "AMBER+STRICT") -> tuple[bool, str]:
    """Intenta convertir el HTML a PDF. Devuelve (exito, detalle)."""
    # wkhtmltopdf primero: permite definir encabezado y pie con numeración
    # de páginas, que es lo que exige un documento de este tipo.
    if shutil.which("wkhtmltopdf"):
        try:
            subprocess.run(
                ["wkhtmltopdf",
                 "--enable-local-file-access",
                 "--page-size", "A4",
                 "--margin-top", "22", "--margin-bottom", "20",
                 "--margin-left", "18", "--margin-right", "18",
                 "--header-right", f"TLP:{(clasificacion or 'AMBER+STRICT').strip().upper()}",
                 "--header-font-size", "8",
                 "--header-spacing", "6",
                 "--footer-center", "Confidencial · Página [page] de [topage]",
                 "--footer-font-size", "8",
                 "--footer-spacing", "6",
                 str(ruta_html.resolve()), str(ruta_pdf.resolve())],
                capture_output=True, timeout=120, check=False,
            )
            if ruta_pdf.exists() and ruta_pdf.stat().st_size > 1000:
                return True, "wkhtmltopdf"
        except (subprocess.SubprocessError, OSError):
            pass

    # Navegador basado en Chromium: mejor render de CSS moderno. Su
    # encabezado y pie no son configurables desde la línea de comandos,
    # de modo que se emiten sin ellos y la numeración queda en el HTML.
    navegador = _buscar_navegador()
    if navegador:
        try:
            subprocess.run(
                [navegador, "--headless", "--disable-gpu", "--no-sandbox",
                 f"--print-to-pdf={ruta_pdf.resolve()}",
                 f"file://{ruta_html.resolve()}"],
                capture_output=True, timeout=120, check=False,
            )
            if ruta_pdf.exists() and ruta_pdf.stat().st_size > 1000:
                return True, Path(navegador).name
        except (subprocess.SubprocessError, OSError):
            pass

    return False, "no se encontró ningún conversor en este equipo"


def instrucciones_manuales(ruta_html: Path) -> str:
    """Explica cómo obtener el PDF sin conversor automático."""
    return "\n".join([
        "",
        "  CÓMO OBTENER EL PDF",
        "  " + "-" * 58,
        "",
        "  No se encontró un conversor automático, pero el documento ya está",
        "  maquetado. Para obtener el PDF:",
        "",
        f"     1. Abrí este archivo:",
        f"        {ruta_html.resolve()}",
        "",
        "     2. En el navegador, Archivo > Imprimir  (o Cmd+P)",
        "",
        "     3. Elegí 'Guardar como PDF' y confirmá.",
        "",
        "  El resultado es idéntico al de la conversión automática: el diseño,",
        "  la numeración de páginas y los encabezados están en el documento.",
        "",
        "  Para que la conversión sea automática en el futuro, alcanza con",
        "  tener instalado Google Chrome, Edge, Brave o Chromium.",
        "",
        {"Darwin":  "     macOS:    brew install --cask google-chrome",
         "Windows": "     Windows:  winget install Google.Chrome",
         "Linux":   "     Linux:    sudo apt install chromium-browser"}.get(
             platform.system(), ""),
        "",
    ])


def guardar(markdown: str, carpeta: str = "output", organizacion: str = "",
            analista: str = "", cargo: str = "",
            clasificacion: str = "AMBER+STRICT") -> tuple[Path, Path | None, str]:
    """Genera el HTML maquetado e intenta producir el PDF.

    Devuelve (ruta_html, ruta_pdf_o_None, detalle).
    """
    destino = Path(carpeta)
    destino.mkdir(parents=True, exist_ok=True)

    ruta_html = destino / "informe_incidente.html"
    ruta_html.write_text(
        generar_html(markdown, organizacion, analista, cargo, clasificacion),
                         encoding="utf-8")

    ruta_pdf = destino / "informe_incidente.pdf"
    exito, detalle = a_pdf(ruta_html, ruta_pdf, clasificacion)

    return ruta_html, (ruta_pdf if exito else None), detalle
