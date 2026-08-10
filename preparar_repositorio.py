#!/usr/bin/env python3
"""
preparar_repositorio.py — Deja el proyecto listo para publicar en GitHub

QUÉ HACE

    1. Crea el .gitignore, que decide qué NO se publica.
    2. Crea el .env.example, la plantilla de claves sin valores.
    3. Arma la carpeta ejemplos/ con el informe y la regla de muestra.
    4. REVISA qué archivos se subirían y avisa si alguno parece sensible.
    5. Prepara el historial local con git.
    6. Te muestra los dos comandos que faltan para publicar.

QUÉ NO HACE

    No publica nada. Los pasos 1 a 5 ocurren en tu computadora y no salen
    de ahí. Publicar requiere tu cuenta de GitHub, y ese comando lo
    ejecutás vos después de revisar la lista de archivos.

    Esa separación es a propósito: subir a un repositorio es irreversible en
    la práctica. Aunque después borres un archivo, queda en el historial, y
    pasar un repositorio de privado a público es un clic. Conviene mirar la
    lista antes, una vez, con tiempo.

CÓMO SE USA

    Poné este archivo en la carpeta del proyecto y ejecutá:

        python3 preparar_repositorio.py

    Para ver qué haría sin tocar nada:

        python3 preparar_repositorio.py --simular
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

# ----------------------------------------------------------------------
# Qué NO se publica
#
#   Cada línea responde a un motivo, no a una costumbre. Los comentarios
#   quedan en el archivo generado para que quien lo lea después entienda
#   por qué está ahí y no lo saque sin pensarlo.
# ----------------------------------------------------------------------
GITIGNORE = """# =====================================================================
#  Qué NO se publica en el repositorio
# =====================================================================

# --- Credenciales -----------------------------------------------------
# Claves de API y URL del webhook. La URL de un webhook es una credencial
# aunque no lo parezca: quien la tenga puede publicar en ese canal.
.env
.env.local
*.key
*.pem

# --- Resultados del análisis ------------------------------------------
# El informe generado está clasificado y puede contener nombres de cuenta,
# archivos y direcciones de una organización real. Se regenera ejecutando
# la aplicación, así que no hay nada que perder.
# Los ejemplos publicados viven en ejemplos/, con datos sintéticos.
output/
cache/

# --- Configuración local ----------------------------------------------
# Trae el nombre del analista, la organización y el número de ticket.
# La aplicación lo crea sola en el primer arranque.
config.yaml

# --- Respaldos del instalador -----------------------------------------
*.respaldo-*
*.backup-*

# --- Python -----------------------------------------------------------
__pycache__/
*.pyc
*.pyo
.venv/
venv/

# --- Sistema operativo ------------------------------------------------
.DS_Store
Thumbs.db
"""

ENV_EXAMPLE = """# =====================================================================
#  Plantilla de credenciales
# =====================================================================
#  Este archivo NO contiene claves: solo indica cuáles hacen falta.
#
#  La aplicación las gestiona sola desde el menú, opción 10, y las guarda
#  en ~/.soc-analyzer/ con permisos restringidos. No hace falta editar
#  este archivo a mano ni definir variables de entorno.
#
#  Las cinco son OPCIONALES. Sin ninguna, el análisis y el informe se
#  generan igual; lo que falta es el contexto externo sobre las
#  direcciones de origen.
# =====================================================================

# Reputación: cuántos operadores reportaron la dirección
# https://www.abuseipdb.com  ->  Account  ->  API
ABUSEIPDB_KEY=

# Geolocalización, organización y sistema autónomo
# https://ipinfo.io/signup
IPINFO_TOKEN=

# Caracterización: VPN, proxy, Tor, hosting, puertos expuestos
# https://www.criminalip.io  ->  My Information  ->  API
CRIMINALIP_KEY=

# Veredicto agregado de múltiples motores de análisis
# https://www.virustotal.com  ->  API Key
GTI_KEY=

