import streamlit as st

from .. import analisis as an
from .. import db
from .. import ui


def _anotado_id(fila, df):
    """id del movimiento recién guardado: el más reciente que coincide en todos sus datos."""
    if df.empty:
        return None
    m = df[(df["fecha"].dt.date == fila["fecha"]) & (df["tipo"] == fila["tipo"]) & (df["categoria"] == fila["categoria"])
           & ((df["monto"] - fila["monto"]).abs() < 0.005) & (df["descripcion"] == fila["descripcion"])]
    return int(m["id"].max()) if not m.empty else None


def _anotar(ctx):
    """Anotar en una línea, sin abrir formularios: «menú 12 yape», «taxi 8 ayer»."""
    with ui.hoja(clave="anotar"):
        with st.form("anotar", clear_on_submit=True, border=False):
            c1, c2 = st.columns([4, 1.25], vertical_alignment="bottom")
            texto = c1.text_input("Anota un gasto o ingreso", placeholder="Ej. menú 12 yape, taxi 8 ayer, sueldo 2500",
                                  help="Escribe como lo dirías. Detecto el monto, la fecha (hoy, ayer, 05/12), "
                                       "la categoría y el medio de pago (yape, plin, tarjeta, efectivo).")
            enviado = c2.form_submit_button("Anotar", type="primary", icon=":material/add:", width="stretch")
        if enviado and texto.strip():
            fila = an.interpretar_linea(texto, ctx.hoy)
            if not fila:
                st.warning("No encontré un monto. Prueba así: «almuerzo 15» o «pasaje 2.50 ayer».",
                           icon=":material/help:")
            else:
                db.agregar_movimientos([fila])
                st.session_state["anotado"] = fila
                st.rerun()
        fila = st.session_state.get("anotado")
        if fila:
            c1, c2 = st.columns([4, 1.25], vertical_alignment="center")
            c1.markdown(f":material/check_circle: {fila['tipo']} de **{ui.fmt(fila['monto'])}** en {fila['categoria']}, "
                        f"«{ui.esc(fila['descripcion'])}», {fila['medio'].lower() if fila['medio'] == 'Efectivo' else 'con ' + fila['medio']}, "
                        f"el {fila['fecha'].strftime('%d/%m')}.")
            if c2.button("Deshacer", icon=":material/undo:", type="tertiary", width="stretch"):
                mov_id = _anotado_id(fila, ctx.df)
                if mov_id is not None:
                    db.aplicar_cambios([], [], [mov_id])
                    ui.flash("Listo, lo quité.", ":material/undo:")
                st.session_state.pop("anotado", None)
                st.rerun()


def _onboarding(ctx):
    ui.encabezado("Bienvenido a tu Planificador", "Ordena tu dinero en tres pasos, o anota tu primer gasto ahora.")
    _anotar(ctx)
    st.markdown("#### O empieza paso a paso")
    c1, c2, c3 = st.columns(3)
    with ui.hoja(c1):
        st.markdown('<div class="paso-onb">1</div>', unsafe_allow_html=True)
        st.markdown("##### Elige tu país")
        st.caption("Ajusta la moneda y las tiendas para comparar precios.")
        ui.enlace(ctx, "ajustes", label="Ir a Ajustes", icon=":material/settings:")
    with ui.hoja(c2):
        st.markdown('<div class="paso-onb">2</div>', unsafe_allow_html=True)
        st.markdown("##### Prueba con ejemplos")
        st.caption("Tres meses de datos, presupuestos, metas y gastos fijos.")
        if st.button("Cargar datos de ejemplo", type="primary", icon=":material/bolt:"):
            db.cargar_datos_ejemplo()
            ui.flash("Datos de ejemplo cargados.")
            st.rerun()
    with ui.hoja(c3):
        st.markdown('<div class="paso-onb">3</div>', unsafe_allow_html=True)
        st.markdown("##### O registra lo tuyo")
        st.caption("Escribe «almuerzo 15 ayer» y la app lo entiende.")
        ui.enlace(ctx, "movimientos", label="Registrar movimientos", icon=":material/edit_note:")


