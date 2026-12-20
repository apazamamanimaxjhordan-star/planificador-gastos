"""Componentes visuales compartidos (Streamlit)."""
import html
from dataclasses import dataclass, field
from datetime import date

import altair as alt
import pandas as pd
import streamlit as st

from . import analisis as an
from . import db
from . import ia
from .config import (CATEGORIAS, COLOR_AHORRO, COLOR_AMBAR, COLOR_ANIL, COLOR_GASTO, COLOR_HUESO,
                     COLOR_INGRESO, DIAS_SEMANA, MEDIO_DEFECTO, MEDIOS)

# Identidad «Gastos»: los colores del logo (marino, petróleo, esmeralda y oro) sobre un fondo claro.
# El gesto propio es el degradado marino-esmeralda del logo, en la cifra principal y la marca del menú.
CSS = """
<style>
:root{--anil:#182448;--marino:#182448;--petroleo:#0E6C74;--esmeralda:#00A884;--fucsia:#D64550;--totora:#00896C;
  --ichu:#D7A25A;--oro:#D7A25A;--lago:#0E6C74;--cal:#F4F7F8;
  --tinta:#182448;--gris:#5E6B7D;--linea:#E1E8EC;--fondo:#F4F7F8;--suave:#EAF0F2;
  --degradado:linear-gradient(120deg,#182448 0%,#0E6C74 55%,#00A884 100%)}
html, body, [class*="css"]{font-variant-numeric: tabular-nums;}
.block-container{padding-top:2.2rem;padding-bottom:4rem;max-width:820px;}
@media (max-width:640px){.block-container{padding-left:.9rem!important;padding-right:.9rem!important;padding-top:1.2rem;}}
html{font-size:16.5px;}
h1,h2,h3,h4,h5{letter-spacing:-.015em;color:var(--tinta);}
h4{font-weight:700;font-size:1.15rem!important;}
h5{font-weight:650;font-size:1.02rem!important;color:var(--tinta);}
p, li{line-height:1.55;}

/* Encabezado: título grande y una línea que dice qué hay aquí */
.enc,.enc .enc-titulo,.enc-sub{text-align:center!important;}
.enc{margin:0 0 1.4rem;}
.enc .enc-titulo{font-size:clamp(1.7rem,3vw,2.2rem)!important;font-weight:700;line-height:1.1!important;
  letter-spacing:-.02em;color:var(--tinta);margin:0!important;padding:0!important;}
.enc .enc-titulo [data-testid="stHeaderActionElements"]{display:none;}
.enc-sub{color:var(--gris);font-size:1rem;max-width:62ch;margin:.35rem auto 0;}
.enc-sub b{color:var(--tinta);font-weight:600;}
.sec-sub{color:var(--gris);font-size:.95rem;margin:-.2rem auto 1rem;max-width:68ch;text-align:center;}

/* Cifra principal de Inicio */
.hero-et{color:var(--gris);font-size:1rem;margin-bottom:.1rem;}
.hero-cifra{font-size:clamp(2.5rem,6.5vw,3.8rem);font-weight:700;letter-spacing:-.03em;line-height:1.05;
  background:var(--degradado);-webkit-background-clip:text;background-clip:text;color:transparent;animation:subir .8s cubic-bezier(.2,.75,.15,1) both;}
.hero-cifra.neg{background:none;color:var(--fucsia);}
.hero-nota{color:var(--gris);font-size:1rem;margin:.55rem 0 1rem;}
.hero-nota b{color:var(--tinta);}
.resumen3{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.4rem 1.5rem;margin-top:.4rem;}
.resumen3 div{font-size:.92rem;color:var(--gris);}
.resumen3 b{display:block;font-size:clamp(1.05rem,1.6vw,1.25rem);color:var(--tinta);font-weight:700;letter-spacing:-.01em;white-space:nowrap;}
.resumen3 .ing b{color:var(--totora);} .resumen3 .gas b{color:var(--fucsia);}
@media (max-width:640px){.st-key-hoja-principal [data-testid="stHorizontalBlock"]{gap:.4rem!important;}
  .resumen3{gap:.4rem .8rem;}}

/* Métricas: sin caja, número claro */
[data-testid="stMetric"]{padding:.1rem 0;background:transparent;}
[data-testid="stMetricLabel"] p{font-size:.9rem;color:var(--gris);}
[data-testid="stMetricValue"]{font-weight:700;letter-spacing:-.02em;color:var(--tinta);font-size:clamp(1.3rem,2.1vw,1.75rem)!important;}
[data-testid="stMetricValue"] div{overflow:visible!important;text-overflow:clip!important;}
[data-testid="stMetricDelta"]{background:none!important;padding:0!important;font-size:.8rem!important;font-weight:600;}

/* Tarjetas: superficie blanca con sombra en capas teñida de marino; encabezado arriba y enlace como pie */
[class*="st-key-hoja"]{--px:1.4rem;--py:1.2rem;background:#fff;border:1px solid #E3E9EE!important;border-radius:14px!important;
  padding:var(--py) var(--px)!important;box-shadow:0 1px 2px rgba(24,36,72,.04),0 4px 14px -6px rgba(24,36,72,.08);}
@media (max-width:640px){[class*="st-key-hoja"]{--px:1rem;--py:.95rem;}}
[class*="st-key-hoja"] [data-testid="stVegaLiteChart"] svg{background:transparent!important;}
/* El título de la tarjeta es su encabezado: separado del contenido por una línea de borde a borde.
   Streamlit fija el ancho de sus envoltorios, así que el estilo va en el elemento interno, con márgenes negativos. */
[class*="st-key-hoja"] > .stElementContainer:first-child h5{display:block;margin:calc(var(--py) * -1) calc(var(--px) * -1) 0!important;
  padding:.95rem var(--px) .85rem!important;border-bottom:1px solid #EDF1F4;font-size:1.02rem!important;font-weight:650;line-height:1.3;text-align:center;}
/* El enlace al final es el pie: alineado abajo, con línea arriba */
[class*="st-key-hoja"] > .stElementContainer:first-child:has(h5){margin-bottom:.4rem;}
[class*="st-key-hoja"] > .stElementContainer:has([data-testid="stPageLink"]):last-child{margin-top:auto;width:100%!important;}
[class*="st-key-hoja"] > .stElementContainer:last-child [data-testid="stPageLink"]{margin:0 calc(var(--px) * -1) calc(var(--py) * -1);
  width:auto!important;padding:.4rem calc(var(--px) - .5rem);border-top:1px solid #EDF1F4;background:#FAFBFC;border-radius:0 0 14px 14px;}
[class*="st-key-hoja"] [data-testid="stPageLink"] a{padding:.35rem .5rem;justify-content:center;}
[class*="st-key-hoja"] [data-testid="stPageLink"] a span{color:var(--petroleo)!important;font-weight:600;font-size:.88rem;}
[class*="st-key-hoja"] [data-testid="stPageLink"] a:hover{background:#E3F2F0;}
[data-testid="stExpander"] details{border-radius:12px!important;background:#fff;border-color:#E3E9EE!important;}

/* Lista de avisos: un punto de color y una línea por aviso, sin cajas apiladas */
.avisos{display:flex;flex-direction:column;}
.aviso{display:grid;grid-template-columns:auto 1fr;gap:.7rem;align-items:start;padding:.65rem 0;border-bottom:1px solid #EDF1F4;
  font-size:.93rem;line-height:1.45;color:var(--tinta);}
.aviso:first-child{padding-top:.2rem;} .aviso:last-child{border-bottom:none;}
.aviso i{width:28px;height:28px;border-radius:8px;display:flex;align-items:center;justify-content:center;font-style:normal;
  font-family:"Material Symbols Rounded";font-size:18px;line-height:1;}
.aviso.error i{background:#FBE6E8;color:var(--fucsia);} .aviso.warning i{background:#F8EEDD;color:#A8752E;}
.aviso.ok i{background:#E0F4EE;color:var(--totora);} .aviso.info i{background:#E3F2F0;color:var(--petroleo);}
.aviso b{font-weight:650;}
.metas-total{display:flex;align-items:baseline;flex-wrap:wrap;gap:.2rem .5rem;color:var(--gris);font-size:.92rem;
  padding:.75rem .9rem;background:#F1F8F7;border-radius:10px;margin-bottom:.3rem;}
.metas-total b{font-size:1.35rem;font-weight:700;color:var(--petroleo);letter-spacing:-.01em;}
.metas-total span{margin-left:auto;font-weight:700;color:var(--petroleo);}

/* Tarjetas de producto (Compras): foto, tienda, nombre, precio y enlace, todas del mismo alto */
.prods{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:.8rem;margin:.4rem 0 .2rem;}
.prod{position:relative;display:flex;flex-direction:column;align-items:center;text-align:center;gap:.25rem;
  border:1px solid #E3E9EE;border-radius:14px;padding:.9rem .8rem .8rem;background:#fff;
  box-shadow:0 1px 2px rgba(24,36,72,.04);transition:box-shadow .2s,transform .2s;}
.prod:hover{box-shadow:0 10px 24px -12px rgba(24,36,72,.25);transform:translateY(-2px);}
.prod.mejor{border:1.5px solid var(--esmeralda);box-shadow:0 0 0 3px rgba(0,168,132,.10);}
.prod-marca{position:absolute;top:.5rem;left:.5rem;font-size:.72rem;font-weight:600;color:#fff;background:var(--esmeralda);
  padding:1px 8px;border-radius:99px;}
.prod-foto{width:100%;height:120px;display:flex;align-items:center;justify-content:center;}
.prod-foto img{max-width:100%;max-height:120px;object-fit:contain;}
.prod-sin-foto{color:var(--gris);font-size:.8rem;}
.prod-tienda{font-size:.78rem;font-weight:600;color:var(--petroleo);margin-top:.3rem;}
.prod-nombre{font-size:.86rem;color:var(--tinta);line-height:1.3;height:2.6em;overflow:hidden;
  display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;}
.prod-precio{font-size:1.15rem;font-weight:700;color:var(--tinta);margin-top:auto;}
.prod-precio s{display:block;font-size:.78rem;font-weight:400;color:var(--gris);line-height:1.1;}
.prod-enlace{display:block;width:100%;margin-top:.35rem;padding:.4rem 0;border-radius:10px;font-size:.85rem;font-weight:600;
  text-decoration:none!important;color:var(--petroleo)!important;background:#E3F2F0;}
.prod-enlace:hover{background:var(--petroleo);color:#fff!important;}
@media (max-width:640px){.prods{grid-template-columns:repeat(2,minmax(0,1fr));}.prod-foto{height:90px}.prod-foto img{max-height:90px}}

/* Diseño simple de una columna: si una fila tiene tarjetas lado a lado, van una debajo de otra
   (las filas pequeñas dentro de una tarjeta, como tres cifras, se quedan en línea) */
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [class*="st-key-hoja"]){flex-direction:column;gap:1rem!important;}
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [class*="st-key-hoja"]) > [data-testid="stColumn"]{width:100%!important;flex:1 1 auto!important;min-width:100%;}
/* Filas de tarjetas: las dos de cada fila miden lo mismo y sus pies quedan alineados abajo */
[class*="st-key-fila"] [data-testid="stColumn"] > div,
[class*="st-key-fila"] [data-testid="stColumn"] > div > div{height:100%;}
[class*="st-key-fila"] [class*="st-key-hoja"]{height:100%;}

/* Tarjeta principal: el degradado del logo como fondo, cifras en blanco */
.st-key-hoja-principal{background:var(--degradado)!important;border:none!important;color:#fff;
  box-shadow:0 12px 32px -14px rgba(14,108,116,.55)!important;--py:1.6rem;--px:1.8rem;position:relative;overflow:hidden;}
.st-key-hoja-principal::after{content:"";position:absolute;right:-90px;top:-120px;width:340px;height:340px;border-radius:50%;
  background:radial-gradient(circle,rgba(255,255,255,.10),rgba(255,255,255,0) 70%);pointer-events:none;}
.st-key-hoja-principal .hero-et,.st-key-hoja-principal .hero-cifra,.st-key-hoja-principal .hero-nota{text-align:center!important;}
.st-key-hoja-principal .resumen3{max-width:480px;margin:.2rem auto .9rem;}
.st-key-hoja-principal .pb{max-width:480px;margin-left:auto;margin-right:auto;text-align:left;}
.st-key-hoja-principal .hero-et{color:rgba(255,255,255,.78);}
.st-key-hoja-principal .hero-cifra{background:none;color:#fff;}
.st-key-hoja-principal .hero-cifra.neg{color:#FFC2C6;}
.st-key-hoja-principal .hero-nota{color:rgba(255,255,255,.82);}
.st-key-hoja-principal .hero-nota b{color:#fff;}
.st-key-hoja-principal .pb-top span{color:rgba(255,255,255,.85)!important;}
.st-key-hoja-principal .pb-track{background:rgba(255,255,255,.18);}
.st-key-hoja-principal .chip{background:rgba(255,255,255,.16);color:#fff;}
.resumen3 div{text-align:center;padding:.75rem .9rem;background:rgba(255,255,255,.10);border:1px solid rgba(255,255,255,.14);
  border-radius:12px;color:rgba(255,255,255,.78);}
.resumen3 b{color:#fff!important;margin-top:.15rem;}
.resumen3 .ing b::before,.resumen3 .gas b::before{content:"";display:inline-block;width:7px;height:7px;border-radius:50%;margin-right:6px;vertical-align:middle;}
.resumen3 .ing b::before{background:#5FE3BE;} .resumen3 .gas b::before{background:#FF8A92;}
@media (max-width:640px){.resumen3{gap:.4rem;}.resumen3 div{padding:.5rem .55rem;font-size:.78rem;overflow-wrap:normal;word-break:keep-all;}
  .resumen3 b{font-size:.95rem;}.resumen3 .ing b::before,.resumen3 .gas b::before{display:none;}}

/* Selector de sección (pestañas de cada página) */
[class*="st-key-seccion"] [data-testid="stButtonGroup"] button{padding:.45rem 1rem;}
[class*="st-key-seccion"]{margin-bottom:.6rem;}
[class*="st-key-seccion"] > .stElementContainer:has([data-testid="stButtonGroup"]){align-self:center;max-width:100%;}
[class*="st-key-seccion"] [data-testid="stButtonGroup"] > div{justify-content:center;flex-wrap:wrap;}

/* Avisos: suaves, con una regla de color */
[data-testid="stAlertContainer"]{border-radius:10px!important;border-left:4px solid var(--petroleo);background:#E8F3F3!important;padding:.6rem .9rem!important;}
[data-testid="stAlertContainer"] p{color:var(--tinta)!important;font-size:.95rem;}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentWarning"]){border-left-color:var(--ichu);background:#FBF6E8!important;}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentError"]){border-left-color:var(--fucsia);background:#FCEEEF!important;}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentSuccess"]){border-left-color:var(--totora);background:#E6F5F0!important;}

/* Barras de avance que crecen hasta su valor */
.pb{margin:.2rem 0 1rem;}
.pb-top{display:flex;justify-content:space-between;gap:12px;font-size:.95rem;margin-bottom:6px;}
.pb-top span:last-child{color:var(--gris);white-space:nowrap;}
.pb-track{height:8px;border-radius:99px;background:var(--suave);overflow:hidden;}
.pb-fill{height:100%;border-radius:99px;transform-origin:left;animation:crecer 1s cubic-bezier(.2,.75,.15,1) .1s both;}
.pb.grande .pb-track{height:12px;}

.chip{display:inline-block;padding:2px 10px;border-radius:99px;font-size:.8rem;font-weight:600;
  background:var(--suave);color:var(--gris);margin-right:4px;}
.chip.ok{color:var(--totora);background:#E0F4EE;}
.chip.warn{color:#8A6912;background:#F6EFD9;}
.chip.mal{color:var(--fucsia);background:#FBE6E8;}
.grande{font-size:2rem;font-weight:700;letter-spacing:-.02em;line-height:1.1;color:var(--tinta);}
.tenue{color:var(--gris);font-size:.92rem;}
.vacio{padding:1.6rem 1.4rem;border:1px dashed #CDD2DD;border-radius:14px;color:var(--gris);max-width:60ch;background:#fff;}
.paso-onb{font-weight:800;color:var(--petroleo);font-size:1.6rem;line-height:1;margin-bottom:.3rem;}
.mov{display:flex;justify-content:space-between;gap:12px;padding:.55rem 0;border-bottom:1px solid var(--suave);font-size:.95rem;}
.mov:last-child{border-bottom:none;}
.mov small{display:block;color:var(--gris);font-size:.82rem;}
.mov .m{font-weight:650;white-space:nowrap;}
.mov .m.gas{color:var(--tinta);} .mov .m.ing{color:var(--totora);}

/* Barra lateral blanca, con la franja del aguayo como marca */
[data-testid="stSidebar"]{border-right:1px solid var(--linea);}
[data-testid="stSidebar"]::before{content:"";display:block;height:4px;background:var(--degradado);}
[data-testid="stSidebarNav"] a{border-radius:10px;padding-top:.4rem;padding-bottom:.4rem;}
[data-testid="stSidebarNav"] a span{font-size:.98rem;}
[data-testid="stSidebarNav"] a[aria-current="page"]{background:#E3F2F0;}
[data-testid="stSidebarNav"] a[aria-current="page"] span{color:var(--petroleo);font-weight:600;}

:focus-visible{outline:2px solid var(--petroleo)!important;outline-offset:2px;}
@keyframes aparecer{from{opacity:0}to{opacity:1}}
@keyframes crecer{from{transform:scaleX(0)}to{transform:scaleX(1)}}
@keyframes subir{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
@media (prefers-reduced-motion: reduce){
  .prod:hover{transform:none;}
  .pb-fill,.hero-cifra{transform:none!important;animation-name:aparecer!important;animation-duration:.7s!important;}
}
</style>
"""

