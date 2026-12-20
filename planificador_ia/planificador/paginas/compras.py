import math
import time
from datetime import date

import altair as alt
import pandas as pd
import streamlit as st

from .. import analisis as an
from .. import db
from .. import ia
from .. import precios
from .. import ui
from ..config import CANASTA_BASICA, COLOR_AHORRO, COLOR_GASTO, PAISES, SUGERENCIAS_COMPRA

MAX_PRODUCTOS = 15
VIGENCIA_CACHE = 3600  # segundos


def _lista_actual():
    lista = db.obtener_lista()
    return [(p, int(c)) for p, c in zip(lista["producto"], lista["cantidad"])]


def _refrescar_lista():
    st.session_state["lista_ver"] = st.session_state.get("lista_ver", 0) + 1


def _agregar_sugerencia():
    valor = st.session_state.get("pill_sugerencia")
    if not valor:
        return
    filas = _lista_actual()
    if valor.lower() not in {p.lower() for p, _ in filas}:
        filas.append((valor, 1))
        db.guardar_lista(filas)
    st.session_state["pill_sugerencia"] = None
    _refrescar_lista()


def _presupuesto_sugerido(ctx):
    """Lo que queda del presupuesto de Alimentación este mes, si existe."""
    limite = ctx.presupuestos.get("Alimentación")
    if not limite:
        return None
    d_mes = ctx.df[ctx.df["mes"] == ctx.hoy.strftime("%Y-%m")]
    gastado = float(an.gasto_por_categoria(d_mes).get("Alimentación", 0.0))
    return max(limite - gastado, 0.0), limite, gastado


def _buscar(pais, lista):
    cache = st.session_state.setdefault("cache_precios", {})
    ahora = time.time()
    faltan = [p for p, _ in lista if (pais, p.lower()) not in cache or ahora - cache[(pais, p.lower())][0] > VIGENCIA_CACHE]
    if faltan:
        nuevos = precios.buscar_lista(pais, faltan)
        for consulta, res in nuevos.items():
            cache[(pais, consulta.lower())] = (ahora, res)
        mejores = precios.mejor_por_tienda(nuevos)
        if mejores:
            db.guardar_precios(pais, list(mejores.values()))
    return {p: cache[(pais, p.lower())][1] for p, _ in lista}


def _seccion_lista(ctx, pais, presupuesto):
    with ui.hoja(st):
        ui.titulo_tarjeta("Mi lista de compras")
        lista = db.obtener_lista()
        editado = st.data_editor(
            lista, key=f"lista_{st.session_state.get('lista_ver', 0)}", hide_index=True, width="stretch",
            num_rows="dynamic",
            column_config={"producto": st.column_config.TextColumn("Producto", required=True, width="medium"),
                           "cantidad": st.column_config.NumberColumn("Cantidad", min_value=1, max_value=99, step=1,
                                                                     default=1, width="small")})
        filas = [(str(p).strip(), int(c) if pd.notna(c) else 1)
                 for p, c in zip(editado["producto"], editado["cantidad"]) if pd.notna(p) and str(p).strip()]
        if filas != _lista_actual():
            db.guardar_lista(filas)

        st.pills("Agregar rápido", [s for s in SUGERENCIAS_COMPRA if s.lower() not in {p.lower() for p, _ in filas}],
                 key="pill_sugerencia", on_change=_agregar_sugerencia)

        with st.expander("Armar una canasta automáticamente"):
            c1, c2 = st.columns([1, 2])
            personas = c1.number_input("Personas", min_value=1, max_value=12, value=2, step=1)
            preferencias = c2.text_input("Preferencias (para la IA)", placeholder="Ej. vegetariano, sin lactosa…")
            b1, b2 = st.columns(2)
            if b1.button("Canasta básica semanal", icon=":material/shopping_basket:", width="stretch"):
                db.guardar_lista([(p, max(1, math.ceil(base * personas))) for p, base in CANASTA_BASICA])
                _refrescar_lista()
                st.rerun()
            if b2.button("Sugerir con IA", icon=":material/psychology:", width="stretch", disabled=not ctx.api_key,
                         help=None if ctx.api_key else "Agrega tu API Key de Gemini en Ajustes"):
                try:
                    with st.spinner("Pensando una lista para tu presupuesto…"):
                        sugerida = ia.sugerir_lista(ctx.api_key, personas, ui.fmt(presupuesto), preferencias,
                                                    PAISES[pais]["nombre"], ctx.modelo)
                    db.guardar_lista(sugerida)
                    _refrescar_lista()
                    st.rerun()
                except ia.IAError as e:
                    st.error(f"No se pudo usar la IA: {e}")
            st.caption("La canasta básica es una plantilla local; la IA la adapta a tu presupuesto y preferencias.")
        if filas and st.button("Vaciar lista", icon=":material/delete_sweep:", type="tertiary"):
            db.guardar_lista([])
            st.session_state.pop("compras_res", None)
            _refrescar_lista()
            st.rerun()
    return filas


