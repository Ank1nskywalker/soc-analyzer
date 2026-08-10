"""
config.py — Configuración de la aplicación
===========================================

Todos los parámetros ajustables viven acá y se guardan en 'config.yaml'.
La idea es que nadie tenga que tocar el código para cambiar un umbral.

Si config.yaml no existe, se crea solo con valores por defecto.
"""

from __future__ import annotations

from pathlib import Path
import lector_yaml

ARCHIVO_CONFIG = Path("config.yaml")

# ----------------------------------------------------------------------
# Valores por defecto
# ----------------------------------------------------------------------
POR_DEFECTO = {
    "carpeta_datos": "data",
    "carpeta_salida": "output",

    # Identidad del informe. La organización figura en la portada y el
    # identificador permite referirse al documento sin ambigüedad: dos informes
    # distintos ya no comparten los mismos INC-001, porque los incidentes
    # cuelgan del identificador del informe que los contiene.
    "organizacion": "Organización analizada",
    "identificador_informe": "IR-2026-0001",

    # Revisión del documento. Un informe de incidente se reemite: llega
    # telemetría nueva, se corrige un dato, cambia una conclusión. Sin número
    # de revisión, dos copias del mismo informe con contenido distinto son
    # indistinguibles, y no hay forma de saber cuál es la vigente.
    "version_informe": "v1",

    # Ticket del sistema de gestión de casos, si lo hay. Es la referencia con
    # la que el resto de la organización conoce el caso: el identificador del
    # informe sirve dentro del documento, el ticket lo vincula con el trabajo
    # operativo. Vacío = no se muestra.
    "ticket": "",

    # Clasificación TLP 2.0 del documento. Determina con quién puede
    # compartirse el informe. La etiqueta y la instrucción de manejo tienen
    # que decir lo mismo: un documento rotulado AMBER cuyo texto exige
    # destinatarios nominados le deja al lector elegir cuál de las dos aplica.
    #   CLEAR         difusión sin restricción
    #   GREEN         comunidad del destinatario, no público
    #   AMBER         organización del destinatario y sus clientes
    #   AMBER+STRICT  organización del destinatario, y nadie más
    #   RED           únicamente los destinatarios nominados
    "clasificacion_tlp": "AMBER+STRICT",

    # Zona horaria en la que están expresadas las marcas temporales.
    #
    #   Se guarda como desplazamiento fijo respecto de UTC y no como nombre de
    #   zona ("America/Caracas") a propósito. El módulo `zoneinfo` de Python
    #   necesita la base de datos de zonas del sistema operativo, que Windows
    #   no trae: usarlo obligaría a instalar el paquete `tzdata` y rompería el
    #   principio de que la aplicación no requiere dependencias.
    #
    #   Venezuela no aplica horario de verano desde 2016, de modo que un
    #   desplazamiento fijo de -4 es exacto todo el año. Si el país reinstaura
    #   el horario estacional, este valor deja de servir y hay que revisarlo.
    "zona_horaria_utc": -4.0,
    "zona_horaria_nombre": "VET",

    # Quién firma el informe. Un análisis post mortem sin autor identificado no
    # tiene a quién repreguntarle, y la responsabilidad sobre las acciones que
    # el documento declara ejecutadas queda sin dueño.
    "analista": "",
    "cargo_analista": "Incident Response Engineer",

    # Cómo se originó el análisis. Un informe post mortem que no dice de dónde
    # salió el caso deja sin respuesta la primera pregunta de cualquier revisión.
    "origen_informe": "Escalamiento de un analista de nivel 1 del SOC",

    # Minutos transcurridos entre cada episodio y su contención. Es un valor
    # DECLARADO por el analista responsable, no medido por la aplicación: la
    # herramienta analiza, no contiene, y por lo tanto no puede cronometrarlo.
    "respuesta_contencion_min": 60,
    "modelo_asistente": "",   # vacío = redacción asistida desactivada

    "deteccion": {
        # Regla 1 — Fuerza bruta
        "fuerza_bruta_min_fallos": 5,      # cuántos fallos hacen falta
        "fuerza_bruta_ventana_min": 10,    # en cuántos minutos

        # Regla 2 — Fuera de horario
        "horario_inicio": 8,               # hora de inicio de jornada
        "horario_fin": 20,                 # hora de fin de jornada
        "dias_habiles": [0, 1, 2, 3, 4],   # 0=lunes ... 6=domingo

        # Regla 3 — Origen no habitual
        "excluir_cuentas_servicio": True,  # no alertar sobre cuentas de servicio

        # Correlación de alertas en incidentes
        "ventana_correlacion_min": 60,     # minutos
    },
}

