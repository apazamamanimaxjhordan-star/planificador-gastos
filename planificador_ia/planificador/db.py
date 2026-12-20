"""Punto único de acceso a los datos.

Por defecto usa la base local (db_local, SQLite). Cuando el usuario inicia sesión en la
versión en internet, app.py llama a usar(db_nube) y todo pasa a Supabase.
Las páginas siempre llaman db.funcion(...) sin saber cuál está activa.

Caché por sesión: Streamlit vuelve a ejecutar todo el script en cada clic, y sin caché
cada clic repetía cuatro o cinco consultas a Supabase. Las lecturas (obtener_*,
consultas_con_historial, historial_precios) se guardan en st.session_state hasta
que cualquier escritura las invalida, o como máximo TTL segundos (por si el mismo
usuario cambia algo desde otra pestaña).
"""
import copy
import time

from . import db_local
from .ejemplo import AJUSTES_POR_DEFECTO  # noqa: F401

TTL = 60
_CLAVE = "_db_cache"
_LECTURAS = ("obtener_", "consultas_con_historial", "historial_precios")
_SIN_EFECTO = {"exportar", "init_db"}

_activo = db_local


def usar(modulo):
    global _activo
    if modulo is not _activo:
        limpiar_cache()
    _activo = modulo


def en_nube():
    return _activo is not db_local


def _estado():
    """st.session_state si hay una sesión de Streamlit; si no (pruebas, scripts), None."""
    try:
        import streamlit as st
        from streamlit.runtime.scriptrunner import get_script_run_ctx
        return st.session_state if get_script_run_ctx() is not None else None
    except Exception:
        return None


def limpiar_cache():
    estado = _estado()
    if estado is not None:
        estado.pop(_CLAVE, None)


def _copia(valor):
    # Las páginas modifican lo que reciben (p. ej. df["fecha"] = ...); se entrega una copia
    # para que nunca alteren lo guardado en caché.
    return valor.copy() if hasattr(valor, "copy") and not isinstance(valor, (str, bytes)) else copy.copy(valor)


def _leer(nombre, funcion):
    def envuelta(*args, **kwargs):
        estado = _estado()
        if estado is None:
            return funcion(*args, **kwargs)
        cache = estado.setdefault(_CLAVE, {})
        clave = (nombre, args, tuple(sorted(kwargs.items())))
        guardado = cache.get(clave)
        if guardado and time.monotonic() - guardado[0] < TTL:
            return _copia(guardado[1])
        valor = funcion(*args, **kwargs)
        cache[clave] = (time.monotonic(), valor)
        return _copia(valor)
    return envuelta


def _escribir(funcion):
    def envuelta(*args, **kwargs):
        try:
            return funcion(*args, **kwargs)
        finally:
            limpiar_cache()
    return envuelta


def __getattr__(nombre):
    funcion = getattr(_activo, nombre)
    if not callable(funcion) or nombre.startswith("_"):
        return funcion
    if nombre.startswith(_LECTURAS):
        return _leer(nombre, funcion)
    if nombre in _SIN_EFECTO:
        return funcion
    return _escribir(funcion)