def _cifra_principal(ctx, ingresos, gastos, saldo, proy):
    """Lo primero que se ve, centrado en una sola columna: cuánto te queda y cuánto puedes gastar por día."""
    with ui.hoja(clave="principal"):
        etiqueta = "Te queda este mes" if ctx.es_mes_actual else ("Te quedó" if ctx.es_mes else "Saldo de todo el historial")
        if proy and saldo > 0:
            nota = (f"Puedes gastar <b>{ui.esc(ui.fmt(proy['disponible_dia']))} por día</b> "
                    f"durante los {proy['restantes']} días que quedan.")
        elif saldo < 0:
            nota = f"Gastaste <b>{ui.esc(ui.fmt(-saldo))}</b> más de lo que ganaste."
        elif ingresos == 0:
            nota = "Anota tu sueldo u otros ingresos para saber cuánto te queda."
        else:
            nota = f"Ahorraste el <b>{saldo / ingresos * 100:.0f}%</b> de lo que ganaste."
        ahorro = f"{saldo / ingresos * 100:.0f}%" if ingresos else "—"
        st.markdown(f'<div class="hero-et">{etiqueta}</div>'
                    f'<div class="hero-cifra{" neg" if saldo < 0 else ""}">{ui.esc(ui.fmt(saldo))}</div>'
                    f'<div class="hero-nota">{nota}</div>'
                    f'<div class="resumen3"><div class="ing">Ganaste<b>{ui.esc(ui.fmt(ingresos, 0))}</b></div>'
                    f'<div class="gas">Gastaste<b>{ui.esc(ui.fmt(gastos, 0))}</b></div>'
                    f'<div>Ahorro<b>{ahorro}</b></div></div>', unsafe_allow_html=True)
        if ingresos:
            pct = gastos / ingresos
            ui.barra("Gastado de lo que ganaste", gastos, ingresos, f"{pct * 100:.0f}%",
                     color="#5FE3BE" if pct < 0.85 else "#F3C98B" if pct <= 1 else "#FF8A92")  # tonos claros sobre el degradado
        if proy:
            exceso = proy["proyectado"] > ingresos
            st.markdown(f'<div class="hero-nota">A este ritmo terminarás el mes gastando '
                        f'<b>{ui.esc(ui.fmt(proy["proyectado"]))}</b><br>'
                        + ui.chip("más de lo que ganas" if exceso else "dentro de lo que ganas", "mal" if exceso else "ok")
                        + "</div>", unsafe_allow_html=True)
        elif ctx.d_prev is not None and not ctx.d_prev.empty:
            _, gas_p, _ = an.totales(ctx.d_prev)
            if gas_p:
                dif = (gastos - gas_p) / gas_p * 100
                st.markdown(f'<div class="hero-nota">Gastaste {abs(dif):.0f}% '
                            f'{"más" if dif > 0 else "menos"} que el mes anterior.</div>', unsafe_allow_html=True)


def _en_que_se_va(ctx):
    with ui.hoja():
        st.markdown("##### En qué se te va el dinero")
        por_cat = an.gasto_por_categoria(ctx.d)
        if por_cat.empty:
            st.caption("Todavía no hay gastos en este periodo.")
            return
        total = por_cat.sum()
        presupuestos = ctx.presupuestos if ctx.es_mes else {}
        for cat, monto in por_cat.head(5).items():
            limite = presupuestos.get(cat)
            if limite:
                ui.barra(cat, monto, limite, f"{ui.fmt(monto, 0)} de {ui.fmt(limite, 0)}")
            else:
                ui.barra(cat, monto, total, f"{ui.fmt(monto, 0)}, {monto / total * 100:.0f}%", color=ui.COLOR_ANIL)
        if not presupuestos and ctx.es_mes:
            ui.enlace(ctx, "presupuestos", label="Ponte un límite por categoría", icon=":material/add:")
        else:
            ui.enlace(ctx, "estadisticas", label="Ver todos los gráficos", icon=":material/bar_chart:")


