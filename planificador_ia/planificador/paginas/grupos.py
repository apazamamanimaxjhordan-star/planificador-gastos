"""Las 6 páginas del menú. Algunas reúnen varias secciones (antes eran páginas sueltas).

Cada sección se elige con un selector arriba de la página y queda en la dirección
(?ver=fijos), así un enlace puede llevar directo a una sección.
"""
import streamlit as st

from .. import ui
from . import (ajustes, asistente, cerca, compras, estadisticas, fijos, inicio, juliaca, metas, movimientos,
               presupuestos)

# clave de página -> (título, icono, descripción, [(sección, etiqueta, icono, módulo)])
GRUPOS = {
    "inicio": ("Inicio", ":material/home:", None, [
        ("resumen", "Resumen", ":material/space_dashboard:", inicio),
        ("graficos", "Gráficos", ":material/bar_chart:", estadisticas),
    ]),
    "movimientos": ("Movimientos", ":material/receipt_long:", "Anota, corrige e importa lo que ganas y gastas.", [
        ("registro", "Mis movimientos", ":material/receipt_long:", movimientos),
        ("fijos", "Pagos fijos", ":material/event_repeat:", fijos),
    ]),
    "plan": ("Presupuestos y metas", ":material/savings:", "Ponte límites para gastar y metas para ahorrar.", [
        ("presupuestos", "Presupuestos", ":material/account_balance_wallet:", presupuestos),
        ("metas", "Metas de ahorro", ":material/flag:", metas),
    ]),
    "compras": ("Compras", ":material/shopping_cart:", "Dónde te conviene comprar lo de tu lista.", [
        ("cerca", "Tiendas cerca", ":material/near_me:", cerca),
        ("comparar", "Comparar precios", ":material/compare_arrows:", compras),
        ("mercados", "Mercados de Juliaca", ":material/storefront:", juliaca),
    ]),
    "asistente": ("Asistente", ":material/smart_toy:", None, [("", "", "", asistente)]),
    "ajustes": ("Ajustes", ":material/settings:", None, [("", "", "", ajustes)]),
}

# Nombre antiguo de cada página -> (página nueva, sección)
SECCION = {sec or pag: (pag, sec or None) for pag, (_, _, _, secs) in GRUPOS.items() for sec, _, _, _ in secs}
SECCION.update({"inicio": ("inicio", "resumen"), "estadisticas": ("inicio", "graficos"),
                "movimientos": ("movimientos", "registro"), "compras": ("compras", "comparar"),
                "juliaca": ("compras", "mercados"), "asistente": ("asistente", None), "ajustes": ("ajustes", None)})


def _elegir(clave, secciones):
    nombres = [s[0] for s in secciones]
    estado = f"ver_{clave}"
    pedida = st.query_params.get("ver")
    if pedida in nombres:
        st.session_state[estado] = pedida
    elif st.session_state.get(estado) not in nombres:
        st.session_state[estado] = nombres[0]

    def _sincronizar():
        elegida = st.session_state.get(estado)
        if elegida is None:  # volver a pulsar la sección activa la deselecciona: se mantiene la anterior
            st.session_state[estado] = st.query_params.get("ver") if st.query_params.get("ver") in nombres else nombres[0]
        st.query_params["ver"] = st.session_state[estado]

    etiquetas = {s[0]: f"{s[2]} {s[1]}" for s in secciones}
    with st.container(key=f"seccion-{clave}"):
        st.segmented_control("Sección", nombres, format_func=etiquetas.get, key=estado, on_change=_sincronizar,
                             label_visibility="collapsed")
    return next(s for s in secciones if s[0] == st.session_state[estado])


def render(clave, ctx):
    titulo, _, descripcion, secciones = GRUPOS[clave]
    if len(secciones) == 1:
        secciones[0][3].render(ctx)
        return
    if clave == "inicio":
        nombre = ctx.ajustes.get("nombre")
        titulo = f"Hola, {nombre}" if nombre else "Tu resumen"
        descripcion = f"Así va tu dinero en <b>{ui.esc(ctx.etiqueta.lower() if ctx.es_mes else ctx.etiqueta)}</b>."
        if ctx.df.empty:  # primera vez: la bienvenida ocupa toda la página
            inicio.render(ctx)
            return
    ui.encabezado(titulo, descripcion)
    _, _, _, modulo = _elegir(clave, secciones)
    with ui.en_seccion():
        modulo.render(ctx)