# Texto explicativo que se escribe dentro del YAML
PLANTILLA = """# =====================================================================
#  CONFIGURACIÓN — SOC Analyzer
# =====================================================================
#  Podés editar este archivo con cualquier editor de texto.
#  Guardá los cambios y volvé a ejecutar la aplicación.
# =====================================================================

# Nombre de la organización. Aparece en la portada del informe.
organizacion: {organizacion}

# Quién firma el informe: nombre y cargo. Aparecen en la portada y al pie.
# Dejar el nombre vacío omite la firma.
analista: {analista}
cargo_analista: {cargo_analista}

# Cómo se originó el caso. Aparece en el encabezado del informe.
origen_informe: {origen_informe}

# Minutos entre cada episodio y su contención. Valor DECLARADO por el analista
# responsable: la aplicación no ejecuta contención y no puede medirlo.
respuesta_contencion_min: {respuesta_contencion_min}

# Identificador del informe. Convención sugerida:  IR-AAAA-NNNN
#   IR    tipo de documento (Incident Report)
#   AAAA  año, primero para que el orden alfabético sea el cronológico
#   NNNN  número correlativo con ceros, para que ordene bien en un listado
# Para una revisión posterior del mismo informe:  IR-2026-0001-v2
# Se asigna a mano: la numeración automática consumiría un número en cada
# prueba y dejaría huecos en la serie.
identificador_informe: {identificador_informe}

# Revisión del documento: v1, v2, v3... Un informe de incidente se reemite
# cuando llega telemetría nueva o cambia una conclusión. Sin este número, dos
# copias con contenido distinto son indistinguibles.
version_informe: {version_informe}

# Ticket del sistema de gestión de casos. Vincula el informe con el trabajo
# operativo del equipo. Dejarlo vacío lo omite del informe.
ticket: {ticket}

# Clasificación TLP 2.0. Define con quién puede compartirse el documento:
#   CLEAR         difusión sin restricción
#   GREEN         comunidad del destinatario, no público
#   AMBER         organización del destinatario y sus clientes
#   AMBER+STRICT  organización del destinatario, y nadie más
#   RED           únicamente los destinatarios nominados
clasificacion_tlp: {clasificacion_tlp}

# Zona horaria de las marcas temporales, como desplazamiento respecto de UTC.
# Venezuela (VET) es -4 y no aplica horario de verano desde 2016.
# Se usa un desplazamiento fijo y no un nombre de zona porque Windows no trae
# la base de datos de zonas y eso obligaría a instalar un paquete externo.
zona_horaria_utc: {zona_horaria_utc}
zona_horaria_nombre: {zona_horaria_nombre}

# Carpeta donde están los archivos del dataset
carpeta_datos: {carpeta_datos}

# Carpeta donde se guardan alertas e informes
carpeta_salida: {carpeta_salida}

# Modelo de Ollama para la redacción asistida del informe.
# Vacío = desactivada. La aplicación funciona igual sin esto.
modelo_asistente: {modelo_asistente}

deteccion:

  # --- REGLA 1: Fuerza bruta ---------------------------------------
  # Cuántos intentos fallidos desde la misma IP hacen falta para alertar,
  # y en qué ventana de tiempo. Si después de esos fallos hay un login
  # exitoso, se genera una alerta.
  fuerza_bruta_min_fallos: {fb_fallos}
  fuerza_bruta_ventana_min: {fb_ventana}

  # --- REGLA 2: Actividad fuera de horario --------------------------
  # Franja considerada horario laboral. Todo acceso a archivos
  # confidenciales fuera de esta franja genera alerta.
  horario_inicio: {h_ini}
  horario_fin: {h_fin}
  # Días laborables: 0=lunes, 1=martes ... 5=sábado, 6=domingo
  dias_habiles: {dias}

  # --- REGLA 3: Origen no habitual ----------------------------------
  # Si está en true, las cuentas de servicio listadas en la whitelist
  # no generan alertas de esta regla.
  excluir_cuentas_servicio: {excluir}

  # --- CORRELACIÓN --------------------------------------------------
  # Dos alertas se agrupan en un mismo incidente si comparten usuario o
  # dirección IP y ocurren dentro de esta ventana de tiempo.
  ventana_correlacion_min: {vent_corr}
"""


