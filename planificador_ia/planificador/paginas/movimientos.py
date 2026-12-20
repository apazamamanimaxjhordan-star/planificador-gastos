import pandas as pd
import streamlit as st

from .. import analisis as an
from .. import db
from .. import ia
from .. import informes
from .. import ui
from ..config import CATEGORIAS, MEDIO_DEFECTO, MEDIOS, TODAS_CATEGORIAS

EJEMPLO_RAPIDO = "almuerzo 15.50\ntaxi 12 ayer con yape\nnetflix 35 tarjeta\nsueldo 2500 01/12"
COLUMNAS = ["fecha", "tipo", "categoria", "monto", "descripcion", "medio"]


def _columnas_editor():
    return {
        "fecha": st.column_config.DateColumn("Fecha", format="DD/MM/YYYY", required=True),
        "tipo": st.column_config.SelectboxColumn("Tipo", options=["Gasto", "Ingreso"], required=True),
        "categoria": st.column_config.SelectboxColumn("Categoría", options=TODAS_CATEGORIAS, required=True),
        "monto": st.column_config.NumberColumn("Monto", min_value=0.01, format=f"{ui.moneda()} %.2f", required=True),
        "descripcion": st.column_config.TextColumn("Descripción"),
        "medio": st.column_config.SelectboxColumn("Medio", options=MEDIOS, default=MEDIO_DEFECTO, required=True),
    }


def _registro_rapido(ctx):
    st.markdown("Escribe uno o varios movimientos, **uno por línea**, como los dirías: "
                "la app detecta el monto, la fecha (*hoy, ayer, 05/12*), el tipo, la categoría y "
                "el medio de pago (*yape, plin, tarjeta, efectivo*).")
    texto = st.text_area("Movimientos", height=130, placeholder=EJEMPLO_RAPIDO, label_visibility="collapsed",
                         key=f"rapido_texto_{st.session_state.get('rapido_lote', 0)}")
    c1, c2, _ = st.columns([1, 1.3, 2])
    if c1.button("Interpretar", type="primary", icon=":material/auto_awesome:", disabled=not texto.strip()):
        filas = [an.interpretar_linea(l, ctx.hoy) for l in texto.splitlines() if l.strip()]
        no_leidas = sum(1 for f in filas if f is None)
        st.session_state["rapido_filas"] = [f for f in filas if f]
        st.session_state["rapido_ver"] = st.session_state.get("rapido_ver", 0) + 1
        if no_leidas:
            ui.flash(f"{no_leidas} línea(s) sin monto se ignoraron.", "")
    if c2.button("Interpretar con IA", icon=":material/psychology:", disabled=not (texto.strip() and ctx.ia_activa),
                 help=None if ctx.ia_activa else "Configura Claude en .env o en Ajustes"):
        try:
            with st.spinner("Interpretando…"):
                datos = ia.interpretar_movimientos(ctx.api_key, texto, ctx.hoy, CATEGORIAS, ctx.modelo)
            filas = []
            for x in datos:
                f = an.normalizar_fila(x)
                if not an.validar_fila(f):
                    filas.append(f)
            st.session_state["rapido_filas"] = filas
            st.session_state["rapido_ver"] = st.session_state.get("rapido_ver", 0) + 1
        except ia.IAError as e:
            st.error(f"No se pudo usar la IA: {e}")

    filas = st.session_state.get("rapido_filas")
    if filas:
        st.caption("Revisa y corrige antes de guardar:")
        vista = pd.DataFrame(filas, columns=COLUMNAS)
        editado = st.data_editor(vista, key=f"rapido_ed_{st.session_state.get('rapido_ver', 0)}", hide_index=True,
                                 width="stretch", num_rows="dynamic", column_config=_columnas_editor())
        validas, errores = [], []
        for i, r in enumerate(editado.to_dict("records"), start=1):
            f = an.normalizar_fila(r)
            err = an.validar_fila(f)
            (errores.append(f"Fila {i}: {err}") if err else validas.append(f))
        for e in errores:
            st.error(e)
        b1, b2, _ = st.columns([1.2, 1, 3])
        if b1.button(f"Guardar {len(validas)} movimiento(s)", type="primary", icon=":material/save:",
                     disabled=not validas or bool(errores)):
            db.agregar_movimientos(validas)
            st.session_state.pop("rapido_filas", None)
            st.session_state["rapido_lote"] = st.session_state.get("rapido_lote", 0) + 1
            st.session_state["editor_ver"] = st.session_state.get("editor_ver", 0) + 1
            ui.flash(f"{len(validas)} movimiento(s) guardados.")
            st.rerun()
        if b2.button("Descartar", icon=":material/close:"):
            st.session_state.pop("rapido_filas", None)
            st.rerun()