TEJIDO = '<div class="aguayo" aria-hidden="true"><i></i><i></i><i></i><i></i></div>'


@dataclass
class Contexto:
    df: pd.DataFrame
    d: pd.DataFrame
    d_prev: pd.DataFrame | None
    periodo: str
    etiqueta: str
    hoy: date
    ajustes: dict
    presupuestos: dict
    metas: pd.DataFrame
    paginas: dict = field(default_factory=dict)

    @property
    def es_mes(self):
        return self.periodo != "Todo el historial"

    @property
    def es_mes_actual(self):
        return self.periodo == self.hoy.strftime("%Y-%m")

    @property
    def api_key(self):
        return st.session_state.get("api_key", "")

    @property
    def ia_activa(self):
        return ia.ia_activa(self.api_key)

    @property
    def modelo(self):
        return self.ajustes.get("modelo") or None


def aplicar_estilos():
    st.session_state["_hojas"] = 0  # numeración de hojas por sesión: dos personas a la vez no chocan
    st.markdown(CSS, unsafe_allow_html=True)


def moneda():
    return st.session_state.get("moneda", "S/")


def fmt(valor, decimales=2):
    return f"{moneda()} {valor:,.{decimales}f}"


def flash(mensaje, icono=":material/check:"):
    st.session_state.setdefault("flash", []).append((mensaje, icono))


