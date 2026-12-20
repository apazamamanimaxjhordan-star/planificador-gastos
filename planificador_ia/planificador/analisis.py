"""Cálculos financieros, motor de reglas e intérprete de texto (sin Streamlit)."""
import calendar
import re
import unicodedata
from datetime import date, timedelta

import pandas as pd

from .config import (CATEGORIAS, DESEOS, MEDIO_DEFECTO, MEDIOS, MESES, NECESIDADES, PALABRAS_CATEGORIA,
                     PALABRAS_INGRESO, PALABRAS_MEDIO)


FIJAS = {"Vivienda", "Servicios", "Educación"}


# --- Fechas ------------------------------------------------------------------------
def desplazar_mes(anio, mes, k):
    idx = anio * 12 + (mes - 1) + k
    return idx // 12, idx % 12 + 1


def mes_anterior(periodo):
    anio, mes = map(int, periodo.split("-"))
    anio, mes = desplazar_mes(anio, mes, -1)
    return f"{anio}-{mes:02d}"


def enumerar(items):
    """["A", "B", "C"] -> "A, B y C"."""
    items = [str(i) for i in items]
    return ", ".join(items[:-1]) + " y " + items[-1] if len(items) > 1 else "".join(items)


def etiqueta_mes(periodo):
    anio, mes = periodo.split("-")
    return f"{MESES[int(mes) - 1]} {anio}"


def dias_del_mes(periodo):
    anio, mes = map(int, periodo.split("-"))
    return calendar.monthrange(anio, mes)[1]


# --- Totales -------------------------------------------------------------------------
def totales(d):
    ingresos = float(d.loc[d["tipo"] == "Ingreso", "monto"].sum())
    gastos = float(d.loc[d["tipo"] == "Gasto", "monto"].sum())
    return ingresos, gastos, ingresos - gastos


def gasto_por_categoria(d):
    return d[d["tipo"] == "Gasto"].groupby("categoria")["monto"].sum().sort_values(ascending=False)


def desglose_503020(d):
    ingresos, _, saldo = totales(d)
    if ingresos == 0:
        return None
    por_cat = gasto_por_categoria(d)
    return {
        "necesidades": por_cat[por_cat.index.isin(NECESIDADES)].sum() / ingresos * 100,
        "deseos": por_cat[por_cat.index.isin(DESEOS)].sum() / ingresos * 100,
        "ahorro": saldo / ingresos * 100,
    }


def promedios_mensuales(df, antes_de, meses=3):
    """Promedios de los últimos `meses` meses con datos anteriores a `antes_de` (YYYY-MM)."""
    previos = sorted(m for m in df["mes"].dropna().unique() if m < antes_de)[-meses:]
    if not previos:
        return None
    sub = df[df["mes"].isin(previos)]
    n = len(previos)
    ingresos, gastos, saldo = totales(sub)
    return {"meses": n, "ingresos": ingresos / n, "gastos": gastos / n, "saldo": saldo / n,
            "por_categoria": gasto_por_categoria(sub) / n}


def proyeccion_mes(d, periodo, hoy):
    """Ritmo de gasto del mes en curso. Devuelve None si el periodo no es el mes actual."""
    if periodo != hoy.strftime("%Y-%m"):
        return None
    dias = dias_del_mes(periodo)
    ingresos, gastos, saldo = totales(d)
    # Solo los gastos variables se proyectan: alquiler, servicios o fijos no se repiten cada día.
    g = d[d["tipo"] == "Gasto"]
    fijos = g["categoria"].isin(FIJAS) | g["descripcion"].str.contains("(fijo)", regex=False)
    diario = float(g.loc[~fijos, "monto"].sum()) / hoy.day
    restantes = dias - hoy.day + 1
    return {"dia": hoy.day, "dias": dias, "restantes": restantes, "gastado": gastos,
            "diario": diario, "proyectado": gastos + diario * (dias - hoy.day),
            "disponible_dia": max(saldo, 0) / restantes}


