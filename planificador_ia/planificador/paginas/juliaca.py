"""Mercados de Juliaca: puntos de compra, precios del día (SISAP Puno) y comparación con Plaza Vea."""
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pandas as pd
import pydeck as pdk
import streamlit as st

from .. import db
from .. import juliaca as jl
from .. import precios
from .. import ui
from .compras import _presupuesto_sugerido

COLOR_ELEGIDO = [180, 35, 90, 235]   # fucsia
COLOR_SUPER = [34, 48, 107, 235]     # añil
COLOR_OTRO = [91, 100, 120, 130]
COLOR_INICIO = [201, 154, 30, 255]  # ichu


@st.cache_data(ttl=6 * 3600, show_spinner="Leyendo el boletín SISAP Puno…")
def _sisap():
    try:
        return jl.precios_sisap()
    except Exception as e:
        return {"error": str(e)}


def _mapa(elegidos, inicio, ruta):
    filas = []
    for p in jl.PUNTOS:
        sel = p["nombre"] in elegidos
        color = (COLOR_SUPER if p["tipo"] == "Supermercado" else COLOR_ELEGIDO) if sel else COLOR_OTRO
        filas.append({**p, "color": color, "radio": 70 if sel else 40,
                      "texto": p["nombre"] if sel else "", "info": f"{p['nombre']}, {p['tipo'].lower()}"})
    puntos = pd.DataFrame(filas)
    camino = [[inicio[1], inicio[0]]] + [[p["lon"], p["lat"]] for p in ruta]
    capas = [
        pdk.Layer("PathLayer", data=[{"path": camino}], get_path="path", get_color=[34, 48, 107, 150],
                  width_min_pixels=2, get_width=4),
        pdk.Layer("ScatterplotLayer", data=puntos, get_position="[lon, lat]", get_fill_color="color",
                  get_radius="radio", radius_min_pixels=5, pickable=True, stroked=True,
                  get_line_color=[255, 255, 255], line_width_min_pixels=1),
        pdk.Layer("ScatterplotLayer", data=[{"lon": inicio[1], "lat": inicio[0], "info": "Punto de partida"}],
                  get_position="[lon, lat]", get_fill_color=COLOR_INICIO, get_radius=45, radius_min_pixels=6,
                  pickable=True),
        pdk.Layer("TextLayer", data=puntos[puntos["texto"] != ""], get_position="[lon, lat]", get_text="texto",
                  get_size=12, get_color=[22, 27, 46], get_pixel_offset=[0, -18], character_set="auto",
                  font_family="'Source Sans Pro', sans-serif", outline_width=4, outline_color=[255, 255, 255],
                  font_settings={"sdf": True}),
    ]
    vista = pdk.ViewState(latitude=-15.490, longitude=-70.133, zoom=13.4, pitch=0)
    st.pydeck_chart(pdk.Deck(layers=capas, initial_view_state=vista, map_style="light",
                             tooltip={"text": "{info}"}), height=430)


def _seccion_puntos():
    nombres = [p["nombre"] for p in jl.PUNTOS]
    st.session_state.setdefault("jl_puntos", [p["nombre"] for p in jl.PUNTOS if p["elegido"]])
    izq, der = st.columns([1.5, 1])
    with ui.hoja(der):
        ui.titulo_tarjeta("Puntos de compra")
        st.caption("Te propongo los mercados más concurridos y Plaza Vea. Agrega o quita los que quieras.")
        elegidos = st.multiselect("Puntos elegidos", nombres, key="jl_puntos", label_visibility="collapsed")
        opciones_inicio = ["Plaza de Armas"] + nombres
        partida = st.selectbox("Sales desde", opciones_inicio, key="jl_inicio")
        inicio = jl.CENTRO if partida == "Plaza de Armas" else next(
            (p["lat"], p["lon"]) for p in jl.PUNTOS if p["nombre"] == partida)
        ruta, km = jl.ruta_corta(inicio, [p for p in jl.PUNTOS if p["nombre"] in elegidos])
        if ruta:
            st.markdown(f"**Ruta sugerida**, {km:.1f} km en línea recta:")
            st.markdown("\n".join(f"{i}. {p['nombre']} <span class='tenue'>{p['tipo'].lower()}</span>"
                                  for i, p in enumerate(ruta, 1)), unsafe_allow_html=True)
        else:
            st.caption("Elige al menos un punto.")
    with izq:
        _mapa(elegidos, inicio, ruta)
        st.caption("Ubicaciones: © colaboradores de OpenStreetMap. Fucsia: mercados elegidos. Añil: supermercado. "
                   "Dorado: punto de partida.")
    return elegidos


