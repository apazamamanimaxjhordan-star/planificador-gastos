"""IA generativa opcional (Gemini). Todas las funciones devuelven texto o lanzan IAError."""
import json

from .config import MODELO_GEMINI


class IAError(Exception):
    pass


def _cliente(api_key):
    try:
        from google import genai
    except ImportError as e:
        raise IAError("Falta la librería google-genai (pip install google-genai).") from e
    return genai.Client(api_key=api_key)


def _generar(api_key, contenidos, modelo=None, sistema=None, buscar_web=False, json_salida=False):
    from google.genai import types
    config = {}
    if sistema:
        config["system_instruction"] = sistema
    if buscar_web:
        config["tools"] = [types.Tool(google_search=types.GoogleSearch())]
    if json_salida:
        config["response_mime_type"] = "application/json"
    try:
        return _cliente(api_key).models.generate_content(
            model=modelo or MODELO_GEMINI, contents=contenidos,
            config=types.GenerateContentConfig(**config) if config else None)
    except IAError:
        raise
    except Exception as e:  # errores de red, clave inválida, cuota...
        raise IAError(str(e)) from e


SISTEMA_ASESOR = (
    "Eres un asesor financiero personal, claro, cercano y práctico. Respondes en español, "
    "con frases cortas, viñetas y montos concretos. Usas la moneda del usuario. "
    "No das asesoría de inversión personalizada en valores ni criptomonedas; si te la piden, "
    "explica que no eres un asesor licenciado. Datos del usuario:\n"
)


def informe(api_key, contexto, modelo=None):
    prompt = ("Analiza mis finanzas. Da un diagnóstico breve y 3 recomendaciones concretas y accionables "
              "para ahorrar más. Formato Markdown.")
    return _generar(api_key, prompt, modelo, sistema=SISTEMA_ASESOR + contexto).text


def chat(api_key, contexto, historial, modelo=None):
    """historial: lista de {"role": "user"|"assistant", "content": str}."""
    contenidos = [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
                  for m in historial]
    return _generar(api_key, contenidos, modelo, sistema=SISTEMA_ASESOR + contexto).text


def buscar_precios_web(api_key, productos, ciudad, pais, presupuesto_txt, modelo=None):
    """Búsqueda con Google a través de Gemini. Devuelve (markdown, [(titulo, url)])."""
    lista = "\n".join(f"- {p} x{c}" for p, c in productos)
    lugar = f"{ciudad}, {pais}" if ciudad else pais
    prompt = (
        f"Busca en internet precios actuales de estos productos en supermercados y tiendas de {lugar}:\n{lista}\n\n"
        f"Presupuesto disponible: {presupuesto_txt}.\n"
        "Devuelve: 1) una tabla Markdown con Producto | Tienda | Precio | Nota; 2) el total estimado de la "
        "opción más barata; 3) si supera el presupuesto, qué quitar o cambiar para ajustarse; 4) 2 consejos "
        "de ahorro locales (mercados, días de oferta). No inventes precios: si no encuentras uno, indícalo."
    )
    resp = _generar(api_key, prompt, modelo, buscar_web=True)
    fuentes = []
    try:
        meta = resp.candidates[0].grounding_metadata
        for ch in (meta.grounding_chunks or []) if meta else []:
            if getattr(ch, "web", None) and ch.web.uri:
                fuentes.append((ch.web.title or ch.web.uri, ch.web.uri))
    except (AttributeError, IndexError):
        pass
    return resp.text or "", fuentes


def sugerir_lista(api_key, personas, presupuesto_txt, preferencias, pais, modelo=None):
    """Pide una lista de compras semanal en JSON: [{"producto": str, "cantidad": int}]."""
    prompt = (
        f"Propón una lista de compras de supermercado para una semana, para {personas} persona(s) en {pais}, "
        f"con un presupuesto de {presupuesto_txt}. Preferencias: {preferencias or 'ninguna'}. "
        "Usa nombres de producto cortos y buscables en una tienda online (ej. 'Arroz 1kg', 'Leche'). "
        'Responde solo JSON: [{"producto": "...", "cantidad": 1}] con máximo 15 productos.'
    )
    texto = _generar(api_key, prompt, modelo, json_salida=True).text
    try:
        datos = json.loads(texto)
        return [(str(x["producto"]), max(1, int(x.get("cantidad", 1)))) for x in datos if x.get("producto")][:15]
    except (ValueError, KeyError, TypeError) as e:
        raise IAError("La IA devolvió una lista con un formato inesperado.") from e


def interpretar_movimientos(api_key, texto, hoy, categorias, modelo=None):
    """Convierte texto libre en movimientos. Devuelve lista de dicts."""
    prompt = (
        f"Hoy es {hoy.isoformat()}. Convierte este texto en movimientos de dinero. Categorías de gasto: "
        f"{categorias['Gasto']}. Categorías de ingreso: {categorias['Ingreso']}. "
        'Responde solo JSON: [{"fecha": "YYYY-MM-DD", "tipo": "Gasto|Ingreso", "categoria": "...", '
        '"monto": 0.0, "descripcion": "...", "medio": "Efectivo|Yape|Plin|Tarjeta de débito|Tarjeta de crédito|'
        'Transferencia"}]. Si el texto no dice el medio de pago, usa "Efectivo".\nTexto:\n' + texto
    )
    salida = _generar(api_key, prompt, modelo, json_salida=True).text
    try:
        return json.loads(salida)
    except ValueError as e:
        raise IAError("La IA devolvió un formato inesperado.") from e