def mostrar_flash():
    for mensaje, icono in st.session_state.pop("flash", []):
        st.toast(mensaje, icon=icono if str(icono).startswith(":material/") else ":material/info:")


def es_error_de_sesion(e):
    texto = str(e).lower()
    return "jwt" in texto and ("expired" in texto or "invalid" in texto)


def es_error_de_red(e):
    nombres = {c.__name__ for c in type(e).__mro__}
    return bool(nombres & {"ConnectError", "ConnectTimeout", "ReadTimeout", "TimeoutException", "NetworkError",
                           "RemoteProtocolError", "ConnectionError", "Timeout"})


def mostrar_fallo(e):
    """Muestra un error comprensible en lugar de la traza de Python y lo deja en el registro del servidor."""
    import logging
    logging.getLogger("planificador").exception("Error no controlado")
    if es_error_de_sesion(e):
        st.warning("Tu sesión venció. Vuelve a entrar con tu correo para seguir.", icon=":material/lock_clock:")
        boton = "Entrar de nuevo"
    elif es_error_de_red(e):
        st.error("No pude conectarme con el servidor de datos. Revisa tu conexión a internet y vuelve a intentar.",
                 icon=":material/wifi_off:")
        boton = "Reintentar"
    else:
        st.error("Algo salió mal al mostrar esta página. Tus datos no se perdieron.", icon=":material/error:")
        boton = "Reintentar"
    with st.expander("Detalle técnico"):
        st.code(f"{type(e).__name__}: {e}", language=None)
    return st.button(boton, type="primary", icon=":material/refresh:")