def _resultados(ctx, pais, presupuesto, res):
    lista, resultados = res["lista"], res["resultados"]
    elegidos, sin_resultado = [], []
    st.write("")
    ui.titulo_tarjeta("Resultados por producto")
    st.caption(f"Consultado a las {res['hora']}. Son los precios publicados en la web de cada tienda; pueden variar en tienda física.")
    for producto, cantidad in lista:
        opciones = resultados.get(producto, [])
        if not opciones:
            sin_resultado.append(producto)
            continue
        etiquetas = [f"{ui.fmt(o['precio'])}  {o['producto']} ({o['tienda']})" for o in opciones]
        mejor = opciones[0]
        tiendas = len({o["tienda"] for o in opciones})
        with ui.hoja():
            st.markdown(f"##### {ui.esc(producto)} <span class='tenue'>×{cantidad}, en {tiendas} "
                        f"{'tienda' if tiendas == 1 else 'tiendas'}</span>", unsafe_allow_html=True)
            ui.tarjetas_producto(opciones)
        with st.expander(f"Ver las {len(opciones)} opciones de {producto} y elegir otra"):
            idx = st.selectbox("Opción elegida", range(len(opciones)), format_func=lambda i: etiquetas[i],
                               key=f"sel_{pais}_{producto}")
            tabla = pd.DataFrame(opciones)[["imagen", "tienda", "producto", "precio", "precio_antes", "url"]]
            tabla["ahorro"] = (tabla["precio_antes"] - tabla["precio"]).where(
                tabla["precio_antes"] > tabla["precio"]).astype("float64")
            st.dataframe(tabla.drop(columns=["precio_antes"]), hide_index=True, width="stretch", column_config={
                "imagen": st.column_config.ImageColumn("", width="small"),
                "tienda": "Tienda", "producto": st.column_config.TextColumn("Producto", width="large"),
                "precio": st.column_config.NumberColumn("Precio", format=f"{ui.moneda()} %.2f"),
                "ahorro": st.column_config.NumberColumn("Oferta", format=f"-{ui.moneda()} %.2f"),
                "url": st.column_config.LinkColumn("Enlace", display_text="Ver en tienda"),
            })
            hist = db.historial_precios(pais, producto)
            if len(hist) > len(opciones):
                minimo = hist.loc[hist["precio"].idxmin()]
                st.caption(f"Precio más bajo registrado: {ui.fmt(minimo['precio'])} en {minimo['tienda']} "
                           f"({minimo['fecha'].strftime('%d/%m/%Y')}).")
        o = opciones[idx]
        elegidos.append({**o, "consulta": producto, "cantidad": cantidad, "subtotal": o["precio"] * cantidad})

    if sin_resultado:
        st.warning("Sin resultados en las tiendas para: " + ", ".join(sin_resultado) +
                   ". Prueba con un nombre más simple (ej. «leche» en vez de «leche evaporada light»).",
                   icon=":material/search_off:")
    return elegidos