def _historial(ctx):
    st.caption(f"Mostrando **{ctx.etiqueta}**. Cambia el periodo en el menú lateral.")
    c1, c2, c3, c4 = st.columns([2, 1, 1, 1])
    busqueda = c1.text_input("Buscar", placeholder="Buscar por descripción o categoría", label_visibility="collapsed")
    tipos = c2.multiselect("Tipo", ["Gasto", "Ingreso"], placeholder="Todos los tipos", label_visibility="collapsed")
    cats = c3.multiselect("Categoría", TODAS_CATEGORIAS, placeholder="Todas las categorías", label_visibility="collapsed")
    medios = c4.multiselect("Medio", MEDIOS, placeholder="Todos los medios", label_visibility="collapsed")

    vista = ctx.d
    if busqueda:
        t = busqueda.strip().lower()
        vista = vista[vista["descripcion"].str.lower().str.contains(t, regex=False)
                      | vista["categoria"].str.lower().str.contains(t, regex=False)]
    if tipos:
        vista = vista[vista["tipo"].isin(tipos)]
    if cats:
        vista = vista[vista["categoria"].isin(cats)]
    if medios:
        vista = vista[vista["medio"].isin(medios)]

    editable = vista[["id"] + COLUMNAS].copy()
    editable["fecha"] = editable["fecha"].dt.date
    editable = editable.reset_index(drop=True)

    st.caption("Edita cualquier celda, agrega filas al final o selecciona filas y pulsa la papelera. "
               "Nada se guarda hasta que pulses **Guardar cambios**.")
    clave = f"editor_{st.session_state.get('editor_ver', 0)}_{hash((busqueda, tuple(tipos), tuple(cats), tuple(medios), ctx.periodo))}"
    editado = st.data_editor(editable, key=clave, num_rows="dynamic", hide_index=True, width="stretch",
                             column_order=COLUMNAS,
                             column_config=_columnas_editor())
    nuevos, actualizados, borrados, errores = an.calcular_cambios(editable, editado)
    hay_cambios = bool(nuevos or actualizados or borrados)
    for e in errores:
        st.error(e, icon=":material/error:")

    b1, b2, b3, b4, info = st.columns([1, 1, 1, 1, 1.6])
    if b1.button("Guardar cambios", type="primary", icon=":material/save:", width="stretch",
                 disabled=not hay_cambios or bool(errores)):
        db.aplicar_cambios(nuevos, actualizados, borrados)
        st.session_state["editor_ver"] = st.session_state.get("editor_ver", 0) + 1
        ui.flash(f"Guardado: {len(nuevos)} nuevos, {len(actualizados)} editados, {len(borrados)} eliminados.")
        st.rerun()
    if b2.button("Descartar", icon=":material/undo:", width="stretch", disabled=not hay_cambios):
        st.session_state["editor_ver"] = st.session_state.get("editor_ver", 0) + 1
        st.rerun()
    exportar = vista[COLUMNAS].copy()
    exportar["fecha"] = exportar["fecha"].dt.strftime("%Y-%m-%d")
    nombre = "movimientos" if not ctx.es_mes else f"movimientos_{ctx.periodo}"
    b3.download_button("Excel", informes.excel_movimientos(vista, ctx.etiqueta, ui.moneda()),
                       file_name=f"{nombre}.xlsx", icon=":material/table_view:", width="stretch",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       disabled=vista.empty, help="Hoja con tus movimientos y un resumen por categoría y medio de pago")
    b4.download_button("CSV", exportar.to_csv(index=False).encode("utf-8-sig"), file_name=f"{nombre}.csv",
                       mime="text/csv", icon=":material/download:", width="stretch", disabled=vista.empty)
    if hay_cambios:
        info.caption(f"Sin guardar: {len(nuevos)} nuevos, {len(actualizados)} editados y {len(borrados)} eliminados")
    else:
        ing, gas, _ = an.totales(vista)
        info.caption(f"{len(vista)} movimientos. Ingresos {ui.fmt(ing)}, gastos {ui.fmt(gas)}")


