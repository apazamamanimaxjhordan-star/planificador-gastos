"""Tiendas cerca de ti: ubicación real del navegador, tiendas cercanas, precio y stock de tu lista."""
import pandas as pd
import pydeck as pdk
import streamlit as st

from .. import cercanos
from .. import db
from .. import juliaca as jl
from .. import precios
from .. import ui
from ..config import PAISES

RADIOS = {"1 km": 1000, "2 km": 2000, "5 km": 5000}

# Botón que pide la ubicación al navegador. El permiso lo da la persona en el aviso del navegador.
_ubicacion = st.components.v2.component(
    "planificador.ubicacion",
    html='<button type="button">Usar mi ubicación</button><span class="msg"></span>',
    css="""
    :host{display:block}
    button{font:600 15px Poppins,system-ui,sans-serif;background:#0E6C74;color:#fff;border:0;border-radius:10px;
      padding:10px 18px;cursor:pointer}
    button:hover{background:#182448}
    button:focus-visible{outline:2px solid #00A884;outline-offset:2px}
    button:disabled{opacity:.6;cursor:progress}
    .msg{margin-left:12px;font:14px Poppins,system-ui,sans-serif;color:#5E6B7D}
    """,
    js="""
    export default function({ parentElement, setStateValue }) {
      const boton = parentElement.querySelector('button');
      const msg = parentElement.querySelector('.msg');
      boton.onclick = () => {
        if (!navigator.geolocation) {
          setStateValue('error', { codigo: 0, t: Date.now() });
          return;
        }
        boton.disabled = true;
        msg.textContent = 'Buscando dónde estás…';
        navigator.geolocation.getCurrentPosition(
          (p) => {
            boton.disabled = false; msg.textContent = '';
            setStateValue('ubicacion', { lat: p.coords.latitude, lon: p.coords.longitude,
                                         precision: p.coords.accuracy, t: Date.now() });
          },
          (e) => {
            boton.disabled = false; msg.textContent = '';
            setStateValue('error', { codigo: e.code, t: Date.now() });
          },
          { enableHighAccuracy: true, timeout: 15000, maximumAge: 300000 });
      };
    }
    """,
)

ERRORES = {0: "Tu navegador no permite compartir la ubicación. Escribe tu dirección.",
           1: "No diste permiso para usar tu ubicación. Puedes permitirlo en el candado de la barra de direcciones, "
              "o escribir tu dirección.",
           2: "El navegador no pudo saber dónde estás. Escribe tu dirección.",
           3: "La ubicación tardó demasiado. Inténtalo de nuevo o escribe tu dirección."}


@st.cache_data(ttl=86400, show_spinner=False)
def _lugar(lat, lon, con_google):
    return cercanos.lugar_de(lat, lon, cercanos.clave_google() if con_google else "")


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def _tiendas(lat, lon, radio, con_google):
    return cercanos.tiendas_cercanas(lat, lon, radio, cercanos.clave_google() if con_google else "")


@st.cache_data(ttl=1800, show_spinner=False)
def _precios(pais, consultas, tiendas):
    return precios.buscar_lista(pais, list(consultas), tiendas=list(tiendas), con_agotados=True)


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def _sisap():
    try:
        return jl.precios_sisap()
    except Exception:
        return None


def _ubicacion_actual():
    """((lat, lon, precisión en m o None, origen) o None, aviso o None)."""
    res = _ubicacion(key="geo", on_ubicacion_change=lambda: None, on_error_change=lambda: None)
    geo, err = getattr(res, "ubicacion", None), getattr(res, "error", None)
    escrita = st.session_state.get("cerca_escrita")
    aviso = None
    if err and (not geo or err.get("t", 0) > geo.get("t", 0)) and (not escrita or err.get("t", 0) > escrita[3]):
        aviso = ERRORES.get(err.get("codigo"), ERRORES[2])
    if geo and (not escrita or geo.get("t", 0) > escrita[3]):
        return (round(geo["lat"], 5), round(geo["lon"], 5), geo.get("precision"), "tu navegador"), aviso
    if escrita:
        return (escrita[0], escrita[1], None, "la dirección que escribiste"), aviso
    return None, aviso


