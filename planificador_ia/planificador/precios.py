"""Comparador de precios en tiendas online del país del usuario.

Consulta el catálogo público (JSON) que usan las propias webs de las tiendas
con plataforma VTEX. Solo se envía el nombre del producto buscado.
"""
import re
from concurrent.futures import ThreadPoolExecutor

import requests

from .analisis import normalizar_texto
from .config import PAISES

CABECERAS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) PlanificadorGastos/2.0",
             "Accept": "application/json"}
VACIAS = {"de", "la", "el", "los", "las", "en", "con", "sin", "y", "para", "un", "una", "x", "bolsa", "paquete", "pack"}


def tiendas_de(pais):
    return PAISES.get(pais, {}).get("tiendas", [])


def palabras_clave(consulta):
    return [w for w in re.findall(r"[a-zñ]+", normalizar_texto(consulta)) if len(w) > 1 and w not in VACIAS]


def es_relevante(nombre, claves):
    nombre = normalizar_texto(nombre)
    return all(k in nombre or k.rstrip("s") in nombre or (k.endswith("es") and k[:-2] in nombre) for k in claves)


# Primeras palabras que delatan un accesorio o algo que no es el producto («Extractor de leche»).
NO_ES = {"sustrato", "cascarilla", "extractor", "bolsas", "bolsa", "recipiente", "olla", "comida", "juguete", "kit",
         "porta", "dispensador", "molde", "set", "cepillo", "funda", "alimento", "envase", "tapa", "vaso", "taza",
         "jarra", "colador", "rallador", "exprimidor", "contenedor", "organizador", "estuche", "lonchera"}


def _variantes(k):
    return {k, k + "s", k + "es", k.rstrip("s"), k[:-2] if k.endswith("es") else k}


# Formas en que un alimento puede venir nombrado sin ir primero: «Trozos de atún», «Filete de atún».
FORMAS = {"trozos", "trozo", "filete", "filetes", "lomo", "lomos", "lomitos", "hojuelas", "harina", "crema", "pure",
          "bebida", "conserva", "pechuga", "medallones", "sachet", "cubitos", "tallarin"}


def es_el_producto(nombre, claves):
    """La primera palabra buscada debe ser lo que el producto ES.

    Vale si va primero («Leche Gloria») o tras «de» en una forma conocida («Trozos de atún»).
    No valen accesorios ni derivados: «Chocolate con leche», «Extractor de leche», «Mousse para gato con atún».
    """
    if not claves:
        return True
    tokens = re.findall(r"[a-zñ]+", normalizar_texto(nombre))
    if not tokens or tokens[0] in NO_ES or "para" in tokens:
        return False
    variantes = _variantes(claves[0])
    if tokens[0] in variantes:
        return es_relevante(nombre, claves)
    for i in (2, 3):
        if len(tokens) > i and tokens[i] in variantes and tokens[i - 1] == "de" and tokens[0] in FORMAS:
            return es_relevante(nombre, claves)
    return False


def _extraer(productos, tienda, base, consulta, con_agotados=False):
    salida = []
    for p in productos or []:
        items = p.get("items") or []
        if not items:
            continue
        sellers = items[0].get("sellers") or []
        if not sellers:
            continue
        oferta = sellers[0].get("commertialOffer") or {}
        precio = oferta.get("Price") or oferta.get("spotPrice") or 0
        stock = int(oferta.get("AvailableQuantity") or 0)
        if not precio or (stock <= 0 and not con_agotados):
            continue
        enlace = p.get("link") or f"/{p.get('linkText', '')}/p"
        if enlace.startswith("/"):
            enlace = base + enlace
        imagen = ((items[0].get("images") or [{}])[0]).get("imageUrl")
        salida.append({
            "consulta": consulta, "tienda": tienda, "producto": (p.get("productName") or "").strip(),
            "marca": p.get("brand") or "", "precio": float(precio),
            "precio_antes": float(oferta.get("ListPrice") or precio), "url": enlace, "imagen": imagen,
            "stock": stock,
        })
    return salida


def nivel_stock(unidades):
    """Texto para el stock publicado. Algunas cadenas redondean (10, 100, 99999), así que no se muestra el número."""
    if unidades <= 0:
        return "Agotado"
    if unidades < 15:
        return "Quedan pocas"
    return "Con stock"


def buscar_en_tienda(tienda, base, consulta, limite=6, timeout=8, con_agotados=False):
    """Devuelve los productos relevantes de una tienda (vacío si falla o no hay)."""
    try:
        r = requests.get(f"{base}/api/catalog_system/pub/products/search", headers=CABECERAS, timeout=timeout,
                         params={"ft": consulta, "O": "OrderByScoreDESC", "_from": 0, "_to": 14})
        datos = r.json() if r.ok else []
        if not datos:
            r = requests.get(f"{base}/api/io/_v/api/intelligent-search/product_search/", headers=CABECERAS,
                             timeout=timeout, params={"query": consulta, "count": 15, "page": 1})
            datos = (r.json() or {}).get("products", []) if r.ok else []
    except (requests.RequestException, ValueError):
        return []
    claves = palabras_clave(consulta)
    encontrados = [x for x in _extraer(datos, tienda, base, consulta, con_agotados) if es_el_producto(x["producto"], claves)]
    # Primero los que empiezan por la palabra buscada («Leche…» antes que «Filete de atún»), luego por precio.
    if claves:
        inicio = _variantes(claves[0])
        encontrados.sort(key=lambda x: (re.findall(r"[a-zñ]+", normalizar_texto(x["producto"]))[:1][0] not in inicio, x["precio"]))
    return encontrados[:limite]


def buscar_lista(pais, consultas, max_hilos=12, tiendas=None, con_agotados=False):
    """Busca varias consultas en todas las tiendas del país en paralelo.

    Devuelve {consulta: [resultados ordenados por precio]}.
    """
    tiendas = tiendas if tiendas is not None else tiendas_de(pais)
    tareas = [(c, t, b) for c in consultas for t, b in tiendas]
    resultados = {c: [] for c in consultas}
    if not tareas:
        return resultados
    with ThreadPoolExecutor(max_workers=max_hilos) as ex:
        for (consulta, _, _), lote in zip(tareas, ex.map(lambda a: buscar_en_tienda(a[1], a[2], a[0], con_agotados=con_agotados), tareas)):
            resultados[consulta].extend(lote)
    for c in resultados:
        resultados[c].sort(key=lambda x: x["precio"])
    return resultados


def mejor_por_tienda(resultados):
    """Para cada consulta y tienda, la opción relevante más barata."""
    salida = {}
    for consulta, lista in resultados.items():
        for r in lista:
            clave = (consulta, r["tienda"])
            if clave not in salida or r["precio"] < salida[clave]["precio"]:
                salida[clave] = r
    return salida


def detectar_ubicacion(timeout=5):
    """Ubicación aproximada por IP (servicio ipapi.co). Solo se llama si el usuario lo pide."""
    r = requests.get("https://ipapi.co/json/", headers=CABECERAS, timeout=timeout)
    r.raise_for_status()
    d = r.json()
    return {"pais": d.get("country_code") or "", "ciudad": d.get("city") or "", "region": d.get("region") or ""}