# Envío de alertas de severidad alta a Slack, Discord o un endpoint propio
# Slack:   apps -> Incoming Webhooks
# Discord: canal -> Integraciones -> Webhooks
# Pruebas: https://webhook.site
WEBHOOK_URL=
"""

# Patrones que delatan una credencial dentro de un archivo que se subiría.
SOSPECHOSOS = [
    (re.compile(r"hooks\.slack\.com/services/\S+"), "URL de webhook de Slack"),
    (re.compile(r"discord(app)?\.com/api/webhooks/\S+"), "URL de webhook de Discord"),
    (re.compile(r"webhook\.site/[0-9a-f-]{20,}"), "URL de webhook.site"),
    (re.compile(r"\b[A-Fa-f0-9]{64}\b"), "cadena de 64 caracteres hexadecimales"),
    (re.compile(r"(?i)(api[_-]?key|token|secret|password)\s*[:=]\s*['\"]?\S{16,}"),
     "algo con forma de clave asignada"),
]

EXTENSIONES_A_REVISAR = {".py", ".yaml", ".yml", ".md", ".txt", ".json", ".csv", ".env"}


def titulo(n, texto):
    print()
    print(f"  [{n}] {texto}")
    print("  " + "-" * 62)


def hay_git() -> bool:
    try:
        subprocess.run(["git", "--version"], capture_output=True, timeout=15)
        return True
    except Exception:
        return False


def archivos_que_se_subirian(base: Path) -> list:
    """Lo que git incluiría, según el .gitignore recién creado."""
    try:
        r = subprocess.run(
            ["git", "add", "-An", "--dry-run", "."],
            cwd=str(base), capture_output=True, text=True, timeout=60)
        rutas = []
        for linea in r.stdout.splitlines():
            m = re.match(r"^add '(.+)'$", linea.strip())
            if m:
                rutas.append(m.group(1))
        return sorted(rutas)
    except Exception:
        return []


def revisar_sensibles(base: Path, rutas: list) -> list:
    """Busca credenciales dentro de los archivos que se subirían."""
    hallazgos = []
    for ruta in rutas:
        archivo = base / ruta
        if archivo.suffix.lower() not in EXTENSIONES_A_REVISAR:
            continue
        if archivo.name == ".env.example":
            continue                      # es la plantilla, va vacía a propósito
        try:
            texto = archivo.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for patron, descripcion in SOSPECHOSOS:
            for coincidencia in patron.finditer(texto):
                fragmento = coincidencia.group(0)[:60]
                hallazgos.append((ruta, descripcion, fragmento))
                break
    return hallazgos


def main() -> int:
    simular = "--simular" in sys.argv
    base = Path.cwd()

    print()
    print("  " + "=" * 62)
    print("  PREPARAR EL PROYECTO PARA GITHUB")
    print("  " + "=" * 62)
    if simular:
        print()
        print("  MODO SIMULACIÓN: no se va a modificar ningún archivo.")

    # --- Comprobaciones previas ---------------------------------------
    titulo(1, "Comprobaciones")

    if not (base / "soc.py").exists():
        print("      No encuentro soc.py en esta carpeta.")
        print("      Poné este script dentro de la carpeta del proyecto.")
        return 1
    print(f"      Carpeta del proyecto: {base}")

    if not hay_git():
        print()
        print("      No tenés git instalado.")
        print("      En macOS se instala solo: escribí 'git' en la terminal y")
        print("      el sistema te ofrece instalarlo. Después volvé a ejecutar")
        print("      este script.")
        return 1
    print("      git disponible")

    # --- Archivos de configuración del repositorio --------------------
    titulo(2, "Archivos del repositorio")

    for nombre, contenido, para_que in (
            (".gitignore", GITIGNORE, "decide qué NO se publica"),
            (".env.example", ENV_EXAMPLE, "plantilla de claves, sin valores")):
        destino = base / nombre
        estado = "se actualiza" if destino.exists() else "se crea    "
        print(f"      {estado}  {nombre:16} {para_que}")
        if not simular:
            destino.write_text(contenido, encoding="utf-8")

    # --- Ejemplos ------------------------------------------------------
    titulo(3, "Carpeta de ejemplos")

    print("      El informe generado y la regla YARA-L se publican como")
    print("      ejemplo, con los datos sintéticos del conjunto de prueba.")
    print("      Así quien reciba el proyecto ve qué produce sin ejecutarlo,")
    print("      y output/ queda ignorado para siempre.")
    print()

    ejemplos = base / "ejemplos"
    copias = [
        (base / "output" / "informe_incidente.pdf",
         ejemplos / "informe_incidente_ejemplo.pdf"),
        (base / "output" / "reglas" / "R1_fuerza_bruta.yaral",
         ejemplos / "R1_fuerza_bruta_ejemplo.yaral"),
    ]
    encontrados = 0
    for origen, destino in copias:
        if origen.exists():
            print(f"      copia      {destino.name}")
            encontrados += 1
            if not simular:
                ejemplos.mkdir(exist_ok=True)
                shutil.copy2(origen, destino)
        else:
            print(f"      falta      {origen.name}  (ejecutá la opción A primero)")

    if encontrados == 0:
        print()
        print("      Sin ejemplos no pasa nada, pero conviene generarlos:")
        print("      ejecutá 'python3 soc.py', opción A, y volvé a correr esto.")

    # --- Qué se subiría ------------------------------------------------
    titulo(4, "Qué se subiría")

    if simular:
        print("      (en modo simulación no se puede calcular con exactitud)")
        print()
        print("  Simulación terminada. No se modificó ningún archivo.")
        return 0

    if not (base / ".git").exists():
        subprocess.run(["git", "init", "-q"], cwd=str(base), timeout=60)

    rutas = archivos_que_se_subirian(base)
    if not rutas:
        print("      No pude calcular la lista. Revisala a mano con:")
        print("          git status")
    else:
        carpetas = {}
        for r in rutas:
            clave = r.split("/")[0] if "/" in r else "(raíz)"
            carpetas.setdefault(clave, []).append(r)
        for clave in sorted(carpetas):
            print(f"      {clave}  ({len(carpetas[clave])} archivos)")
        print()
        print(f"      Total: {len(rutas)} archivos")

    # --- Revisión de seguridad -----------------------------------------
    titulo(5, "Revisión de seguridad")

    ignorados = [n for n in ("output", "cache", "config.yaml", ".env")
                 if (base / n).exists() and not any(r.startswith(n) for r in rutas)]
    for n in ignorados:
        print(f"      queda fuera   {n}")

    hallazgos = revisar_sensibles(base, rutas)
    if hallazgos:
        print()
        print("      ATENCIÓN: encontré esto en archivos que se subirían.")
        print()
        for ruta, descripcion, fragmento in hallazgos:
            print(f"        {ruta}")
            print(f"          {descripcion}: {fragmento}")
        print()
        print("      Revisalo antes de publicar. Si es un ejemplo o una")
        print("      constante del programa, no pasa nada. Si es una clave")
        print("      real, sacala del archivo primero.")
    else:
        print()
        print("      No encontré credenciales en los archivos que se subirían.")

    # --- Historial local -----------------------------------------------
    titulo(6, "Historial local")

    subprocess.run(["git", "add", "."], cwd=str(base), timeout=120)
    r = subprocess.run(["git", "commit", "-q", "-m",
                        "SOC Analyzer: analisis de registros, deteccion y "
                        "generacion de informe de incidente"],
                       cwd=str(base), capture_output=True, text=True, timeout=120)
    if r.returncode == 0:
        print("      Historial creado. Todo esto sigue en tu computadora.")
    elif "nothing to commit" in (r.stdout + r.stderr):
        print("      No había cambios nuevos que registrar.")
    else:
        print("      git pidió configurar tu nombre y correo. Ejecutá:")
        print()
        print('          git config --global user.name "David Perez"')
        print('          git config --global user.email "tu@correo.com"')
        print()
        print("      y después volvé a ejecutar este script.")
        return 1

    subprocess.run(["git", "branch", "-M", "main"], cwd=str(base),
                   capture_output=True, timeout=60)

    # --- Lo que falta ---------------------------------------------------
    print()
    print("  " + "=" * 62)
    print("  LISTO. Falta publicarlo, y eso lo hacés vos.")
    print("  " + "=" * 62)
    print()
    print("  1. Entrá a  https://github.com/new")
    print()
    print("     Repository name .... soc-analyzer")
    print("     Description ........ Análisis de registros de seguridad,")
    print("                          detección y generación de informe")
    print("     Visibilidad ........ Private")
    print()
    print("     NO marques ninguna casilla de 'Initialize this repository'.")
    print("     El proyecto ya tiene sus archivos.")
    print()
    print("  2. Volvé acá y ejecutá estos dos comandos, con TU usuario:")
    print()
    print("       git remote add origin \\")
    print("           https://github.com/Ank1nskywalker/soc-analyzer.git")
    print("       git push -u origin main")
    print()
    print("  3. GitHub te va a pedir usuario y contraseña. La contraseña NO")
    print("     es la de tu cuenta: es un token que generás en")
    print("     https://github.com/settings/tokens  ->  Generate new token")
    print("     (classic), marcando el permiso 'repo'.")
    print()
    print("  Para compartirlo después:")
    print("     En el repositorio  ->  Settings  ->  Collaborators")
    print("     ->  Add people, y ponés el usuario de GitHub de la persona.")
    print()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n\n  Cancelado.\n")
        sys.exit(1)