def _tabla_sisap(datos):
    df = pd.DataFrame(datos["filas"])
    df["ahorro"] = (1 - df["mayorista"] / df["minorista"]).where(df["minorista"] > 0)
    filtro = st.text_input("Buscar producto", placeholder="Ej. papa, pollo, manzana…", key="jl_buscar")
    if filtro:
        df = df[df["producto"].str.lower().str.contains(filtro.strip().lower(), regex=False)]
    st.dataframe(df, hide_index=True, width="stretch", height=min(38 * len(df) + 40, 560), column_config={
        "producto": st.column_config.TextColumn("Producto", width="large"),
        "mayorista": st.column_config.NumberColumn("Mayorista /kg", format=f"{ui.moneda()} %.2f"),
        "minorista": st.column_config.NumberColumn("Minorista /kg", format=f"{ui.moneda()} %.2f"),
        "ahorro": st.column_config.ProgressColumn("Ahorro comprando al por mayor", format="percent",
                                                  min_value=0, max_value=1),
    })
    st.caption(f"Fuente: [boletín SISAP Puno]({datos['url']}) de la Dirección Regional Agraria Puno"
               f"{', actualizado al ' + datos['fecha'] if datos.get('fecha') else ''}. "
               "Son precios de referencia de los mercados de la región; cada puesto puede variar.")


def _comparar(lista, datos, con_plaza_vea):
    tienda, base = jl.PLAZA_VEA
    online = {}
    if con_plaza_vea:
        with ThreadPoolExecutor(max_workers=6) as ex:
            for (p, _), res in zip(lista, ex.map(lambda x: precios.buscar_en_tienda(tienda, base, x[0]), lista)):
                online[p] = sorted(res, key=lambda r: r["precio"])
    filas = []
    for producto, cantidad in lista:
        sis = jl.buscar_sisap(producto, datos["filas"]) if datos else []
        pv = online.get(producto) or []
        filas.append({
            "producto": producto, "cantidad": cantidad,
            "mercado": sis[0]["minorista"] if sis else None, "mercado_nombre": sis[0]["producto"] if sis else "",
            "pv": pv[0]["precio"] if pv else None, "pv_nombre": pv[0]["producto"] if pv else "",
            "pv_url": pv[0]["url"] if pv else None,
        })
    return {"filas": filas, "hora": time.strftime("%H:%M")}


def _resultado(res, presupuesto, hay_mercados, con_plaza_vea):
    df = pd.DataFrame(res["filas"])
    df["sub_mercado"] = df["mercado"] * df["cantidad"]
    df["sub_pv"] = df["pv"] * df["cantidad"]

    def donde(r):
        opciones = [(r["sub_mercado"], "Mercado"), (r["sub_pv"], "Plaza Vea")]
        opciones = [o for o in opciones if pd.notna(o[0])]
        return min(opciones)[1] if opciones else "—"

    df["mejor"] = df.apply(donde, axis=1)
    df["sub_mejor"] = df[["sub_mercado", "sub_pv"]].min(axis=1)
    total = float(df["sub_mejor"].sum())
    encontrados = int(df["sub_mejor"].notna().sum())

    c1, c2, c3 = st.columns(3)
    c1.metric(f"Combinando ({encontrados} de {len(df)} productos)", ui.fmt(total))
    solo_pv = df["sub_pv"].notna().all() and con_plaza_vea
    c2.metric("Todo en Plaza Vea" if solo_pv else "En mercados", ui.fmt(df["sub_pv"].sum() if solo_pv else df["sub_mercado"].sum()))
    diferencia = presupuesto - total
    c3.metric("Te sobra del presupuesto" if diferencia >= 0 else "Te pasas del presupuesto", ui.fmt(abs(diferencia)))

    st.dataframe(df[["producto", "cantidad", "mercado", "mercado_nombre", "pv", "pv_nombre", "mejor", "pv_url"]],
                 hide_index=True, width="stretch", column_config={
                     "producto": "Tu producto", "cantidad": st.column_config.NumberColumn("Cant.", width="small"),
                     "mercado": st.column_config.NumberColumn("Mercado /kg", format=f"{ui.moneda()} %.2f"),
                     "mercado_nombre": "Referencia SISAP",
                     "pv": st.column_config.NumberColumn("Plaza Vea", format=f"{ui.moneda()} %.2f"),
                     "pv_nombre": st.column_config.TextColumn("Producto Plaza Vea", width="medium"),
                     "mejor": "Conviene en", "pv_url": st.column_config.LinkColumn("", display_text="Ver"),
                 })
    st.caption(f"Consultado a las {res['hora']}. En mercados el precio es por kilo: la cantidad se toma como kilos.")

    with ui.hoja(st):
        ui.titulo_tarjeta("Recomendación")
        en_mercado = df[df["mejor"] == "Mercado"]["producto"].tolist()
        en_pv = df[df["mejor"] == "Plaza Vea"]["producto"].tolist()
        faltan = df[df["mejor"] == "—"]["producto"].tolist()
        if en_mercado:
            st.markdown(f"- **En el mercado:** {', '.join(en_mercado)}.")
        if en_pv:
            st.markdown(f"- **En Plaza Vea:** {', '.join(en_pv)}.")
        if faltan:
            st.markdown(f"- Sin precio en las fuentes: {', '.join(faltan)}.")
        ahorro_pv = (df["sub_pv"] - df["sub_mercado"]).where(df["mejor"] == "Mercado").sum()
        if ahorro_pv > 0:
            st.markdown(f"- Comprando esos productos en el mercado ahorras **{ui.fmt(ahorro_pv)}** frente a Plaza Vea.")
        if presupuesto > 0:
            if diferencia >= 0:
                st.success(f"Tu compra entra en el presupuesto y te quedan **{ui.fmt(diferencia)}**.",
                           icon=":material/check_circle:")
            else:
                st.error(f"Te pasas por **{ui.fmt(-diferencia)}**. Reduce cantidades de lo más caro: "
                         + ", ".join(df.sort_values("sub_mejor", ascending=False)["producto"].head(2)) + ".",
                         icon=":material/warning:")
        if not hay_mercados:
            st.caption("No elegiste ningún mercado: solo se compara Plaza Vea.")

    if st.button(f"Registrar compra ({ui.fmt(total)})", type="primary", icon=":material/receipt_long:",
                 disabled=not encontrados):
        db.agregar_movimientos([{"fecha": date.today(), "tipo": "Gasto", "categoria": "Alimentación",
                                 "monto": round(total, 2), "descripcion": f"Compra en Juliaca ({encontrados} productos)"}])
        ui.flash(f"Compra de {ui.fmt(total)} registrada en Alimentación.")
        st.rerun()


