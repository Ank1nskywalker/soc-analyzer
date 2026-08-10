#!/usr/bin/env python3
"""
soc.py — SOC ANALYZER
======================

Programa principal. Se ejecuta con:

    python3 soc.py

Está pensado para que lo use alguien que no programa: todo se hace
eligiendo números en un menú, y si falta algo la aplicación explica
qué hacer.
"""

from __future__ import annotations

import sys
from pathlib import Path

# ----------------------------------------------------------------------
# Comprobación del entorno
#   Se ejecuta antes que nada, para dar un mensaje claro si falta algo
#   en lugar de un error de Python.
# ----------------------------------------------------------------------
MIN_PYTHON = (3, 7)

if sys.version_info < MIN_PYTHON:
    print(f"\n  Esta aplicación necesita Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]} o superior.")
    print(f"  Estás usando Python {sys.version_info.major}.{sys.version_info.minor}.\n")
    print("  Descargalo desde https://www.python.org/downloads/\n")
    sys.exit(1)

# La aplicación no requiere dependencias externas: trae su propio lector
# de YAML. Si PyYAML está instalado, lo usa; si no, funciona igual.


import config
import ingesta
import deteccion
import correlacion
import inteligencia
import informe
import documento
import asistente
import salidas
import credenciales
import autotest


# ----------------------------------------------------------------------
# Presentación
# ----------------------------------------------------------------------
# ----------------------------------------------------------------------
# Compatibilidad de terminal
#
#   La consola de Windows no usa UTF-8 por defecto, de modo que los
#   caracteres de dibujo y las tildes provocan un error al imprimir. Se
#   intenta reconfigurar la salida y, si el terminal igualmente no puede
#   representarlos, se usan caracteres ASCII.
# ----------------------------------------------------------------------
try:
    sys.stdout.reconfigure(encoding="utf-8")
except (AttributeError, OSError):
    pass


def _soporta(caracteres: str) -> bool:
    """¿Puede este terminal mostrar estos caracteres?"""
    codificacion = getattr(sys.stdout, "encoding", None) or "ascii"
    try:
        caracteres.encode(codificacion)
        return True
    except (UnicodeEncodeError, LookupError):
        return False


UNICODE = _soporta("╔═╗║╚╝─·")

if UNICODE:
    MARCO = {"esq_si": "╔", "esq_sd": "╗", "esq_ii": "╚", "esq_id": "╝",
             "hor": "═", "ver": "║", "linea": "─", "punto": "·"}
else:
    MARCO = {"esq_si": "+", "esq_sd": "+", "esq_ii": "+", "esq_id": "+",
             "hor": "=", "ver": "|", "linea": "-", "punto": "-"}


VERSION = "0.20.2"
FECHA_VERSION = "2026-08-09"

ANCHO = 62

def limpiar():
    print("\n" * 2)

def _fecha_de_hoy() -> str:
    """La fecha de hoy, en la zona horaria que la organización declara.

    No usa la hora del equipo a secas. Si el análisis se ejecuta desde un huso
    distinto al de la organización analizada, el encabezado mostraría un día
    y el informe otro, y no habría forma de saber cuál de los dos rige. Es el
    mismo criterio que aplica el informe a su fecha de emisión.

    Si la configuración todavía no se cargó —el encabezado se dibuja antes que
    nada en algunos caminos— cae a la hora local del equipo, que es lo único
    disponible en ese momento.
    """
    from datetime import datetime, timedelta, timezone
    try:
        horas = float((estado.get("config") or {}).get("zona_horaria_utc", -4.0))
        horas = max(-14.0, min(14.0, horas))
        ahora = datetime.now(timezone(timedelta(hours=horas)))
    except Exception:
        ahora = datetime.now()
    return f"{ahora:%d-%m-%Y}"


def titulo():
    m = MARCO
    print(m["esq_si"] + m["hor"] * ANCHO + m["esq_sd"])
    print(m["ver"] + "SOC ANALYZER".center(ANCHO) + m["ver"])
    print(m["ver"] + "Detección, triage, enriquecimiento e informe".center(ANCHO) + m["ver"])
    print(m["ver"] + f"versión {VERSION}  {m['punto']}  Fecha actual: {_fecha_de_hoy()}"
          .center(ANCHO) + m["ver"])
    print(m["esq_ii"] + m["hor"] * ANCHO + m["esq_id"])

def separador():
    print("  " + MARCO["linea"] * (ANCHO - 4))

def pausa():
    input("\n  Enter para volver al menú...")


# ----------------------------------------------------------------------
# Estado de la aplicación
#   Guardamos acá lo que se va cargando para no releer todo cada vez.
# ----------------------------------------------------------------------
estado = {
    "config":     None,
    "dataset":    None,
    "alertas":    None,
    "incidentes": None,
    "inteligencia": None,
    "notificacion": None,
}

ARCHIVOS_REQUERIDOS = [
    ("auth_events.csv",            "eventos de autenticación (login)"),
    ("file_access.json",           "eventos de acceso a archivos"),
    ("whitelist_corporativo.yaml", "rangos de IP y cuentas confiables"),
]


# ----------------------------------------------------------------------
# Verificación de archivos
# ----------------------------------------------------------------------
def revisar_carpeta(carpeta: str) -> tuple[list, list]:
    """Devuelve (presentes, faltantes) según los archivos requeridos."""
    base = Path(carpeta)
    presentes, faltantes = [], []
    for nombre, descripcion in ARCHIVOS_REQUERIDOS:
        if (base / nombre).exists():
            presentes.append(nombre)
        else:
            faltantes.append((nombre, descripcion))
    return presentes, faltantes


def mostrar_instrucciones_carga(carpeta: str, faltantes: list):
    """Guía al usuario cuando faltan archivos. Este es el mensaje que
    convierte un error en una instrucción."""
    ruta_absoluta = Path(carpeta).resolve()

    print()
    print("  ┌" + "─" * (ANCHO - 4) + "┐")
    print("  │" + " FALTAN ARCHIVOS DEL DATASET ".center(ANCHO - 4) + "│")
    print("  └" + "─" * (ANCHO - 4) + "┘")
    print()
    print("  Copiá estos archivos en la siguiente carpeta:")
    print()
    print(f"      {ruta_absoluta}")
    print()
    for nombre, descripcion in faltantes:
        print(f"      • {nombre}")
        print(f"        {descripcion}")
    print()
    print("  Cuando estén ahí, elegí la opción 1 del menú.")
    print()
    print("  ¿Los archivos están en otra carpeta?")
    print("  Elegí la opción 1 y te va a preguntar dónde buscarlos.")
    print()



