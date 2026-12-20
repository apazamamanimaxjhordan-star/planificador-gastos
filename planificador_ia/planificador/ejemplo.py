"""Valores por defecto y datos de ejemplo, comunes a la base local y a la nube."""
import calendar
from datetime import date

from .config import DESEOS

AJUSTES_POR_DEFECTO = {"pais": "PE", "ciudad": "", "moneda": "", "auto_fijos": "1",
                       "alertas": "1", "api_key": "", "modelo": "", "nombre": ""}


def datos_ejemplo(hoy=None):
    """Tres meses de movimientos, presupuestos, metas, fijos y una lista de compras."""
    hoy = hoy or date.today()
    plantilla = [  # (día, tipo, categoría, monto, descripción)
        (1, "Ingreso", "Salario", 2500.0, "Sueldo mensual"),
        (2, "Gasto", "Vivienda", 700.0, "Alquiler (fijo)"),
        (3, "Gasto", "Transporte", 180.0, "Pasajes del mes"),
        (5, "Gasto", "Alimentación", 320.0, "Mercado"),
        (10, "Gasto", "Servicios", 89.0, "Internet y celular (fijo)"),
        (12, "Gasto", "Salud", 80.0, "Farmacia"),
        (15, "Gasto", "Entretenimiento", 250.0, "Salidas y streaming"),
        (18, "Gasto", "Alimentación", 210.0, "Comidas fuera"),
        (20, "Gasto", "Otros", 120.0, "Gastos varios"),
    ]
    factor_por_mes = {2: 0.9, 1: 1.0, 0: 1.4}
    movs = []

    medios = {"Salario": "Transferencia", "Freelance": "Yape", "Vivienda": "Transferencia", "Servicios": "Tarjeta de débito",
              "Transporte": "Efectivo", "Alimentación": "Yape", "Salud": "Tarjeta de débito",
              "Entretenimiento": "Tarjeta de crédito", "Ropa": "Tarjeta de crédito", "Otros": "Efectivo"}

    def mov(fecha, tipo, cat, monto, desc):
        movs.append({"fecha": fecha.isoformat(), "tipo": tipo, "categoria": cat, "monto": monto, "descripcion": desc,
                     "medio": medios.get(cat, "Efectivo")})

    for atras in (2, 1, 0):
        idx = hoy.year * 12 + hoy.month - 1 - atras
        anio, mes = idx // 12, idx % 12 + 1
        tope = hoy.day if atras == 0 else calendar.monthrange(anio, mes)[1]
        for dia, tipo, cat, monto, desc in plantilla:
            factor = factor_por_mes[atras] if (cat in DESEOS or cat == "Alimentación") else 1.0
            mov(date(anio, mes, min(dia, tope)), tipo, cat, round(monto * factor, 2), desc)
        if atras == 1:
            mov(date(anio, mes, min(22, tope)), "Ingreso", "Freelance", 400.0, "Proyecto extra")
        if atras == 2:
            mov(date(anio, mes, min(25, tope)), "Gasto", "Ropa", 160.0, "Zapatillas")

    mes_actual = hoy.strftime("%Y-%m")
    return {
        "movimientos": movs,
        "presupuestos": {"Alimentación": 650.0, "Transporte": 200.0, "Vivienda": 700.0, "Servicios": 100.0,
                         "Salud": 100.0, "Entretenimiento": 250.0, "Ropa": 100.0, "Otros": 150.0},
        "metas": [
            {"nombre": "Fondo de emergencia", "icono": "health_and_safety", "objetivo": 3000.0, "ahorrado": 1200.0,
             "fecha_limite": None, "creada": hoy.isoformat()},
            {"nombre": "Viaje de vacaciones", "icono": "flight", "objetivo": 1800.0, "ahorrado": 450.0,
             "fecha_limite": date(hoy.year + 1, 7, 15).isoformat(), "creada": hoy.isoformat()},
        ],
        "recurrentes": [
            {"descripcion": "Alquiler", "tipo": "Gasto", "categoria": "Vivienda", "monto": 700.0, "dia": 2,
             "activo": True, "ultimo_mes": mes_actual},
            {"descripcion": "Internet y celular", "tipo": "Gasto", "categoria": "Servicios", "monto": 89.0, "dia": 10,
             "activo": True, "ultimo_mes": mes_actual if hoy.day >= 10 else None},
            {"descripcion": "Netflix", "tipo": "Gasto", "categoria": "Entretenimiento", "monto": 35.0, "dia": 28,
             "activo": True, "ultimo_mes": None},
        ],
        "lista": [("Arroz 1kg", 2), ("Aceite vegetal", 1), ("Leche", 6), ("Huevos", 1), ("Azúcar 1kg", 1)],
    }