def estado_presupuestos(d, presupuestos):
    por_cat = gasto_por_categoria(d)
    filas = []
    for cat, limite in presupuestos.items():
        gastado = float(por_cat.get(cat, 0.0))
        filas.append({"categoria": cat, "limite": limite, "gastado": gastado,
                      "restante": limite - gastado, "pct": gastado / limite if limite else 0})
    return pd.DataFrame(filas, columns=["categoria", "limite", "gastado", "restante", "pct"]).sort_values("pct", ascending=False)


def avance_metas(metas, ahorro_mensual, hoy):
    """Añade a cada meta: progreso, aporte mensual necesario y si va a tiempo."""
    filas = []
    for m in metas.to_dict("records"):
        falta = max(m["objetivo"] - m["ahorrado"], 0)
        necesario = None
        meses_rest = None
        if pd.notna(m["fecha_limite"]):
            limite = m["fecha_limite"].date()
            meses_rest = max((limite.year - hoy.year) * 12 + limite.month - hoy.month, 1)
            necesario = falta / meses_rest
        estimado = falta / ahorro_mensual if ahorro_mensual > 0 else None
        filas.append({**m, "falta": falta, "pct": m["ahorrado"] / m["objetivo"] if m["objetivo"] else 0,
                      "necesario_mes": necesario, "meses_restantes": meses_rest, "meses_estimados": estimado,
                      "a_tiempo": None if necesario is None else ahorro_mensual >= necesario})
    return filas


# --- Edición del historial ---------------------------------------------------------------
def normalizar_fila(r):
    fecha = pd.to_datetime(r.get("fecha"), errors="coerce")
    monto = r.get("monto")
    desc = r.get("descripcion")
    return {
        "fecha": None if pd.isna(fecha) else fecha.date(),
        "tipo": None if pd.isna(r.get("tipo")) else str(r["tipo"]),
        "categoria": None if pd.isna(r.get("categoria")) else str(r["categoria"]),
        "monto": None if pd.isna(monto) else round(float(monto), 2),
        "descripcion": "" if pd.isna(desc) else str(desc).strip(),
        "medio": _medio_valido(r.get("medio")),
    }


def _medio_valido(valor):
    if valor is None or (not isinstance(valor, str) and pd.isna(valor)):
        return MEDIO_DEFECTO
    texto = str(valor).strip()
    if texto in MEDIOS:
        return texto
    return adivinar_medio(texto) or MEDIO_DEFECTO


def gasto_por_medio(d):
    g = d[d["tipo"] == "Gasto"]
    if "medio" not in g:
        return pd.Series(dtype=float)
    return g.groupby("medio")["monto"].sum().sort_values(ascending=False)


def validar_fila(f):
    if f["fecha"] is None:
        return "falta la fecha."
    if f["tipo"] not in CATEGORIAS:
        return "el tipo debe ser Gasto o Ingreso."
    if f["categoria"] not in CATEGORIAS[f["tipo"]]:
        return f"la categoría «{f['categoria'] or '—'}» no es válida para un {f['tipo'].lower()}."
    if f["monto"] is None or f["monto"] <= 0:
        return "el monto debe ser mayor a 0."
    return None


def calcular_cambios(original, editado):
    previos = {int(r["id"]): normalizar_fila(r) for r in original.to_dict("records")}
    nuevos, actualizados, errores, vistos = [], [], [], set()
    for i, r in enumerate(editado.to_dict("records"), start=1):
        f = normalizar_fila(r)
        rid = r.get("id")
        es_nuevo = rid is None or pd.isna(rid)
        if not es_nuevo:
            vistos.add(int(rid))
        if es_nuevo and all(f[k] in (None, "") for k in ("fecha", "tipo", "categoria", "monto", "descripcion")):  # medio siempre tiene valor
            continue
        error = validar_fila(f)
        if error:
            errores.append(f"Fila {i}: {error}")
        elif es_nuevo:
            nuevos.append(f)
        elif f != previos[int(rid)]:
            actualizados.append((int(rid), f))
    return nuevos, actualizados, sorted(set(previos) - vistos), errores


