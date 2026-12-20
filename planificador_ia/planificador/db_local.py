"""Base de datos local SQLite (finanzas.db), para usar la app sin internet."""
import calendar
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime

import pandas as pd

from .config import DB_PATH, MEDIO_DEFECTO
from .ejemplo import AJUSTES_POR_DEFECTO, datos_ejemplo


@contextmanager
def conexion():
    conn = sqlite3.connect(DB_PATH)
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with conexion() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS movimientos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha TEXT NOT NULL, tipo TEXT NOT NULL, categoria TEXT NOT NULL,
                monto REAL NOT NULL, descripcion TEXT, medio TEXT NOT NULL DEFAULT 'Efectivo'
            );
            CREATE TABLE IF NOT EXISTS configuracion (clave TEXT PRIMARY KEY, valor REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS ajustes (clave TEXT PRIMARY KEY, valor TEXT);
            CREATE TABLE IF NOT EXISTS presupuestos (categoria TEXT PRIMARY KEY, monto REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS metas (
                id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT NOT NULL, icono TEXT,
                objetivo REAL NOT NULL, ahorrado REAL NOT NULL DEFAULT 0, fecha_limite TEXT, creada TEXT
            );
            CREATE TABLE IF NOT EXISTS recurrentes (
                id INTEGER PRIMARY KEY AUTOINCREMENT, descripcion TEXT NOT NULL, tipo TEXT NOT NULL,
                categoria TEXT NOT NULL, monto REAL NOT NULL, dia INTEGER NOT NULL,
                activo INTEGER NOT NULL DEFAULT 1, ultimo_mes TEXT
            );
            CREATE TABLE IF NOT EXISTS lista_compras (
                id INTEGER PRIMARY KEY AUTOINCREMENT, producto TEXT NOT NULL, cantidad INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS precios (
                id INTEGER PRIMARY KEY AUTOINCREMENT, fecha TEXT, pais TEXT, consulta TEXT,
                tienda TEXT, nombre TEXT, precio REAL, url TEXT
            );
        """)
        # Migración: medio de pago (bases creadas antes de esta columna).
        columnas = {c[1] for c in conn.execute("PRAGMA table_info(movimientos)")}
        if "medio" not in columnas:
            conn.execute("ALTER TABLE movimientos ADD COLUMN medio TEXT NOT NULL DEFAULT 'Efectivo'")
        # Migración: la antigua «meta_ahorro» única pasa a ser la primera meta.
        migrada = conn.execute("SELECT valor FROM ajustes WHERE clave = 'meta_migrada'").fetchone()
        if not migrada:
            fila = conn.execute("SELECT valor FROM configuracion WHERE clave = 'meta_ahorro'").fetchone()
            hay_metas = conn.execute("SELECT COUNT(*) FROM metas").fetchone()[0]
            if fila and not hay_metas:
                conn.execute("INSERT INTO metas (nombre, icono, objetivo, ahorrado, creada) VALUES (?, ?, ?, 0, ?)",
                             ("Mi meta de ahorro", "flag", float(fila[0]), date.today().isoformat()))
            conn.execute("INSERT OR REPLACE INTO ajustes VALUES ('meta_migrada', '1')")


# --- Ajustes ------------------------------------------------------------------


def obtener_ajustes():
    with conexion() as conn:
        filas = dict(conn.execute("SELECT clave, valor FROM ajustes").fetchall())
    return {**AJUSTES_POR_DEFECTO, **{k: v for k, v in filas.items() if v is not None}}


def guardar_ajustes(**valores):
    with conexion() as conn:
        conn.executemany("INSERT OR REPLACE INTO ajustes (clave, valor) VALUES (?, ?)",
                         [(k, str(v)) for k, v in valores.items()])


# --- Movimientos --------------------------------------------------------------
def obtener_movimientos():
    with conexion() as conn:
        df = pd.read_sql_query("SELECT * FROM movimientos ORDER BY fecha DESC, id DESC", conn)
    df["fecha"] = pd.to_datetime(df["fecha"], errors="coerce")
    df["mes"] = df["fecha"].dt.strftime("%Y-%m")
    df["descripcion"] = df["descripcion"].fillna("")
    df["medio"] = df["medio"].fillna(MEDIO_DEFECTO)
    return df


def _fila_mov(f):
    return (str(f["fecha"])[:10], f["tipo"], f["categoria"], float(f["monto"]), f.get("descripcion", "") or "",
            f.get("medio") or MEDIO_DEFECTO)


_INSERTAR = "INSERT INTO movimientos (fecha, tipo, categoria, monto, descripcion, medio) VALUES (?, ?, ?, ?, ?, ?)"


def agregar_movimientos(filas):
    """filas: lista de dicts con fecha (date), tipo, categoria, monto, descripcion y medio (opcional)."""
    with conexion() as conn:
        conn.executemany(_INSERTAR, [_fila_mov(f) for f in filas])


def aplicar_cambios(nuevos, actualizados, borrados):
    with conexion() as conn:
        conn.executemany(_INSERTAR, [_fila_mov(f) for f in nuevos])
        for mov_id, f in actualizados:
            conn.execute("UPDATE movimientos SET fecha=?, tipo=?, categoria=?, monto=?, descripcion=?, medio=? WHERE id=?",
                         (*_fila_mov(f), mov_id))
        conn.executemany("DELETE FROM movimientos WHERE id = ?", [(i,) for i in borrados])


# --- Presupuestos ---------------------------------------------------------------
def obtener_presupuestos():
    with conexion() as conn:
        return {c: m for c, m in conn.execute("SELECT categoria, monto FROM presupuestos") if m and m > 0}


def guardar_presupuestos(limites):
    with conexion() as conn:
        conn.execute("DELETE FROM presupuestos")
        conn.executemany("INSERT INTO presupuestos VALUES (?, ?)",
                         [(c, float(m)) for c, m in limites.items() if m and m > 0])


# --- Metas ------------------------------------------------------------------------
def obtener_metas():
    with conexion() as conn:
        df = pd.read_sql_query("SELECT * FROM metas ORDER BY id", conn)
    df["fecha_limite"] = pd.to_datetime(df["fecha_limite"], errors="coerce")
    return df


def crear_meta(nombre, icono, objetivo, ahorrado, fecha_limite):
    with conexion() as conn:
        conn.execute("INSERT INTO metas (nombre, icono, objetivo, ahorrado, fecha_limite, creada) VALUES (?, ?, ?, ?, ?, ?)",
                     (nombre, icono, float(objetivo), float(ahorrado),
                      fecha_limite.isoformat() if fecha_limite else None, date.today().isoformat()))


def mover_ahorro_meta(meta_id, monto):
    """Suma (o resta, si es negativo) al ahorro de una meta, sin bajar de cero."""
    with conexion() as conn:
        conn.execute("UPDATE metas SET ahorrado = MAX(0, ahorrado + ?) WHERE id = ?", (float(monto), int(meta_id)))


def eliminar_meta(meta_id):
    with conexion() as conn:
        conn.execute("DELETE FROM metas WHERE id = ?", (int(meta_id),))


# --- Gastos e ingresos fijos ------------------------------------------------------
def obtener_recurrentes():
    with conexion() as conn:
        df = pd.read_sql_query("SELECT * FROM recurrentes ORDER BY dia, id", conn)
    df["activo"] = df["activo"].astype(bool)
    return df


def guardar_recurrentes(nuevos, actualizados, borrados, hoy=None):
    """Los nuevos cuyo día ya pasó este mes empiezan a registrarse el próximo mes."""
    hoy = hoy or date.today()
    mes = hoy.strftime("%Y-%m")
    with conexion() as conn:
        for f in nuevos:
            conn.execute(
                "INSERT INTO recurrentes (descripcion, tipo, categoria, monto, dia, activo, ultimo_mes) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (f["descripcion"], f["tipo"], f["categoria"], f["monto"], f["dia"], int(f["activo"]),
                 mes if f["dia"] < hoy.day else None))
        for rid, f in actualizados:
            conn.execute("UPDATE recurrentes SET descripcion=?, tipo=?, categoria=?, monto=?, dia=?, activo=? WHERE id=?",
                         (f["descripcion"], f["tipo"], f["categoria"], f["monto"], f["dia"], int(f["activo"]), rid))
        conn.executemany("DELETE FROM recurrentes WHERE id = ?", [(i,) for i in borrados])


def registrar_fijos_pendientes(hoy=None):
    """Registra los fijos activos cuyo día ya llegó y aún no se anotaron este mes."""
    hoy = hoy or date.today()
    mes = hoy.strftime("%Y-%m")
    ultimo = calendar.monthrange(hoy.year, hoy.month)[1]
    registrados = []
    with conexion() as conn:
        filas = conn.execute(
            "SELECT id, descripcion, tipo, categoria, monto, dia FROM recurrentes "
            "WHERE activo = 1 AND (ultimo_mes IS NULL OR ultimo_mes < ?)", (mes,)).fetchall()
        for rid, desc, tipo, cat, monto, dia in filas:
            dia_real = min(int(dia), ultimo)
            if dia_real > hoy.day:
                continue
            conn.execute("INSERT INTO movimientos (fecha, tipo, categoria, monto, descripcion) VALUES (?, ?, ?, ?, ?)",
                         (date(hoy.year, hoy.month, dia_real).isoformat(), tipo, cat, monto, f"{desc} (fijo)"))
            conn.execute("UPDATE recurrentes SET ultimo_mes = ? WHERE id = ?", (mes, rid))
            registrados.append(desc)
    return registrados


# --- Lista de compras e historial de precios ---------------------------------------
def obtener_lista():
    with conexion() as conn:
        return pd.read_sql_query("SELECT producto, cantidad FROM lista_compras ORDER BY id", conn)


def guardar_lista(filas):
    with conexion() as conn:
        conn.execute("DELETE FROM lista_compras")
        conn.executemany("INSERT INTO lista_compras (producto, cantidad) VALUES (?, ?)",
                         [(p.strip(), max(1, int(c))) for p, c in filas if p and str(p).strip()])


def guardar_precios(pais, filas):
    ahora = datetime.now().isoformat(timespec="seconds")
    with conexion() as conn:
        conn.executemany(
            "INSERT INTO precios (fecha, pais, consulta, tienda, nombre, precio, url) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(ahora, pais, f["consulta"], f["tienda"], f["producto"], f["precio"], f["url"]) for f in filas])


def consultas_con_historial(pais):
    with conexion() as conn:
        return [c for (c,) in conn.execute(
            "SELECT consulta FROM precios WHERE pais = ? GROUP BY lower(consulta) ORDER BY MAX(fecha) DESC", (pais,))]


def historial_precios(pais, consulta):
    with conexion() as conn:
        df = pd.read_sql_query(
            "SELECT fecha, tienda, nombre, precio FROM precios WHERE pais = ? AND lower(consulta) = lower(?) ORDER BY fecha",
            conn, params=(pais, consulta))
    df["fecha"] = pd.to_datetime(df["fecha"], errors="coerce")
    return df


# --- Datos de ejemplo y borrado ------------------------------------------------------
def cargar_datos_ejemplo(hoy=None):
    """Reemplaza todo por tres meses de datos de ejemplo, con presupuestos, metas y fijos."""
    d = datos_ejemplo(hoy)
    with conexion() as conn:
        for tabla in ("movimientos", "presupuestos", "metas", "recurrentes", "lista_compras"):
            conn.execute(f"DELETE FROM {tabla}")
        conn.executemany(_INSERTAR, [_fila_mov(m) for m in d["movimientos"]])
        conn.executemany("INSERT INTO presupuestos VALUES (?, ?)", list(d["presupuestos"].items()))
        conn.executemany("INSERT INTO metas (nombre, icono, objetivo, ahorrado, fecha_limite, creada) VALUES (?, ?, ?, ?, ?, ?)",
                         [(m["nombre"], m["icono"], m["objetivo"], m["ahorrado"], m["fecha_limite"], m["creada"])
                          for m in d["metas"]])
        conn.executemany(
            "INSERT INTO recurrentes (descripcion, tipo, categoria, monto, dia, activo, ultimo_mes) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(r["descripcion"], r["tipo"], r["categoria"], r["monto"], r["dia"], int(r["activo"]), r["ultimo_mes"])
             for r in d["recurrentes"]])
        conn.executemany("INSERT INTO lista_compras (producto, cantidad) VALUES (?, ?)", d["lista"])


def borrar_todo():
    with conexion() as conn:
        for tabla in ("movimientos", "presupuestos", "metas", "recurrentes", "lista_compras", "precios"):
            conn.execute(f"DELETE FROM {tabla}")
