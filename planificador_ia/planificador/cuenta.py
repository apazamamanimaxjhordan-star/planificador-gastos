"""Cuentas de usuario para la versión en internet (Supabase Auth).

La clave «publishable» es pública por diseño: la seguridad la ponen las políticas RLS,
que solo dejan a cada usuario ver sus propias filas.
Para usar la app sin internet (base local), define PLANIFICADOR_MODO=local.
"""
import os
from pathlib import Path

import streamlit as st

LOGO = Path(__file__).resolve().parents[1] / "assets" / "logo.svg"

URL_POR_DEFECTO = "https://syauzsviyrawqicrcmwl.supabase.co"
CLAVE_POR_DEFECTO = "sb_publishable_7UXgOPXOyFrAn31MmXvsJQ_E2UOZyiF"


def _secreto(nombre, defecto):
    try:
        if nombre in st.secrets:
            return st.secrets[nombre]
    except Exception:  # sin secrets.toml
        pass
    return os.environ.get(nombre, defecto)


def modo():
    return "local" if os.environ.get("PLANIFICADOR_MODO", "").lower() == "local" else "nube"


def _cliente():
    from supabase import create_client
    return create_client(_secreto("SUPABASE_URL", URL_POR_DEFECTO), _secreto("SUPABASE_KEY", CLAVE_POR_DEFECTO))


def usuario():
    return st.session_state.get("usuario")


def cerrar_sesion():
    try:
        st.session_state["sb"].auth.sign_out()
    except Exception:
        pass
    for k in list(st.session_state):
        del st.session_state[k]


def _entrar(cliente, sesion):
    st.session_state["sb"] = cliente
    st.session_state["usuario"] = {"id": sesion.user.id, "email": sesion.user.email}
    st.rerun()


def _mensaje_error(e):
    texto = str(e)
    if "Invalid login" in texto:
        return "Correo o contraseña incorrectos."
    if "Email not confirmed" in texto:
        return "Aún no confirmas tu correo. Revisa tu bandeja (y la carpeta de spam)."
    if "already registered" in texto:
        return "Ese correo ya tiene una cuenta. Inicia sesión."
    if "rate limit" in texto.lower():
        return "Demasiados intentos seguidos. Espera unos minutos y vuelve a probar."
    if "Password should" in texto:
        return "La contraseña debe tener al menos 6 caracteres."
    return f"No se pudo completar: {texto}"


ESTILO_ACCESO = """
<style>
[data-testid="stMain"] .block-container{padding-top:2.4rem!important;}
.acc-h1{font-size:clamp(2.2rem,4.4vw,3.6rem);line-height:1.05;font-weight:700;color:var(--marino);
  margin:1.2rem 0 1rem;letter-spacing:-.03em;max-width:17ch;animation:subir .7s ease-out .2s both;}
.acc-h1 span{background:var(--degradado);-webkit-background-clip:text;background-clip:text;color:transparent;}
.acc-lead{color:var(--gris);font-size:1.08rem;line-height:1.55;max-width:46ch;margin-bottom:1.8rem;}
.acc-lista{list-style:none;padding:0;margin:0 0 2rem;max-width:56ch;}
.acc-lista li{display:grid;grid-template-columns:11rem 1fr;gap:1rem;padding:.7rem 0;border-top:1px solid var(--linea);margin:0;}
.acc-lista li b{color:var(--tinta);font-stretch:110%;}
.acc-lista li span{color:var(--gris);font-size:.95rem;}
.acc-tablero{background:var(--degradado);color:#E9F2F3;border-radius:14px;padding:.9rem 0 .8rem;overflow:hidden;}
.acc-tablero h3{color:#E9ECF4;font-size:.98rem;font-stretch:110%;margin:0 1.1rem .6rem;padding:0;}
.acc-tablero h3 small{color:#AEB6D6;font-weight:400;font-stretch:100%;}
.acc-cinta{display:flex;width:max-content;animation:correr 48s linear infinite;}
.acc-tablero:hover .acc-cinta{animation-play-state:paused;}
.acc-precio{white-space:nowrap;padding:0 1.4rem;border-right:1px solid rgba(233,236,244,.18);font-size:.95rem;}
.acc-precio b{color:#F3C98B;margin-left:.35rem;}
.acc-form-t{font-size:1.35rem;font-weight:700;color:var(--marino);margin:.2rem 0 .2rem;}
@keyframes subir{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
@keyframes correr{from{transform:translateX(0)}to{transform:translateX(-50%)}}
@media (max-width:640px){
  .acc-lista li{grid-template-columns:1fr;gap:.1rem}
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]{flex-direction:column-reverse}
  }
@media (prefers-reduced-motion: reduce){.acc-cinta{animation:none!important;flex-wrap:wrap;width:auto;row-gap:.5rem} .acc-cinta .acc-precio:nth-child(n+11){display:none}}
</style>
"""

