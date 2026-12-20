"""Informes descargables (Excel). Sin Streamlit, para poder probarlos aparte."""
from io import BytesIO

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from . import analisis as an

ANIL = "22306B"
CAL = "EDEFF2"
_TITULO = Font(name="Arial", size=14, bold=True, color=ANIL)
_CABECERA = Font(name="Arial", bold=True, color="FFFFFF")
_FONDO_CABECERA = PatternFill("solid", fgColor=ANIL)
_NORMAL = Font(name="Arial", size=10)
_NEGRITA = Font(name="Arial", size=10, bold=True)
_FONDO_TOTAL = PatternFill("solid", fgColor=CAL)


def _formato_moneda(moneda):
    return f'"{moneda} "#,##0.00;[Red]-"{moneda} "#,##0.00'


def _tabla(hoja, fila, columnas, filas, formatos, anchos=None):
    """Escribe una tabla con cabecera desde la fila dada; devuelve la fila siguiente a la tabla."""
    for c, nombre in enumerate(columnas, start=1):
        celda = hoja.cell(row=fila, column=c, value=nombre)
        celda.font, celda.fill = _CABECERA, _FONDO_CABECERA
        celda.alignment = Alignment(horizontal="center")
    for i, valores in enumerate(filas, start=fila + 1):
        for c, valor in enumerate(valores, start=1):
            celda = hoja.cell(row=i, column=c, value=valor)
            celda.font = _NORMAL
            if formatos.get(c):
                celda.number_format = formatos[c]
    for c, ancho in enumerate(anchos or [], start=1):
        hoja.column_dimensions[get_column_letter(c)].width = max(hoja.column_dimensions[get_column_letter(c)].width or 0,
                                                                 ancho)
    return fila + len(filas) + 1


def excel_movimientos(d, etiqueta, moneda="S/"):
    """Libro con dos hojas: «Resumen» (totales, categorías y medios) y «Movimientos» (el detalle)."""
    dinero = _formato_moneda(moneda)
    libro = Workbook()

    # --- Movimientos -------------------------------------------------------------------
    movs = libro.active
    movs.title = "Movimientos"
    datos = d.sort_values("fecha")
    medio = datos["medio"] if "medio" in datos else pd.Series("Efectivo", index=datos.index)
    filas = [(f.date() if pd.notna(f) else None, t, c, desc, m, monto)
             for f, t, c, desc, m, monto in zip(datos["fecha"], datos["tipo"], datos["categoria"],
                                                datos["descripcion"], medio, datos["monto"])]
    fin = _tabla(movs, 1, ["Fecha", "Tipo", "Categoría", "Descripción", "Medio de pago", "Monto"], filas,
                 {1: "DD/MM/YYYY", 6: dinero}, [12, 10, 16, 34, 18, 14])
    movs.freeze_panes = "A2"
    movs.auto_filter.ref = f"A1:F{max(fin - 1, 1)}"

    # --- Resumen (con fórmulas que leen la hoja Movimientos) ---------------------------
    res = libro.create_sheet("Resumen", 0)
    res["A1"] = f"Planificador de gastos: {etiqueta}"
    res["A1"].font = _TITULO
    ultima = max(fin - 1, 2)
    rango_tipo, rango_monto = f"Movimientos!$B$2:$B${ultima}", f"Movimientos!$F$2:$F${ultima}"
    totales = [("Ingresos", f'=SUMIFS({rango_monto},{rango_tipo},"Ingreso")'),
               ("Gastos", f'=SUMIFS({rango_monto},{rango_tipo},"Gasto")'),
               ("Saldo", "=B4-B5")]
    for i, (nombre, formula) in enumerate(totales, start=4):
        res.cell(row=i, column=1, value=nombre).font = _NEGRITA
        celda = res.cell(row=i, column=2, value=formula)
        celda.number_format, celda.font = dinero, _NEGRITA
    res["A3"], res["B3"] = "Concepto", "Monto"
    for c in ("A3", "B3"):
        res[c].font, res[c].fill = _CABECERA, _FONDO_CABECERA
    for c in ("A6", "B6"):
        res[c].fill = _FONDO_TOTAL

    gastos = an.gasto_por_categoria(d)
    fila = 8
    res.cell(row=fila - 1, column=1, value="Gastos por categoría").font = _NEGRITA
    filas_cat = []
    for i, cat in enumerate(gastos.index, start=fila + 1):
        filas_cat.append((cat, f'=SUMIFS({rango_monto},{rango_tipo},"Gasto",Movimientos!$C$2:$C${ultima},A{i})',
                          f"=IF($B$5=0,0,B{i}/$B$5)"))
    fila = _tabla(res, fila, ["Categoría", "Gastado", "% del gasto"], filas_cat, {2: dinero, 3: "0.0%"}, [24, 16, 13])

    por_medio = an.gasto_por_medio(d)
    fila += 1
    res.cell(row=fila, column=1, value="Gastos por medio de pago").font = _NEGRITA
    fila += 1
    filas_med = []
    for i, med in enumerate(por_medio.index, start=fila + 1):
        filas_med.append((med, f'=SUMIFS({rango_monto},{rango_tipo},"Gasto",Movimientos!$E$2:$E${ultima},A{i})',
                          f"=IF($B$5=0,0,B{i}/$B$5)"))
    _tabla(res, fila, ["Medio", "Gastado", "% del gasto"], filas_med, {2: dinero, 3: "0.0%"})

    salida = BytesIO()
    libro.save(salida)
    return salida.getvalue()
