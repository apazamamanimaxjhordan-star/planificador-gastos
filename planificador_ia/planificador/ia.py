"""IA generativa opcional (Claude / Anthropic). Todas las funciones devuelven texto o lanzan IAError."""
import json
import os
import re
from pathlib import Path

import requests

from .config import MODELO_CLAUDE, RAIZ

URL_OFICIAL = "https://api.anthropic.com"
VERSION_ANTHROPIC = "2023-06-01"
TIEMPO_LIMITE_MS_DEFECTO = 90000
ENV_PATH = RAIZ / ".env"

_VERDADEROS = {"1", "true", "si", "sí", "yes", "on"}


class IAError(Exception):
    pass


def cargar_env(ruta=None):
    """Carga variables desde .env en os.environ sin pisar valores ya definidos y no vacíos."""
    archivo = Path(ruta) if ruta is not None else ENV_PATH
    if not archivo.is_file():
        return {}
    cargadas = {}
    for linea in archivo.read_text(encoding="utf-8").splitlines():
        limpia = linea.strip()
        if not limpia or limpia.startswith("#") or "=" not in limpia:
            continue
        clave, valor = limpia.split("=", 1)
        clave = clave.strip()
        valor = valor.strip()
        if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in {"'", '"'}:
            valor = valor[1:-1]
        if not clave:
            continue
        cargadas[clave] = valor
        if not os.environ.get(clave):
            os.environ[clave] = valor
    return cargadas


cargar_env()


def _leer(nombre, defecto=""):
    if nombre in os.environ:
        return str(os.environ[nombre])
    try:
        import streamlit as st
        if nombre in st.secrets:
            valor = st.secrets[nombre]
            return "" if valor is None else str(valor)
    except Exception:  # sin secrets.toml o fuera de Streamlit
        pass
    return defecto


def modo_simulado():
    return _leer("RAIZ_MOCK_AI").strip().lower() in _VERDADEROS


def clave_entorno():
    if modo_simulado():
        return ""
    return _leer("ANTHROPIC_API_KEY").strip()


def ia_activa(api_key=""):
    return bool(resolver_clave(api_key))


def resolver_clave(api_key=""):
    manual = (api_key or "").strip()
    if manual and not (manual.startswith("AIza") and clave_entorno()):
        return manual
    return clave_entorno()


def base_url():
    url = (_leer("RAIZ_ANTHROPIC_BASE_URL") or _leer("ANTHROPIC_BASE_URL") or URL_OFICIAL).strip()
    return url or URL_OFICIAL


def endpoint_mensajes():
    base = base_url().rstrip("/")
    if base.endswith("/v1"):
        return f"{base}/messages"
    return f"{base}/v1/messages"


def tiempo_limite_ms():
    bruto = (_leer("RAIZ_TIEMPO_LIMITE_MS") or _leer("ANTHROPIC_TIMEOUT_MS")).strip()
    if not bruto:
        return TIEMPO_LIMITE_MS_DEFECTO
    try:
        return max(1000, int(float(bruto)))
    except ValueError:
        return TIEMPO_LIMITE_MS_DEFECTO


def resolver_modelo(modelo=None):
    elegido = (modelo or "").strip()
    # Ignora modelos antiguos guardados de Gemini tras migrar a Claude.
    if not elegido or elegido.lower().startswith("gemini"):
        elegido = (_leer("RAIZ_ANTHROPIC_MODEL") or _leer("ANTHROPIC_MODEL") or MODELO_CLAUDE).strip()
    return elegido or MODELO_CLAUDE


def _mensaje_error_http(resp):
    try:
        datos = resp.json()
        err = datos.get("error")
        if isinstance(err, dict):
            msg = err.get("message") or err.get("type")
        else:
            msg = datos.get("message") or datos.get("detail")
    except ValueError:
        msg = None
    msg = (msg or resp.text or resp.reason or "Error desconocido").strip()
    return f"La IA respondió {resp.status_code}: {msg[:300]}"


def _extraer_texto(datos):
    partes = []
    for bloque in datos.get("content") or []:
        if isinstance(bloque, dict) and bloque.get("type") == "text" and bloque.get("text"):
            partes.append(str(bloque["text"]))
    texto = "\n".join(partes).strip()
    if not texto:
        raise IAError("Claude devolvió una respuesta vacía.")
    return texto