def _resumen(ctx, pais, presupuesto, res, elegidos):
    lista, resultados = res["lista"], res["resultados"]
    total = sum(e["subtotal"] for e in elegidos)
    mejores = precios.mejor_por_tienda(resultados)
    por_tienda = []
    for tienda, _ in precios.tiendas_de(pais):
        encontrados = [(p, c) for p, c in lista if (p, tienda) in mejores]
        por_tienda.append({"tienda": tienda, "total": sum(mejores[(p, tienda)]["precio"] * c for p, c in encontrados),
                           "encontrados": len(encontrados), "faltan": len(lista) - len(encontrados)})
    tiendas_df = pd.DataFrame(por_tienda)
    completas = tiendas_df[tiendas_df["faltan"] == 0].sort_values("total")

    c1, c2, c3 = st.columns(3)
    c1.metric(f"Tu canasta ({len(elegidos)} de {len(lista)} productos)", ui.fmt(total))
    if not completas.empty:
        t = completas.iloc[0]
        c2.metric(f"Todo en {t['tienda']}", ui.fmt(t["total"]))
    else:
        c2.metric("Todo en una tienda", "—", help="Ninguna tienda tiene todos los productos")
    diferencia = presupuesto - total
    c3.metric("Te sobra del presupuesto" if diferencia >= 0 else "Te pasas del presupuesto", ui.fmt(abs(diferencia)))

    izq, der = st.columns([1.2, 1])
    with ui.hoja(izq):
        ui.titulo_tarjeta("Total por tienda")
        if tiendas_df["encontrados"].sum():
            tiendas_df["etiqueta"] = tiendas_df.apply(
                lambda r: f"{r['tienda']}" + (f" (faltan {r['faltan']})" if r["faltan"] else ""), axis=1)
            graf = alt.Chart(tiendas_df[tiendas_df["encontrados"] > 0]).mark_bar(cornerRadiusEnd=4).encode(
                x=alt.X("total:Q", title=f"Total ({ui.moneda()})"),
                y=alt.Y("etiqueta:N", sort="x", title=None),
                color=alt.condition(alt.datum.faltan == 0, alt.value(COLOR_AHORRO), alt.value("#6b6f78")),
                tooltip=["tienda:N", alt.Tooltip("total:Q", format=",.2f"), "encontrados:Q", "faltan:Q"],
            )
            regla = alt.Chart(pd.DataFrame({"x": [presupuesto]})).mark_rule(color=COLOR_GASTO, strokeDash=[5, 4]).encode(x="x:Q")
            st.altair_chart((graf + regla).properties(height=max(140, 46 * len(tiendas_df))), width="stretch")
            st.caption("En gris: tiendas a las que les falta algún producto. Línea roja: tu presupuesto.")
    with ui.hoja(der):
        ui.titulo_tarjeta("Recomendación")
        if not elegidos:
            st.caption("Sin productos encontrados.")
        else:
            cambios = [e for e in elegidos if e["precio"] > resultados[e["consulta"]][0]["precio"]]
            ahorro_cambio = sum((e["precio"] - resultados[e["consulta"]][0]["precio"]) * e["cantidad"] for e in cambios)
            if presupuesto <= 0:
                st.info("Pon un presupuesto para esta compra y te diré si te alcanza.", icon=":material/savings:")
            elif diferencia >= 0:
                st.success(f"Tu compra entra en el presupuesto y te quedan **{ui.fmt(diferencia)}**.", icon=":material/check_circle:")
            else:
                st.error(f"Te pasas por **{ui.fmt(-diferencia)}**.", icon=":material/warning:")
                if ahorro_cambio:
                    st.markdown(f"- Elige la opción más barata en {len(cambios)} producto(s): ahorras {ui.fmt(ahorro_cambio)}.")
                quitar, acumulado = [], 0.0
                for e in sorted(elegidos, key=lambda x: -x["subtotal"]):
                    if total - acumulado <= presupuesto:
                        break
                    quitar.append(e["consulta"])
                    acumulado += e["subtotal"]
                st.markdown(f"- O deja para otra compra: **{', '.join(quitar)}** (−{ui.fmt(acumulado)}).")
            if not completas.empty and completas.iloc[0]["total"] - total > 0:
                st.markdown(f"- Mezclar tiendas te ahorra **{ui.fmt(completas.iloc[0]['total'] - total)}** frente a comprar todo en {completas.iloc[0]['tienda']}.")
            ofertas = [e for e in elegidos if e["precio_antes"] > e["precio"]]
            if ofertas:
                st.markdown(f"- {len(ofertas)} producto(s) elegidos están en oferta.")

    b1, b2, _ = st.columns([1.3, 1, 2])
    if b1.button(f"Registrar compra ({ui.fmt(total)})", type="primary", icon=":material/receipt_long:",
                 disabled=not elegidos):
        db.agregar_movimientos([{"fecha": date.today(), "tipo": "Gasto", "categoria": "Alimentación", "monto": round(total, 2),
                                 "descripcion": f"Compra supermercado ({len(elegidos)} productos)"}])
        ui.flash(f"Compra de {ui.fmt(total)} registrada en Alimentación.")
        st.rerun()
    if elegidos:
        csv = pd.DataFrame(elegidos)[["consulta", "cantidad", "tienda", "producto", "precio", "subtotal", "url"]]
        b2.download_button("Descargar lista", csv.to_csv(index=False).encode("utf-8-sig"), "lista_compras.csv",
                           "text/csv", icon=":material/download:")


