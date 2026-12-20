from datetime import date

from openpyxl import load_workbook
from io import BytesIO

from planificador import db, informes


def test_movimientos_con_medio_de_pago(base_temporal):
    base_temporal.agregar_movimientos([
        {"fecha": date(2026, 12, 1), "tipo": "Gasto", "categoria": "Transporte", "monto": 8, "descripcion": "Taxi",
         "medio": "Yape"},
        {"fecha": date(2026, 12, 2), "tipo": "Gasto", "categoria": "Otros", "monto": 5, "descripcion": "Sin medio"},
    ])
    df = base_temporal.obtener_movimientos()
    assert dict(zip(df["descripcion"], df["medio"])) == {"Taxi": "Yape", "Sin medio": "Efectivo"}


def test_migracion_agrega_columna_medio(tmp_path, monkeypatch):
    import sqlite3
    from planificador import db_local
    ruta = tmp_path / "vieja.db"
    with sqlite3.connect(ruta) as conn:  # una base creada antes de existir «medio»
        conn.execute("CREATE TABLE movimientos (id INTEGER PRIMARY KEY AUTOINCREMENT, fecha TEXT NOT NULL, "
                     "tipo TEXT NOT NULL, categoria TEXT NOT NULL, monto REAL NOT NULL, descripcion TEXT)")
        conn.execute("INSERT INTO movimientos (fecha, tipo, categoria, monto, descripcion) "
                     "VALUES ('2026-01-01', 'Gasto', 'Otros', 3, 'antiguo')")
    monkeypatch.setattr(db_local, "DB_PATH", ruta)
    db_local.init_db()
    db_local.init_db()  # dos veces: la migración no debe fallar si ya se aplicó
    assert db_local.obtener_movimientos()["medio"].tolist() == ["Efectivo"]


def test_editar_y_borrar(base_temporal):
    base_temporal.agregar_movimientos([{"fecha": date(2026, 12, 1), "tipo": "Gasto", "categoria": "Otros",
                                        "monto": 10, "descripcion": "a"}])
    mov_id = int(base_temporal.obtener_movimientos()["id"].iloc[0])
    base_temporal.aplicar_cambios([], [(mov_id, {"fecha": date(2026, 12, 3), "tipo": "Gasto", "categoria": "Ropa",
                                                 "monto": 20.0, "descripcion": "b", "medio": "Plin"})], [])
    fila = base_temporal.obtener_movimientos().iloc[0]
    assert (fila["categoria"], fila["monto"], fila["medio"]) == ("Ropa", 20.0, "Plin")
    base_temporal.aplicar_cambios([], [], [mov_id])
    assert base_temporal.obtener_movimientos().empty


def test_datos_de_ejemplo(base_temporal):
    base_temporal.cargar_datos_ejemplo(date(2026, 12, 19))
    df = base_temporal.obtener_movimientos()
    assert len(df) > 20 and set(df["medio"]) > {"Yape", "Efectivo"}
    assert len(base_temporal.obtener_metas()) == 2


def test_fachada_db_sin_streamlit_no_cachea(base_temporal):
    """Fuera de una sesión de Streamlit (pruebas, scripts) db lee directo de la base."""
    db.usar(base_temporal)
    assert db.obtener_movimientos().empty
    db.agregar_movimientos([{"fecha": date(2026, 12, 1), "tipo": "Gasto", "categoria": "Otros", "monto": 1,
                             "descripcion": "x"}])
    assert len(db.obtener_movimientos()) == 1


def test_excel_resumen_con_formulas(base_temporal):
    base_temporal.cargar_datos_ejemplo(date(2026, 12, 19))
    df = base_temporal.obtener_movimientos()
    libro = load_workbook(BytesIO(informes.excel_movimientos(df, "Diciembre 2026")))
    assert libro.sheetnames == ["Resumen", "Movimientos"]
    movs = libro["Movimientos"]
    assert movs.max_row == len(df) + 1
    assert [c.value for c in movs[1]] == ["Fecha", "Tipo", "Categoría", "Descripción", "Medio de pago", "Monto"]
    assert str(libro["Resumen"]["B5"].value).startswith("=SUMIFS(")
