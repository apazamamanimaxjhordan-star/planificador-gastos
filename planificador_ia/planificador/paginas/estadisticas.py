import streamlit as st

from .. import analisis as an
from .. import ui
from ..config import ICONOS


def render(ctx):
    ui.encabezado("Estadísticas", "Pasa el mouse sobre los gráficos para ver el detalle.")
    if ctx.df.empty:
        ui.vacio("Registra algunos movimientos para ver los gráficos.", "")
        return
    if ctx.es_mes:
        with ui.hoja():
            ui.titulo_tarjeta("Cómo vas gastando en el mes")
            ingresos = an.totales(ctx.d)[0]
            st.altair_chart(ui.grafico_ritmo_mes(ctx.d, ctx.periodo, ingresos, sum(ctx.presupuestos.values())),
                            width="stretch")

    gastos = ctx.d[ctx.d["tipo"] == "Gasto"]
    c1, c2 = st.columns(2)
    with ui.hoja(c1):
        ui.titulo_tarjeta("Distribución de gastos")
        if gastos.empty:
            st.caption("No hay gastos en este periodo.")
        else:
            st.altair_chart(ui.grafico_dona(gastos), width="stretch")
    with ui.hoja(c2):
        ui.titulo_tarjeta("Gasto frente a presupuesto")
        if gastos.empty:
            st.caption("No hay gastos en este periodo.")
        else:
            st.altair_chart(ui.grafico_barras_categoria(gastos, ctx.presupuestos if ctx.es_mes else None), width="stretch")
            if ctx.es_mes and ctx.presupuestos:
                st.caption("La marca añil indica el presupuesto de cada categoría.")

    c3, c4 = st.columns(2)
    with ui.hoja(c3):
        ui.titulo_tarjeta("¿Qué días gastas más?")
        if gastos.empty:
            st.caption("No hay gastos en este periodo.")
        else:
            st.altair_chart(ui.grafico_dia_semana(ctx.d), width="stretch")
    with ui.hoja(c4):
        ui.titulo_tarjeta("Gastos más grandes")
        if gastos.empty:
            st.caption("No hay gastos en este periodo.")
        else:
            top = gastos.nlargest(6, "monto")
            st.dataframe(ui.tabla_movimientos(top).drop(columns=["tipo", "medio"], errors="ignore"), hide_index=True, width="stretch",
                         column_config=ui.config_columnas_tabla())
            ingresos = an.totales(ctx.d)[0]
            det = an.gasto_por_categoria(ctx.d)
            if ingresos:
                st.caption(", ".join(f"{c} {v / ingresos * 100:.0f}%" for c, v in det.head(4).items())
                           + " del ingreso")

    with ui.hoja():
        ui.titulo_tarjeta("¿Con qué pagas?")
        if gastos.empty:
            st.caption("No hay gastos en este periodo.")
        else:
            st.altair_chart(ui.grafico_medios(gastos), width="stretch")
            por_medio = an.gasto_por_medio(ctx.d)
            digital = por_medio.drop(labels=["Efectivo"], errors="ignore").sum()
            credito = float(por_medio.get("Tarjeta de crédito", 0))
            if len(por_medio) == 1:
                texto = (f"Todo lo de este periodo figura como {por_medio.index[0].lower()}. Al anotar, agrega "
                         "«yape», «plin» o «tarjeta» para ver con qué pagas de verdad.")
            else:
                texto = f"El {digital / por_medio.sum() * 100:.0f}% de tus gastos fue sin efectivo."
            if credito:
                texto += f" Con tarjeta de crédito gastaste {ui.fmt(credito)}: recuerda pagarla completa para no pagar intereses."
            st.caption(texto)

    mensual = ui.resumen_mensual(ctx.df)
    st.markdown("#### Evolución mensual")
    st.caption("Todo el historial, sin importar el periodo elegido.")
    c5, c6 = st.columns(2)
    with ui.hoja(c5):
        ui.titulo_tarjeta("Ingresos vs. gastos")
        st.altair_chart(ui.grafico_evolucion(mensual), width="stretch")
    with ui.hoja(c6):
        ui.titulo_tarjeta("Saldo de cada mes")
        st.altair_chart(ui.grafico_saldo(mensual), width="stretch")