def _extraer_fuentes(datos):
    fuentes, vistos = [], set()

    def _agregar(titulo, url):
        if not url or url in vistos:
            return
        vistos.add(url)
        fuentes.append((titulo or url, url))

    for bloque in datos.get("content") or []:
        if not isinstance(bloque, dict):
            continue
        if bloque.get("type") == "web_search_tool_result" and isinstance(bloque.get("content"), list):
            for item in bloque["content"]:
                if isinstance(item, dict) and item.get("url"):
                    _agregar(item.get("title"), item["url"])
        elif bloque.get("type") == "text" and isinstance(bloque.get("citations"), list):
            for cita in bloque["citations"]:
                if isinstance(cita, dict) and cita.get("url"):
                    _agregar(cita.get("title"), cita["url"])
    return fuentes


def _normalizar_historial(historial):
    mensajes = []
    for m in historial or []:
        rol = "assistant" if m.get("role") in {"assistant", "model"} else "user"
        texto = str(m.get("content") or "").strip()
        if not texto:
            continue
        if not mensajes and rol != "user":
            continue
        if mensajes and mensajes[-1]["role"] == rol:
            mensajes[-1]["content"] += f"\n\n{texto}"
        else:
            mensajes.append({"role": rol, "content": texto})
    if not mensajes:
        raise IAError("No hay mensajes válidos para enviar a la IA.")
    return mensajes


def _extraer_json(texto):
    limpio = (texto or "").strip()
    for candidato in (limpio,):
        try:
            return json.loads(candidato)
        except ValueError:
            pass
    bloque = re.search(r"```(?:json)?\s*(.*?)```", limpio, re.DOTALL | re.IGNORECASE)
    if bloque:
        try:
            return json.loads(bloque.group(1).strip())
        except ValueError:
            pass
    decodificador = json.JSONDecoder()
    for idx, ch in enumerate(limpio):
        if ch in "[{":
            try:
                objeto, _ = decodificador.raw_decode(limpio[idx:])
                return objeto
            except ValueError:
                continue
    raise ValueError("No se encontró JSON válido en la respuesta.")


def _generar(api_key, mensajes, modelo=None, sistema=None, buscar_web=False, max_tokens=2048):
    clave = resolver_clave(api_key)
    if not clave:
        raise IAError("Falta configurar la API Key de Claude (en .env o en Ajustes).")

    if isinstance(mensajes, str):
        mensajes = [{"role": "user", "content": mensajes}]

    cuerpo = {
        "model": resolver_modelo(modelo),
        "max_tokens": max_tokens,
        "messages": mensajes,
    }
    if sistema:
        cuerpo["system"] = sistema
    if buscar_web:
        cuerpo["tools"] = [{"type": "web_search_20250305", "name": "web_search", "max_uses": 5}]

    timeout_s = tiempo_limite_ms() / 1000.0
    cabeceras = {
        "x-api-key": clave,
        "anthropic-version": VERSION_ANTHROPIC,
        "content-type": "application/json",
    }
    try:
        resp = requests.post(endpoint_mensajes(), headers=cabeceras, json=cuerpo, timeout=timeout_s)
    except requests.Timeout as e:
        raise IAError(f"La IA tardó más de {int(round(timeout_s))} s en responder. Intenta de nuevo.") from e
    except requests.RequestException as e:
        raise IAError(f"No pude conectarme con la IA: {e}") from e

    if not resp.ok:
        raise IAError(_mensaje_error_http(resp))
    try:
        return resp.json()
    except ValueError as e:
        raise IAError("La IA devolvió una respuesta que no es JSON válido.") from e


SISTEMA_ASESOR = (
    "Eres un asesor financiero personal, claro, cercano y práctico. Respondes en español, "
    "con frases cortas, viñetas y montos concretos. Usas la moneda del usuario. "
    "No das asesoría de inversión personalizada en valores ni criptomonedas; si te la piden, "
    "explica que no eres un asesor licenciado. Datos del usuario:\n"
)


def informe(api_key, contexto, modelo=None):
    prompt = ("Analiza mis finanzas. Da un diagnóstico breve y 3 recomendaciones concretas y accionables "
              "para ahorrar más. Formato Markdown.")
    datos = _generar(api_key, prompt, modelo, sistema=SISTEMA_ASESOR + contexto, max_tokens=4096)
    return _extraer_texto(datos)