def _buscar_direccion():
    texto = st.session_state.get("cerca_direccion", "").strip()
    if not texto:
        return
    pos = cercanos.buscar_direccion(texto, cercanos.clave_google())
    if pos:
        import time
        st.session_state["cerca_escrita"] = (round(pos[0], 5), round(pos[1], 5), texto, time.time() * 1000)
    else:
        ui.flash(f"No encontré «{texto}». Prueba con la calle y la ciudad.", ":material/search_off:")


def _mapa(lat, lon, lugares, con_cadena):
    color = {"Mercado": [180, 35, 90]}
    filas = [{"lon": p["lon"], "lat": p["lat"], "info": f"{p['nombre']}, {p['tipo'].lower()} a {p['km']:.1f} km",
              "color": [34, 48, 107] if p["nombre"] in con_cadena else color.get(p["tipo"], [91, 100, 120])}
             for p in lugares]
    capas = [
        pdk.Layer("ScatterplotLayer", data=filas, get_position="[lon, lat]", get_fill_color="color", get_radius=40,
                  radius_min_pixels=5, radius_max_pixels=12, pickable=True),
        pdk.Layer("ScatterplotLayer", data=[{"lon": lon, "lat": lat, "info": "Estás aquí"}],
                  get_position="[lon, lat]", get_fill_color=[201, 154, 30], get_line_color=[255, 255, 255],
                  line_width_min_pixels=2, stroked=True, get_radius=55, radius_min_pixels=8, pickable=True),
    ]
    st.pydeck_chart(pdk.Deck(layers=capas, map_style="light", tooltip={"text": "{info}"},
                             initial_view_state=pdk.ViewState(latitude=lat, longitude=lon, zoom=14)), height=380)


def _lista_lugares(lugares, cadenas):
    for p in lugares[:25]:
        partes = [f"{p['tipo']}, a {p['km'] * 1000:.0f} m" if p["km"] < 1 else f"{p['tipo']}, a {p['km']:.1f} km"]
        chips = ""
        if p["abierto"] is True:
            chips += ui.chip("Abierto ahora", "ok")
        elif p["abierto"] is False:
            chips += ui.chip("Cerrado ahora", "mal")
        if p["nombre"] in cadenas:
            chips += ui.chip(f"Precios de {cadenas[p['nombre']][0]}")
        nombre = f"<a href='{ui.esc(p['mapa'])}' target='_blank'>{ui.esc(p['nombre'])}</a>" if p["mapa"] else ui.esc(p["nombre"])
        st.markdown(f"<div style='padding:.45rem 0;border-bottom:1px solid #E1E5EB'><b>{nombre}</b><br>"
                    f"<span class='tenue'>{ui.esc(partes[0])}</span> {chips}</div>", unsafe_allow_html=True)
    if len(lugares) > 25:
        st.caption(f"Y {len(lugares) - 25} lugares más en el mapa.")


