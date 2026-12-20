from datetime import date

import streamlit as st

from .. import analisis as an
from .. import db
from .. import ui
from ..config import ICONOS_META


@st.dialog("Nueva meta de ahorro")
def _dialogo_nueva():
    with st.form("nueva_meta", border=False):
        icono = st.pills("Icono", ICONOS_META, default=ICONOS_META[0], format_func=lambda n: f":material/{n}:")
        nombre = st.text_input("Nombre", placeholder="Ej. Fondo de emergencia, viaje, laptop…")
        c3, c4 = st.columns(2)
        objetivo = c3.number_input(f"Objetivo ({ui.moneda()})", min_value=1.0, value=1000.0, step=100.0)
        ahorrado = c4.number_input(f"Ya ahorrado ({ui.moneda()})", min_value=0.0, value=0.0, step=50.0)
        con_fecha = st.checkbox("Tiene fecha límite")
        fecha = st.date_input("Fecha límite", value=date(date.today().year + 1, date.today().month, 1),
                              min_value=date.today(), format="DD/MM/YYYY", disabled=False)
        if st.form_submit_button("Crear meta", type="primary", icon=":material/add:", width="stretch"):
            if not nombre.strip():
                st.error("Ponle un nombre a tu meta.")
                return
            db.crear_meta(nombre.strip(), icono or ICONOS_META[0], objetivo, ahorrado, fecha if con_fecha else None)
            ui.flash(f"Meta «{nombre.strip()}» creada.")
            st.rerun()


def render(ctx):
    ui.encabezado("Metas de ahorro", "Ponle nombre y fecha a lo que quieres lograr.")

    prom = an.promedios_mensuales(ctx.df, "9999-99")
    ahorro_mensual = max(prom["saldo"], 0) if prom else 0.0
    c1, c2, c3 = st.columns([1, 1, 1])
    c1.metric("Ahorro mensual promedio", ui.fmt(ahorro_mensual), help="Saldo promedio de tus últimos 3 meses")
    c2.metric("Total en metas", ui.fmt(float(ctx.metas["ahorrado"].sum()) if not ctx.metas.empty else 0))
    with c3:
        st.write("")
        if st.button("Nueva meta", type="primary", icon=":material/add:", width="stretch"):
            _dialogo_nueva()

    if ctx.metas.empty:
        st.write("")
        ui.vacio("Aún no tienes metas. Crea la primera: un fondo de emergencia de 3 meses de gastos es un gran inicio.", "")
        return

    st.write("")
    metas = an.avance_metas(ctx.metas, ahorro_mensual, ctx.hoy)
    columnas = st.columns(2)
    for i, m in enumerate(metas):
        with ui.hoja(columnas[i % 2]):
            cab, menu = st.columns([5, 1])
            cab.markdown(f"#### {ui.icono(m['icono'])} {ui.esc(m['nombre'])}")
            with menu.popover("⋯", help="Opciones"):
                if st.button("Eliminar meta", key=f"del_{m['id']}", icon=":material/delete:", type="tertiary"):
                    st.session_state[f"confirmar_{m['id']}"] = True
                if st.session_state.get(f"confirmar_{m['id']}"):
                    st.warning("¿Seguro? No se puede deshacer.")
                    if st.button("Sí, eliminar", key=f"delok_{m['id']}", type="primary"):
                        db.eliminar_meta(m["id"])
                        ui.flash("Meta eliminada.", "")
                        st.rerun()

            ui.barra(f"{ui.fmt(m['ahorrado'])} de {ui.fmt(m['objetivo'])}", m["ahorrado"], m["objetivo"],
                     f"{m['pct'] * 100:.0f}%", color=ui.COLOR_INGRESO if m["falta"] <= 0 else ui.COLOR_AHORRO)
            if m["falta"] <= 0:
                st.markdown(ui.chip("Completada", "ok"), unsafe_allow_html=True)
            else:
                partes = [f"Faltan **{ui.fmt(m['falta'])}**"]
                if m["necesario_mes"] is not None:
                    partes.append(f"para el {m['fecha_limite'].strftime('%d/%m/%Y')}: aparta **{ui.fmt(m['necesario_mes'])}/mes**")
                elif m["meses_estimados"]:
                    partes.append(f"a tu ritmo, en **{m['meses_estimados']:.1f} meses**")
                estado = ""
                if m["a_tiempo"] is True:
                    estado = ui.chip("a tiempo", "ok")
                elif m["a_tiempo"] is False:
                    estado = ui.chip("necesitas ahorrar más", "warn")
                st.markdown(", ".join(partes) + ". " + estado, unsafe_allow_html=True)

            a1, a2, a3 = st.columns([1.4, 1, 1])
            monto = a1.number_input("Monto", min_value=0.0, step=50.0, value=None, placeholder="Monto",
                                    key=f"monto_{m['id']}", label_visibility="collapsed")
            if a2.button("Aportar", key=f"ap_{m['id']}", icon=":material/add:", width="stretch", disabled=not monto):
                db.mover_ahorro_meta(m["id"], monto)
                ui.flash(f"Aportaste {ui.fmt(monto)} a «{m['nombre']}».")
                st.rerun()
            if a3.button("Retirar", key=f"re_{m['id']}", icon=":material/remove:", width="stretch", disabled=not monto):
                db.mover_ahorro_meta(m["id"], -monto)
                ui.flash(f"Retiraste {ui.fmt(monto)} de «{m['nombre']}».", "")
                st.rerun()
