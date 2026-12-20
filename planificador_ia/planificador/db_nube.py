"""Datos en la nube (Supabase / Postgres).

Cada usuario inicia sesión y su cliente viaja en st.session_state["sb"]; las políticas
RLS de la base hacen que cada quien solo pueda leer y escribir sus propias filas.
Las funciones replican la interfaz de db_local.
"""
import calendar
from datetime import date

import pandas as pd
import streamlit as st

from .config import MEDIO_DEFECTO
from .ejemplo import AJUSTES_POR_DEFECTO, datos_ejemplo

TABLAS = ("movimientos", "presupuestos", "metas", "recurrentes", "lista_compras", "precios", "ajustes")
COLUMNAS = {
    "movimientos": ["id", "fecha", "tipo", "categoria", "monto", "descripcion", "medio"],
    "metas": ["id", "nombre", "icono", "objetivo", "ahorrado", "fecha_limite", "creada"],
    "recurrentes": ["id", "descripcion", "tipo", "categoria", "monto", "dia", "activo", "ultimo_mes"],
}


def _c():
    return st.session_state["sb"]


def _t(tabla):
    return _c().table(tabla)


def _todas(consulta, lote=1000):
    """Lee todas las filas, paginando (Supabase devuelve como máximo 1000 por consulta)."""
    filas, desde = [], 0
    while True:
        parte = consulta.range(desde, desde + lote - 1).execute().data
        filas += parte
        if len(parte) < lote:
            return filas
        desde += lote


def _df(filas, tabla):
    return pd.DataFrame(filas, columns=COLUMNAS[tabla]) if not filas else pd.DataFrame(filas)[COLUMNAS[tabla]]


def _borrar(tabla):
    # RLS limita el borrado a las filas del usuario; el filtro es obligatorio para la API.
    _t(tabla).delete().neq("user_id", "00000000-0000-0000-0000-000000000000").execute()


def init_db():
    pass


# --- Ajustes ------------------------------------------------------------------
def obtener_ajustes():
    filas = _t("ajustes").select("clave, valor").execute().data
    return {**AJUSTES_POR_DEFECTO, **{f["clave"]: f["valor"] for f in filas if f["valor"] is not None}}


def guardar_ajustes(**valores):
    if valores:
        _t("ajustes").upsert([{"clave": k, "valor": str(v)} for k, v in valores.items()],
                             on_conflict="user_id,clave").execute()


# --- Movimientos --------------------------------------------------------------
def obtener_movimientos():
    filas = _todas(_t("movimientos").select(",".join(COLUMNAS["movimientos"]))
                   .order("fecha", desc=True).order("id", desc=True))
    df = _df(filas, "movimientos")
    df["fecha"] = pd.to_datetime(df["fecha"], errors="coerce")
    df["monto"] = pd.to_numeric(df["monto"])
    df["mes"] = df["fecha"].dt.strftime("%Y-%m")
    df["descripcion"] = df["descripcion"].fillna("")
    df["medio"] = df["medio"].fillna(MEDIO_DEFECTO)
    return df


def _mov(f):
    fecha = f["fecha"]
    return {"fecha": fecha if isinstance(fecha, str) else fecha.isoformat()[:10], "tipo": f["tipo"],
            "categoria": f["categoria"], "monto": float(f["monto"]), "descripcion": f.get("descripcion", "") or "",
            "medio": f.get("medio") or MEDIO_DEFECTO}


def agregar_movimientos(filas):
    if filas:
        _t("movimientos").insert([_mov(f) for f in filas]).execute()


def aplicar_cambios(nuevos, actualizados, borrados):
    agregar_movimientos(nuevos)
    for mov_id, f in actualizados:
        _t("movimientos").update(_mov(f)).eq("id", int(mov_id)).execute()
    if borrados:
        _t("movimientos").delete().in_("id", [int(i) for i in borrados]).execute()


# --- Presupuestos ---------------------------------------------------------------
def obtener_presupuestos():
    return {f["categoria"]: f["monto"] for f in _t("presupuestos").select("categoria, monto").execute().data
            if f["monto"] and f["monto"] > 0}


def guardar_presupuestos(limites):
    _borrar("presupuestos")
    filas = [{"categoria": c, "monto": float(m)} for c, m in limites.items() if m and m > 0]
    if filas:
        _t("presupuestos").insert(filas).execute()


# --- Metas ------------------------------------------------------------------------
def obtener_metas():
    df = _df(_t("metas").select(",".join(COLUMNAS["metas"])).order("id").execute().data, "metas")
    df["fecha_limite"] = pd.to_datetime(df["fecha_limite"], errors="coerce")
    for c in ("objetivo", "ahorrado"):
        df[c] = pd.to_numeric(df[c])
    return df


def crear_meta(nombre, icono, objetivo, ahorrado, fecha_limite):
    _t("metas").insert({"nombre": nombre, "icono": icono, "objetivo": float(objetivo), "ahorrado": float(ahorrado),
                        "fecha_limite": fecha_limite.isoformat() if fecha_limite else None,
                        "creada": date.today().isoformat()}).execute()