def _leer_csv(archivo, hoy):
    df = pd.read_csv(archivo, sep=None, engine="python", encoding="utf-8-sig")
    df.columns = [an.normalizar_texto(c).strip() for c in df.columns]
    alias = {"date": "fecha", "importe": "monto", "amount": "monto", "valor": "monto", "concepto": "descripcion",
             "detalle": "descripcion", "description": "descripcion", "type": "tipo", "category": "categoria",
             "medio de pago": "medio", "metodo": "medio", "forma de pago": "medio", "payment": "medio"}
    df = df.rename(columns={c: alias.get(c, c) for c in df.columns})
    if "fecha" not in df or "monto" not in df:
        raise ValueError("El archivo necesita al menos las columnas «fecha» y «monto».")
    montos = pd.to_numeric(df["monto"].astype(str).str.replace(r"[^\d,.\-]", "", regex=True).str.replace(",", "."),
                           errors="coerce")
    filas = []
    for i, r in df.iterrows():
        m = montos[i]
        tipo = str(r.get("tipo", "")).strip().capitalize() if "tipo" in df else ""
        if tipo not in CATEGORIAS:
            tipo = "Ingreso" if ("tipo" not in df and pd.notna(m) and m > 0) else "Gasto"
        desc = "" if pd.isna(r.get("descripcion")) else str(r.get("descripcion", ""))
        cat = str(r.get("categoria", "")).strip() if "categoria" in df and pd.notna(r.get("categoria")) else ""
        if cat not in CATEGORIAS[tipo]:
            cat = an.adivinar_categoria(desc, tipo)
        fecha = pd.to_datetime(r["fecha"], errors="coerce", dayfirst=True)
        medio = an.normalizar_fila({"medio": r.get("medio") if "medio" in df else an.adivinar_medio(desc)})["medio"]
        filas.append({"fecha": None if pd.isna(fecha) else fecha.date(), "tipo": tipo, "categoria": cat,
                      "monto": None if pd.isna(m) else abs(float(m)), "descripcion": desc, "medio": medio})
    return pd.DataFrame(filas, columns=COLUMNAS)


def _importar(ctx):
    st.markdown("Importa un CSV exportado de esta app o de tu banco. Columnas mínimas: **fecha** y **monto**. "
                "Si no hay columna *tipo*, los montos negativos se toman como gastos y los positivos como ingresos.")
    archivo = st.file_uploader("Archivo CSV", type=["csv"], label_visibility="collapsed")
    if not archivo:
        return
    try:
        vista = _leer_csv(archivo, ctx.hoy)
    except Exception as e:
        st.error(f"No se pudo leer el archivo: {e}")
        return
    editado = st.data_editor(vista, hide_index=True, width="stretch", num_rows="dynamic",
                             column_config=_columnas_editor(), key=f"imp_{archivo.file_id}")
    validas, errores = [], []
    for i, r in enumerate(editado.to_dict("records"), start=1):
        f = an.normalizar_fila(r)
        err = an.validar_fila(f)
        (errores.append(f"Fila {i}: {err}") if err else validas.append(f))
    if errores:
        st.warning(f"{len(errores)} fila(s) con problemas no se importarán. Primera: {errores[0]}")
    if st.button(f"Importar {len(validas)} movimiento(s)", type="primary", icon=":material/upload:", disabled=not validas):
        db.agregar_movimientos(validas)
        st.session_state["editor_ver"] = st.session_state.get("editor_ver", 0) + 1
        ui.flash(f"{len(validas)} movimiento(s) importados.")
        st.rerun()


def render(ctx):
    ui.encabezado("Movimientos", "Registra, corrige e importa tus ingresos y gastos." if not ui._seccion["activa"] else None)
    t1, t2, t3, t4 = st.tabs([":material/table: Ver y editar", ":material/bolt: Anotar varios a la vez",
                              ":material/edit: Formulario", ":material/upload: Importar de tu banco"])
    with t1:
        _historial(ctx)
    with t2:
        _registro_rapido(ctx)
    with t3:
        if ui.formulario_movimiento("pag"):
            st.rerun()
    with t4:
        _importar(ctx)
