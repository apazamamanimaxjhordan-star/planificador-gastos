import json

import streamlit as st

from .. import db
from .. import ia
from .. import precios
from .. import ui
from ..config import DB_PATH, MODELO_CLAUDE, PAISES


@st.dialog("Borrar todos los datos")
def _dialogo_borrar():
    st.write("Se eliminarán **todos** tus movimientos, presupuestos, metas, fijos, lista de compras e historial de "
             "precios. Esta acción no se puede deshacer. Te recomiendo descargar una copia antes.")
    texto = st.text_input("Escribe BORRAR para confirmar")
    c1, c2 = st.columns(2)
    if c1.button("Cancelar", width="stretch"):
        st.rerun()
    if c2.button("Borrar todo", type="primary", width="stretch", disabled=texto.strip().upper() != "BORRAR"):
        db.borrar_todo()
        st.session_state["editor_ver"] = st.session_state.get("editor_ver", 0) + 1
        ui.flash("Datos borrados.", "")
        st.rerun()


@st.dialog("Cargar datos de ejemplo")
def _dialogo_ejemplo():
    st.write("Se **reemplazarán** tus movimientos, presupuestos, metas, fijos y lista de compras por datos de ejemplo. "
             "Esta acción no se puede deshacer.")
    c1, c2 = st.columns(2)
    if c1.button("Cancelar", width="stretch"):
        st.rerun()
    if c2.button("Sí, reemplazar", type="primary", width="stretch"):
        db.cargar_datos_ejemplo()
        st.session_state["editor_ver"] = st.session_state.get("editor_ver", 0) + 1
        ui.flash("Datos de ejemplo cargados.")
        st.rerun()


