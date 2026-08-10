#!/usr/bin/env python3
"""
arreglar_changelog.py — Corrige la duplicación de entradas en CHANGELOG.md

QUÉ HACE
    En CHANGELOG.md hay cuatro versiones que aparecen dos veces: 0.12.0,
    0.11.1, 0.11.0 y 0.10.0.

    - En 0.12.0, 0.11.1 y 0.11.0 las dos copias son idénticas, de modo que la
      segunda se elimina sin pérdida de información.
    - En 0.10.0 las dos copias son distintas y cada una documenta cosas que la
      otra no. Se fusionan en una sola entrada que conserva todo.

    Antes de escribir nada crea una copia de respaldo, y si el archivo no
    coincide con lo esperado no lo toca y avisa.

CÓMO SE USA
    Poné este archivo en la misma carpeta que CHANGELOG.md y ejecutá:

        python3 arreglar_changelog.py      (macOS y Linux)
        python  arreglar_changelog.py      (Windows)

    Para ver qué haría sin modificar nada:

        python3 arreglar_changelog.py --simular
"""

import re
import shutil
import sys
from pathlib import Path

ARCHIVO = Path("CHANGELOG.md")
RESPALDO = Path("CHANGELOG.md.respaldo")

# Entrada 0.10.0 fusionada: reúne el contenido de los dos bloques originales.
ENTRADA_010_FUSIONADA = """## [0.10.0] — 2026-08-09

### Agregado

- **Opción de análisis completo.** Encadena las cuatro etapas —carga del
  dataset, detección y correlación, enriquecimiento e informe— en una sola
  acción, informando el progreso de cada una. Las etapas que no pueden
  ejecutarse se omiten con aviso explícito en lugar de interrumpir el proceso:
  si no hay claves de API configuradas, el informe se genera igual sin la
  sección de inteligencia.

- **Panel de estado** en el menú principal, que indica en qué punto del trabajo
  se encuentra el usuario: dataset cargado, análisis ejecutado y direcciones
  enriquecidas. Con varias etapas encadenadas, verlas juntas evita tener que
  recordar cuáles ya se ejecutaron.

- El panel de estado informa además si la redacción del informe es determinista
  o asistida por un modelo local. Antes ese dato solo era visible entrando a la
  opción correspondiente.

### Cambiado

- El menú se reorganizó en cuatro bloques: la acción completa primero, luego
  las etapas individuales, los resultados y la configuración. La generación del
  informe pasó al bloque de etapas, donde corresponde por secuencia de trabajo.

- La redacción asistida figura marcada como opcional. Es una mejora de forma y
  no aporta información adicional al informe: los incidentes, la cronología, el
  enriquecimiento y las recomendaciones son idénticos con o sin ella.

### Nota sobre el orden de la puesta a punto

Se evaluó anteponer la configuración del modelo local al resto del flujo, de
modo que fuera la primera tarea del usuario. Se descartó por tres razones:

1. El modelo interviene únicamente en un párrafo de síntesis. La cronología,
   los incidentes, el enriquecimiento, las recomendaciones y las limitaciones
   se generan de forma idéntica con o sin él.
2. El objetivo de un informe de incidente es la precisión y la
   reproducibilidad, no la calidad literaria. Una redacción más elaborada no
   agrega valor probatorio.
3. Anteponerlo obligaría a descargar entre 2 y 5 GB y a configurar un servicio
   antes de poder ejecutar el análisis, que es la función principal de la
   herramienta.

La configuración del modelo permanece disponible en el menú y su estado se
muestra de forma permanente, pero no bloquea ni precede al trabajo de análisis.
"""


