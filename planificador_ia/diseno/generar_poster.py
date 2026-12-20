"""Genera diseno/poster.png siguiendo la filosofía «Quietud Contable».

Uso:  python diseno/generar_poster.py
"""
import math
import random
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

S = 3                      # supermuestreo para bordes limpios
W, H = 2400, 3200          # tamaño final (3:4)
M = 180                    # margen exterior
OUT = Path(__file__).with_name("poster.png")
FUENTES = Path("C:/Windows/Fonts")

INK = (13, 15, 19)
BONE = (232, 226, 213)
OCHRE = (196, 88, 62)
GREEN = (98, 164, 118)
BLUE = (92, 134, 208)


def s(v):
    return int(round(v * S))


def fuente(nombre, tam):
    return ImageFont.truetype(str(FUENTES / nombre), s(tam))


def ancho(texto, f, tracking):
    return sum(f.getlength(c) for c in texto) + s(tracking) * (len(texto) - 1)


def texto(draw, x, y, cadena, f, color, tracking=0, alinear="izq"):
    """Texto con interletrado manual. (x, y) en píxeles finales, y = línea base."""
    total = ancho(cadena, f, tracking)
    cx = s(x) - (total if alinear == "der" else total / 2 if alinear == "centro" else 0)
    for c in cadena:
        draw.text((cx, s(y)), c, font=f, fill=color, anchor="ls")
        cx += f.getlength(c) + s(tracking)


def polar(cx, cy, r, ang):
    return cx + r * math.cos(ang), cy + r * math.sin(ang)


def linea(draw, p1, p2, color, grosor):
    draw.line([(s(p1[0]), s(p1[1])), (s(p2[0]), s(p2[1]))], fill=color, width=max(1, s(grosor)))


def punto(draw, x, y, r, color):
    draw.ellipse([s(x - r), s(y - r), s(x + r), s(y + r)], fill=color)


# --- Datos de un año imaginario ---------------------------------------------
rng = random.Random(2026)
DIAS_MES = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
inicio_mes = [sum(DIAS_MES[:i]) for i in range(12)]
gasto_dia = []
for d in range(365):
    v = rng.lognormvariate(3.15, 0.5)
    if d % 7 in (5, 6):
        v *= 1.55
    gasto_dia.append(v)
tope = sorted(gasto_dia)[int(365 * 0.97)]
tasa_ahorro = [0.12, 0.17, 0.14, 0.21, 0.19, 0.24, 0.16, 0.22, 0.26, 0.20, 0.28, 0.25]
INGRESO = 2500

# --- Lienzo -----------------------------------------------------------------
img = Image.new("RGB", (s(W), s(H)), INK)   # RGB + dibujo RGBA = transparencias mezcladas
dr = ImageDraw.Draw(img, "RGBA")

mono = fuente("consola.ttf", 25)
mono_peq = fuente("consola.ttf", 21)
serif_it = fuente("georgiai.ttf", 46)
titulo = fuente("segoeuil.ttf", 172)

# Cabecera
texto(dr, M, M + 6, "FIG. 01 — ESTUDIO DEL AHORRO", mono, BONE + (175,), tracking=7)
texto(dr, W - M, M + 6, "S/ · 365 · 12", mono, BONE + (175,), tracking=7, alinear="der")
linea(dr, (M, M + 44), (W - M, M + 44), BONE + (70,), 1.2)

# --- Figura central ---------------------------------------------------------
CX, CY = W / 2, 1180
R_ARCO, G_ARCO = 640, 62
R_TICK = 726

# 1) Trescientas sesenta y cinco marcas: el gasto de cada día
for d, v in enumerate(gasto_dia):
    ang = -math.pi / 2 + 2 * math.pi * (d + 0.5) / 365
    largo = 12 + 78 * math.sqrt(min(v / tope, 1.0))
    alfa = int(110 + 120 * min(v / tope, 1.0))
    linea(dr, polar(CX, CY, R_TICK, ang), polar(CX, CY, R_TICK + largo, ang), BONE + (alfa,), 2.1)

# Inicio de cada mes: alquiler (ocre) e ingreso (verde)
for m in range(12):
    ang = -math.pi / 2 + 2 * math.pi * inicio_mes[m] / 365
    linea(dr, polar(CX, CY, R_TICK + 104, ang), polar(CX, CY, R_TICK + 128, ang), OCHRE + (255,), 2.6)
    px, py = polar(CX, CY, R_ARCO + G_ARCO / 2 + 30, ang)
    punto(dr, px, py, 5.2, GREEN + (255,))

# 2) Anillo 50 / 30 / 20
partes = [(0.50, BONE + (232,)), (0.30, OCHRE + (255,)), (0.20, BLUE + (255,))]
hueco = 1.6
caja = [s(CX - R_ARCO - G_ARCO / 2), s(CY - R_ARCO - G_ARCO / 2),
        s(CX + R_ARCO + G_ARCO / 2), s(CY + R_ARCO + G_ARCO / 2)]