def render(ctx):
    ui.encabezado("Ajustes", "Personaliza la app, tu ubicación y la IA.")
    a = ctx.ajustes
    izq, der = st.columns(2)

    with ui.hoja(izq):
        ui.titulo_tarjeta("Ubicación y moneda")
        st.caption("Se usan para elegir las tiendas del comparador y para buscar precios en tu ciudad.")
        st.session_state.setdefault("aj_pais", a["pais"] if a["pais"] in PAISES else "PE")
        st.session_state.setdefault("aj_ciudad", a["ciudad"])
        if "ubic_detectada" in st.session_state:
            det = st.session_state.pop("ubic_detectada")
            st.session_state["aj_pais"] = det["pais"] if det["pais"] in PAISES else "OT"
            st.session_state["aj_ciudad"] = det["ciudad"]
        pais = st.selectbox("País", list(PAISES),
                            format_func=lambda c: PAISES[c]["nombre"] + (f" ({len(PAISES[c]['tiendas'])} tiendas)"
                                                                         if PAISES[c]["tiendas"] else ""),
                            key="aj_pais")
        ciudad = st.text_input("Ciudad", placeholder="Ej. Lima, Arequipa, Bogotá…", key="aj_ciudad")
        moneda = st.text_input("Símbolo de moneda", value=a["moneda"] or PAISES[pais]["moneda"], max_chars=4,
                               help=f"Por defecto para {PAISES[pais]['nombre']}: {PAISES[pais]['moneda']}")
        nombre = st.text_input("Tu nombre (opcional)", value=a["nombre"], placeholder="Para saludarte en el inicio")
        c1, c2 = st.columns(2)
        if c1.button("Guardar", type="primary", icon=":material/save:", width="stretch", key="guardar_ubic"):
            db.guardar_ajustes(pais=pais, ciudad=ciudad.strip(), moneda=moneda.strip(), nombre=nombre.strip())
            st.session_state.pop("compras_res", None)
            ui.flash("Ajustes guardados.")
            st.rerun()
        if db.en_nube():
            # En internet la IP sería la del servidor, no la tuya: se ofrece un atajo a Juliaca.
            if c2.button("Estoy en Juliaca", icon=":material/my_location:", width="stretch"):
                st.session_state["ubic_detectada"] = {"pais": "PE", "ciudad": "Juliaca"}
                st.rerun()
        else:
            if c2.button("Detectar mi ubicación", icon=":material/my_location:", width="stretch",
                         help="Consulta ipapi.co con tu dirección IP para estimar país y ciudad."):
                try:
                    st.session_state["ubic_detectada"] = precios.detectar_ubicacion()
                    st.rerun()
                except Exception as e:
                    st.error(f"No se pudo detectar: {e}")
            st.caption("«Detectar» envía tu dirección IP a ipapi.co. Revisa el resultado y pulsa Guardar.")
        tiendas = PAISES[pais]["tiendas"]
        if tiendas:
            st.markdown("Tiendas del comparador: " + " ".join(ui.chip(t) for t, _ in tiendas), unsafe_allow_html=True)
        else:
            st.info("Para este país no hay tiendas con catálogo directo; el comparador usará la búsqueda con IA.",
                    icon=":material/info:")

    with ui.hoja(der):
        ui.titulo_tarjeta("Inteligencia artificial (Claude)")
        st.caption("Claude habilita el chat, los informes, la lista sugerida, la lectura de movimientos y la búsqueda "
                   "de precios en internet.")
        if ia.clave_entorno():
            st.success(f"Clave de entorno activa (pasarela: `{ia.base_url()}` · límite: {ia.tiempo_limite_ms() // 1000} s).",
                       icon=":material/check_circle:")
        elif ia.modo_simulado():
            st.info("Modo simulado activo (`RAIZ_MOCK_AI=true`). Pega una clave abajo si deseas probar Claude.",
                    icon=":material/info:")
        clave = st.text_input(
            "API Key de Claude (opcional)" if ia.clave_entorno() else "API Key de Claude",
            type="password",
            value=ctx.api_key,
            placeholder="Usando clave configurada en .env / secrets" if ia.clave_entorno() else "sk-ant-...",
        )
        recordar = st.checkbox("Recordar en mi cuenta" if db.en_nube() else "Recordar en este equipo", value=bool(a["api_key"]),
                               help="Se guarda sin cifrar en tu base de datos (solo tu cuenta puede leerla). "
                                    "Si no la recuerdas, deberás pegarla en cada sesión.")
        modelo_guardado = "" if (a["modelo"] or "").lower().startswith("gemini") else a["modelo"]
        modelo = st.text_input("Modelo", value=modelo_guardado, placeholder=MODELO_CLAUDE)
        if st.button("Guardar IA", type="primary", icon=":material/save:"):
            st.session_state["api_key"] = clave.strip()
            db.guardar_ajustes(api_key=clave.strip() if recordar else "", modelo=modelo.strip())
            ui.flash("Ajustes de IA guardados.")
            st.rerun()
        st.caption("Con IA, solo se envía un resumen de tus totales y lo que preguntes; nunca la base de datos.")

    izq2, der2 = st.columns(2)
    with ui.hoja(izq2):
        ui.titulo_tarjeta("Automatización")
        auto = st.toggle("Registrar gastos e ingresos fijos automáticamente", value=a["auto_fijos"] == "1",
                         help="Al abrir la app se anotan los fijos cuyo día ya llegó este mes.")
        alertas = st.toggle("Avisarme al abrir si me paso de un presupuesto", value=a["alertas"] == "1")
        if (auto, alertas) != (a["auto_fijos"] == "1", a["alertas"] == "1"):
            db.guardar_ajustes(auto_fijos="1" if auto else "0", alertas="1" if alertas else "0")
            ui.flash("Automatización actualizada.")
            st.rerun()
        ui.enlace(ctx, "fijos", label="Configurar gastos fijos", icon=":material/event_repeat:")

    with ui.hoja(der2):
        ui.titulo_tarjeta("Tus datos")
        c1, c2 = st.columns(2)
        if db.en_nube():
            st.caption("Tus datos están en la nube (Supabase) y solo tu cuenta puede verlos.")
            if c1.button("Preparar copia", icon=":material/backup:", width="stretch"):
                st.session_state["respaldo"] = json.dumps(db.exportar(), ensure_ascii=False, default=str, indent=1)
            if st.session_state.get("respaldo"):
                st.download_button("Descargar copia (JSON)", st.session_state["respaldo"].encode("utf-8"),
                                   file_name="finanzas_respaldo.json", mime="application/json", icon=":material/download:")
        else:
            st.caption(f"Todo se guarda en tu equipo, en `{DB_PATH.name}`.")
            if DB_PATH.exists():
                c1.download_button("Copia de seguridad", DB_PATH.read_bytes(), file_name="finanzas_respaldo.db",
                                   mime="application/octet-stream", icon=":material/backup:", width="stretch")
        if c2.button("Datos de ejemplo", icon=":material/bolt:", width="stretch"):
            if ctx.df.empty:
                db.cargar_datos_ejemplo()
                ui.flash("Datos de ejemplo cargados.")
                st.rerun()
            else:
                _dialogo_ejemplo()
        if st.button("Borrar todos los datos", icon=":material/delete_forever:", type="tertiary"):
            _dialogo_borrar()
        if not db.en_nube():
            st.caption("Para restaurar una copia, cierra la app y reemplaza finanzas.db por tu archivo de respaldo.")