def _escribir(config: dict) -> None:
    """Guarda la configuración en disco, conservando los comentarios."""
    d = config["deteccion"]
    ARCHIVO_CONFIG.write_text(
        PLANTILLA.format(
            organizacion=config.get("organizacion", "Organización analizada"),
            analista=config.get("analista", ""),
            cargo_analista=config.get("cargo_analista", ""),
            origen_informe=config.get("origen_informe", ""),
            respuesta_contencion_min=config.get("respuesta_contencion_min", 60),
            identificador_informe=config.get("identificador_informe", "IR-2026-0001"),
            version_informe=config.get("version_informe", "v1"),
            ticket=config.get("ticket", ""),
            clasificacion_tlp=config.get("clasificacion_tlp", "AMBER+STRICT"),
            zona_horaria_utc=config.get("zona_horaria_utc", -4.0),
            zona_horaria_nombre=config.get("zona_horaria_nombre", "VET"),
            carpeta_datos=config["carpeta_datos"],
            carpeta_salida=config["carpeta_salida"],
            modelo_asistente=config.get("modelo_asistente", ""),
            fb_fallos=d["fuerza_bruta_min_fallos"],
            fb_ventana=d["fuerza_bruta_ventana_min"],
            h_ini=d["horario_inicio"],
            h_fin=d["horario_fin"],
            dias=d["dias_habiles"],
            excluir=str(d["excluir_cuentas_servicio"]).lower(),
            vent_corr=d["ventana_correlacion_min"],
        ),
        encoding="utf-8",
    )


def cargar() -> dict:
    """Devuelve la configuración. Si el archivo no existe, lo crea.

    Si el archivo existe pero le faltan campos —porque se creó con una versión
    anterior de la aplicación—, se reescribe conservando los valores actuales y
    agregando los que falten con su explicación.

    Sin esto, quien ya tenía un `config.yaml` nunca veía las opciones nuevas:
    la aplicación funcionaba con los valores de fábrica y el usuario no tenía
    dónde cambiarlos, sin ninguna indicación de que existieran.
    """
    if not ARCHIVO_CONFIG.exists():
        _escribir(POR_DEFECTO)
        return dict(POR_DEFECTO)

    crudo = lector_yaml.cargar(ARCHIVO_CONFIG.read_text(encoding="utf-8")) or {}

    # Completamos lo que falte con los valores por defecto, para que un
    # archivo incompleto no rompa la aplicación
    config = dict(POR_DEFECTO)
    # Solo se toman valores del tipo esperado: una clave mal escrita en el
    # archivo no debe propagarse al resto de la aplicación.
    for k, v in crudo.items():
        if k == "deteccion":
            continue
        if isinstance(POR_DEFECTO.get(k), str) and not isinstance(v, str):
            continue
        config[k] = v
    if "deteccion" in crudo and isinstance(crudo["deteccion"], dict):
        config["deteccion"] = {**POR_DEFECTO["deteccion"], **crudo["deteccion"]}

    # ¿El archivo quedó viejo? Se reescribe con lo que ya tenía más los campos
    # que falten. Los valores del usuario se conservan: solo se agrega lo
    # ausente, con su comentario explicativo.
    faltan = ([k for k in POR_DEFECTO if k != "deteccion" and k not in crudo]
              + [k for k in POR_DEFECTO["deteccion"]
                 if k not in (crudo.get("deteccion") or {})])
    if faltan:
        try:
            _escribir(config)
        except OSError:
            pass   # si no se puede escribir, la app sigue con los valores en memoria

    return config


def guardar(config: dict) -> None:
    """Escribe la configuración modificada."""
    _escribir(config)


def resumir(config: dict) -> str:
    """Muestra la configuración actual en pantalla."""
    d = config["deteccion"]
    dias_nombres = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
    habiles = ", ".join(dias_nombres[i] for i in d["dias_habiles"])
    return f"""
  CONFIGURACIÓN ACTUAL
  {'─' * 56}

  Carpeta de datos ................ {config['carpeta_datos']}
  Carpeta de salida ............... {config['carpeta_salida']}
  Redacción asistida .............. {config.get('modelo_asistente') or 'desactivada'}

  Regla 1 — Fuerza bruta
     Fallos mínimos ............... {d['fuerza_bruta_min_fallos']}
     Ventana de tiempo ............ {d['fuerza_bruta_ventana_min']} minutos

  Regla 2 — Fuera de horario
     Horario laboral .............. {d['horario_inicio']:02d}:00 a {d['horario_fin']:02d}:00
     Días hábiles ................. {habiles}

  Regla 3 — Origen no habitual
     Excluir cuentas de servicio .. {'sí' if d['excluir_cuentas_servicio'] else 'no'}

  Correlación
     Ventana de agrupación ........ {d['ventana_correlacion_min']} minutos

  Para cambiar estos valores, editá el archivo: {ARCHIVO_CONFIG}
"""