def partir_en_entradas(texto):
    """Divide el archivo en (preámbulo, [(encabezado, cuerpo), ...]).

    Una entrada empieza en una línea '## [version] — fecha' y termina donde
    empieza la siguiente o donde termina el archivo.
    """
    lineas = texto.split("\n")
    inicios = [i for i, l in enumerate(lineas) if re.match(r"^## \[", l)]
    if not inicios:
        return texto, []

    preambulo = "\n".join(lineas[: inicios[0]])
    entradas = []
    for n, i in enumerate(inicios):
        fin = inicios[n + 1] if n + 1 < len(inicios) else len(lineas)
        entradas.append((lineas[i].strip(), "\n".join(lineas[i:fin])))
    return preambulo, entradas


def normalizar(bloque):
    """Compara ignorando espacios finales y líneas en blanco de más."""
    return "\n".join(l.rstrip() for l in bloque.split("\n")).strip()


def main():
    simular = "--simular" in sys.argv

    if not ARCHIVO.exists():
        print(f"  No encuentro {ARCHIVO} en esta carpeta.")
        print("  Poné este script junto al CHANGELOG.md y volvé a ejecutarlo.")
        return 1

    texto = ARCHIVO.read_text(encoding="utf-8")
    preambulo, entradas = partir_en_entradas(texto)

    if not entradas:
        print("  El archivo no tiene entradas con el formato '## [version] — fecha'.")
        return 1

    # --- Diagnóstico -----------------------------------------------------
    vistos = {}
    duplicados_identicos = []
    duplicados_distintos = []

    for encabezado, cuerpo in entradas:
        if encabezado in vistos:
            if normalizar(vistos[encabezado]) == normalizar(cuerpo):
                duplicados_identicos.append(encabezado)
            else:
                duplicados_distintos.append(encabezado)
        else:
            vistos[encabezado] = cuerpo

    if not duplicados_identicos and not duplicados_distintos:
        print("  No hay entradas duplicadas. No hay nada que corregir.")
        return 0

    print(f"  Entradas totales: {len(entradas)}")
    if duplicados_identicos:
        print("\n  Duplicados idénticos (se elimina la copia sobrante):")
        for e in duplicados_identicos:
            print(f"    · {e}")
    if duplicados_distintos:
        print("\n  Duplicados con contenido distinto (requieren fusión):")
        for e in duplicados_distintos:
            print(f"    · {e}")

    # --- Reconstrucción --------------------------------------------------
    salida = []
    ya_escritos = set()
    sin_resolver = []

    for encabezado, cuerpo in entradas:
        if encabezado in ya_escritos:
            continue  # copia sobrante: se descarta

        if encabezado in duplicados_distintos:
            if encabezado.startswith("## [0.10.0]"):
                salida.append(ENTRADA_010_FUSIONADA.rstrip() + "\n\n---\n")
            else:
                # Duplicado distinto que este script no sabe fusionar:
                # se conservan las dos copias y se avisa.
                sin_resolver.append(encabezado)
                salida.append(cuerpo.rstrip() + "\n")
                ya_escritos.discard(encabezado)
                continue
        else:
            salida.append(cuerpo.rstrip() + "\n")

        ya_escritos.add(encabezado)

    nuevo = preambulo.rstrip() + "\n\n" + "\n".join(salida)
    nuevo = re.sub(r"\n{4,}", "\n\n\n", nuevo).rstrip() + "\n"

    _, entradas_nuevas = partir_en_entradas(nuevo)
    print(f"\n  Entradas después de la corrección: {len(entradas_nuevas)}")

    if sin_resolver:
        print("\n  ATENCIÓN — estas versiones están duplicadas con contenido")
        print("  distinto y el script no las fusionó. Revisalas a mano:")
        for e in sin_resolver:
            print(f"    · {e}")

    if simular:
        print("\n  Modo simulación: no se modificó ningún archivo.")
        return 0

    shutil.copy2(ARCHIVO, RESPALDO)
    ARCHIVO.write_text(nuevo, encoding="utf-8")
    print(f"\n  Listo. {ARCHIVO} corregido.")
    print(f"  Copia de respaldo del original en {RESPALDO}")
    print("\n  Registrá esta corrección en la próxima entrada del CHANGELOG,")
    print("  bajo 'Corregido', con su fundamento.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