def _historial(pais):
    consultas = db.consultas_con_historial(pais)
    if not consultas:
        ui.vacio("Cada vez que comparas precios se guarda un registro. Aquí verás cómo cambian con el tiempo.", "")
        return
    consulta = st.selectbox("Producto", consultas)
    hist = db.historial_precios(pais, consulta)
    hist["dia"] = hist["fecha"].dt.date
    diario = hist.groupby(["dia", "tienda"], as_index=False)["precio"].min()
    diario["dia"] = pd.to_datetime(diario["dia"])
    st.altair_chart(alt.Chart(diario).mark_line(point=True).encode(
        x=alt.X("dia:T", title=None), y=alt.Y("precio:Q", title=f"Precio ({ui.moneda()})", scale=alt.Scale(zero=False)),
        color=alt.Color("tienda:N", title="Tienda"),
        tooltip=["tienda:N", alt.Tooltip("dia:T", format="%d/%m/%Y"), alt.Tooltip("precio:Q", format=",.2f")],
    ).properties(height=300), width="stretch")
    ultimo = hist.sort_values("fecha").groupby("tienda").tail(1).sort_values("precio")
    st.dataframe(ultimo[["tienda", "nombre", "precio", "fecha"]], hide_index=True, width="stretch", column_config={
        "tienda": "Tienda", "nombre": "Producto", "precio": st.column_config.NumberColumn("Último precio", format=f"{ui.moneda()} %.2f"),
        "fecha": st.column_config.DatetimeColumn("Consultado", format="DD/MM/YYYY HH:mm")})