def icono(nombre):
    """Icono Material para usar en markdown; tolera metas antiguas guardadas con emoji."""
    nombre = str(nombre or "")
    return f":material/{nombre}:" if nombre.replace("_", "").isalpha() and nombre.isascii() else ":material/flag:"


def esc(texto):
    return html.escape(str(texto))


def hoja(padre=None, clave=None, **kw):
    """Contenedor con borde y fondo blanco. «clave» da un estilo propio (kpis, hoy)."""
    n = st.session_state.get("_hojas", 0) + 1
    st.session_state["_hojas"] = n
    return (padre or st).container(border=True, key=f"hoja-{clave or n}", **kw)


_seccion = {"activa": False}


class en_seccion:
    """Dentro de una página con secciones, el encabezado de cada sección se reduce a su descripción."""
    def __enter__(self):
        _seccion["activa"] = True

    def __exit__(self, *exc):
        _seccion["activa"] = False


def encabezado(titulo, subtitulo=None, etiqueta=None):
    # «etiqueta» se acepta por compatibilidad, pero ya no se muestra.
    if _seccion["activa"]:
        if subtitulo:
            st.markdown(f'<div class="sec-sub">{subtitulo}</div>', unsafe_allow_html=True)
        return
    partes = ['<div class="enc">']
    partes.append(f'<h1 class="enc-titulo">{esc(titulo)}</h1>')
    if subtitulo:
        partes.append(f'<div class="enc-sub">{subtitulo}</div>')
    partes.append("</div>")
    st.markdown("".join(partes), unsafe_allow_html=True)