def chat(api_key, contexto, historial, modelo=None):
    """historial: lista de {"role": "user"|"assistant", "content": str}."""
    mensajes = _normalizar_historial(historial)
    datos = _generar(api_key, mensajes, modelo, sistema=SISTEMA_ASESOR + contexto, max_tokens=2048)
    return _extraer_texto(datos)


def buscar_precios_web(api_key, productos, ciudad, pais, presupuesto_txt, modelo=None):
    """Búsqueda web a través de Claude. Devuelve (markdown, [(titulo, url)])."""
    lista = "\n".join(f"- {p} x{c}" for p, c in productos)
    lugar = f"{ciudad}, {pais}" if ciudad else pais
    prompt = (
        f"Busca en internet precios actuales de estos productos en supermercados y tiendas de {lugar}:\n{lista}\n\n"
        f"Presupuesto disponible: {presupuesto_txt}.\n"
        "Devuelve: 1) una tabla Markdown con Producto | Tienda | Precio | Nota; 2) el total estimado de la "
        "opción más barata; 3) si supera el presupuesto, qué quitar o cambiar para ajustarse; 4) 2 consejos "
        "de ahorro locales (mercados, días de oferta). No inventes precios: si no encuentras uno, indícalo."
    )
    datos = _generar(api_key, prompt, modelo, buscar_web=True, max_tokens=4096)
    return _extraer_texto(datos), _extraer_fuentes(datos)


def sugerir_lista(api_key, personas, presupuesto_txt, preferencias, pais, modelo=None):
    """Pide una lista de compras semanal en JSON: [{"producto": str, "cantidad": int}]."""
    prompt = (
        f"Propón una lista de compras de supermercado para una semana, para {personas} persona(s) en {pais}, "
        f"con un presupuesto de {presupuesto_txt}. Preferencias: {preferencias or 'ninguna'}. "
        "Usa nombres de producto cortos y buscables en una tienda online (ej. 'Arroz 1kg', 'Leche'). "
        'Responde únicamente con JSON válido (sin markdown ni explicaciones): [{"producto": "...", "cantidad": 1}] '
        "con máximo 15 productos."
    )
    datos = _generar(
        api_key, prompt, modelo,
        sistema="Respondes únicamente con un arreglo JSON válido, sin texto adicional ni bloques markdown.",
        max_tokens=1536,
    )
    texto = _extraer_texto(datos)
    try:
        items = _extraer_json(texto)
        if not isinstance(items, list):
            raise TypeError("Se esperaba una lista JSON.")
        return [(str(x["producto"]), max(1, int(x.get("cantidad", 1)))) for x in items if x.get("producto")][:15]
    except (ValueError, KeyError, TypeError) as e:
        raise IAError("La IA devolvió una lista con un formato inesperado.") from e


def interpretar_movimientos(api_key, texto, hoy, categorias, modelo=None):
    """Convierte texto libre en movimientos. Devuelve lista de dicts."""
    prompt = (
        f"Hoy es {hoy.isoformat()}. Convierte este texto en movimientos de dinero. Categorías de gasto: "
        f"{categorias['Gasto']}. Categorías de ingreso: {categorias['Ingreso']}. "
        'Responde únicamente con JSON válido (sin markdown ni explicaciones): '
        '[{"fecha": "YYYY-MM-DD", "tipo": "Gasto|Ingreso", "categoria": "...", '
        '"monto": 0.0, "descripcion": "...", "medio": "Efectivo|Yape|Plin|Tarjeta de débito|Tarjeta de crédito|'
        'Transferencia"}]. Si el texto no dice el medio de pago, usa "Efectivo".\nTexto:\n' + texto
    )
    datos = _generar(
        api_key, prompt, modelo,
        sistema="Respondes únicamente con un arreglo JSON válido, sin texto adicional ni bloques markdown.",
        max_tokens=2048,
    )
    salida = _extraer_texto(datos)
    try:
        movs = _extraer_json(salida)
        if not isinstance(movs, list):
            raise TypeError("Se esperaba una lista JSON.")
        return movs
    except (ValueError, TypeError) as e:
        raise IAError("La IA devolvió un formato inesperado.") from e