# ----------------------------------------------------------------------
# Opción — Análisis completo
#
#   Encadena las cuatro etapas para quien solo quiere el resultado.
#   Las etapas que requieren algo que falta se omiten con aviso, en lugar
#   de interrumpir todo el proceso.
# ----------------------------------------------------------------------
def ofrecer_regla_yaral(cfg: dict, alertas: list, carpeta: str) -> tuple:
    """Ofrece trasladar la detección al SIEM. Devuelve (resumen, ruta) o (None, None).

    Se pregunta y no se genera siempre porque el archivo tiene efecto fuera
    de la aplicación: es una entrega para otro equipo, y el informe la declara
    como acción ejecutada. Producirla sin que nadie la haya pedido haría que
    el informe afirmara un trabajo que no se encargó.

    Se pregunta ANTES de redactar el informe porque el informe la menciona.
    """
    import yaral

    if not yaral.hay_evidencia(alertas):
        return None, None

    n = sum(1 for a in alertas if a.get("regla", "").startswith("R1"))
    print()
    print("  " + "-" * 58)
    print("  TRASLADO DE LA DETECCIÓN AL SIEM")
    print("  " + "-" * 58)
    print()
    print(f"  La regla R1 —fuerza bruta con acceso exitoso— generó {n} alerta"
          f"{'' if n == 1 else 's'} en este análisis.")
    print()
    print("  Puedo traducirla a YARA-L, para que el equipo de Detection")
    print("  Engineering la incorpore al SIEM. El archivo incluye la lógica")
    print("  y la explicación de su estructura.")
    print()
    print("  Si aceptás, el informe lo declara como acción ejecutada.")
    print()

    if input("  ¿Generar la regla? (s/n): ").strip().lower() not in ("s", "si", "sí"):
        return None, None

    try:
        ruta = yaral.guardar(cfg, alertas, carpeta, f"v{VERSION}")
    except OSError as e:
        print(f"\n  No pude escribir la regla: {e}")
        print("  El análisis sigue: el informe se genera sin esta sección.")
        return None, None

    print(f"\n  Regla escrita en {ruta}")
    return yaral.resumen(alertas), ruta


def ofrecer_notificacion(cfg: dict, alertas: list) -> dict | None:
    """Ofrece avisar al equipo de las alertas de severidad alta.

    Se ubica apenas terminan la detección y la correlación, y no al final del
    análisis, porque el sentido de un webhook es la velocidad: avisarle a quien
    está de guardia. Esperar a que se redacte el informe y se convierta el PDF
    desperdicia justamente eso.

    Muestra el cuerpo exacto antes de enviarlo. Una notificación viaja a un
    canal, que es un destino más laxo que un informe clasificado: se reenvía,
    se cita y queda alojado en una plataforma de terceros. Ver lo que sale es
    la única forma de saber lo que sale.
    """
    import notificacion

    altas = notificacion.alertas_altas(alertas)
    if not altas:
        return None

    url = (credenciales.cargar().get("WEBHOOK_URL", "") or "").strip()

    print()
    print("  " + "-" * 58)
    print("  NOTIFICACIÓN AL EQUIPO")
    print("  " + "-" * 58)
    print()
    print(f"  Hay {len(altas)} alerta{'' if len(altas) == 1 else 's'} de severidad "
          f"alta que justifican un aviso inmediato.")

    if not url:
        print()
        print("  No hay webhook configurado, así que no puedo enviarlas.")
        print("  Se configura en el menú, opción 9 (Claves de API),")
        print("  en el campo WEBHOOK_URL.")
        print()
        print("  Para probar sin cuenta ni permisos: https://webhook.site")
        print("  te da una URL al instante y te muestra lo que llega.")
        return None

    print(f"  Destino: {notificacion.nombre_destino(url)}  "
          f"({notificacion.enmascarar(url)})")

    if notificacion.es_publico_de_prueba(url):
        print()
        print("  ATENCIÓN: es un servicio público de captura de webhooks.")
        print("  No autentica a quien lee: cualquiera con la URL ve el")
        print("  contenido. Sirve para probar con datos de ejemplo, NO para")
        print("  enviar registros reales.")

    print()
    print("  Esto es exactamente lo que se va a enviar:")
    print()
    for linea in notificacion.vista_previa(altas, cfg, url).split("\n"):
        print("    " + linea)
    print()

    if input("  ¿Enviar? (s/n): ").strip().lower() not in ("s", "si", "sí"):
        return None

    print("\n  Enviando...")
    resultado = notificacion.enviar(altas, cfg, url)

    if resultado["enviado"]:
        print(f"  Enviado a {resultado['destino']} "
              f"(respuesta {resultado['codigo']}).")
    else:
        # Un fallo de envío no interrumpe: las alertas están y el informe se
        # genera igual. Lo único que se pierde es el aviso.
        print(f"  No se pudo enviar: {resultado['error']}")
        print("  El análisis continúa. Podés reintentar desde el menú.")

    return resultado


def opcion_completo():
    limpiar()
    titulo()
    print()
    print("  ANÁLISIS COMPLETO")
    separador()
    print()
    print("  Se van a ejecutar las cuatro etapas en orden. Las que no puedan")
    print("  ejecutarse se omiten con aviso.")
    print()

    # 1. Dataset
    print("  [1/4]  Cargando dataset...")
    try:
        estado["dataset"] = ingesta.cargar_dataset(estado["config"]["carpeta_datos"])
        ds = estado["dataset"]
        print(f"         {len(ds['auth'])} eventos de login, {len(ds['archivos'])} de archivos")
    except ingesta.ErrorDeIngesta as e:
        print(f"\n  No se pudo continuar: {str(e).splitlines()[0]}")
        print("  Usá la opción 1 para ver dónde deben estar los archivos.")
        pausa(); return

    # 2. Detección y correlación
    print()
    print("  [2/4]  Detectando y correlacionando...")
    cfg = estado["config"]
    estado["alertas"] = deteccion.ejecutar_todas(estado["dataset"], cfg)
    estado["incidentes"] = correlacion.correlacionar(estado["alertas"], cfg)
    print(f"         {len(estado['alertas'])} alertas agrupadas en "
          f"{len(estado['incidentes'])} incidentes")

    # 2.5 Aviso al equipo. Va acá y no al final: una alerta de severidad alta
    #     tiene que salir cuando se detecta, no cuando el PDF está listo.
    estado["notificacion"] = ofrecer_notificacion(cfg, estado["alertas"])

    # 3. Inteligencia
    print()
    print("  [3/4]  Enriqueciendo con Threat Intelligence...")
    claves = credenciales.cargar()
    activas = [nom for _, nom, var, _ in inteligencia.FUENTES if claves.get(var)]

    if not activas:
        print("         omitido: no hay claves de API configuradas (opción 9)")
        print("         El informe se genera igual, sin contexto de inteligencia.")
        estado["inteligencia"] = None
    elif not estado["incidentes"]:
        print("         omitido: no hay direcciones que consultar")
        estado["inteligencia"] = None
    else:
        ips = inteligencia.extraer_ips(estado["incidentes"])
        print(f"         consultando {len(ips)} direcciones en {len(activas)} fuentes...")
        estado["inteligencia"] = inteligencia.enriquecer(ips, claves)
        inteligencia.aplicar_a_incidentes(estado["incidentes"], estado["inteligencia"])
        consultadas = sum(1 for d in estado["inteligencia"].values() if d["consultable"])
        omitidas = len(ips) - consultadas
        print(f"         {consultadas} consultadas, {omitidas} "
              f"{'omitida' if omitidas == 1 else 'omitidas'} por rango reservado")

    # 3.5 Traslado de la detección al SIEM.
    #     Va antes del informe porque el informe lo declara: preguntarlo
    #     después obligaría a redactarlo dos veces o a mentir en uno de los dos.
    carpeta = cfg["carpeta_salida"]
    regla, ruta_regla = ofrecer_regla_yaral(cfg, estado["alertas"], carpeta)

    # 4. Salidas
    print()
    print("  [4/4]  Generando informe y archivos...")
    generados = []
    try:
        texto = informe.generar(estado["dataset"], estado["alertas"],
                                estado["incidentes"], estado["inteligencia"], cfg,
                                regla_generada=regla,
                                aviso_enviado=__import__("notificacion")
                                .resumen_para_informe(estado.get("notificacion")))
        generados.append(informe.guardar(texto, carpeta))
        # Documento maquetado: es el que se entrega
        cfg_doc = estado["config"]
        ruta_html, ruta_pdf, _ = documento.guardar(
            texto, carpeta,
            organizacion=cfg_doc.get("organizacion", ""),
            analista=cfg_doc.get("analista", ""),
            cargo=cfg_doc.get("cargo_analista", ""),
            clasificacion=cfg_doc.get("clasificacion_tlp", "AMBER+STRICT"))
        if ruta_pdf:
            generados.insert(0, ruta_pdf)
        generados.append(ruta_html)
        if ruta_regla:
            generados.append(ruta_regla)
        if estado["alertas"]:
            generados.append(salidas.guardar_json(estado["alertas"], carpeta))
            generados.append(salidas.guardar_csv(estado["alertas"], carpeta))
        if estado["incidentes"]:
            generados.append(salidas.guardar_incidentes(estado["incidentes"], carpeta))
            generados.append(salidas.guardar_iocs_csv(estado["alertas"], carpeta))
            generados.append(salidas.guardar_iocs_stix(
                estado["alertas"], carpeta,
                estado["config"].get("identificador_informe", "")))
    except OSError as e:
        print(f"         ERROR al escribir: {e}")
        pausa(); return

    print(f"         {len(generados)} archivos generados")
    print()
    separador()
    print()
    print("  RESULTADO")
    print()
    for ruta in generados:
        print(f"     {ruta.name}")
    print()
    print(f"  Carpeta: {generados[0].parent.resolve()}")
    print()
    print("  Para revisar: opción 5 (incidentes) u opción 6 (inteligencia).")
    pausa()