def enlace(ctx, destino, label, icon=None, padre=None):
    """Enlace a una página o a una sección de una página («fijos» está dentro de Movimientos)."""
    from .paginas.grupos import SECCION
    pagina, ver = SECCION[destino]
    (padre or st).page_link(ctx.paginas[pagina], label=label, icon=icon, query_params={"ver": ver} if ver else None)


def tarjetas_producto(opciones, maximo=4):
    """Tarjetas con foto, tienda, precio y enlace: la opción más barata de cada tienda, de menor a mayor precio."""
    por_tienda = {}
    for o in sorted(opciones, key=lambda x: x["precio"]):
        por_tienda.setdefault(o["tienda"], o)
    tarjetas = []
    for i, o in enumerate(list(por_tienda.values())[:maximo]):
        oferta = o.get("precio_antes") and o["precio_antes"] > o["precio"]
        foto = (f'<img src="{esc(o["imagen"])}" alt="" loading="lazy">' if o.get("imagen")
                else '<div class="prod-sin-foto">Sin foto</div>')
        tarjetas.append(
            f'<div class="prod{" mejor" if i == 0 else ""}">'
            + (f'<span class="prod-marca">Más barato</span>' if i == 0 else "")
            + f'<div class="prod-foto">{foto}</div><div class="prod-tienda">{esc(o["tienda"])}</div>'
            f'<div class="prod-nombre" title="{esc(o["producto"])}">{esc(o["producto"])}</div>'
            f'<div class="prod-precio">'
            + (f'<s>antes {esc(fmt(o["precio_antes"]))}</s>' if oferta else "") + f'{esc(fmt(o["precio"]))}</div>'
            f'<a class="prod-enlace" href="{esc(o["url"])}" target="_blank" rel="noopener">Ver en la tienda</a></div>')
    st.markdown(f'<div class="prods">{"".join(tarjetas)}</div>', unsafe_allow_html=True)


