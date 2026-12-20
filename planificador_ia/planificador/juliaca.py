"""Precios y puntos de compra en Juliaca (Puno, Perú).

Fuentes, todas públicas:
- SISAP Puno (Dirección Regional Agraria Puno): boletín semanal en PDF con precios
  mayoristas y minoristas por kilo de los mercados de la región.
- Plaza Vea (tienda del Real Plaza Juliaca): su catálogo online, vía precios.buscar_en_tienda.
- Ubicaciones de mercados y supermercados: OpenStreetMap.
"""
import io
import math
import re

import requests

from .analisis import normalizar_texto

FUENTE_SISAP = "https://www.agropuno.gob.pe/sisap-puno/"
CABECERAS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) PlanificadorGastos/2.0"}
CENTRO = (-15.4932, -70.1356)  # Plaza de Armas

# Puntos de compra (coordenadas de OpenStreetMap). «elegido»: los que la app propone por defecto.
PUNTOS = [
    {"nombre": "Mercado Manco Cápac", "tipo": "Mercado", "lat": -15.48644, "lon": -70.13225, "elegido": True},
    {"nombre": "Mercado Túpac Amaru", "tipo": "Mercado", "lat": -15.48953, "lon": -70.12624, "elegido": True},
    {"nombre": "Mercado Central Santa Bárbara", "tipo": "Mercado", "lat": -15.49139, "lon": -70.13699, "elegido": True},
    {"nombre": "Mercado San José", "tipo": "Mercado", "lat": -15.48312, "lon": -70.12873, "elegido": True},
    {"nombre": "Mercado Cerro Colorado", "tipo": "Mercado", "lat": -15.50199, "lon": -70.12722, "elegido": True},
    {"nombre": "Plaza Vea · Real Plaza", "tipo": "Supermercado", "lat": -15.49443, "lon": -70.13088, "elegido": True},
    {"nombre": "Mercado 24 de Octubre", "tipo": "Mercado", "lat": -15.48206, "lon": -70.13168, "elegido": False},
    {"nombre": "Mercado Pedro Vilcapaza", "tipo": "Mercado", "lat": -15.48488, "lon": -70.12523, "elegido": False},
    {"nombre": "Mercado Dominical Las Mercedes", "tipo": "Feria", "lat": -15.48433, "lon": -70.13684, "elegido": False},
    {"nombre": "Mercado Internacional", "tipo": "Mercado", "lat": -15.44232, "lon": -70.10508, "elegido": False},
    {"nombre": "Mercado San Luis", "tipo": "Mercado", "lat": -15.48771, "lon": -70.15150, "elegido": False},
    {"nombre": "Mercado Ccancollani", "tipo": "Mercado", "lat": -15.48372, "lon": -70.14965, "elegido": False},
    {"nombre": "Mercado San Camilo", "tipo": "Mercado", "lat": -15.47418, "lon": -70.15180, "elegido": False},
    {"nombre": "Mercado 24 de Junio", "tipo": "Mercado", "lat": -15.51729, "lon": -70.12799, "elegido": False},
    {"nombre": "Campo Ferial", "tipo": "Feria", "lat": -15.48988, "lon": -70.14530, "elegido": False},
    {"nombre": "Mia Market", "tipo": "Minimarket", "lat": -15.49506, "lon": -70.13274, "elegido": False},
]
PLAZA_VEA = ("Plaza Vea", "https://www.plazavea.com.pe")
MESES = {m: i for i, m in enumerate(["ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO", "AGOSTO",
                                     "SETIEMBRE", "OCTUBRE", "NOVIEMBRE", "DICIEMBRE"], 1)}
MESES["SEPTIEMBRE"] = 9


