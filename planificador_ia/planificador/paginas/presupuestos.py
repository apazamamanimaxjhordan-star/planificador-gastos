import pandas as pd
import streamlit as st

from .. import analisis as an
from .. import db
from .. import ui
from ..config import CAT_GASTO, ICONOS, NECESIDADES


def render(ctx):
    ui.encabezado("Presupuestos", "Pon un límite mensual a cada categoría y sigue cuánto te queda.")

    izq, der = st.columns([1, 1.25])
    with ui.hoja(izq):
        ui.titulo_tarjeta("Límites mensuales")
        sugeridos = st.session_state.get("pres_sugeridos")
        base = sugeridos if sugeridos is not None else ctx.presupuestos
        tabla = pd.DataFrame([{"categoria": c, "grupo": "Necesidad" if c in NECESIDADES else "Deseo",
                               "limite": float(base.get(c, 0.0))} for c in CAT_GASTO])
        editado = st.data_editor(
            tabla, key=f"pres_ed_{st.session_state.get('pres_ver', 0)}", hide_index=True, width="stretch",
            disabled=["categoria", "grupo"],
            column_config={
                "categoria": st.column_config.TextColumn("Categoría"),
                "grupo": st.column_config.TextColumn("Grupo"),
                "limite": st.column_config.NumberColumn(f"Límite ({ui.moneda()})", min_value=0.0, step=10.0,
                                                        format="%.0f", help="0 = sin límite"),
            })
        total = float(editado["limite"].fillna(0).sum())
        prom = an.promedios_mensuales(ctx.df, ctx.hoy.strftime("%Y-%m"))
        if prom and prom["ingresos"]:
            pct = total / prom["ingresos"] * 100
            st.markdown(f"Total presupuestado: **{ui.fmt(total)}**, el {pct:.0f}% de tu ingreso promedio "
                        + ui.chip("deja espacio para ahorrar" if pct <= 80 else "deja poco para ahorrar",
                                  "ok" if pct <= 80 else "warn"), unsafe_allow_html=True)
        else:
            st.markdown(f"Total presupuestado: **{ui.fmt(total)}**")

        nuevos = {r["categoria"]: float(r["limite"] or 0) for r in editado.to_dict("records")}
        cambiado = {c: v for c, v in nuevos.items() if v > 0} != ctx.presupuestos
        if st.button("Guardar presupuestos", type="primary", icon=":material/save:", disabled=not cambiado, width="stretch"):
            db.guardar_presupuestos(nuevos)
            st.session_state.pop("pres_sugeridos", None)
            st.session_state["pres_ver"] = st.session_state.get("pres_ver", 0) + 1
            ui.flash("Presupuestos guardados.")
            st.rerun()

        st.caption("¿No sabes por dónde empezar? Te propongo valores:")
        c1, c2 = st.columns(2)
        for col, modo, etiqueta, ayuda in (
                (c1, "historial", "Según mi historial", "Promedio de tus últimos 3 meses"),
                (c2, "503020", "Regla 50/30/20", "Reparte tu ingreso promedio: 50% necesidades, 30% deseos")):
            if col.button(etiqueta, icon=":material/auto_awesome:", width="stretch", help=ayuda,
                          disabled=ctx.df.empty):
                st.session_state["pres_sugeridos"] = an.sugerir_presupuestos(ctx.df, ctx.hoy.strftime("%Y-%m"), modo)
                st.session_state["pres_ver"] = st.session_state.get("pres_ver", 0) + 1
                st.rerun()
        if sugeridos is not None:
            st.info("Valores sugeridos cargados en la tabla. Revísalos y pulsa **Guardar presupuestos**.",
                    icon=":material/lightbulb:")

    with ui.hoja(der):
        ui.titulo_tarjeta(f"Cómo vas en {ctx.etiqueta}")
        if not ctx.es_mes:
            st.caption("Elige un mes en el menú lateral para ver el seguimiento.")
            return
        if not ctx.presupuestos:
            ui.vacio("Define límites a la izquierda para ver aquí tu avance.", "")
            return
        est = an.estado_presupuestos(ctx.d, ctx.presupuestos)
        gastado, limite = est["gastado"].sum(), est["limite"].sum()
        proy = an.proyeccion_mes(ctx.d, ctx.periodo, ctx.hoy)
        c1, c2, c3 = st.columns(3)
        c1.metric("Presupuesto", ui.fmt(limite, 0))
        c2.metric("Gastado", ui.fmt(gastado, 0), f"{gastado / limite * 100:.0f}%" if limite else None, delta_color="off")
        c3.metric("Disponible", ui.fmt(limite - gastado, 0))
        st.write("")
        for f in est.itertuples():
            if f.restante >= 0:
                derecha = f"{ui.fmt(f.gastado, 0)} de {ui.fmt(f.limite, 0)}, quedan {ui.fmt(f.restante, 0)}"
                if proy and f.restante > 0:
                    derecha += f" ({ui.fmt(f.restante / proy['restantes'], 0)}/día)"
            else:
                derecha = f"{ui.fmt(f.gastado, 0)} de {ui.fmt(f.limite, 0)}, te pasaste {ui.fmt(-f.restante, 0)}"
            ui.barra(f.categoria, f.gastado, f.limite, derecha)
        sin_limite = an.gasto_por_categoria(ctx.d)
        sin_limite = sin_limite[~sin_limite.index.isin(ctx.presupuestos.keys())]
        if not sin_limite.empty:
            st.caption("Sin límite: " + ", ".join(f"{c} {ui.fmt(v, 0)}" for c, v in sin_limite.items()))
