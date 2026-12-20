import pandas as pd
import streamlit as st

from .. import analisis as an
from .. import db
from .. import ui
from ..config import CATEGORIAS, TODAS_CATEGORIAS


def _validar(r):
    desc = "" if pd.isna(r.get("descripcion")) else str(r["descripcion"]).strip()
    tipo = r.get("tipo")
    cat = r.get("categoria")
    monto = r.get("monto")
    dia = r.get("dia")
    if not desc:
        return None, "falta la descripción."
    if tipo not in CATEGORIAS or cat not in CATEGORIAS[tipo]:
        return None, f"la categoría «{cat}» no corresponde a un {str(tipo).lower()}."
    if pd.isna(monto) or float(monto) <= 0:
        return None, "el monto debe ser mayor a 0."
    if pd.isna(dia) or not 1 <= int(dia) <= 31:
        return None, "el día debe estar entre 1 y 31."
    return {"descripcion": desc, "tipo": tipo, "categoria": cat, "monto": round(float(monto), 2),
            "dia": int(dia), "activo": bool(r.get("activo", True))}, None


def render(ctx):
    ui.encabezado("Gastos e ingresos fijos", "Alquiler, servicios, suscripciones o tu sueldo: regístralos solos cada mes.")

    fijos = db.obtener_recurrentes()
    auto = ctx.ajustes.get("auto_fijos") == "1"
    c1, c2, c3 = st.columns([1, 1, 1.3])
    gastos_fijos = fijos[(fijos["tipo"] == "Gasto") & fijos["activo"]]["monto"].sum() if not fijos.empty else 0
    c1.metric("Gastos fijos al mes", ui.fmt(gastos_fijos))
    prom = an.promedios_mensuales(ctx.df, "9999-99")
    if prom and prom["ingresos"]:
        c2.metric("De tu ingreso promedio", f"{gastos_fijos / prom['ingresos'] * 100:.0f}%")
    with ui.hoja(c3):
        nuevo_auto = st.toggle("Registrar automáticamente", value=auto,
                               help="Al abrir la app se anotan los fijos cuyo día ya llegó este mes.")
        if nuevo_auto != auto:
            db.guardar_ajustes(auto_fijos="1" if nuevo_auto else "0")
            ui.flash("Registro automático " + ("activado." if nuevo_auto else "desactivado."))
            st.rerun()

    with ui.hoja(st):
        ui.titulo_tarjeta("Tus movimientos fijos")
        st.caption("Agrega filas al final, edita o borra. Los nuevos cuyo día ya pasó este mes empiezan el próximo mes.")
        mes = ctx.hoy.strftime("%Y-%m")
        vista = fijos[["id", "descripcion", "tipo", "categoria", "monto", "dia", "activo", "ultimo_mes"]].copy()
        vista["estado"] = vista["ultimo_mes"].map(lambda u: "Registrado" if u == mes else "Pendiente")
        editado = st.data_editor(
            vista.drop(columns=["ultimo_mes"]), key=f"fijos_{st.session_state.get('fijos_ver', 0)}", hide_index=True,
            width="stretch", num_rows="dynamic", disabled=["estado"],
            column_order=["descripcion", "tipo", "categoria", "monto", "dia", "activo", "estado"],
            column_config={
                "descripcion": st.column_config.TextColumn("Descripción", required=True),
                "tipo": st.column_config.SelectboxColumn("Tipo", options=["Gasto", "Ingreso"], default="Gasto", required=True),
                "categoria": st.column_config.SelectboxColumn("Categoría", options=TODAS_CATEGORIAS, required=True),
                "monto": st.column_config.NumberColumn("Monto", min_value=0.01, format=f"{ui.moneda()} %.2f", required=True),
                "dia": st.column_config.NumberColumn("Día del mes", min_value=1, max_value=31, step=1, required=True),
                "activo": st.column_config.CheckboxColumn("Activo", default=True),
                "estado": st.column_config.TextColumn("Este mes"),
            })

        originales = {int(r["id"]): r for r in vista.to_dict("records")}
        nuevos, actualizados, errores, vistos = [], [], [], set()
        for i, r in enumerate(editado.to_dict("records"), start=1):
            rid = r.get("id")
            es_nuevo = rid is None or pd.isna(rid)
            if not es_nuevo:
                vistos.add(int(rid))
            if es_nuevo and all(pd.isna(r.get(k)) or r.get(k) in ("", None) for k in ("descripcion", "monto", "dia")):
                continue
            f, err = _validar(r)
            if err:
                errores.append(f"Fila {i}: {err}")
                continue
            if es_nuevo:
                nuevos.append(f)
            else:
                o = originales[int(rid)]
                previo = {k: o[k] for k in f}
                previo["activo"] = bool(previo["activo"])
                if f != previo:
                    actualizados.append((int(rid), f))
        borrados = sorted(set(originales) - vistos)
        for e in errores:
            st.error(e)

        b1, b2, _ = st.columns([1, 1.4, 2])
        if b1.button("Guardar", type="primary", icon=":material/save:", width="stretch",
                     disabled=bool(errores) or not (nuevos or actualizados or borrados)):
            db.guardar_recurrentes(nuevos, actualizados, borrados, ctx.hoy)
            st.session_state["fijos_ver"] = st.session_state.get("fijos_ver", 0) + 1
            ui.flash("Fijos guardados.")
            st.rerun()
        if b2.button("Registrar pendientes ahora", icon=":material/playlist_add_check:", width="stretch",
                     help="Anota los fijos activos cuyo día ya llegó y aún no se registraron este mes."):
            hechos = db.registrar_fijos_pendientes(ctx.hoy)
            st.session_state["fijos_ver"] = st.session_state.get("fijos_ver", 0) + 1
            ui.flash(f"Registrados: {', '.join(hechos)}." if hechos else "No había fijos pendientes hasta hoy.",
                     "" if hechos else "ℹ️")
            st.rerun()