def distancia_km(a, b):
    """Distancia en línea recta entre dos (lat, lon)."""
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def ruta_corta(inicio, puntos):
    """Ordena los puntos visitando siempre el más cercano (vecino más próximo)."""
    pendientes, actual, orden, total = list(puntos), inicio, [], 0.0
    while pendientes:
        sig = min(pendientes, key=lambda p: distancia_km(actual, (p["lat"], p["lon"])))
        total += distancia_km(actual, (sig["lat"], sig["lon"]))
        orden.append(sig)
        pendientes.remove(sig)
        actual = (sig["lat"], sig["lon"])
    return orden, total


# --- SISAP Puno ---------------------------------------------------------------------------
def boletines(timeout=20):
    """URLs de los boletines SISAP publicados, del más reciente al más antiguo."""
    r = requests.get(FUENTE_SISAP, headers=CABECERAS, timeout=timeout)
    r.raise_for_status()
    vistos, salida = set(), []
    for u in re.findall(r'href="([^"]+\.pdf)"', r.text, re.I):
        if "/SISAP/" in u and u not in vistos:
            vistos.add(u)
            salida.append(u)
    return salida


def _precio(texto):
    m = re.search(r"(\d+)\.+(\d+)", texto)
    return float(f"{m.group(1)}.{m.group(2)}") if m else None


def interpretar_boletin(pdf_bytes):
    """Lee un boletín SISAP (PDF de una página, maquetado como infografía).

    Cada producto tiene un par de rótulos «Mayorista / Minorista» con su precio debajo
    y el nombre del producto bajo el par. Se reconstruye por posición.
    Devuelve (fecha_texto, [{producto, mayorista, minorista}]).
    """
    import pdfplumber

    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        pagina = pdf.pages[0]
        palabras = pagina.extract_words()
        texto = pagina.extract_text() or ""
    alto = max((w["bottom"] for w in palabras), default=0)

    rotulos = [w for w in palabras if w["text"] in ("Mayorista", "Minorista")]
    precios = [w for w in palabras if re.search(r"\d\.", w["text"]) and _precio(w["text"]) is not None]
    nombres_w = [w for w in palabras
                 if w not in rotulos and w not in precios and len(w["text"]) > 1 and not w["text"].startswith("S/")
                 and not any(c.isdigit() for c in w["text"]) and 150 < w["top"] < alto - 20
                 and not (w["text"].isupper() and len(w["text"]) >= 5)]

    # Precio de cada rótulo: el número justo debajo.
    def cx(w):
        return (w["x0"] + w["x1"]) / 2

    valor = {}
    usados = set()
    for r in rotulos:
        cand = [p for p in precios if -3 <= p["top"] - r["top"] <= 16 and abs(cx(p) - cx(r)) < 40 and id(p) not in usados]
        if cand:
            p = min(cand, key=lambda p: abs(cx(p) - cx(r)) + abs(p["top"] - r["top"]))
            usados.add(id(p))
            valor[id(r)] = _precio(p["text"])

    # Pares Mayorista → Minorista en la misma fila.
    pares = []
    minoristas = [r for r in rotulos if r["text"] == "Minorista"]
    for may in (r for r in rotulos if r["text"] == "Mayorista"):
        cand = [m for m in minoristas if abs(m["top"] - may["top"]) < 4 and 0 < m["x0"] - may["x0"] < 80]
        if cand:
            mi = min(cand, key=lambda m: m["x0"] - may["x0"])
            pares.append({"top": may["top"], "cx": (may["x0"] + mi["x1"]) / 2,
                          "mayorista": valor.get(id(may)), "minorista": valor.get(id(mi))})

    # Nombres: palabras contiguas en una línea; «(Granel)» se une a la línea de arriba.
    bloques = []
    for w in sorted(nombres_w, key=lambda w: (round(w["top"]), w["x0"])):
        for b in bloques:
            if abs(b["top"] - w["top"]) < 3 and 0 <= w["x0"] - b["x1"] < 15:
                b["texto"] += " " + w["text"]
                b["x1"] = w["x1"]
                break
        else:
            bloques.append({"texto": w["text"], "top": w["top"], "x0": w["x0"], "x1": w["x1"]})
    for b in [b for b in bloques if b["texto"].startswith("(")]:
        arriba = [a for a in bloques if a is not b and 0 < b["top"] - a["top"] < 10 and a["x0"] - 5 < (b["x0"] + b["x1"]) / 2 < a["x1"] + 5]
        if arriba:
            arriba[0]["texto"] += " " + b["texto"]
            bloques.remove(b)

    # Asignación nombre ↔ par (el nombre está debajo del par).
    opciones = []
    for i, par in enumerate(pares):
        for j, b in enumerate(bloques):
            dy = b["top"] - par["top"]
            if 15 < dy < 75:
                opciones.append((abs(par["cx"] - (b["x0"] + b["x1"]) / 2) + 0.3 * dy, i, j))
    filas, pares_ok, bloques_ok = [], set(), set()
    for _, i, j in sorted(opciones):
        if i in pares_ok or j in bloques_ok:
            continue
        pares_ok.add(i)
        bloques_ok.add(j)
        par = pares[i]
        if par["minorista"] or par["mayorista"]:
            filas.append({"producto": bloques[j]["texto"].replace("  ", " ").strip(),
                          "mayorista": par["mayorista"], "minorista": par["minorista"]})

    m = re.search(r"ACTUALIZADO\s+HASTA\s+(\d{1,2})\s+DE\s+([A-ZÁÉÍÓÚ]+)\s+(\d{4})", texto.upper())
    fecha = None
    if m and m.group(2) in MESES:
        fecha = f"{int(m.group(1)):02d}/{MESES[m.group(2)]:02d}/{m.group(3)}"
    return fecha, sorted(filas, key=lambda f: f["producto"])