def _avisos(ctx, proy):
    with ui.hoja():
        st.markdown("##### Para tener en cuenta")
        diag, _ = an.analizar(ctx.d, ctx.d_prev, ctx.presupuestos if ctx.es_mes else {}, ctx.metas, ui.fmt, proy, ctx.hoy)
        items = [x for x in diag if x[0] in ("error", "warning")][:3]
        if not items:
            items = [("ok", "**Vas bien:** nada que corregir en este periodo.")]
        fijos = db.obtener_recurrentes()
        mes = ctx.hoy.strftime("%Y-%m")
        pendientes = fijos[fijos["activo"] & (fijos["ultimo_mes"].isna() | (fijos["ultimo_mes"] < mes))] if not fijos.empty else fijos
        if not pendientes.empty:
            lista = an.enumerar([f"{f.descripcion} el día {f.dia} ({ui.fmt(f.monto, 0)})" for f in pendientes.head(3).itertuples()])
            items.append(("info", f"**Por pagar este mes:** {lista}."))
        ui.avisos(items)
        ui.enlace(ctx, "asistente", label="Pedir consejos al asistente", icon=":material/smart_toy:")


def _metas(ctx):
    with ui.hoja():
        st.markdown("##### Tus metas")
        if ctx.metas.empty:
            st.caption("Ponle nombre y monto a algo que quieras lograr: un viaje, un fondo de emergencia.")
            ui.enlace(ctx, "metas", label="Crear una meta", icon=":material/add:")
            return
        ahorrado, objetivo = ctx.metas["ahorrado"].sum(), ctx.metas["objetivo"].sum()
        st.markdown(f'<div class="metas-total"><b>{ui.esc(ui.fmt(ahorrado, 0))}</b> ahorrados de '
                    f'{ui.esc(ui.fmt(objetivo, 0))} entre tus {len(ctx.metas)} metas'
                    f'<span>{ahorrado / objetivo * 100 if objetivo else 0:.0f}%</span></div>', unsafe_allow_html=True)
        for m in ctx.metas.head(4).itertuples():
            ui.barra(m.nombre, m.ahorrado, m.objetivo, f"{ui.fmt(m.ahorrado, 0)} de {ui.fmt(m.objetivo, 0)}",
                     color=ui.COLOR_AHORRO)
        ui.enlace(ctx, "metas", label="Ver mis metas", icon=":material/flag:")


def _ultimos(ctx):
    with ui.hoja():
        st.markdown("##### Lo último que anotaste")
        if ctx.d.empty:
            st.caption("No hay movimientos en este periodo.")
            return
        filas = []
        for f in ctx.d.head(4).itertuples():
            signo, clase = ("+", "ing") if f.tipo == "Ingreso" else ("", "gas")
            detalle = f"{f.categoria}, {f.fecha.strftime('%d/%m')}" + ("" if f.medio == "Efectivo" else f", {f.medio}")
            filas.append(f'<div class="mov"><div>{ui.esc(f.descripcion or f.categoria)}<small>{ui.esc(detalle)}</small></div>'
                         f'<div class="m {clase}">{signo}{ui.esc(ui.fmt(f.monto))}</div></div>')
        st.markdown("".join(filas), unsafe_allow_html=True)
        ui.enlace(ctx, "movimientos", label="Ver todos y editar", icon=":material/receipt_long:")


def render(ctx):
    if ctx.df.empty:
        _onboarding(ctx)
        return
    ingresos, gastos, saldo = an.totales(ctx.d)
    proy = an.proyeccion_mes(ctx.d, ctx.periodo, ctx.hoy) if ctx.es_mes else None
    _cifra_principal(ctx, ingresos, gastos, saldo, proy)
    _anotar(ctx)
    # Una sola columna: se lee igual en un celular pequeño que en una computadora.
    _avisos(ctx, proy)
    _en_que_se_va(ctx)
    _ultimos(ctx)
    _metas(ctx)