def _comparar(ctx, lista, pais, cadenas_cerca, en_puno):
    tiendas_pais = precios.tiendas_de(pais)
    cerca = {c for c in cadenas_cerca.values()}
    tiendas = sorted(cerca) if cerca else tiendas_pais
    consultas = tuple(p for p, _ in lista)
    with st.spinner("Buscando precios y stock de tu lista…"):
        resultados = _precios(pais, consultas, tuple(tiendas)) if tiendas else {c: [] for c in consultas}
    sisap = _sisap() if en_puno else None
    filas_sisap = sisap.get("filas", []) if sisap else []

    filas, detalle, total = [], {}, 0.0
    for producto, cantidad in lista:
        opciones = []
        for r in resultados.get(producto, []):
            opciones.append({"Dónde": r["tienda"] + (" (tienda cercana)" if cerca else " (online)"),
                             "Producto": r["producto"], "Precio": r["precio"], "Stock": precios.nivel_stock(r["stock"]),
                             "con_stock": r["stock"] > 0, "url": r["url"], "imagen": r.get("imagen")})
        for f in jl.buscar_sisap(producto, filas_sisap)[:1]:
            if f.get("minorista"):
                opciones.append({"Dónde": "Mercado de Juliaca (precio por kilo)", "Producto": f["producto"],
                                 "Precio": f["minorista"], "Stock": "Sin dato", "con_stock": True, "url": None,
                                 "imagen": None})
        detalle[producto] = opciones
        validas = [o for o in opciones if o["con_stock"]]
        mejor = min(validas, key=lambda o: o["Precio"]) if validas else None
        if mejor:
            total += mejor["Precio"] * cantidad
        filas.append({"Foto": mejor["imagen"] if mejor else None,
                      "Producto": f"{producto} x{cantidad}" if cantidad > 1 else producto,
                      "Dónde conviene": mejor["Dónde"] if mejor else "No lo encontré con stock",
                      "Precio": mejor["Precio"] if mejor else float("nan"),
                      "Stock": mejor["Stock"] if mejor else "Agotado o sin resultados",
                      "Enlace": mejor["url"] if mejor else None})

    encontrados = sum(1 for f in filas if f["Precio"] == f["Precio"])
    c1, c2 = st.columns(2)
    c1.metric(f"Tu lista ({encontrados} de {len(filas)} productos)", ui.fmt(total))
    c2.metric("Tiendas consultadas", len(tiendas) + (1 if filas_sisap else 0))
    st.dataframe(pd.DataFrame(filas), hide_index=True, width="stretch", row_height=56, column_config={
        "Foto": st.column_config.ImageColumn("", width="small"),
        "Precio": st.column_config.NumberColumn("Precio", format=f"{ui.moneda()} %.2f"),
        "Enlace": st.column_config.LinkColumn("Enlace", display_text="Ver en la tienda")})

    for producto, opciones in detalle.items():
        if not opciones:
            continue
        agotados = sum(1 for o in opciones if not o["con_stock"])
        n = len(opciones)
        titulo = f"{producto}: {n} {'opción' if n == 1 else 'opciones'}"
        if agotados:
            titulo += f", {agotados} {'agotada' if agotados == 1 else 'agotadas'}"
        with st.expander(titulo):
            tabla = pd.DataFrame(opciones).sort_values(["con_stock", "Precio"], ascending=[False, True])
            st.dataframe(tabla[["imagen", "Dónde", "Producto", "Precio", "Stock", "url"]], hide_index=True, width="stretch",
                         row_height=52,
                         column_config={"imagen": st.column_config.ImageColumn("", width="small"),
                                        "Precio": st.column_config.NumberColumn("Precio", format=f"{ui.moneda()} %.2f"),
                                        "url": st.column_config.LinkColumn("Ver", display_text="Abrir")})

    if cerca:
        st.caption("El stock es el que cada cadena publica en su tienda online para tu zona; en el estante de la "
                   "tienda física puede variar. Los mercados no publican stock.")
    elif tiendas_pais:
        st.caption("Ninguna cadena con tienda online tiene local cerca de ti, así que muestro sus precios y stock "
                   "online (para delivery).")