def mover_ahorro_meta(meta_id, monto):
    _c().rpc("mover_ahorro_meta", {"p_meta": int(meta_id), "p_monto": float(monto)}).execute()


def eliminar_meta(meta_id):
    _t("metas").delete().eq("id", int(meta_id)).execute()


# --- Gastos e ingresos fijos ------------------------------------------------------
def obtener_recurrentes():
    df = _df(_t("recurrentes").select(",".join(COLUMNAS["recurrentes"])).order("dia").order("id").execute().data,
             "recurrentes")
    df["activo"] = df["activo"].astype(bool)
    df["monto"] = pd.to_numeric(df["monto"])
    return df


def _fijo(f):
    return {"descripcion": f["descripcion"], "tipo": f["tipo"], "categoria": f["categoria"],
            "monto": float(f["monto"]), "dia": int(f["dia"]), "activo": bool(f["activo"])}


def guardar_recurrentes(nuevos, actualizados, borrados, hoy=None):
    hoy = hoy or date.today()
    mes = hoy.strftime("%Y-%m")
    if nuevos:
        _t("recurrentes").insert([{**_fijo(f), "ultimo_mes": mes if f["dia"] < hoy.day else None}
                                  for f in nuevos]).execute()
    for rid, f in actualizados:
        _t("recurrentes").update(_fijo(f)).eq("id", int(rid)).execute()
    if borrados:
        _t("recurrentes").delete().in_("id", [int(i) for i in borrados]).execute()


def registrar_fijos_pendientes(hoy=None):
    hoy = hoy or date.today()
    mes = hoy.strftime("%Y-%m")
    ultimo = calendar.monthrange(hoy.year, hoy.month)[1]
    filas = (_t("recurrentes").select("id, descripcion, tipo, categoria, monto, dia, ultimo_mes")
             .eq("activo", True).execute().data)
    registrados, movs, ids = [], [], []
    for f in filas:
        if f["ultimo_mes"] and f["ultimo_mes"] >= mes:
            continue
        dia_real = min(int(f["dia"]), ultimo)
        if dia_real > hoy.day:
            continue
        movs.append({"fecha": date(hoy.year, hoy.month, dia_real), "tipo": f["tipo"], "categoria": f["categoria"],
                     "monto": f["monto"], "descripcion": f"{f['descripcion']} (fijo)"})
        ids.append(f["id"])
        registrados.append(f["descripcion"])
    if movs:
        agregar_movimientos(movs)
        _t("recurrentes").update({"ultimo_mes": mes}).in_("id", ids).execute()
    return registrados


# --- Lista de compras e historial de precios ---------------------------------------
def obtener_lista():
    filas = _t("lista_compras").select("producto, cantidad").order("id").execute().data
    return pd.DataFrame(filas, columns=["producto", "cantidad"])


def guardar_lista(filas):
    _borrar("lista_compras")
    datos = [{"producto": p.strip(), "cantidad": max(1, int(c))} for p, c in filas if p and str(p).strip()]
    if datos:
        _t("lista_compras").insert(datos).execute()


def guardar_precios(pais, filas):
    if filas:
        _t("precios").insert([{"pais": pais, "consulta": f["consulta"], "tienda": f["tienda"], "nombre": f["producto"],
                               "precio": f["precio"], "url": f["url"]} for f in filas]).execute()


def consultas_con_historial(pais):
    filas = _t("precios").select("consulta, fecha").eq("pais", pais).order("fecha", desc=True).limit(2000).execute().data
    vistos, salida = set(), []
    for f in filas:
        if f["consulta"].lower() not in vistos:
            vistos.add(f["consulta"].lower())
            salida.append(f["consulta"])
    return salida


def historial_precios(pais, consulta):
    filas = (_t("precios").select("fecha, tienda, nombre, precio").eq("pais", pais).ilike("consulta", consulta)
             .order("fecha").execute().data)
    df = pd.DataFrame(filas, columns=["fecha", "tienda", "nombre", "precio"])
    df["fecha"] = pd.to_datetime(df["fecha"], errors="coerce", utc=True).dt.tz_convert("America/Lima").dt.tz_localize(None)
    return df


# --- Datos de ejemplo y borrado ------------------------------------------------------
def cargar_datos_ejemplo(hoy=None):
    d = datos_ejemplo(hoy)
    for tabla in ("movimientos", "presupuestos", "metas", "recurrentes", "lista_compras"):
        _borrar(tabla)
    _t("movimientos").insert(d["movimientos"]).execute()
    _t("presupuestos").insert([{"categoria": c, "monto": m} for c, m in d["presupuestos"].items()]).execute()
    _t("metas").insert(d["metas"]).execute()
    _t("recurrentes").insert(d["recurrentes"]).execute()
    _t("lista_compras").insert([{"producto": p, "cantidad": c} for p, c in d["lista"]]).execute()


def borrar_todo():
    for tabla in ("movimientos", "presupuestos", "metas", "recurrentes", "lista_compras", "precios"):
        _borrar(tabla)


def exportar():
    """Todas las tablas del usuario, para su copia de seguridad."""
    return {t: _todas(_t(t).select("*").order("user_id")) for t in TABLAS}