def render(ctx):
    pais = ctx.ajustes.get("pais", "PE")
    info = PAISES.get(pais, PAISES["OT"])
    ciudad = ctx.ajustes.get("ciudad", "")
    tiendas = precios.tiendas_de(pais)
    lugar = f"{ciudad}, {info['nombre']}" if ciudad else info["nombre"]
    sub = (f"Comparamos tu lista en {', '.join(t for t, _ in tiendas)}, las tiendas online de <b>{ui.esc(lugar)}</b>."
           if tiendas else f"Para <b>{ui.esc(lugar)}</b> no hay tiendas con catálogo directo: usa la búsqueda con IA.")
    ui.encabezado("Compras inteligentes", sub)

    tab_lista, tab_hist = st.tabs([":material/shopping_cart: Comparar mi lista", ":material/monitoring: Historial de precios"])
    with tab_hist:
        _historial(pais)

    with tab_lista:
        sugerido = _presupuesto_sugerido(ctx)
        izq, der = st.columns([1.35, 1])
        with ui.hoja(der):
            ui.titulo_tarjeta("Presupuesto de esta compra")
            if sugerido and sugerido[0] > 0:
                inicial = round(sugerido[0], 2)
            elif sugerido:
                inicial = round(sugerido[1] * 0.25, 2)
            else:
                inicial = 200.0
            presupuesto = st.number_input(f"Monto ({ui.moneda()})", min_value=0.0, step=10.0, format="%.2f",
                                          value=inicial, key="pres_compra")
            if sugerido:
                ui.barra("Alimentación este mes", sugerido[2], sugerido[1],
                         f"{ui.fmt(sugerido[2], 0)} de {ui.fmt(sugerido[1], 0)}")
                if sugerido[0] > 0:
                    st.caption("Por defecto usamos lo que te queda del presupuesto de Alimentación.")
                else:
                    st.warning("Ya usaste todo tu presupuesto de Alimentación este mes; esta compra lo excederá.",
                               icon=":material/warning:")
            else:
                st.caption("Tip: define un presupuesto de Alimentación y aquí se llenará solo.")
            if not ciudad or not tiendas:
                ui.enlace(ctx, "ajustes", label="Cambiar país o ciudad", icon=":material/location_on:")
        with izq:
            lista = _seccion_lista(ctx, pais, presupuesto)

        lista = lista[:MAX_PRODUCTOS]
        st.write("")
        b1, b2, _ = st.columns([1.4, 1.4, 1])
        comparar = b1.button(f"Comparar precios en {len(tiendas)} tienda(s)", type="primary", icon=":material/search:",
                             width="stretch", disabled=not (lista and tiendas),
                             help=None if tiendas else f"No hay tiendas directas para {info['nombre']}")
        web = b2.button("Buscar en internet con IA", icon=":material/travel_explore:", width="stretch",
                        disabled=not (lista and ctx.api_key),
                        help="Usa Gemini con búsqueda de Google para tu ciudad" if ctx.api_key else "Agrega tu API Key de Gemini en Ajustes")

        if comparar:
            with st.spinner(f"Consultando {len(lista)} productos en {len(tiendas)} tiendas…"):
                resultados = _buscar(pais, lista)
            st.session_state["compras_res"] = {"pais": pais, "lista": lista, "resultados": resultados,
                                               "hora": time.strftime("%H:%M")}
        if web:
            try:
                with st.spinner("Buscando precios en internet…"):
                    texto, fuentes = ia.buscar_precios_web(ctx.api_key, lista, ciudad, info["nombre"], ui.fmt(presupuesto), ctx.modelo)
                st.session_state["compras_web"] = (texto, fuentes)
            except ia.IAError as e:
                st.error(f"No se pudo usar la IA: {e}")

        res = st.session_state.get("compras_res")
        if res and res["pais"] == pais:
            if [p for p, _ in res["lista"]] != [p for p, _ in lista]:
                st.info("Tu lista cambió desde la última búsqueda. Pulsa **Comparar precios** para actualizar.",
                        icon=":material/refresh:")
            elegidos = _resultados(ctx, pais, presupuesto, res)
            st.write("")
            _resumen(ctx, pais, presupuesto, res, elegidos)

        if st.session_state.get("compras_web"):
            texto, fuentes = st.session_state["compras_web"]
            with ui.hoja(st):
                ui.titulo_tarjeta("Lo que encontró la IA en internet")
                st.markdown(texto)
                if fuentes:
                    st.caption("Fuentes: " + ", ".join(f"[{ui.esc(t)}]({u})" for t, u in fuentes[:8]))
                st.caption("Verifica los precios en la fuente: la IA puede equivocarse.")