# ----------------------------------------------------------------------
# Opción 1 — Cargar dataset
# ----------------------------------------------------------------------
def opcion_cargar():
    limpiar()
    titulo()
    print()
    print("  CARGAR DATASET")
    separador()

    carpeta = estado["config"]["carpeta_datos"]
    presentes, faltantes = revisar_carpeta(carpeta)

    # Mostramos SIEMPRE dónde se buscan los archivos y cuáles son, estén o no.
    # Así el usuario sabe dónde poner un dataset nuevo sin tener que provocar
    # un error para descubrirlo.
    print()
    print("  Los archivos del dataset se leen de la carpeta 'data' del proyecto.")
    print("  En este equipo, esa carpeta es:")
    print()
    print(f"      {Path(carpeta).resolve()}")
    print()
    print("  Archivos esperados:")
    print()
    for nombre, descripcion in ARCHIVOS_REQUERIDOS:
        marca = "presente" if nombre in presentes else "FALTA"
        print(f"      [{marca:8s}]  {nombre}")
        print(f"                   {descripcion}")
    print()
    print("  Para analizar otro dataset, reemplazá estos archivos por los tuyos")
    print("  respetando los mismos nombres y formato (ver README.md).")

    # Si falta algo, ofrecemos indicar otra carpeta
    if faltantes:
        mostrar_instrucciones_carga(carpeta, faltantes)
        respuesta = input("  ¿Querés indicar otra carpeta? (s/n): ").strip().lower()

        if respuesta == "s":
            nueva = input("  Ruta de la carpeta: ").strip().strip("'\"")
            if not nueva:
                print("\n  No ingresaste ninguna ruta.")
                pausa(); return
            if not Path(nueva).is_dir():
                print(f"\n  Esa carpeta no existe: {nueva}")
                pausa(); return

            presentes, faltantes = revisar_carpeta(nueva)
            if faltantes:
                print(f"\n  En esa carpeta también faltan archivos:")
                for nombre, _ in faltantes:
                    print(f"      • {nombre}")
                pausa(); return

            # Si la carpeta elegida está dentro del proyecto, la guardamos
            # como ruta relativa. De ese modo la configuración sigue siendo
            # válida en cualquier equipo y no queda atada a esta máquina.
            carpeta = nueva
            try:
                relativa = Path(nueva).resolve().relative_to(Path.cwd())
                a_guardar = str(relativa)
            except ValueError:
                a_guardar = str(Path(nueva).resolve())

            estado["config"]["carpeta_datos"] = a_guardar
            config.guardar(estado["config"])
            print(f"\n  Carpeta actualizada: {a_guardar}")
            print("  Queda guardada para la próxima vez.")
        else:
            pausa(); return

    # Lectura
    try:
        estado["dataset"] = ingesta.cargar_dataset(carpeta)
        estado["alertas"] = None      # invalidamos resultados viejos
        estado["incidentes"] = None
        estado["inteligencia"] = None
        print(ingesta.resumir(estado["dataset"]))
        print("  Dataset cargado correctamente.")
    except ingesta.ErrorDeIngesta as e:
        print(f"\n  ERROR: {e}")

    pausa()


# ----------------------------------------------------------------------
# Opción 2 — Ejecutar detección
# ----------------------------------------------------------------------
def opcion_detectar():
    limpiar()
    titulo()
    print()
    print("  EJECUTAR DETECCIÓN Y CORRELACIÓN")
    separador()

    if estado["dataset"] is None:
        print("\n  Todavía no cargaste el dataset.")
        print("  Elegí primero la opción 1 del menú.")
        pausa(); return

    cfg = estado["config"]
    d = cfg["deteccion"]

    print()
    print("  Reglas que se van a aplicar:")
    print()
    print(f"     R1  Fuerza bruta ............. {d['fuerza_bruta_min_fallos']}+ fallos "
          f"en {d['fuerza_bruta_ventana_min']} min, seguidos de un acceso exitoso")
    print(f"     R2  Fuera de horario ......... acceso a confidenciales "
          f"fuera de {d['horario_inicio']:02d}:00–{d['horario_fin']:02d}:00 en día hábil")
    print(f"     R3  Origen no habitual ....... acceso exitoso desde IP "
          f"fuera de la whitelist")

    estado["alertas"] = deteccion.ejecutar_todas(estado["dataset"], cfg)
    print(deteccion.resumir(estado["alertas"]))

    # La correlación se ejecuta a continuación: agrupa las alertas que
    # corresponden a un mismo hecho para que se revisen juntas.
    estado["incidentes"] = correlacion.correlacionar(estado["alertas"], cfg)
    print(correlacion.resumir(estado["incidentes"], len(estado["alertas"])))

    print("  Opción 4: incidentes correlacionados (recomendado).")
    print("  Opción 3: enriquecer las direcciones con Threat Intelligence.")
    pausa()