def precios_sisap(max_intentos=3, timeout=60):
    """Descarga e interpreta el boletín más reciente que se pueda leer.

    Devuelve {"fecha", "url", "filas"}; lanza RuntimeError si ninguno sirve.
    """
    errores = []
    for url in boletines()[:max_intentos]:
        try:
            r = requests.get(url, headers=CABECERAS, timeout=timeout)
            r.raise_for_status()
            fecha, filas = interpretar_boletin(r.content)
            if len(filas) >= 10:
                return {"fecha": fecha, "url": url, "filas": filas}
            errores.append(f"{url}: solo {len(filas)} productos legibles")
        except Exception as e:  # PDF corrupto, red, etc.: probar el anterior
            errores.append(f"{url}: {e}")
    raise RuntimeError("; ".join(errores) or "No hay boletines publicados")


SINONIMOS = {"pollo": "carne de pollo", "res": "vacuno", "carne": "vacuno", "cerdo": "porcino", "chancho": "porcino",
             "papas": "papa", "limones": "limon", "tomates": "tomate", "cebollas": "cebolla", "zanahorias": "zanahoria",
             "frejol": "frijol", "frejoles": "frijol", "lentejas": "lenteja", "naranjas": "naranja", "platano": "platano"}


def buscar_sisap(consulta, filas):
    """Productos del boletín que corresponden a lo que escribió el usuario (más barato primero)."""
    texto = normalizar_texto(consulta)
    palabras = [SINONIMOS.get(p, p) for p in re.findall(r"[a-zñ]+", texto) if len(p) > 2]
    if not palabras:
        return []
    candidatos = []
    for f in filas:
        nombre = normalizar_texto(f["producto"])
        primera = palabras[0]
        if primera in nombre or (len(primera) > 4 and primera.rstrip("s") in nombre):
            # La primera palabra manda («papa amarilla» → papas); las demás afinan si coinciden.
            extra = sum(1 for p in palabras[1:] if p in nombre)
            candidatos.append((-extra, f["minorista"] or f["mayorista"] or 1e9, f))
    return [f for _, _, f in sorted(candidatos, key=lambda c: (c[0], c[1]))]