def render(ctx):
    ui.encabezado("Tiendas cerca de ti",
                  "Comparte tu ubicación y la app busca sola las tiendas y mercados cercanos, el precio de tu "
                  "lista y si tienen stock.")
    con_google = bool(cercanos.clave_google())

    with ui.hoja():
        c1, c2, c3 = st.columns([1, 1.4, .8], vertical_alignment="bottom")
        with c2:
            st.text_input("O escribe tu dirección o barrio", key="cerca_direccion",
                          placeholder="Ej. Jr. San Román 250, Juliaca", on_change=_buscar_direccion)
        radio_txt = c3.segmented_control("Buscar a", list(RADIOS), default="2 km", key="cerca_radio") or "2 km"
        with c1:
            st.markdown("<div class='tenue' style='margin-bottom:6px'>Desde este dispositivo</div>",
                        unsafe_allow_html=True)
            pos, aviso = _ubicacion_actual()

    if aviso:
        st.warning(aviso, icon=":material/location_off:")
    if not pos:
        ui.vacio("Pulsa «Usar mi ubicación» y acepta el aviso del navegador. Tu ubicación solo se usa para buscar "
                 "tiendas y no se guarda.")
        return
    lat, lon, precision, origen = pos

    try:
        lugar = _lugar(lat, lon, con_google)
    except Exception:
        lugar = {"ciudad": "", "region": "", "pais": "", "direccion": ""}
    pais = lugar["pais"] if lugar["pais"] in PAISES else ctx.ajustes.get("pais", "PE")
    donde = ", ".join(x for x in (lugar["ciudad"], lugar["region"]) if x) or "tu zona"
    texto = f"Estás en <b>{ui.esc(donde)}</b>, según {origen}"
    if precision:
        texto += f", con una precisión de unos {precision:,.0f} m"
    st.markdown(f"<div class='enc-sub' style='margin:0 0 .8rem'>{texto}.</div>", unsafe_allow_html=True)
    if lugar["ciudad"] and lugar["ciudad"] != ctx.ajustes.get("ciudad"):
        if st.button(f"Guardar {lugar['ciudad']} como mi ciudad", icon=":material/save:", type="tertiary"):
            db.guardar_ajustes(ciudad=lugar["ciudad"], pais=pais)
            ui.flash(f"Guardé {lugar['ciudad']} en tus ajustes.")
            st.rerun()

    with st.spinner("Buscando tiendas cerca de ti…"):
        try:
            lugares, fuente = _tiendas(lat, lon, RADIOS[radio_txt], con_google)
        except cercanos.ErrorGoogle as e:
            st.warning(f"Google Maps no respondió bien ({e}). Uso OpenStreetMap mientras tanto.",
                       icon=":material/warning:")
            lugares, fuente = _tiendas(lat, lon, RADIOS[radio_txt], False)
        except Exception:
            lugares, fuente = [], "OpenStreetMap"

    tiendas_pais = precios.tiendas_de(pais)
    cadenas = {p["nombre"]: c for p in lugares if (c := cercanos.cadena_de(p["nombre"], tiendas_pais))}

    izq, der = st.columns([1.5, 1])
    with izq:
        _mapa(lat, lon, lugares, cadenas)
        nota = f"Lugares de {fuente}. Amarillo: tú. Añil: cadenas con precios online. Fucsia: mercados."
        if not con_google:
            nota += " Con una clave de Google Maps verías también horarios y más tiendas."
        st.caption(nota)
    with der, ui.hoja(height=440):
        ui.titulo_tarjeta(f"{len(lugares)} lugares a menos de {radio_txt}" if lugares else "Sin lugares cerca")
        if lugares:
            _lista_lugares(lugares, cadenas)
        else:
            st.caption("No encontré tiendas en ese radio. Prueba con 5 km.")

    with ui.hoja():
        ui.titulo_tarjeta("Tu lista en las tiendas cercanas")
        lista_df = db.obtener_lista()
        lista = [(p, int(c)) for p, c in zip(lista_df["producto"], lista_df["cantidad"])]
        if not lista:
            st.caption("Tu lista de compras está vacía.")
            ui.enlace(ctx, "compras", label="Armar mi lista", icon=":material/add:")
            return
        en_puno = "puno" in (lugar["region"] or "").lower() or jl.distancia_km((lat, lon), jl.CENTRO) < 60
        if not tiendas_pais and not en_puno:
            st.caption("Aún no tengo tiendas online con stock para tu país.")
            return
        _comparar(ctx, lista, pais, cadenas, en_puno)
        ui.enlace(ctx, "compras", label="Editar mi lista", icon=":material/edit:")