# ----------------------------------------------------------------------
# Opción 3 — Ver alertas
# ----------------------------------------------------------------------
def opcion_ver_alertas():
    limpiar()
    titulo()

    if estado["alertas"] is None:
        print("\n  Todavía no ejecutaste la detección.")
        print("  Elegí primero la opción 2 del menú.")
        pausa(); return

    print(deteccion.detalle(estado["alertas"]))
    pausa()


# ----------------------------------------------------------------------
# Opción 4 — Configuración
# ----------------------------------------------------------------------
def opcion_whitelist():
    """Ver y editar la whitelist corporativa sin salir de la aplicación.

    La whitelist siempre fue configurable por archivo. Esta opción existe
    porque configurable por archivo, en la práctica, exige saber que el
    archivo existe, dónde está, qué sangría lleva el YAML y que después hay
    que recargar el dataset. Quien nunca usó la aplicación no sabe nada de
    eso, y una configuración que solo puede tocar quien ya la conoce no
    reduce ningún falso positivo.
    """
    import whitelist as wl

    cfg = estado["config"]
    carpeta = cfg["carpeta_datos"]
    cambios = False

    while True:
        limpiar()
        titulo()
        print()
        print("  WHITELIST CORPORATIVA")
        separador()
        print()
        print("  Lo que figure acá se excluye del análisis, para no alertar")
        print("  sobre actividad legítima conocida.")
        print()

        datos = wl.leer(carpeta)
        print(wl.resumir(datos))

        print(f"  Archivo: {wl.ruta(carpeta)}")
        print()
        separador()
        print("   1.  Agregar rango de IP o dirección")
        print("   2.  Agregar cuenta de servicio")
        print("   3.  Quitar un elemento")
        print("   0.  Volver" + ("   (los cambios se aplican al volver)" if cambios else ""))
        separador()

        opcion = input("\n  Opción: ").strip()

        if opcion == "0":
            break

        elif opcion == "1":
            print()
            print("  Formato: 10.10.0.0/16, 198.51.100.0/24, o una dirección suelta.")
            valor = input("  Rango o dirección: ").strip()
            valido, detalle = wl.validar_rango(valor)
            if not valido:
                print(f"\n  No lo agregué: {detalle}")
                pausa(); continue

            canonico = wl.normalizar_rango(valor)
            if canonico != valor.strip():
                print(f"\n  Se guarda como {canonico}, que es la forma canónica.")

            if any(v == canonico for v, _ in datos["rangos_ip_confiables"]):
                print("\n  Ya estaba en la lista.")
                pausa(); continue

            aviso = wl.advertencia_rango(canonico)
            if aviso:
                print()
                print("  ATENCIÓN: este rango " + aviso + ".")
                if input("\n  ¿Agregarlo igual? (s/n): ").strip().lower() != "s":
                    continue

            # El efecto sobre el análisis en curso, si lo hay. Ver cuántos
            # falsos positivos evita convierte una decisión a ciegas en una
            # con evidencia.
            evitaria = wl.alertas_que_evitaria(canonico, "rangos_ip_confiables",
                                               estado["alertas"] or [])
            if evitaria:
                print(f"\n  Sobre el análisis actual, esto evitaría {evitaria} "
                      f"alerta{'' if evitaria == 1 else 's'}.")

            desc = input("\n  Descripción (para qué es este rango): ").strip()
            datos["rangos_ip_confiables"].append((canonico, desc))
            wl.guardar(datos, carpeta)
            cambios = True
            print(f"\n  Agregado: {canonico}")
            pausa()

        elif opcion == "2":
            print()
            cuenta = input("  Nombre de la cuenta de servicio: ").strip()
            valido, detalle = wl.validar_cuenta(cuenta)
            if not valido:
                print(f"\n  No la agregué: {detalle}")
                pausa(); continue
            if any(v == cuenta for v, _ in datos["cuentas_de_servicio"]):
                print("\n  Ya estaba en la lista.")
                pausa(); continue

            evitaria = wl.alertas_que_evitaria(cuenta, "cuentas_de_servicio",
                                               estado["alertas"] or [])
            if evitaria:
                print(f"\n  Sobre el análisis actual, esto evitaría {evitaria} "
                      f"alerta{'' if evitaria == 1 else 's'}.")

            desc = input("\n  Descripción (qué hace esta cuenta): ").strip()
            datos["cuentas_de_servicio"].append((cuenta, desc))
            wl.guardar(datos, carpeta)
            cambios = True
            print(f"\n  Agregada: {cuenta}")
            pausa()

        elif opcion == "3":
            print()
            print("  Indicá la sección y el número que figura arriba.")
            print("     r = rangos de IP     c = cuentas de servicio")
            eleccion = input("\n  Sección y número (ej: r2): ").strip().lower()
            seccion = {"r": "rangos_ip_confiables",
                       "c": "cuentas_de_servicio"}.get(eleccion[:1])
            if not seccion or not eleccion[1:].isdigit():
                print("\n  No entendí. Se escribe así: r1, c2.")
                pausa(); continue

            indice = int(eleccion[1:]) - 1
            elementos = datos[seccion]
            if not 0 <= indice < len(elementos):
                print(f"\n  Esa sección tiene {len(elementos)} elementos.")
                pausa(); continue

            valor, desc = elementos[indice]
            print(f"\n  Vas a quitar: {valor}" + (f"  ({desc})" if desc else ""))
            print("  Dejará de estar excluido y podría volver a generar alertas.")
            if input("\n  ¿Confirmás? (s/n): ").strip().lower() == "s":
                elementos.pop(indice)
                wl.guardar(datos, carpeta)
                cambios = True
                print(f"\n  Quitado: {valor}")
            pausa()

        else:
            print("\n  Opción inválida.")
            pausa()

    # La whitelist se lee junto con el dataset, de modo que un cambio no tiene
    # efecto hasta recargarlo. Hacerlo acá evita el paso que nadie recuerda.
    if cambios and estado["dataset"] is not None:
        try:
            estado["dataset"] = ingesta.cargar_dataset(carpeta)
            estado["alertas"] = None
            estado["incidentes"] = None
            print("\n  Dataset recargado con la whitelist nueva.")
            print("  Volvé a ejecutar la detección (opción 2) para aplicarla.")
            pausa()
        except ingesta.ErrorDeIngesta as e:
            print(f"\n  La whitelist quedó guardada, pero no pude recargar: {e}")
            pausa()


def opcion_configuracion():
    limpiar()
    titulo()
    print(config.resumir(estado["config"]))
    print("  Después de editarlo, volvé a entrar acá para verificar los cambios.")
    respuesta = input("\n  ¿Recargar la configuración ahora? (s/n): ").strip().lower()
    if respuesta == "s":
        estado["config"] = config.cargar()
        estado["alertas"] = None
        print("\n  Configuración recargada. Volvé a ejecutar la detección.")
    pausa()