inicio = -90.0
for frac, color in partes:
    fin = inicio + 360 * frac
    dr.arc(caja, inicio + hueco / 2, fin - hueco / 2, fill=color, width=s(G_ARCO))
    inicio = fin

# 3) Doce órbitas (2,5 % cada una) y un radar con la tasa de ahorro de cada mes
def r_tasa(t):
    return 214 + (t / 0.025 - 1) * 30

for i in range(1, 13):
    r = r_tasa(i * 0.025)
    if i == 8:                    # la órbita del 20 %: la meta, punteada en azul
        pasos = 220
        for k in range(pasos):
            a0 = 2 * math.pi * k / pasos
            dr.arc([s(CX - r), s(CY - r), s(CX + r), s(CY + r)], math.degrees(a0),
                   math.degrees(a0) + 0.75, fill=BLUE + (200,), width=s(2))
    else:
        dr.ellipse([s(CX - r), s(CY - r), s(CX + r), s(CY + r)], outline=BONE + (30,), width=s(1.1))

# radios de cada mes
for m in range(12):
    ang = -math.pi / 2 + 2 * math.pi * (m + 0.5) / 12
    linea(dr, polar(CX, CY, r_tasa(0.025), ang), polar(CX, CY, r_tasa(0.30), ang), BONE + (22,), 1.1)

puntos = [polar(CX, CY, r_tasa(t), -math.pi / 2 + 2 * math.pi * (m + 0.5) / 12)
          for m, t in enumerate(tasa_ahorro)]
dr.polygon([(s(x), s(y)) for x, y in puntos], fill=BLUE + (30,))
dr.line([(s(x), s(y)) for x, y in puntos + puntos[:1]], fill=BLUE + (210,), width=s(2), joint="curve")
for (x, y), t in zip(puntos, tasa_ahorro):
    punto(dr, x, y, 8, (BLUE if t >= 0.20 else BONE) + (255,))
    punto(dr, x, y, 3.2, INK + (255,))

tx, ty = CX, CY - r_tasa(0.20)
texto(dr, tx + 30, ty - 14, "20%", mono_peq, BLUE + (230,), tracking=2)

texto(dr, CX, CY + 16, "S/", serif_it, BONE + (210,), alinear="centro")

# --- Curva del ahorro acumulado ---------------------------------------------
X0, X1 = M + 40, W - M - 40
BASE, ALTO = 2560, 360
acum, total = [0.0], 0.0
for t in tasa_ahorro:
    total += t * INGRESO
    acum.append(total)
ancho_mes = (X1 - X0) / 12
esc = ALTO / total

poli = [(X0, BASE)]
for m in range(12):
    xa, xb = X0 + m * ancho_mes, X0 + (m + 1) * ancho_mes
    y = BASE - acum[m + 1] * esc
    poli += [(xa, y), (xb, y)]
poli.append((X1, BASE))
dr.polygon([(s(x), s(y)) for x, y in poli], fill=BLUE + (26,))
dr.line([(s(x), s(y)) for x, y in poli[1:-1]], fill=BLUE + (255,), width=s(2.6))

for m in range(13):
    x = X0 + m * ancho_mes
    linea(dr, (x, BASE), (x, BASE + 12), BONE + (110,), 1.2)
linea(dr, (X0, BASE), (X1, BASE), BONE + (90,), 1.2)
for m in range(12):
    xb = X0 + (m + 1) * ancho_mes
    punto(dr, xb, BASE - acum[m + 1] * esc, 6.5, BLUE + (255,))
    texto(dr, X0 + (m + 0.5) * ancho_mes, BASE + 52, "EFMAMJJASOND"[m], mono_peq, BONE + (150,), alinear="centro")

texto(dr, X1, BASE - ALTO - 34, f"S/ {total:,.0f}".replace(",", " "), mono_peq, BLUE + (230,), tracking=2, alinear="der")
texto(dr, X0 - 18, BASE + 7, "0", mono_peq, BONE + (120,), alinear="der")

# --- Pie ----------------------------------------------------------------------
linea(dr, (M, 2720), (W - M, 2720), BONE + (70,), 1.2)
texto(dr, M - 8, 2928, "Planificador", titulo, BONE + (245,), tracking=-1)
texto(dr, W - M, 2866, "50 / 30 / 20", serif_it, BONE + (220,), alinear="der")
texto(dr, W - M, 2928, "INGRESOS · GASTOS · AHORRO", mono_peq, BONE + (150,), tracking=6, alinear="der")

# --- Acabado: reducción y grano de papel ------------------------------------
final = img.resize((W, H), Image.LANCZOS)
arr = np.asarray(final).astype(np.int16)
grano = np.random.default_rng(7).normal(0, 2.4, arr.shape[:2])[..., None]
arr = np.clip(arr + grano, 0, 255).astype(np.uint8)
Image.fromarray(arr).save(OUT, optimize=True)
print("Guardado:", OUT)