def barra(etiqueta, valor, total, derecha="", color=None):
    pct = valor / total if total else 0
    if color is None:
        color = COLOR_INGRESO if pct < 0.85 else COLOR_AMBAR if pct <= 1 else COLOR_GASTO
    st.markdown(
        f'<div class="pb"><div class="pb-top"><span>{esc(etiqueta)}</span><span>{esc(derecha)}</span></div>'
        f'<div class="pb-track"><div class="pb-fill" style="width:{min(max(pct, 0), 1) * 100:.1f}%;'
        f'background:{color}"></div></div></div>', unsafe_allow_html=True)


_ICONO_AVISO = {"error": "error", "warning": "warning", "ok": "check_circle", "info": "event_repeat"}


def avisos(items):
    """Lista de avisos (nivel, texto con **negritas**): un icono de color y una línea por aviso."""
    import re
    filas = []
    for nivel, texto in items:
        cuerpo = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", esc(texto))
        filas.append(f'<div class="aviso {nivel}"><i aria-hidden="true">{_ICONO_AVISO.get(nivel, "info")}</i>'
                     f'<div>{cuerpo}</div></div>')
    st.markdown(f'<div class="avisos">{"".join(filas)}</div>', unsafe_allow_html=True)


def chip(texto, clase=""):
    return f'<span class="chip {clase}">{esc(texto)}</span>'


def vacio(mensaje, icono=None):
    st.markdown(f'<div class="vacio">{mensaje}</div>', unsafe_allow_html=True)


def titulo_tarjeta(texto):
    st.markdown(f"##### {texto}")


# --- Tablas ---------------------------------------------------------------------------
def config_columnas_tabla():
    return {
        "fecha": st.column_config.DateColumn("Fecha", format="DD/MM/YYYY"),
        "tipo": st.column_config.TextColumn("Tipo"),
        "categoria": st.column_config.TextColumn("Categoría"),
        "descripcion": st.column_config.TextColumn("Descripción"),
        "medio": st.column_config.TextColumn("Medio"),
        "monto": st.column_config.NumberColumn("Monto", format=f"{moneda()} %.2f"),
    }


def tabla_movimientos(d):
    t = d[["fecha", "tipo", "categoria", "descripcion"] + (["medio"] if "medio" in d else []) + ["monto"]].copy()
    return t