# ----------------------------------------------------------------------
# Opción — Enriquecer con Threat Intelligence
# ----------------------------------------------------------------------
def opcion_enriquecer():
    limpiar()
    titulo()
    print()
    print("  ENRIQUECER CON THREAT INTELLIGENCE")
    separador()

    if not estado["incidentes"]:
        print("\n  Todavía no hay incidentes.")
        print("  Elegí primero la opción 2 del menú.")
        pausa(); return

    claves = credenciales.cargar()
    activas = [nom for _, nom, var, _ in inteligencia.FUENTES if claves.get(var)]

    if not activas:
        print("\n  No hay claves de API configuradas.")
        print()
        print("  Las claves se leen de este archivo:")
        print()
        print(f"      {credenciales.ubicacion()}")
        print()
        if credenciales.ubicacion().exists():
            print("  El archivo existe pero no tiene ninguna clave con valor.")
        else:
            print("  El archivo no existe todavía. Cargá las claves con la")
            print("  opción 10: se guardan fuera de la carpeta del proyecto, de")
            print("  modo que no se pierden al actualizar la aplicación.")
        print()
        print("  Cargalas desde la opción 10 del menú y volvé a intentar.")
        print("  Sin claves, la aplicación funciona igual pero omite esta etapa.")
        pausa(); return

    ips = inteligencia.extraer_ips(estado["incidentes"])
    consultables = [ip for ip in ips if inteligencia.clasificar(ip)[0]]

    print()
    print(f"  Direcciones a analizar ....... {len(ips)}")
    print(f"  Consultables ................. {len(consultables)}")
    print(f"  Fuentes activas .............. {', '.join(activas)}")
    print()
    print(f"  Se harán hasta {len(consultables) * len(activas)} consultas.")
    print("  Las direcciones ya consultadas se leen de la caché local.")
    print()

    if input("  ¿Continuar? (s/n): ").strip().lower() != "s":
        pausa(); return

    print("\n  Consultando... (puede tardar unos segundos)")

    estado["inteligencia"] = inteligencia.enriquecer(ips, claves)
    inteligencia.aplicar_a_incidentes(estado["incidentes"], estado["inteligencia"])

    print(inteligencia.resumir(estado["inteligencia"], claves))
    print("  Opción 5 para ver el detalle por dirección.")
    pausa()


# ----------------------------------------------------------------------
# Opción — Ver enriquecimiento
# ----------------------------------------------------------------------
def opcion_ver_inteligencia():
    limpiar()
    titulo()

    if estado["inteligencia"] is None:
        print("\n  Todavía no ejecutaste el enriquecimiento.")
        print("  Elegí primero la opción 3 del menú.")
        pausa(); return

    print(inteligencia.detalle(estado["inteligencia"]))
    pausa()


# ----------------------------------------------------------------------
# Opción — Ver incidentes correlacionados
# ----------------------------------------------------------------------
def opcion_ver_incidentes():
    limpiar()
    titulo()

    if estado["incidentes"] is None:
        print("\n  Todavía no ejecutaste la detección.")
        print("  Elegí primero la opción 2 del menú.")
        pausa(); return

    print(correlacion.detalle(estado["incidentes"]))
    pausa()



# ----------------------------------------------------------------------
# Opción — Generar informe de incidente
# ----------------------------------------------------------------------
def opcion_informe():
    limpiar()
    titulo()
    print()
    print("  GENERAR INFORME DE INCIDENTE")
    separador()

    if estado["incidentes"] is None:
        print("\n  Todavía no hay incidentes.")
        print("  Elegí primero la opción 2 del menú.")
        pausa(); return

    cfg = estado["config"]

    if estado["inteligencia"] is None:
        print("\n  Nota: no se ejecutó el enriquecimiento (opción 3).")
        print("  El informe se generará sin la sección de inteligencia.")

    # Se propone el nombre configurado: quien genera el informe varias veces
    # no debería tener que reescribirlo cada vez.
    org_cfg = cfg.get("organizacion", "") or "Organización analizada"
    org = input(f"\n  Nombre de la organización analizada [{org_cfg}]: ").strip() or org_cfg

    # Se ofrece antes de redactar, porque el informe declara la regla como
    # acción ejecutada y no puede mencionarla si todavía no existe.
    regla, ruta_regla = ofrecer_regla_yaral(cfg, estado["alertas"] or [],
                                            cfg["carpeta_salida"])

    print("\n  Generando...")

    texto = informe.generar(estado["dataset"], estado["alertas"],
                            estado["incidentes"], estado["inteligencia"], cfg,
                            regla_generada=regla,
                            aviso_enviado=__import__("notificacion")
                            .resumen_para_informe(estado.get("notificacion")))

    try:
        ruta_md = informe.guardar(texto, cfg["carpeta_salida"])
        ruta_html, ruta_pdf, detalle = documento.guardar(
            texto, cfg["carpeta_salida"], org,
            analista=cfg.get("analista", ""),
            cargo=cfg.get("cargo_analista", ""),
            clasificacion=cfg.get("clasificacion_tlp", "AMBER+STRICT"))
    except OSError as e:
        print(f"\n  ERROR al escribir los archivos: {e}")
        pausa(); return

    print()
    separador()
    print("  INFORME GENERADO")
    separador()
    print()

    if ruta_pdf:
        print(f"     informe_incidente.pdf        <- para compartir")
        print(f"        {ruta_pdf.resolve()}")
        print(f"        {ruta_pdf.stat().st_size:,} bytes".replace(",", "."))
        print(f"        convertido con {detalle}")
        print()

    print(f"     informe_incidente.html")
    print(f"        {ruta_html.resolve()}")
    print()
    print(f"     informe_incidente.md         <- texto plano, para editar")
    print(f"        {ruta_md.resolve()}")
    print()

    if not ruta_pdf:
        print(documento.instrucciones_manuales(ruta_html))
    else:
        print("  El PDF lleva portada, tablas con formato, marca TLP en cada")
        print("  página y numeración. Es el que se entrega.")

    pausa()


# ----------------------------------------------------------------------
# Opción — Guardar alertas en archivo
# ----------------------------------------------------------------------
def opcion_notificar():
    """Envía las alertas de severidad alta al webhook, sin repetir el análisis."""
    limpiar()
    titulo()
    print()
    print("  NOTIFICAR ALERTAS DE SEVERIDAD ALTA")
    separador()

    if not estado["alertas"]:
        print("\n  Todavía no hay alertas.")
        print("  Elegí primero la opción 2 del menú.")
        pausa(); return

    resultado = ofrecer_notificacion(estado["config"], estado["alertas"])
    if resultado is not None:
        estado["notificacion"] = resultado
    pausa()