FUNCIONES = [
    ("Compras inteligentes", "Compara tu lista en 9 tiendas online del Perú, con foto y enlace de cada producto."),
    ("Mercados de Juliaca", "Precios del día de los mercados y la ruta más corta entre los que elijas."),
    ("Presupuestos y metas", "Un límite por categoría, cuánto puedes gastar hoy y metas con fecha."),
    ("Registro rápido", "Escribe «taxi 12 ayer» y queda anotado. Tus pagos fijos se registran solos."),
]
LOGO_COMPLETO = Path(__file__).resolve().parents[1] / "assets" / "logo-completo.png"


def _formulario():
    st.markdown("<div class='acc-form-t'>Entra a tu cuenta</div>", unsafe_allow_html=True)
    st.caption("¿Primera vez? Crea tu cuenta gratis, toma un minuto.")
    entrar, crear = st.tabs([":material/login: Ingresar", ":material/person_add: Crear cuenta"])
    with entrar:
        with st.form("form_ingreso", border=False):
            correo = st.text_input("Correo", autocomplete="email", placeholder="tu@correo.com")
            clave = st.text_input("Contraseña", type="password", autocomplete="current-password")
            if st.form_submit_button("Ingresar", type="primary", width="stretch", icon=":material/arrow_forward:"):
                try:
                    c = _cliente()
                    r = c.auth.sign_in_with_password({"email": correo.strip(), "password": clave})
                    _entrar(c, r)
                except Exception as e:
                    st.error(_mensaje_error(e))
    with crear:
        with st.form("form_registro", border=False):
            correo = st.text_input("Correo", key="reg_correo", autocomplete="email", placeholder="tu@correo.com")
            clave = st.text_input("Contraseña (mínimo 6 caracteres)", type="password", key="reg_clave",
                                  autocomplete="new-password")
            clave2 = st.text_input("Repite la contraseña", type="password", key="reg_clave2",
                                   autocomplete="new-password")
            if st.form_submit_button("Crear cuenta", type="primary", width="stretch", icon=":material/person_add:"):
                if clave != clave2:
                    st.error("Las contraseñas no coinciden.")
                else:
                    try:
                        c = _cliente()
                        r = c.auth.sign_up({"email": correo.strip(), "password": clave})
                        if r.session:
                            _entrar(c, r)
                        st.success("¡Listo! Te enviamos un correo para confirmar tu cuenta. Confírmala y luego ingresa.")
                    except Exception as e:
                        st.error(_mensaje_error(e))
    st.caption(":material/lock: Solo tú ves tus datos. Las contraseñas las protege Supabase Auth.")


def _precios_juliaca():
    """Tira con precios reales del día; se carga al final para no demorar el ingreso."""
    from .paginas.juliaca import _sisap
    datos = _sisap()
    if datos.get("error") or not datos.get("filas"):
        return
    elegidos = ["Papa Canchan", "Arroz", "Carne de Pollo", "Tomate", "Cebolla", "Azúcar Blanca", "Limon",
                "Zanahoria", "Manzana Delicia", "Carne Fresca de Vacuno"]
    filas = [next(f for f in datos["filas"] if f["producto"].startswith(n))
             for n in elegidos if any(f["producto"].startswith(n) for f in datos["filas"])]
    vistos, precios = set(), []
    for f in filas:
        if f["producto"] in vistos or not f["minorista"]:
            continue
        vistos.add(f["producto"])
        nombre = f["producto"].replace(" Nacional (Granel)", "").replace("Carne de ", "").replace("Carne Fresca de ", "")
        precios.append(f"<span class='acc-precio'>{nombre}<b>S/ {f['minorista']:.2f}</b> el kilo</span>")
    cinta = "".join(precios)
    fecha = f" <small>al {datos['fecha']}, boletín SISAP Puno</small>" if datos.get("fecha") else ""
    st.markdown(f"<div class='acc-tablero'><h3>Hoy en los mercados de Juliaca{fecha}</h3>"
                f"<div class='acc-cinta'>{cinta}{cinta}</div></div>", unsafe_allow_html=True)


def pantalla_acceso():
    """Pantalla de bienvenida con ingreso / registro. Detiene la página hasta que el usuario entra."""
    st.markdown(ESTILO_ACCESO, unsafe_allow_html=True)
    izq, _, der = st.columns([1.3, .1, .8])
    with der:  # el formulario se dibuja primero: es lo que importa
        st.write("")
        with st.container(border=True):
            _formulario()
    with izq:
        st.image(str(LOGO_COMPLETO), width=170)
        lista = "".join(f"<li><b>{t}</b><span>{d}</span></li>" for t, d in FUNCIONES)
        st.markdown(
            "<div class='acc-h1'>Tu dinero,<br><span>ordenado</span><br>mes a mes.</div>"
            "<div class='acc-lead'>Anota lo que gastas, ponle un límite a cada cosa y compra donde te rinde más. "
            "Desde el celular o la computadora, siempre con los mismos datos.</div>"
            f"<ul class='acc-lista'>{lista}</ul>", unsafe_allow_html=True)
        _precios_juliaca()
    st.stop()
