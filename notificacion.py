"""
notificacion.py — Envío de alertas de severidad alta a un webhook
==================================================================

PROBLEMA QUE RESUELVE

    Un informe se lee cuando alguien lo abre. Una alerta de severidad alta a
    las tres de la mañana de un domingo necesita llegar antes: al canal donde
    está el equipo, en el momento en que se detecta.

    Este módulo envía las alertas de severidad alta a un webhook. No reemplaza
    al informe: lo antecede.

TRES DESTINOS, UN SOLO CÓDIGO

    Slack, Discord y cualquier endpoint propio aceptan un POST con un cuerpo
    JSON, pero esperan claves distintas:

        Slack     {"text": "..."}
        Discord   {"content": "..."}   con límite de 2.000 caracteres
        Propio    estructura libre; se envía el detalle completo

    El formato se deduce del dominio de la URL. Configurar el destino se
    reduce a pegar la URL: si hiciera falta declarar además de qué tipo es,
    la mitad de las veces quedaría mal declarado y el envío fallaría sin
    motivo visible.

QUÉ SE ENVÍA Y QUÉ NO

    La notificación viaja a un canal. Un canal es un destino más laxo que un
    informe clasificado: se reenvía, se cita, queda en el historial de una
    plataforma de terceros.

    Por eso el envío SIEMPRE muestra el texto exacto antes de mandarlo y
    espera confirmación. Ver lo que sale es la única forma de saber lo que
    sale; el resto es confiar.

    Y por eso también se detectan los servicios públicos de prueba
    —webhook.site y equivalentes— y se avisa antes de enviarles nada: son
    endpoints sin autenticación, donde cualquiera con la URL lee el
    contenido. Sirven para probar con datos de ejemplo, no para operar con
    registros reales.

SIN DEPENDENCIAS

    Usa `urllib.request` de la biblioteca estándar, igual que el módulo de
    inteligencia. No incorpora `requests` ni ningún cliente HTTP externo.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

TIEMPO_ESPERA = 10          # segundos
LIMITE_DISCORD = 2000       # caracteres del campo content

# Servicios públicos de captura de webhooks. No son destinos seguros: no
# autentican a quien lee, y el contenido queda alojado en un tercero.
PUBLICOS_DE_PRUEBA = (
    "webhook.site", "requestbin", "pipedream.net", "requestcatcher.com",
    "beeceptor.com", "hookbin.com", "ngrok.io", "ngrok-free.app",
    "postb.in", "typedwebhook.tools",
)


# ----------------------------------------------------------------------
# Zona horaria
#
#   Mismo criterio que el informe: la marca de generación se calcula en la
#   zona que la organización declara, no en la del equipo que ejecuta.
#
#   La primera versión usaba `datetime.now().astimezone()`, que adjunta el
#   desplazamiento del equipo. Ejecutando desde Argentina, el mismo objeto
#   JSON declaraba `"zona_horaria": "VET"` y estampaba `-03:00`: dos datos
#   contradictorios en el mismo mensaje, y quien lo reciba no tiene cómo
#   saber cuál rige.
# ----------------------------------------------------------------------
def _zona(cfg: dict) -> timezone:
    try:
        horas = float((cfg or {}).get("zona_horaria_utc", -4.0))
    except (TypeError, ValueError):
        horas = -4.0
    return timezone(timedelta(hours=max(-14.0, min(14.0, horas))))


def _ahora(cfg: dict) -> datetime:
    return datetime.now(_zona(cfg))


# ----------------------------------------------------------------------
# Destino
# ----------------------------------------------------------------------
def detectar_formato(url: str) -> str:
    """Deduce el formato del cuerpo a partir de la URL. slack | discord | generico."""
    u = (url or "").lower()
    if "hooks.slack.com" in u:
        return "slack"
    if "discord.com/api/webhooks" in u or "discordapp.com/api/webhooks" in u:
        return "discord"
    return "generico"


def nombre_destino(url: str) -> str:
    """Cómo se llama el destino, para mostrárselo al usuario."""
    return {"slack": "Slack", "discord": "Discord",
            "generico": "endpoint propio"}[detectar_formato(url)]


def es_publico_de_prueba(url: str) -> bool:
    """¿La URL apunta a un servicio público de captura de webhooks?"""
    u = (url or "").lower()
    return any(dominio in u for dominio in PUBLICOS_DE_PRUEBA)


def enmascarar(url: str) -> str:
    """La URL con su parte secreta oculta, para mostrarla sin filtrarla.

    Una URL de webhook impresa entera en pantalla puede terminar en una
    captura, en un registro de terminal o en un ticket. El token es lo único
    que hay que proteger; el dominio conviene mostrarlo, porque es lo que le
    permite al usuario confirmar que apunta a donde cree.
    """
    url = (url or "").strip()
    if len(url) < 24:
        return "(no configurada)" if not url else url[:8] + "…"
    corte = url.find("/", 8)
    dominio = url[:corte] if corte > 0 else url[:24]
    return f"{dominio}/…{url[-6:]}"


# ----------------------------------------------------------------------
# Contenido
# ----------------------------------------------------------------------
def alertas_altas(alertas: list) -> list:
    """Las alertas que justifican interrumpir a alguien."""
    return [a for a in alertas or [] if a.get("severidad") in ("alta", "critica")]


def _linea(alerta: dict) -> str:
    """Una alerta en una línea, con lo necesario para empezar el triage."""
    return (f"{alerta['timestamp']:%d/%m %H:%M:%S}  ·  "
            f"{alerta.get('regla', '')[:2]}  ·  "
            f"{alerta.get('usuario', '—')}  ·  "
            f"{alerta.get('ip_origen') or 'origen no registrado'}")


def componer_texto(alertas: list, cfg: dict) -> str:
    """El mensaje, en texto plano legible en cualquier destino.

    Se arma una sola vez para todas las alertas y no una por alerta. Seis
    mensajes seguidos son ilegibles en un canal, y además chocan con los
    límites de envío: Slack admite alrededor de uno por segundo y Discord
    treinta por minuto.
    """
    altas = alertas_altas(alertas)
    ident = cfg.get("identificador_informe", "") or "sin identificador"
    org = cfg.get("organizacion", "") or "organización no declarada"
    zona = (cfg.get("zona_horaria_nombre", "") or "").strip()

    cabecera = (f"[{ident}] {len(altas)} alerta"
                f"{'' if len(altas) == 1 else 's'} de severidad alta — {org}")

    lineas = [cabecera, ""]
    for a in sorted(altas, key=lambda x: x["timestamp"]):
        lineas.append("  " + _linea(a))

    lineas.append("")
    usuarios = sorted({a.get("usuario") for a in altas if a.get("usuario")})
    if usuarios:
        lineas.append(f"Cuentas alcanzadas: {', '.join(usuarios)}")
    if zona:
        lineas.append(f"Horas expresadas en {zona}.")
    lineas.append("Detalle completo en el informe de incidente.")

    return "\n".join(lineas)


def componer_cuerpo(alertas: list, cfg: dict, url: str) -> dict:
    """El cuerpo JSON que espera cada destino."""
    formato = detectar_formato(url)
    texto = componer_texto(alertas, cfg)

    if formato == "slack":
        return {"text": texto}

    if formato == "discord":
        # El límite es del servicio, no una elección: un cuerpo más largo se
        # rechaza entero y no llega nada.
        if len(texto) > LIMITE_DISCORD:
            corte = LIMITE_DISCORD - 40
            texto = texto[:corte].rsplit("\n", 1)[0] + "\n… (ver el informe)"
        return {"content": texto}

    # Endpoint propio: se envía la estructura completa, que es más útil para
    # una integración que un bloque de texto ya formateado.
    altas = alertas_altas(alertas)
    return {
        "origen": "SOC Analyzer",
        "identificador_informe": cfg.get("identificador_informe", ""),
        "organizacion": cfg.get("organizacion", ""),
        "generado": _ahora(cfg).isoformat(timespec="seconds"),
        "zona_horaria": cfg.get("zona_horaria_nombre", ""),
        "total_alertas_altas": len(altas),
        "resumen": texto,
        "alertas": [{
            "timestamp": f"{a['timestamp']:%Y-%m-%d %H:%M:%S}",
            "severidad": a.get("severidad", ""),
            "regla": a.get("regla", ""),
            "usuario": a.get("usuario", ""),
            "ip_origen": a.get("ip_origen") or "",
            "tecnica": a.get("tecnica", ""),
            "tactica": a.get("tactica", ""),
            "descripcion": a.get("descripcion", ""),
        } for a in sorted(altas, key=lambda x: x["timestamp"])],
    }


def vista_previa(alertas: list, cfg: dict, url: str) -> str:
    """El cuerpo tal como va a enviarse, para mostrarlo antes de mandarlo."""
    return json.dumps(componer_cuerpo(alertas, cfg, url),
                      indent=2, ensure_ascii=False)


# ----------------------------------------------------------------------
# Envío
# ----------------------------------------------------------------------
def enviar(alertas: list, cfg: dict, url: str, emisor=None) -> dict:
    """Envía la notificación. Devuelve el resultado, nunca lanza excepción.

    Un fallo de red no puede interrumpir un análisis ya hecho: las alertas
    están, el informe se genera igual, y lo único que se pierde es el aviso.
    Por eso todo error se captura y se devuelve descrito.

    `emisor` permite inyectar un envío de prueba sin salir a la red, para
    verificar la lógica sin depender de un servicio externo.
    """
    altas = alertas_altas(alertas)
    resultado = {
        "enviado": False,
        "destino": nombre_destino(url),
        "formato": detectar_formato(url),
        "url_enmascarada": enmascarar(url),
        "alertas": len(altas),
        "codigo": None,
        "error": "",
        "momento": _ahora(cfg).isoformat(timespec="seconds"),
    }

    if not altas:
        resultado["error"] = "no hay alertas de severidad alta que notificar"
        return resultado
    if not (url or "").strip():
        resultado["error"] = "no hay URL de webhook configurada"
        return resultado

    cuerpo = json.dumps(componer_cuerpo(altas, cfg, url)).encode("utf-8")

    if emisor is not None:
        try:
            resultado["codigo"] = int(emisor(url, cuerpo))
            resultado["enviado"] = 200 <= resultado["codigo"] < 300
            if not resultado["enviado"]:
                resultado["error"] = f"el destino respondió {resultado['codigo']}"
        except Exception as e:
            resultado["error"] = str(e)
        return resultado

    peticion = urllib.request.Request(
        url, data=cuerpo, method="POST",
        headers={"Content-Type": "application/json",
                 "User-Agent": "SOC-Analyzer"})
    try:
        with urllib.request.urlopen(peticion, timeout=TIEMPO_ESPERA) as r:
            resultado["codigo"] = r.status
            resultado["enviado"] = 200 <= r.status < 300
    except urllib.error.HTTPError as e:
        resultado["codigo"] = e.code
        detalle = ""
        try:
            detalle = e.read().decode("utf-8", "replace")[:120]
        except Exception:
            pass
        resultado["error"] = f"el destino respondió {e.code}" + (
            f": {detalle}" if detalle else "")
    except urllib.error.URLError as e:
        resultado["error"] = f"no se pudo alcanzar el destino: {e.reason}"
    except Exception as e:
        resultado["error"] = f"error inesperado: {e}"

    return resultado


def resumen_para_informe(resultado: dict) -> dict | None:
    """Datos del envío, para que el informe lo declare. None si no se envió.

    Solo se declara lo que efectivamente salió. Un intento fallido no es una
    notificación: si el equipo no la recibió, el informe no puede decir que
    se le avisó.
    """
    if not resultado or not resultado.get("enviado"):
        return None
    return {
        "destino": resultado["destino"],
        "alertas": resultado["alertas"],
        "codigo": resultado.get("codigo"),
    }