# --- Gráficos -------------------------------------------------------------------------
def grafico_barras_categoria(gastos, presupuestos=None):
    por_cat = gastos.groupby("categoria", as_index=False)["monto"].sum()
    barras = alt.Chart(por_cat).mark_bar(cornerRadiusEnd=4, color=COLOR_GASTO).encode(
        x=alt.X("monto:Q", title=f"Monto ({moneda()})"),
        y=alt.Y("categoria:N", sort="-x", title=None),
        tooltip=[alt.Tooltip("categoria:N", title="Categoría"), alt.Tooltip("monto:Q", title="Gastado", format=",.2f")],
    )
    capas = [barras]
    if presupuestos:
        lim = pd.DataFrame([{"categoria": c, "limite": v} for c, v in presupuestos.items() if c in set(por_cat["categoria"])])
        if not lim.empty:
            capas.append(alt.Chart(lim).mark_tick(color=COLOR_HUESO, thickness=2, size=22).encode(
                x="limite:Q", y=alt.Y("categoria:N", sort=list(por_cat.sort_values("monto", ascending=False)["categoria"])),
                tooltip=[alt.Tooltip("categoria:N", title="Categoría"), alt.Tooltip("limite:Q", title="Presupuesto", format=",.2f")]))
    return alt.layer(*capas).properties(height=max(170, 36 * len(por_cat)))


def grafico_dona(gastos):
    por_cat = gastos.groupby("categoria", as_index=False)["monto"].sum()
    por_cat["pct"] = por_cat["monto"] / por_cat["monto"].sum()
    return alt.Chart(por_cat).mark_arc(innerRadius=70, cornerRadius=3).encode(
        theta="monto:Q",
        color=alt.Color("categoria:N", title="Categoría"),
        tooltip=[alt.Tooltip("categoria:N", title="Categoría"), alt.Tooltip("monto:Q", title="Monto", format=",.2f"),
                 alt.Tooltip("pct:Q", title="% del gasto", format=".1%")],
    ).properties(height=300)


def grafico_medios(gastos):
    por_medio = gastos.groupby("medio", as_index=False)["monto"].sum()
    por_medio["pct"] = por_medio["monto"] / por_medio["monto"].sum()
    return alt.Chart(por_medio).mark_bar(cornerRadiusEnd=4, color=COLOR_ANIL).encode(
        x=alt.X("monto:Q", title=f"Gastado ({moneda()})"),
        y=alt.Y("medio:N", sort="-x", title=None),
        tooltip=[alt.Tooltip("medio:N", title="Medio"), alt.Tooltip("monto:Q", title="Gastado", format=",.2f"),
                 alt.Tooltip("pct:Q", title="% del gasto", format=".1%")],
    ).properties(height=max(120, 42 * len(por_medio)))


def resumen_mensual(df):
    tabla = df.pivot_table(index="mes", columns="tipo", values="monto", aggfunc="sum", fill_value=0)
    tabla = tabla.reindex(columns=["Ingreso", "Gasto"], fill_value=0).reset_index()
    tabla["Saldo"] = tabla["Ingreso"] - tabla["Gasto"]
    tabla["Mes"] = tabla["mes"].map(an.etiqueta_mes)
    return tabla.sort_values("mes")


def grafico_evolucion(mensual):
    largo = mensual.melt(id_vars=["mes", "Mes"], value_vars=["Ingreso", "Gasto"], var_name="Tipo", value_name="Monto")
    return alt.Chart(largo).mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(
        x=alt.X("Mes:N", sort=list(mensual["Mes"]), title=None, axis=alt.Axis(labelAngle=0)),
        xOffset=alt.XOffset("Tipo:N", sort=["Ingreso", "Gasto"]),
        y=alt.Y("Monto:Q", title=f"Monto ({moneda()})"),
        color=alt.Color("Tipo:N", scale=alt.Scale(domain=["Ingreso", "Gasto"], range=[COLOR_INGRESO, COLOR_GASTO]),
                        legend=alt.Legend(orient="top", title=None)),
        tooltip=["Mes:N", "Tipo:N", alt.Tooltip("Monto:Q", format=",.2f")],
    ).properties(height=290)


def grafico_saldo(mensual):
    base = alt.Chart(mensual).encode(x=alt.X("Mes:N", sort=list(mensual["Mes"]), title=None, axis=alt.Axis(labelAngle=0)))
    linea = base.mark_line(point=alt.OverlayMarkDef(size=70), color=COLOR_AHORRO, strokeWidth=3).encode(
        y=alt.Y("Saldo:Q", title=f"Saldo ({moneda()})"), tooltip=["Mes:N", alt.Tooltip("Saldo:Q", format=",.2f")])
    cero = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(strokeDash=[4, 4], opacity=0.5).encode(y="y:Q")
    return (linea + cero).properties(height=290)