def render(ctx):
    datos = _sisap()
    error = datos.get("error")
    fecha = f"precios al {datos['fecha']}" if not error and datos.get("fecha") else "precios"
    ui.encabezado("Mercados de Juliaca",
                  f"Compara tu lista con los {fecha} del boletín SISAP Puno y con Plaza Vea online, y arma tu ruta.")
    if error:
        st.warning("No se pudo leer el boletín SISAP ahora mismo; se compara solo con Plaza Vea. "
                   f"Detalle: {error[:200]}", icon=":material/cloud_off:")
        datos = None

    elegidos = _seccion_puntos()
    hay_mercados = any(p["nombre"] in elegidos and p["tipo"] != "Supermercado" for p in jl.PUNTOS)
    con_pv = "Plaza Vea · Real Plaza" in elegidos

    tab_lista, tab_dia = st.tabs([":material/shopping_basket: Comparar mi lista",
                                  ":material/price_change: Precios del día"])
    with tab_dia:
        if datos:
            _tabla_sisap(datos)
        else:
            ui.vacio("El boletín SISAP no está disponible en este momento.", "")

    with tab_lista:
        lista = db.obtener_lista()
        lista = [(p, int(c)) for p, c in zip(lista["producto"], lista["cantidad"])][:15]
        sugerido = _presupuesto_sugerido(ctx)
        c1, c2 = st.columns([1, 2])
        presupuesto = c1.number_input(f"Presupuesto ({ui.moneda()})", min_value=0.0, step=10.0, format="%.2f",
                                      value=round(sugerido[0], 2) if sugerido and sugerido[0] > 0 else 150.0,
                                      key="jl_presupuesto")
        c2.markdown("**Tu lista:** " + (", ".join(f"{p} ×{c}" for p, c in lista) if lista else "vacía"))
        ui.enlace(ctx, "compras", padre=c2, label="Editar la lista en Compras inteligentes", icon=":material/edit:")
        if st.button("Comparar en Juliaca", type="primary", icon=":material/search:",
                     disabled=not lista or not (hay_mercados or con_pv)):
            with st.spinner("Consultando precios…"):
                st.session_state["jl_res"] = {**_comparar(lista, datos if hay_mercados else None, con_pv),
                                              "lista": lista}
        res = st.session_state.get("jl_res")
        if res:
            if res["lista"] != lista:
                st.info("Tu lista cambió. Pulsa **Comparar en Juliaca** para actualizar.", icon=":material/refresh:")
            _resultado(res, presupuesto, hay_mercados, con_pv)
