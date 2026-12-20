"""Planificador Inteligente de Gastos — punto de entrada.

Ejecuta:  python -m streamlit run app.py   (o doble clic en iniciar.bat)
Sin internet:  define PLANIFICADOR_MODO=local para usar la base local finanzas.db.
"""
from datetime import date
from pathlib import Path

import streamlit as st

from planificador import analisis as an
from planificador import cuenta, db, ui
from planificador.config import PAISES, TODO
from planificador.paginas import grupos

st.set_page_config(page_title="Gastos: control de gastos", page_icon=str(Path(__file__).with_name("assets") / "icono.png"), layout="wide",
                   initial_sidebar_state="auto")
ui.aplicar_estilos()

# --- Cuenta: en internet cada usuario entra con su correo ---------------------------------
if cuenta.modo() == "nube":
    if not cuenta.usuario():
        cuenta.pantalla_acceso()
    from planificador import db_nube
    db.usar(db_nube)

# --- Estado inicial -------------------------------------------------------------------
def _fallo(e):
    """Error al leer datos o al dibujar una página: mensaje claro y botón para reintentar."""
    if ui.mostrar_fallo(e):
        db.limpiar_cache()
        if ui.es_error_de_sesion(e):
            cuenta.cerrar_sesion()
        st.rerun()
    st.stop()


hoy = date.today()
try:
    db.init_db()
    config = db.obtener_ajustes()
except Exception as e:  # sin conexión, sesión vencida, base dañada…
    _fallo(e)
st.session_state["moneda"] = config["moneda"] or PAISES.get(config["pais"], PAISES["OT"])["moneda"]
if "api_key" not in st.session_state:
    st.session_state["api_key"] = config["api_key"]

# Automatizaciones: una vez por sesión, al abrir la app
def _automatizaciones():
    if config["auto_fijos"] == "1":
        registrados = db.registrar_fijos_pendientes(hoy)
        if registrados:
            ui.flash(f"Registré tus fijos del mes: {', '.join(registrados)}.", ":material/event_repeat:")
    if config["alertas"] == "1":
        df_ini = db.obtener_movimientos()
        pres = db.obtener_presupuestos()
        if pres and not df_ini.empty:
            est = an.estado_presupuestos(df_ini[df_ini["mes"] == hoy.strftime("%Y-%m")], pres)
            pasadas = list(est[est["pct"] > 1]["categoria"])
            if pasadas:
                ui.flash(f"Este mes te pasaste del presupuesto en {an.enumerar(pasadas)}.", ":material/warning:")


if not st.session_state.get("inicio_hecho"):
    try:
        _automatizaciones()
    except Exception as e:
        _fallo(e)
    st.session_state["inicio_hecho"] = True

ui.mostrar_flash()
try:
    df = db.obtener_movimientos()
    presupuestos_, metas_ = db.obtener_presupuestos(), db.obtener_metas()
except Exception as e:
    _fallo(e)

# --- Barra lateral --------------------------------------------------------------------
ASSETS = Path(__file__).with_name("assets")
st.logo(str(ASSETS / "logo.png"), icon_image=str(ASSETS / "icono.png"), size="large")

with st.sidebar:
    if st.button("Registrar movimiento", type="primary", icon=":material/add:", width="stretch"):
        ui.dialogo_registro()
    mes_actual = hoy.strftime("%Y-%m")
    meses = sorted(set(df["mes"].dropna()) | {mes_actual}, reverse=True)
    periodo = st.selectbox("Mes que estás viendo", meses + [TODO], format_func=lambda p: p if p == TODO else an.etiqueta_mes(p),
                           key="periodo")

if periodo == TODO:
    d_periodo, d_prev, etiqueta = df, None, TODO
else:
    d_periodo = df[df["mes"] == periodo]
    d_prev = df[df["mes"] == an.mes_anterior(periodo)]
    etiqueta = an.etiqueta_mes(periodo)

ctx = ui.Contexto(df=df, d=d_periodo, d_prev=d_prev, periodo=periodo, etiqueta=etiqueta, hoy=hoy, ajustes=config,
                  presupuestos=presupuestos_, metas=metas_)


def pagina(clave, default=False):
    titulo, icono, _, _ = grupos.GRUPOS[clave]
    return st.Page(lambda: grupos.render(clave, ctx), title=titulo, icon=icono, url_path=clave, default=default)


ctx.paginas = {clave: pagina(clave, default=(clave == "inicio")) for clave in grupos.GRUPOS}
p = ctx.paginas
navegacion = st.navigation([p["inicio"], p["movimientos"], p["plan"], p["compras"], p["asistente"], p["ajustes"]])

with st.sidebar:
    pais = PAISES.get(config["pais"], PAISES["OT"])
    lugar = f"{config['ciudad']}, {pais['nombre']}" if config["ciudad"] else pais["nombre"]
    st.caption(f":material/location_on: {lugar}, {st.session_state['moneda']}  \n"
               f":material/smart_toy: IA {'activa' if st.session_state.get('api_key') else 'sin configurar'}")
    if cuenta.usuario():
        st.html(f"<span style='color:#5E6B7D;font-size:.85rem'>Sesión de {ui.esc(cuenta.usuario()['email'])}</span>")
        if st.button("Cerrar sesión", icon=":material/logout:", type="tertiary"):
            cuenta.cerrar_sesion()
            st.rerun()

try:
    navegacion.run()
except Exception as e:
    _fallo(e)