def opcion_guardar():
    limpiar()
    titulo()
    print()
    print("  GUARDAR RESULTADOS")
    separador()

    if estado["alertas"] is None:
        print("\n  Todavía no ejecutaste la detección.")
        print("  Elegí primero la opción 2 del menú.")
        pausa(); return

    if not estado["alertas"]:
        print("\n  No hay alertas para guardar.")
        pausa(); return

    carpeta = estado["config"]["carpeta_salida"]
    print(f"\n  Guardando {len(estado['alertas'])} alertas...")

    try:
        ruta_json = salidas.guardar_json(estado["alertas"], carpeta)
        ruta_csv  = salidas.guardar_csv(estado["alertas"], carpeta)
        rutas = [ruta_json, ruta_csv]
        if estado["incidentes"]:
            rutas.append(salidas.guardar_incidentes(estado["incidentes"], carpeta))
        rutas.append(salidas.guardar_iocs_csv(estado["alertas"], carpeta))
        rutas.append(salidas.guardar_iocs_stix(
            estado["alertas"], carpeta,
            estado["config"].get("identificador_informe", "")))
    except OSError as e:
        print(f"\n  ERROR al escribir los archivos: {e}")
        pausa(); return

    print(salidas.resumir(rutas))
    print("  alertas.json     evidencia completa de cada alerta")
    print("  alertas.csv      una fila por alerta, para planilla de cálculo")
    print("  incidentes.json  alertas agrupadas por hecho, con su narrativa")
    pausa()




# ----------------------------------------------------------------------
# Opción — Redacción asistida (Ollama)
#
#   Asistente por etapas. Cada etapa comprueba una condición y, si no se
#   cumple, muestra el comando exacto para resolverla en este sistema
#   operativo. La aplicación nunca ejecuta instaladores.
# ----------------------------------------------------------------------
def _mostrar_etapas(etapas):
    print()
    for i, (nombre, cumplida, detalle) in enumerate(etapas, 1):
        marca = " OK " if cumplida else " -- "
        print(f"     [{marca}]  Paso {i}. {nombre}")
        print(f"               {detalle}")
    print()


def _guiar_instalacion(cmd):
    print("  QUÉ HACER AHORA")
    separador()
    print()
    print("  Ollama no está instalado en este equipo. Ejecutá en una terminal:")
    print()
    for linea in cmd["instalar"]:
        print(f"      {linea}")
    print()
    if cmd["instalar_alt"]:
        print(f"  {cmd['instalar_alt']}")
        print()
    print("  Ollama ejecuta modelos de lenguaje en tu propia máquina: los datos")
    print("  que se le envían no salen de este equipo.")
    print()
    print("  Esta aplicación no descarga ni ejecuta instaladores. Que una")
    print("  herramienta de análisis de seguridad baje binarios de Internet y")
    print("  los ejecute introduce un riesgo que no corresponde asumir.")
    print()


def _guiar_arranque(cmd):
    print("  QUÉ HACER AHORA")
    separador()
    print()
    print("  Ollama está instalado pero el servicio no responde. Arrancalo con:")
    print()
    for linea in cmd["arrancar"]:
        print(f"      {linea}")
    print()
    print(f"  {cmd['arrancar_nota']}")
    print()
    print("  Dejá esa terminal abierta y volvé acá.")
    print()


def _guiar_modelo():
    print("  QUÉ HACER AHORA")
    separador()
    print()
    print("  El servicio funciona pero no hay ningún modelo descargado.")
    print()
    print("  CÓMO ELEGIR")
    print()
    for linea in asistente.CRITERIO.split("\n"):
        print(f"     {linea}")
    print()
    separador()
    print("  Opciones sugeridas, de menor a mayor requerimiento:")
    print()
    for nombre, tamano, ram, nota in asistente.MODELOS_SUGERIDOS:
        print(f"      ollama pull {nombre}")
        print(f"          {tamano} de descarga  ·  {ram}")
        print(f"          {nota}")
        print()
    print("  La descarga tarda unos minutos según tu conexión.")
    print()


def _elegir_modelo(cfg):
    instalados = asistente.modelos_instalados()

    # Si la configuración apunta a un modelo que ya no está descargado, se
    # avisa acá: es el único lugar donde el usuario puede corregirlo, y
    # enterarse recién cuando falla la generación del informe es tarde.
    anotado = cfg.get("modelo_asistente", "")
    if not isinstance(anotado, str):
        anotado = ""
    if anotado and not asistente.modelo_presente(anotado, instalados):
        print()
        print(f"  ATENCIÓN: la configuración apunta a '{anotado}', que ya no")
        print("  está descargado en este equipo. Elegí otro de la lista, o")
        print(f"  volvé a bajarlo con:  ollama pull {anotado}")
        print()

    print("  QUÉ HACE Y QUÉ NO HACE EL MODELO")
    separador()
    print()
    print("     Reescribe en prosa los datos que la aplicación ya calculó.")
    print("     No calcula, no deduce y no aporta información propia.")
    print()
    print("     Todo texto generado se verifica contra los datos: si contiene")
    print("     una cifra que no está en ellos, se descarta.")
    print()
    print("     Solo se le envían cantidades y nombres de cuenta, nunca los")
    print("     registros originales. Nada sale de este equipo.")
    print()
    separador()
    print("  Opciones:")
    print()
    print("     0.  Volver al menú")
    print("     d.  Desactivar la redacción asistida")
    print("     o.  Ver instrucciones para otro sistema (para un compañero)")
    for i, nombre in enumerate(instalados, 1):
        # 'llama3.2' y 'llama3.2:latest' son el mismo modelo: la comparación
        # tiene que contemplarlo o la marca '(en uso)' no aparece nunca.
        actual = "   (en uso)" if asistente.modelo_presente(anotado, [nombre]) and anotado else ""
        print(f"     {i}.  Usar {nombre}{actual}")
    separador()

    eleccion = input("\n  Opción [0]: ").strip().lower()

    if eleccion in ("", "0"):
        return

    if eleccion == "o":
        _instrucciones_otro_sistema()
        return

    if eleccion == "d":
        cfg["modelo_asistente"] = ""
        config.guardar(cfg)
        print("\n  Redacción asistida desactivada.")
        print("  El informe se genera igual, con la redacción determinista.")
        pausa(); return

    if not (eleccion.isdigit() and 1 <= int(eleccion) <= len(instalados)):
        print("\n  Opción inválida.")
        pausa(); return

    modelo = instalados[int(eleccion) - 1]
    print(f"\n  Probando {modelo}...")
    print("  La primera vez el modelo tiene que cargarse en memoria: puede")
    print("  tardar hasta un minuto.")

    texto, error = asistente.redactar(
        "- Incidentes identificados: 2\n- Cuentas afectadas: 1\n- Alertas: 4", modelo)

    if error:
        print(f"\n  No se pudo usar este modelo: {error}")
        print("  Probá con otro o dejá la redacción desactivada.")
    else:
        cfg["modelo_asistente"] = modelo
        config.guardar(cfg)
        print(f"\n  Configurado: {modelo}")
        print("\n  Ejemplo de redacción generada a partir de esos tres datos:")
        print()
        for linea in texto[:400].split(". "):
            if linea.strip():
                print(f"     {linea.strip()}.")
        print()
        print("  A partir de ahora el informe incluye un párrafo de síntesis,")
        print("  marcado como generado por modelo local.")

    pausa()