def grafico_ritmo_mes(d, periodo, ingresos, presupuesto_total):
    """Gasto acumulado día a día frente a ingresos y presupuesto."""
    dias = an.dias_del_mes(periodo)
    gastos = d[d["tipo"] == "Gasto"].copy()
    gastos["dia"] = gastos["fecha"].dt.day
    por_dia = gastos.groupby("dia")["monto"].sum().reindex(range(1, dias + 1), fill_value=0)
    ultimo = int(gastos["dia"].max()) if not gastos.empty else 0
    serie = pd.DataFrame({"Día": por_dia.index, "Acumulado": por_dia.cumsum().values})
    serie = serie[serie["Día"] <= max(ultimo, 1)]
    area = alt.Chart(serie).mark_area(line={"color": COLOR_GASTO, "strokeWidth": 2.5}, color=COLOR_GASTO, opacity=0.18,
                                      interpolate="step-after").encode(
        x=alt.X("Día:Q", scale=alt.Scale(domain=[1, dias]), title="Día del mes"),
        y=alt.Y("Acumulado:Q", title=f"Gastado ({moneda()})"),
        tooltip=["Día:Q", alt.Tooltip("Acumulado:Q", format=",.2f")])
    refs = []
    if ingresos:
        refs.append({"ref": "Ingresos", "valor": ingresos})
    if presupuesto_total:
        refs.append({"ref": "Presupuesto", "valor": presupuesto_total})
    capas = [area]
    if refs:
        capas.append(alt.Chart(pd.DataFrame(refs)).mark_rule(strokeDash=[5, 4], strokeWidth=1.5).encode(
            y="valor:Q", color=alt.Color("ref:N", scale=alt.Scale(domain=["Ingresos", "Presupuesto"],
                                                                     range=[COLOR_INGRESO, COLOR_HUESO]),
                                         legend=alt.Legend(orient="top", title=None)),
            tooltip=["ref:N", alt.Tooltip("valor:Q", format=",.2f")]))
    return alt.layer(*capas).properties(height=280)


def grafico_dia_semana(d):
    gastos = d[d["tipo"] == "Gasto"].copy()
    gastos["dia"] = gastos["fecha"].dt.dayofweek.map(lambda i: DIAS_SEMANA[i])
    por_dia = gastos.groupby("dia", as_index=False)["monto"].sum()
    return alt.Chart(por_dia).mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, color=COLOR_AHORRO).encode(
        x=alt.X("dia:N", sort=DIAS_SEMANA, title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("monto:Q", title=f"Gastado ({moneda()})"),
        tooltip=[alt.Tooltip("dia:N", title="Día"), alt.Tooltip("monto:Q", title="Gastado", format=",.2f")],
    ).properties(height=260)


# --- Registro de movimientos (formulario compartido) ------------------------------------------
def formulario_movimiento(clave, en_dialogo=False):
    tipo = st.segmented_control("Tipo", ["Gasto", "Ingreso"], default="Gasto", key=f"{clave}_tipo",
                                width="stretch") or "Gasto"
    with st.form(f"{clave}_form", clear_on_submit=True, border=not en_dialogo):
        c1, c2 = st.columns(2)
        monto = c1.number_input(f"Monto ({moneda()})", min_value=0.0, value=None, step=10.0, format="%.2f",
                                placeholder="0.00")
        fecha = c1.date_input("Fecha", value=date.today(), format="DD/MM/YYYY")
        categoria = c2.selectbox("Categoría", CATEGORIAS[tipo])
        descripcion = c2.text_input("Descripción", placeholder="Ej. almuerzo, pasaje, sueldo…")
        medio = st.pills("Medio de pago", MEDIOS, default=st.session_state.get("ultimo_medio", MEDIO_DEFECTO),
                         key=f"{clave}_medio")
        enviado = st.form_submit_button(f"Guardar {tipo.lower()}", type="primary", icon=":material/save:",
                                        width="stretch" if en_dialogo else "content")
    if enviado:
        if not monto or monto <= 0:
            st.error("Ingresa un monto mayor a 0.", icon=":material/error:")
            return False
        medio = medio or MEDIO_DEFECTO
        db.agregar_movimientos([{"fecha": fecha, "tipo": tipo, "categoria": categoria, "monto": monto,
                                 "descripcion": descripcion.strip(), "medio": medio}])
        st.session_state["ultimo_medio"] = medio
        st.session_state["editor_ver"] = st.session_state.get("editor_ver", 0) + 1
        flash(f"{tipo} de {fmt(monto)} guardado.")
        return True
    return False


@st.dialog("Registrar movimiento")
def dialogo_registro():
    if formulario_movimiento("dlg", en_dialogo=True):
        st.rerun()