# --- Registro rápido en lenguaje natural ---------------------------------------------------
def normalizar_texto(t):
    t = unicodedata.normalize("NFKD", str(t).lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def _coincide(texto_norm, palabras):
    tokens = set(re.findall(r"[a-zñ]+", texto_norm))
    tokens |= {t.rstrip("s") for t in tokens}
    for p in palabras:
        if (" " in p and p in texto_norm) or p in tokens:
            return True
    return False


def adivinar_categoria(texto, tipo="Gasto"):
    norm = normalizar_texto(texto)
    fuente = PALABRAS_INGRESO if tipo == "Ingreso" else PALABRAS_CATEGORIA
    for cat, palabras in fuente.items():
        if _coincide(norm, palabras):
            return cat
    return "Otros"


def adivinar_medio(texto):
    """«taxi 12 yape» -> "Yape"; None si el texto no menciona un medio de pago."""
    norm = normalizar_texto(texto)
    for medio, palabras in PALABRAS_MEDIO.items():
        if _coincide(norm, palabras):
            return medio
    return None


def _sin_tilde_regex(palabra):
    return "".join({"a": "[aá]", "e": "[eé]", "i": "[ií]", "o": "[oó]", "u": "[uú]"}.get(c, re.escape(c)) for c in palabra)


# «con yape», «pagué con tarjeta», «por plin»: se quitan de la descripción.
RE_MEDIO = re.compile(
    r"\b(?:(?:pagu[eé] |pagado )?(?:con|por|en) (?:la |el |mi )?)?(?:"
    + "|".join(_sin_tilde_regex(p) for p in sorted({p for ps in PALABRAS_MEDIO.values() for p in ps}, key=len, reverse=True))
    + r")\b", re.IGNORECASE)
RE_FECHA = re.compile(r"\b(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?\b")
RE_NUM = re.compile(r"(s/\.?|\$|bs\.?|€)?\s*(\d+(?:[.,]\d{1,2})?)(\s*[a-zñ%]+)?")
UNIDADES = {"kg", "k", "g", "gr", "grs", "l", "lt", "lts", "ml", "x", "un", "und", "unid", "unidades",
            "%", "cc", "oz", "mg", "kilos", "kilo", "litros", "litro", "pack", "personas", "dias", "días"}
MONEDA_PAL = {"soles", "sol", "pesos", "dolares", "dólares", "bs", "euros", "lucas", "mangos", "bolivianos"}


def interpretar_linea(linea, hoy=None):
    """«almuerzo 15.50 ayer» -> {fecha, tipo, categoria, monto, descripcion}; None si no hay monto."""
    hoy = hoy or date.today()
    original = str(linea).strip()
    if not original:
        return None
    t = original.lower()

    fecha = hoy
    if re.search(r"\banteayer\b", t):
        fecha = hoy - timedelta(days=2)
    elif re.search(r"\bayer\b", t):
        fecha = hoy - timedelta(days=1)
    m = RE_FECHA.search(t)
    if m:
        d, mo, y = m.groups()
        anio = (int(y) + 2000 if int(y) < 100 else int(y)) if y else hoy.year
        try:
            fecha = date(anio, int(mo), int(d))
            t = t[:m.start()] + " " + t[m.end():]
        except ValueError:
            pass

    candidatos = []
    for mm in RE_NUM.finditer(t):
        simbolo, numero, sufijo = mm.groups()
        suf = (sufijo or "").strip()
        if suf in UNIDADES:
            continue
        peso = 2 if (simbolo or suf in MONEDA_PAL) else 1
        fin_num = mm.end(2) + (len(sufijo) if suf in MONEDA_PAL else 0)
        candidatos.append((peso, mm.start(), float(numero.replace(",", ".")), (mm.start(), fin_num)))
    if not candidatos:
        return None
    _, _, monto, (ini, fin) = max(candidatos, key=lambda c: (c[0], c[1]))
    if monto <= 0:
        return None

    norm = normalizar_texto(t)
    tipo = "Ingreso" if any(_coincide(norm, p) for p in PALABRAS_INGRESO.values()) else "Gasto"
    medio = adivinar_medio(t) or MEDIO_DEFECTO
    resto = t[:ini] + " " + t[fin:]
    resto = re.sub(r"\b(hoy|ayer|anteayer|soles?|pesos|d[oó]lares|euros|bolivianos|bs)\b|s/\.?|\$|€", " ", resto)
    resto = RE_MEDIO.sub(" ", resto)
    resto = re.sub(r"\s+", " ", resto).strip(" -,.:;")
    categoria = adivinar_categoria(resto or t, tipo)
    return {"fecha": fecha, "tipo": tipo, "categoria": categoria, "monto": round(monto, 2),
            "descripcion": resto[:1].upper() + resto[1:] if resto else categoria, "medio": medio}


# --- Motor de reglas -------------------------------------------------------------------------
def analizar(d, d_prev, presupuestos, metas, fmt, proyeccion=None, hoy=None):
    """Devuelve (diagnósticos [(nivel, texto)], recomendaciones [texto])."""
    hoy = hoy or date.today()
    ingresos, gastos, saldo = totales(d)
    diag, rec = [], []

    if ingresos == 0:
        diag.append(("info", "No hay ingresos registrados en este periodo."))
        rec.append("Registra tus ingresos en **Movimientos** para activar el análisis completo.")
        return diag, rec

    pct_ahorro = saldo / ingresos * 100
    if saldo < 0:
        diag.append(("error", f"**Déficit:** gastas {fmt(abs(saldo))} más de lo que ganas."))
        rec.append("Frena los gastos no esenciales (Entretenimiento, Ropa y Otros) hasta equilibrar tu saldo.")
    elif pct_ahorro < 20:
        diag.append(("warning", f"**Ahorro bajo ({pct_ahorro:.1f}%):** lo recomendable es ahorrar al menos el 20%."))
        rec.append(f"Reduce tus gastos en {fmt(ingresos * 0.20 - saldo)} para llegar al 20% de ahorro.")
    else:
        diag.append(("success", f"**Salud financiera estable:** ahorras el {pct_ahorro:.1f}% de tus ingresos."))
        rec.append("Mantén el ritmo: separa tu ahorro apenas recibas tu ingreso.")

    b = desglose_503020(d)
    por_cat = gasto_por_categoria(d)
    if b["necesidades"] > 50:
        nec = por_cat[por_cat.index.isin(NECESIDADES)]
        mayor = nec.index[0] if not nec.empty else "tus gastos básicos"
        diag.append(("warning", f"**Necesidades al {b['necesidades']:.1f}%** de tu ingreso (ideal: hasta 50%)."))
        rec.append(f"Revisa **{mayor}**, tu mayor gasto esencial. En **Compras inteligentes** puedes comparar precios.")
    if b["deseos"] > 30:
        diag.append(("warning", f"**Deseos al {b['deseos']:.1f}%** de tu ingreso (ideal: hasta 30%)."))
        rec.append(f"Recorta {fmt(ingresos * (b['deseos'] - 30) / 100)} en deseos para volver al 30%.")

    # Presupuestos (solo con un mes concreto)
    if presupuestos and d["mes"].nunique() == 1:
        est = estado_presupuestos(d, presupuestos)
        for f in est[est["pct"] > 1].itertuples():
            diag.append(("error", f"**Presupuesto superado en {f.categoria}:** {fmt(f.gastado)} de {fmt(f.limite)} (+{fmt(-f.restante)})."))
        cerca = est[(est["pct"] >= 0.85) & (est["pct"] <= 1)]
        for f in cerca.itertuples():
            diag.append(("warning", f"**{f.categoria} al {f.pct * 100:.0f}%** de su presupuesto; quedan {fmt(f.restante)}."))
        if not est[est["pct"] > 1].empty:
            rec.append("Mueve presupuesto desde categorías con margen o pausa los gastos de las categorías superadas.")

    if not por_cat.empty and "Entretenimiento" in por_cat and por_cat["Entretenimiento"] / ingresos > 0.15:
        ent = por_cat["Entretenimiento"]
        rec.append(f"Si reduces Entretenimiento a la mitad, sumarías {fmt(ent / 2)} a tu ahorro.")

    # Comparación con el mes anterior
    if d_prev is not None and not d_prev.empty:
        _, gastos_prev, _ = totales(d_prev)
        if gastos_prev > 0:
            var = (gastos - gastos_prev) / gastos_prev * 100
            if var > 10:
                subida = por_cat.sub(gasto_por_categoria(d_prev), fill_value=0).sort_values(ascending=False)
                detalle = f" Lo que más subió: **{subida.index[0]}** (+{fmt(subida.iloc[0])})." if subida.iloc[0] > 0 else ""
                diag.append(("warning", f"**Tus gastos subieron {var:.0f}%** respecto al mes anterior.{detalle}"))
            elif var < -5:
                diag.append(("success", f"**Bien:** tus gastos bajaron {abs(var):.0f}% respecto al mes anterior."))

    # Ritmo del mes en curso
    if proyeccion and proyeccion["proyectado"] > ingresos:
        diag.append(("warning", f"**A este ritmo** terminarías el mes gastando {fmt(proyeccion['proyectado'])}, más que tus ingresos."))
        rec.append(f"Para no pasarte, gasta como máximo {fmt(proyeccion['disponible_dia'])} por día lo que queda del mes.")

    # Metas
    ahorro_mensual = saldo / max(d["mes"].nunique(), 1)
    if metas is None or metas.empty:
        rec.append("Crea una meta de ahorro en **Metas** para saber cuánto apartar cada mes.")
    else:
        for m in avance_metas(metas, ahorro_mensual, hoy):
            if m["falta"] <= 0:
                diag.append(("success", f"**{m['nombre']}:** ¡meta completada!"))
            elif m["a_tiempo"] is False:
                diag.append(("warning", f"**{m['nombre']}:** para llegar a tiempo necesitas {fmt(m['necesario_mes'])} al mes; hoy ahorras {fmt(max(ahorro_mensual, 0))}."))
            elif m["meses_estimados"]:
                diag.append(("info", f"**{m['nombre']}:** a tu ritmo la completarás en **{m['meses_estimados']:.1f} meses**."))
    return diag, rec


def contexto_financiero(d, etiqueta, presupuestos, metas, fmt):
    """Resumen en texto para dar contexto a la IA generativa."""
    ingresos, gastos, saldo = totales(d)
    b = desglose_503020(d) or {"necesidades": 0, "deseos": 0, "ahorro": 0}
    lineas = [
        f"Periodo: {etiqueta}",
        f"Ingresos: {fmt(ingresos)} | Gastos: {fmt(gastos)} | Saldo: {fmt(saldo)}",
        f"Distribución 50/30/20: necesidades {b['necesidades']:.1f}%, deseos {b['deseos']:.1f}%, ahorro {b['ahorro']:.1f}%",
        "Gastos por categoría: " + ", ".join(f"{c} {fmt(v)}" for c, v in gasto_por_categoria(d).items()),
    ]
    if presupuestos:
        lineas.append("Presupuestos mensuales: " + ", ".join(f"{c} {fmt(v)}" for c, v in presupuestos.items()))
    if metas is not None and not metas.empty:
        lineas.append("Metas: " + "; ".join(f"{m.nombre}: {fmt(m.ahorrado)} de {fmt(m.objetivo)}" for m in metas.itertuples()))
    return "\n".join(lineas)


def sugerir_presupuestos(df, periodo, modo="historial"):
    """modo «historial»: promedio de los últimos 3 meses. modo «503020»: reparte el ingreso promedio."""
    prom = promedios_mensuales(df, periodo) or promedios_mensuales(df, "9999-99")
    if not prom:
        return {}
    por_cat = prom["por_categoria"]
    if modo == "historial":
        return {c: float(round(v / 10) * 10) for c, v in por_cat.items() if v > 0}
    sugerido = {}
    for grupo, share in ((NECESIDADES, 0.50), (DESEOS, 0.30)):
        sub = por_cat[por_cat.index.isin(grupo)]
        total = sub.sum()
        bolsa = prom["ingresos"] * share
        for c, v in sub.items():
            sugerido[c] = float(round(bolsa * (v / total if total else 1 / len(sub)) / 10) * 10)
    return sugerido