def _instrucciones_otro_sistema():
    """Guía de instalación para la máquina de otra persona.

    La detección automática resuelve el caso propio, pero no este: la
    aplicación se comparte con el equipo, y armarle las instrucciones a un
    compañero que usa otro sistema es una necesidad real que ninguna
    detección puede cubrir, porque el dato no está en este equipo.
    """
    nombres = [("Darwin", "macOS"), ("Windows", "Windows"), ("Linux", "Linux")]

    limpiar()
    titulo()
    print()
    print("  INSTRUCCIONES PARA OTRO SISTEMA")
    separador()
    print()
    print("  Para pasarle la guía a un compañero que usa otro sistema.")
    print("  Se muestran los comandos genéricos: no se puede comprobar qué")
    print("  hay instalado en una máquina que no es esta.")
    print()
    for i, (_, legible) in enumerate(nombres, 1):
        print(f"     {i}.  {legible}")
    print("     0.  Volver")
    separador()

    eleccion = input("\n  Opción [0]: ").strip()
    if not eleccion.isdigit() or not (1 <= int(eleccion) <= len(nombres)):
        return

    clave, legible = nombres[int(eleccion) - 1]
    cmd = asistente.comandos_del_sistema(clave, detectar=False)

    limpiar()
    titulo()
    print()
    print(f"  INSTALAR OLLAMA EN {legible.upper()}")
    separador()
    print()
    print("  1. Instalar:")
    print()
    for linea in cmd["instalar"]:
        print(f"      {linea}")
    if cmd["instalar_alt"]:
        print()
        print(f"     {cmd['instalar_alt']}")
    print()
    print("  2. Arrancar el servicio:")
    print()
    for linea in cmd["arrancar"]:
        print(f"      {linea}")
    print()
    print(f"     {cmd['arrancar_nota']}")
    print()
    print("  3. Descargar un modelo:")
    print()
    print("      ollama pull llama3.2:3b")
    print()
    print("  4. Abrir la opción 12 de esta aplicación y elegir el modelo.")
    print()
    pausa()


def opcion_asistente():
    while True:
        limpiar()
        titulo()
        print()
        print("  REDACCIÓN ASISTIDA CON MODELO LOCAL")
        separador()
        print()
        print(f"  Sistema detectado: {asistente.sistema()}")

        modelo_cfg = estado["config"].get("modelo_asistente", "")
        if not isinstance(modelo_cfg, str):
            modelo_cfg = ""

        etapas = asistente.etapas(modelo_cfg)
        _mostrar_etapas(etapas)

        # Solo las tres primeras etapas son obstáculos que el usuario debe
        # resolver afuera de la aplicación. La cuarta —elegir el modelo— es
        # la acción que hace acá mismo, así que no se trata como bloqueo.
        pendiente = next((i for i, (_, ok, _) in enumerate(etapas[:3]) if not ok), None)

        # Las condiciones técnicas están dadas: elegir o cambiar el modelo
        if pendiente is None:
            _elegir_modelo(estado["config"])
            return

        cmd = asistente.comandos_del_sistema()
        if pendiente == 0:
            _guiar_instalacion(cmd)
        elif pendiente == 1:
            _guiar_arranque(cmd)
        else:
            _guiar_modelo()

        separador()
        print("     1.  Ya lo hice, volver a comprobar")
        print("     2.  Ver instrucciones para otro sistema (para un compañero)")
        print("     0.  Volver al menú")
        separador()

        respuesta = input("\n  Opción [0]: ").strip()
        if respuesta == "2":
            _instrucciones_otro_sistema()
            continue
        if respuesta != "1":
            return


# ----------------------------------------------------------------------
# Opción — Configurar claves de API
# ----------------------------------------------------------------------
def opcion_claves():
    limpiar()
    titulo()
    print()
    print("  CONFIGURAR CLAVES DE API")
    separador()

    valores = credenciales.cargar()
    print(credenciales.resumir(valores))

    print("  Las claves se guardan en un archivo '.env' de esta carpeta, con")
    print("  permisos restringidos y excluido del control de versiones.")
    print("  Nunca se muestran completas ni se incluyen en los informes.")
    print()
    print("  Ninguna es obligatoria: sin claves, la aplicación funciona igual")
    print("  pero omite el enriquecimiento de inteligencia de amenazas.")
    print()

    respuesta = input("  ¿Querés cargar o cambiar alguna? (s/n): ").strip().lower()
    if respuesta != "s":
        pausa(); return

    print()
    print("  Para cada una: pegá la clave y Enter.")
    print("  Enter en blanco = dejar como está.")
    print("  Escribir 'borrar' = eliminar esa clave.")
    print()

    for definicion in credenciales.CLAVES:
        var = definicion["variable"]
        actual = valores.get(var, "")

        print(separador() or "")
        print(f"  {definicion['nombre']}")
        print(f"     {definicion['aporta']}")
        print(f"     Estado actual: {credenciales.enmascarar(actual)}")
        if not actual:
            print(f"     Obtener en: {definicion['obtener_en']}")

        entrada = input(f"\n     Clave: ").strip()

        if entrada.lower() == "borrar":
            valores.pop(var, None)
            print("     Eliminada.")
        elif entrada:
            # Se avisa, no se rechaza: los proveedores cambian el formato de sus
            # claves y una app que se niega a guardar una clave válida por no
            # reconocerla es peor que una que no comprueba nada.
            aviso = credenciales.revisar_formato(var, entrada)
            valores[var] = entrada.strip().strip("'\"")
            print(f"     Guardada: {credenciales.enmascarar(valores[var])}")
            if aviso:
                print(f"     {aviso}")
                print("     Se guardó igual. Verificá con la opción 10.")
        print()

    ruta = credenciales.guardar(valores)
    credenciales.crear_ejemplo()

    print()
    print(f"  Guardado en: {ruta.resolve()}")
    print("  Permisos: solo tu usuario puede leer este archivo.")
    print()
    print(credenciales.resumir(credenciales.cargar()))
    pausa()



# ----------------------------------------------------------------------
# Opción — Diagnosticar claves de API
# ----------------------------------------------------------------------
def opcion_diagnostico():
    limpiar()
    titulo()
    print()
    print("  DIAGNÓSTICO DE CLAVES DE API")
    separador()

    claves = credenciales.cargar()
    if not any(claves.values()):
        print("\n  No hay claves configuradas. Cargalas con la opción 10.")
        pausa(); return

    print("\n  Probando cada clave contra su API...")
    print("  Requiere conexión a Internet.")
    print(inteligencia.diagnosticar(claves))
    print("  Una clave que falla no impide el resto del análisis:")
    print("  la aplicación consulta las fuentes que sí responden.")

    # Bucle con opciones numeradas. Se evita una pregunta de sí/no porque,
    # después de una pantalla larga, un Enter reflejo la respondería sin
    # que el usuario lo advierta.
    while True:
        print()
        separador()
        print("  ¿Qué querés hacer?")
        print()
        print("     0.  Volver al menú principal")
        print("     Ver la respuesta completa de una fuente:")
        for i, (_, nombre, _, _) in enumerate(inteligencia.PRUEBAS, 1):
            print(f"     {i}.  {nombre}")
        separador()

        eleccion = input("\n  Opción [0]: ").strip()

        if eleccion in ("", "0"):
            return

        if eleccion.isdigit() and 1 <= int(eleccion) <= len(inteligencia.PRUEBAS):
            fuente_id = inteligencia.PRUEBAS[int(eleccion) - 1][0]
            print(inteligencia.respuesta_cruda(fuente_id, claves))
            print("  La clave nunca aparece en esta salida: se reemplaza por una marca.")
            input("\n  Enter para continuar...")
        else:
            print("\n  Opción inválida.")


