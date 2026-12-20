"""Tiendas cerca del usuario, a partir de su ubicación real.

- Con una clave de Google Maps (GOOGLE_MAPS_API_KEY en secrets o variable de entorno):
  Places API (New) para tiendas y mercados cercanos, con horario «abierto ahora», y
  Geocoding API para saber en qué ciudad y país está.
- Sin clave: OpenStreetMap (Nominatim), gratis, sin horarios.

Solo se envían coordenadas o el texto de dirección que escribe el usuario.
"""
import math
import os
import time

import requests

from .analisis import normalizar_texto
from .juliaca import distancia_km

CABECERAS = {"User-Agent": "PlanificadorGastos/2.0 (app de finanzas personales)"}
PLACES = "https://places.googleapis.com/v1/places"
CAMPOS = ("places.id,places.displayName,places.formattedAddress,places.location,places.primaryType,"
          "places.types,places.currentOpeningHours.openNow,places.rating,places.googleMapsUri")
TIPOS = {"supermarket": "Supermercado", "grocery_store": "Bodega", "convenience_store": "Minimarket",
         "marketplace": "Mercado", "market": "Mercado", "greengrocer": "Verdulería", "convenience": "Minimarket",
         "wholesale_store": "Mayorista", "food_store": "Tienda de alimentos"}


MERCADO = ("mercado", "feria", "ferial", "abasto", "mercadillo")


class ErrorGoogle(Exception):
    """Google respondió con un error (clave inválida, API no habilitada, sin facturación…)."""


def clave_google():
    try:
        import streamlit as st
        if "GOOGLE_MAPS_API_KEY" in st.secrets:
            return st.secrets["GOOGLE_MAPS_API_KEY"]
    except Exception:  # sin secrets.toml
        pass
    return os.environ.get("GOOGLE_MAPS_API_KEY", "")


def _error_google(r):
    try:
        e = r.json().get("error", {})
        mensaje = e.get("message") or r.text[:200]
    except ValueError:
        mensaje = r.text[:200]
    return ErrorGoogle(f"Google respondió {r.status_code}: {mensaje}")


# --- Dónde está el usuario -------------------------------------------------------------
def lugar_de(lat, lon, clave=""):
    """Ciudad, región y país (código ISO) de unas coordenadas."""
    if clave:
        r = requests.get("https://maps.googleapis.com/maps/api/geocode/json", timeout=10,
                         params={"latlng": f"{lat},{lon}", "key": clave, "language": "es"})
        datos = r.json() if r.ok else {}
        if datos.get("status") == "OK":
            comp = {t: c for res in datos["results"][:3] for c in res["address_components"] for t in c["types"]}
            return {"ciudad": (comp.get("locality") or comp.get("administrative_area_level_2") or {}).get("long_name", ""),
                    "region": (comp.get("administrative_area_level_1") or {}).get("long_name", ""),
                    "pais": (comp.get("country") or {}).get("short_name", ""),
                    "direccion": datos["results"][0].get("formatted_address", "")}
        if datos.get("status") not in (None, "ZERO_RESULTS"):
            raise ErrorGoogle(f"Geocoding: {datos.get('status')} {datos.get('error_message', '')}".strip())
    r = requests.get("https://nominatim.openstreetmap.org/reverse", headers=CABECERAS, timeout=10,
                     params={"lat": lat, "lon": lon, "format": "jsonv2", "zoom": 16, "accept-language": "es"})
    d = r.json() if r.ok else {}
    a = d.get("address", {})
    return {"ciudad": a.get("city") or a.get("town") or a.get("village") or a.get("county") or "",
            "region": a.get("state") or "", "pais": (a.get("country_code") or "").upper(),
            "direccion": d.get("display_name", "")}


def buscar_direccion(texto, clave=""):
    """Coordenadas de una dirección o barrio escrito por el usuario. None si no se encuentra."""
    if clave:
        r = requests.get("https://maps.googleapis.com/maps/api/geocode/json", timeout=10,
                         params={"address": texto, "key": clave, "language": "es"})
        datos = r.json() if r.ok else {}
        if datos.get("status") == "OK":
            loc = datos["results"][0]["geometry"]["location"]
            return loc["lat"], loc["lng"]
    r = requests.get("https://nominatim.openstreetmap.org/search", headers=CABECERAS, timeout=10,
                     params={"q": texto, "format": "jsonv2", "limit": 1})
    res = r.json() if r.ok else []
    return (float(res[0]["lat"]), float(res[0]["lon"])) if res else None


# --- Tiendas cercanas ------------------------------------------------------------------
def _lugar(nombre, tipo, lat, lon, origen, **extra):
    return {"nombre": nombre, "tipo": tipo, "lat": lat, "lon": lon, "origen": origen,
            "abierto": extra.get("abierto"), "direccion": extra.get("direccion", ""),
            "valoracion": extra.get("valoracion"), "mapa": extra.get("mapa", "")}


