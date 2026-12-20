from datetime import date

import pandas as pd
import pytest

from planificador import analisis as an

HOY = date(2026, 12, 19)


@pytest.mark.parametrize("texto, monto, categoria, medio, fecha", [
    ("almuerzo 15.50", 15.5, "Alimentación", "Efectivo", HOY),
    ("taxi 12 ayer con yape", 12.0, "Transporte", "Yape", date(2026, 12, 18)),
    ("menú 10 plin", 10.0, "Alimentación", "Plin", HOY),
    ("polo 45 tarjeta de crédito", 45.0, "Ropa", "Tarjeta de crédito", HOY),
    ("pagué con tarjeta 30 farmacia", 30.0, "Salud", "Tarjeta de débito", HOY),
    ("arroz 2kg 7.80", 7.8, "Alimentación", "Efectivo", HOY),
    ("netflix 35 05/12", 35.0, "Entretenimiento", "Efectivo", date(2026, 12, 5)),
])
def test_interpretar_linea(texto, monto, categoria, medio, fecha):
    f = an.interpretar_linea(texto, HOY)
    assert (f["monto"], f["categoria"], f["medio"], f["fecha"]) == (monto, categoria, medio, fecha)
    assert f["tipo"] == "Gasto"


def test_interpretar_linea_ingreso_y_descripcion_limpia():
    f = an.interpretar_linea("sueldo 2500 transferencia", HOY)
    assert (f["tipo"], f["categoria"], f["medio"], f["descripcion"]) == ("Ingreso", "Salario", "Transferencia", "Sueldo")
    assert an.interpretar_linea("menú 10 plin", HOY)["descripcion"] == "Menú"


def test_interpretar_linea_sin_monto():
    assert an.interpretar_linea("almuerzo", HOY) is None
    assert an.interpretar_linea("   ", HOY) is None


def test_enumerar():
    assert an.enumerar([]) == ""
    assert an.enumerar(["A"]) == "A"
    assert an.enumerar(["A", "B", "C"]) == "A, B y C"


def test_desplazar_mes_cruza_anios():
    assert an.desplazar_mes(2026, 1, -1) == (2025, 12)
    assert an.desplazar_mes(2026, 12, 1) == (2027, 1)
    assert an.mes_anterior("2026-01") == "2025-12"


def _df(filas):
    df = pd.DataFrame(filas, columns=["id", "fecha", "tipo", "categoria", "monto", "descripcion", "medio"])
    df["fecha"] = pd.to_datetime(df["fecha"])
    df["mes"] = df["fecha"].dt.strftime("%Y-%m")
    return df


DF = _df([
    (1, "2026-12-01", "Ingreso", "Salario", 2000.0, "Sueldo", "Transferencia"),
    (2, "2026-12-02", "Gasto", "Vivienda", 700.0, "Alquiler", "Transferencia"),
    (3, "2026-12-05", "Gasto", "Alimentación", 300.0, "Mercado", "Yape"),
    (4, "2026-12-10", "Gasto", "Entretenimiento", 200.0, "Cine", "Tarjeta de crédito"),
])


def test_totales_y_503020():
    assert an.totales(DF) == (2000.0, 1200.0, 800.0)
    b = an.desglose_503020(DF)
    assert b == {"necesidades": 50.0, "deseos": 10.0, "ahorro": 40.0}


def test_gasto_por_medio():
    medios = an.gasto_por_medio(DF)
    assert medios.to_dict() == {"Transferencia": 700.0, "Yape": 300.0, "Tarjeta de crédito": 200.0}


def test_presupuesto_superado():
    est = an.estado_presupuestos(DF, {"Alimentación": 250.0, "Vivienda": 800.0})
    fila = est.iloc[0]
    assert fila["categoria"] == "Alimentación" and fila["restante"] == -50.0


def test_proyeccion_no_proyecta_fijos():
    p = an.proyeccion_mes(DF, "2026-12", date(2026, 12, 10))
    # Vivienda es fija: solo 500 de gastos variables en 10 días -> 50 por día
    assert p["diario"] == 50.0
    assert p["proyectado"] == 1200.0 + 50.0 * 21
    assert an.proyeccion_mes(DF, "2026-11", date(2026, 12, 10)) is None


def test_calcular_cambios_detecta_nuevos_editados_y_borrados():
    original = DF[["id", "fecha", "tipo", "categoria", "monto", "descripcion", "medio"]].copy()
    original["fecha"] = original["fecha"].dt.date
    editado = original.copy()
    editado.loc[0, "medio"] = "Yape"            # editado
    editado = editado.drop(index=3)              # borrado
    editado.loc[9] = [None, date(2026, 12, 15), "Gasto", "Transporte", 8.0, "Taxi", "Efectivo"]  # nuevo
    editado.loc[10] = [None, None, None, None, None, None, None]  # fila vacía: se ignora
    nuevos, actualizados, borrados, errores = an.calcular_cambios(original, editado)
    assert errores == []
    assert [n["descripcion"] for n in nuevos] == ["Taxi"]
    assert [(i, f["medio"]) for i, f in actualizados] == [(1, "Yape")]
    assert borrados == [4]


def test_validar_fila_rechaza_categoria_de_otro_tipo():
    f = an.normalizar_fila({"fecha": "2026-12-01", "tipo": "Ingreso", "categoria": "Ropa", "monto": 10})
    assert "no es válida" in an.validar_fila(f)
    assert an.normalizar_fila({"medio": "yape"})["medio"] == "Yape"
    assert an.normalizar_fila({"medio": "cualquier cosa"})["medio"] == "Efectivo"


@pytest.mark.parametrize("nombre, consulta, esperado", [
    ("Leche Entera UHT GLORIA Caja 946ml", "leche", True),
    ("Trozos de Atún en Aceite BELL'S Lata 140g", "atún", True),
    ("Filete de Atún en Aceite Vegetal 140g", "atun", True),
    ("Huevos Pardos BELL'S Paquete 8un", "huevos", True),
    ("Azúcar Rubia BELL'S Bolsa 1Kg", "azúcar 1kg", True),
    ("Chocolate con Leche Sin Azúcares", "leche", False),
    ("Extractor de leche materna manual", "leche", False),
    ("Bolsas preesterilizadas para Leche AVENT", "leche", False),
    ("Lechero 1.8L Acero Orange", "leche", False),
    ("Comida para Perros Canbo Adultos con arroz", "arroz", False),
    ("Sustrato Orgánico Cascarilla de Arroz", "arroz", False),
    ("Tama Gourmet Atún 85g - Mousse para Gato", "atún", False),
])
def test_filtro_de_productos(nombre, consulta, esperado):
    from planificador import precios
    assert precios.es_el_producto(nombre, precios.palabras_clave(consulta)) is esperado