# ----------------------------------------------------------------------
# Opción — Verificar instalación
# ----------------------------------------------------------------------
def opcion_verificar():
    limpiar()
    titulo()
    print()
    print("  Ejecutando comprobaciones...")

    resultado = autotest.ejecutar(estado["config"]["carpeta_datos"])
    print(autotest.informe(resultado))
    pausa()


# ----------------------------------------------------------------------
# Menú principal
# ----------------------------------------------------------------------
def panel_estado() -> str:
    """Panel que muestra en qué punto del trabajo está el usuario.

    Reemplaza a una única línea de estado: con varias etapas encadenadas,
    ver todas juntas evita tener que recordar qué se ejecutó y qué no.
    """
    lineas = []

    # Dataset
    if estado["dataset"] is None:
        carpeta = estado["config"]["carpeta_datos"]
        _, faltantes = revisar_carpeta(carpeta)
        if faltantes:
            lineas.append(f"  Dataset ........ faltan {len(faltantes)} archivo(s) en '{carpeta}/'")
        else:
            lineas.append(f"  Dataset ........ sin cargar (listo en '{carpeta}/')")
    else:
        ds = estado["dataset"]
        lineas.append(f"  Dataset ........ {len(ds['auth'])} eventos de login, "
                      f"{len(ds['archivos'])} de archivos")

    # Análisis
    if estado["alertas"] is None:
        lineas.append("  Análisis ....... pendiente")
    else:
        n_inc = len(estado["incidentes"]) if estado["incidentes"] is not None else 0
        lineas.append(f"  Análisis ....... {len(estado['alertas'])} alertas en {n_inc} incidentes")

    # Inteligencia
    cfg = estado["config"] or {}
    claves = credenciales.cargar()
    activas = sum(1 for _, _, var, _ in inteligencia.FUENTES if claves.get(var))
    if estado["inteligencia"] is None:
        if activas:
            lineas.append(f"  Inteligencia ... pendiente ({activas} fuentes configuradas)")
        else:
            lineas.append("  Inteligencia ... sin claves de API (opción 9)")
    else:
        consultadas = sum(1 for d in estado["inteligencia"].values() if d["consultable"])
        lineas.append(f"  Inteligencia ... {consultadas} direcciones enriquecidas")

    # Redacción asistida. Es opcional y afecta a un párrafo del informe:
    # se muestra para que su estado no sea una sorpresa, no como pendiente.
    modelo = cfg.get("modelo_asistente", "")
    # Solo se acepta un nombre de modelo. Cualquier otro tipo se ignora:
    # un valor inesperado en la configuración no debe ensuciar la pantalla.
    if not isinstance(modelo, str):
        modelo = ""
    # El resumen consulta el estado real de Ollama, no solo lo que dice la
    # configuración: un modelo anotado ahí puede haberse borrado, o el
    # servicio puede estar apagado, y en ambos casos el informe saldría sin
    # la sección asistida sin que nadie lo hubiera anticipado.
    lineas.append(f"  Redacción ...... {asistente.resumen_breve(modelo)}")

    return "\n".join(lineas)


def revisar_migracion():
    """Si quedaron claves de una versión anterior en la carpeta del proyecto,
    ofrece mudarlas a la ubicación personal, donde no se pierden al actualizar."""
    if not credenciales.hay_migracion_pendiente():
        return

    limpiar()
    titulo()
    print()
    print("  CLAVES DE UNA VERSIÓN ANTERIOR")
    separador()
    print()
    print("  Encontré claves guardadas dentro de la carpeta del proyecto:")
    print()
    print(f"      {credenciales.ENV_PROYECTO.resolve()}")
    print()
    print("  Desde la versión 0.6.0 las claves se guardan en tu carpeta")
    print("  personal, para que no se pierdan al actualizar la aplicación:")
    print()
    print(f"      {credenciales.ENV_PERSONAL}")
    print()

    if input("  ¿Las muevo ahora? (s/n): ").strip().lower() == "s":
        try:
            destino = credenciales.migrar()
            print(f"\n  Listo. Ahora están en: {destino}")
            print("  Ya podés actualizar la aplicación sin perderlas.")
        except OSError as e:
            print(f"\n  No pude moverlas: {e}")
            print("  Podés hacerlo a mano con estos comandos:")
            print(f"      mkdir -p {credenciales.ENV_PERSONAL.parent}")
            print(f"      mv {credenciales.ENV_PROYECTO.resolve()} {credenciales.ENV_PERSONAL}")
    else:
        print("\n  Se dejan donde están. Tené presente que se pierden si")
        print("  reemplazás la carpeta del proyecto.")

    pausa()


def menu():
    estado["config"] = config.cargar()
    revisar_migracion()

    # El menú se agrupa por etapa del trabajo, no por orden de aparición.
    opciones = {
        "A": ("Análisis completo   (hace todo: 1 a 4)", opcion_completo, None),
        "1": ("Cargar dataset",            opcion_cargar,        "PASO A PASO"),
        "2": ("Detección y correlación",   opcion_detectar,      None),
        "3": ("Enriquecer con Threat Intelligence", opcion_enriquecer, None),
        "4": ("Generar informe",           opcion_informe,       None),
        "5": ("Ver incidentes",            opcion_ver_incidentes, "RESULTADOS"),
        "6": ("Ver enriquecimiento",       opcion_ver_inteligencia, None),
        "7": ("Ver alertas (detalle)",     opcion_ver_alertas,   None),
        "8": ("Guardar alertas e incidentes", opcion_guardar,     None),
        "9": ("Notificar alertas altas al equipo", opcion_notificar, None),
        "10": ("Claves de API",            opcion_claves,        "CONFIGURACIÓN"),
        "11": ("Diagnosticar claves de API", opcion_diagnostico, None),
        "12": ("Whitelist corporativa",    opcion_whitelist,     None),
        "13": ("Ajustes de detección",     opcion_configuracion, None),
        "14": ("Redacción asistida (opcional)", opcion_asistente, None),
        "15": ("Verificar instalación",    opcion_verificar,     None),
    }

    while True:
        limpiar()
        titulo()
        print()
        print(panel_estado())
        print()
        separador()
        for clave, (texto, _, grupo) in opciones.items():
            if grupo:
                print(f"\n  {grupo}")
            # Alineado a la derecha: con indentación fija, las opciones de dos
            # dígitos empujan su texto una columna y la lista deja de leerse
            # como una columna.
            print(f"  {clave:>2}.  {texto}")
        print("\n   0.  Salir")
        separador()

        eleccion = input("\n  Opción: ").strip().upper()

        if eleccion == "0":
            print("\n  May the force be with you.\n")
            return
        if eleccion in opciones:
            opciones[eleccion][1]()
        else:
            print("\n  Opción inválida. Elegí un número del menú.")
            pausa()


# ----------------------------------------------------------------------
if __name__ == "__main__":
    try:
        menu()
    except KeyboardInterrupt:
        print("\n\n  Interrumpido por el usuario.\n")
        sys.exit(0)