def _google(lat, lon, radio_m, clave):
    cab = {"Content-Type": "application/json", "X-Goog-Api-Key": clave, "X-Goog-FieldMask": CAMPOS}
    circulo = {"circle": {"center": {"latitude": lat, "longitude": lon}, "radius": float(radio_m)}}
    lugares = []
    r = requests.post(f"{PLACES}:searchNearby", headers=cab, timeout=12, json={
        "includedTypes": ["supermarket", "grocery_store", "convenience_store"], "maxResultCount": 20,
        "rankPreference": "DISTANCE", "locationRestriction": circulo, "languageCode": "es"})
    if not r.ok:
        raise _error_google(r)
    lugares += r.json().get("places", [])
    # Los mercados de abastos no tienen un tipo propio en Places: se buscan por texto.
    r = requests.post(f"{PLACES}:searchText", headers=cab, timeout=12, json={
        "textQuery": "mercado de abastos", "maxResultCount": 20, "locationBias": circulo, "languageCode": "es"})
    if r.ok:
        lugares += r.json().get("places", [])
    salida, vistos = [], set()
    for p in lugares:
        if p.get("id") in vistos or "location" not in p:
            continue
        vistos.add(p.get("id"))
        tipo = TIPOS.get(p.get("primaryType", ""), "")
        if not tipo:
            tipo = "Mercado" if "mercado" in normalizar_texto(p.get("displayName", {}).get("text", "")) else "Tienda"
        salida.append(_lugar(p.get("displayName", {}).get("text", "Sin nombre"), tipo, p["location"]["latitude"],
                             p["location"]["longitude"], "Google Maps",
                             abierto=(p.get("currentOpeningHours") or {}).get("openNow"),
                             direccion=p.get("formattedAddress", ""), valoracion=p.get("rating"),
                             mapa=p.get("googleMapsUri", "")))
    return salida


def _osm(lat, lon, radio_m):
    # Grados aproximados del radio; Nominatim pide como máximo una consulta por segundo.
    d_lat = radio_m / 111_000
    d_lon = d_lat / max(0.2, abs(math.cos(math.radians(lat))))
    caja = f"{lon - d_lon},{lat + d_lat},{lon + d_lon},{lat - d_lat}"
    salida = []
    for i, q in enumerate(("[supermarket]", "[marketplace]", "[convenience]", "[greengrocer]")):
        if i:
            time.sleep(1.05)
        try:
            r = requests.get("https://nominatim.openstreetmap.org/search", headers=CABECERAS, timeout=12,
                             params={"q": q, "format": "jsonv2", "limit": 25, "bounded": 1, "viewbox": caja,
                                     "accept-language": "es"})
            res = r.json() if r.ok else []
        except (requests.RequestException, ValueError):
            continue
        for x in res:
            nombre = x.get("name") or ""
            if not nombre or nombre.lower() == "tienda":
                continue
            # En OSM muchos lugares están marcados como mercado sin serlo («Moto reyes»).
            if x.get("type") == "marketplace" and not any(w in normalizar_texto(nombre) for w in MERCADO):
                continue
            salida.append(_lugar(nombre, TIPOS.get(x.get("type"), "Tienda"), float(x["lat"]), float(x["lon"]),
                                 "OpenStreetMap", direccion=x.get("display_name", "")))
    return salida


def tiendas_cercanas(lat, lon, radio_m=2000, clave=""):
    """Tiendas y mercados dentro del radio, del más cercano al más lejano.

    Devuelve (lugares, fuente). Con clave usa Google Maps; si Google falla, lanza ErrorGoogle.
    """
    lugares = _google(lat, lon, radio_m, clave) if clave else _osm(lat, lon, radio_m)
    unicos = {}
    for p in lugares:
        p["km"] = distancia_km((lat, lon), (p["lat"], p["lon"]))
        clave_u = (normalizar_texto(p["nombre"]), round(p["lat"], 3), round(p["lon"], 3))
        if p["km"] * 1000 <= radio_m * 1.15 and clave_u not in unicos:
            unicos[clave_u] = p
    return sorted(unicos.values(), key=lambda p: p["km"]), ("Google Maps" if clave else "OpenStreetMap")


def cadena_de(nombre_lugar, tiendas):
    """Si el lugar pertenece a una cadena con tienda online (Plaza Vea, Wong…), devuelve (nombre, url)."""
    n = normalizar_texto(nombre_lugar)
    for nombre, base in sorted(tiendas, key=lambda t: -len(t[0])):
        if normalizar_texto(nombre) in n:
            return nombre, base
    return None
