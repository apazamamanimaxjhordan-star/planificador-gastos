import streamlit as st

from .. import analisis as an
from .. import ia
from .. import ui

PREGUNTAS = [
    "¿En qué estoy gastando de más?",
    "Hazme un plan para ahorrar 20% el próximo mes",
    "¿Cuánto debería tener en mi fondo de emergencia?",
    "Ideas para gastar menos en comida",
]


def _sin_clave(ctx):
    st.info("Esta función usa Claude (Anthropic). Configura `ANTHROPIC_API_KEY` en `.env` o pega tu API Key en **Ajustes**.",
            icon=":material/key:")
    ui.enlace(ctx, "ajustes", label="Ir a Ajustes", icon=":material/settings:")


def _diagnostico(ctx, proy):
    izq, der = st.columns([1.5, 1])
    with izq:
        diag, rec = an.analizar(ctx.d, ctx.d_prev, ctx.presupuestos if ctx.es_mes else {}, ctx.metas, ui.fmt, proy, ctx.hoy)
        mostrar = {"error": st.error, "warning": st.warning, "success": st.success, "info": st.info}
        iconos = {"error": ":material/error:", "warning": ":material/warning:", "success": ":material/check_circle:",
                  "info": ":material/flag:"}
        for nivel, texto in diag:
            mostrar[nivel](texto, icon=iconos[nivel])
    with der:
        with ui.hoja(st):
            ui.titulo_tarjeta("Recomendaciones")
            st.markdown("\n".join(f"{i}. {r}" for i, r in enumerate(rec, start=1)))
        with ui.hoja(st):
            ui.titulo_tarjeta("Regla 50/30/20")
            b = an.desglose_503020(ctx.d)
            if b is None:
                st.caption("Registra ingresos para ver tu distribución.")
            else:
                for nombre, clave, ideal, minimo in (("Necesidades", "necesidades", 50, False),
                                                      ("Deseos", "deseos", 30, False), ("Ahorro", "ahorro", 20, True)):
                    valor = b[clave]
                    ok = valor >= ideal if minimo else valor <= ideal
                    ui.barra(nombre, max(valor, 0), 100,
                             f"{valor:.1f}% (ideal {'≥' if minimo else '≤'} {ideal}%)",
                             color=ui.COLOR_INGRESO if ok else ui.COLOR_AMBAR)
        st.caption("Motor de reglas local: funciona sin internet y sin API.")


def _chat(ctx, contexto):
    if not ctx.ia_activa:
        _sin_clave(ctx)
        return
    historial = st.session_state.setdefault("chat", [])
    if not historial:
        st.caption("Pregúntame sobre tus finanzas. Conozco tu resumen del periodo elegido.")
        cols = st.columns(2)
        for i, p in enumerate(PREGUNTAS):
            if cols[i % 2].button(p, key=f"preg_{i}", width="stretch", icon=":material/chat_bubble:"):
                st.session_state["chat_pendiente"] = p
                st.rerun()
    for m in historial:
        with st.chat_message(m["role"], avatar=":material/person:" if m["role"] == "user" else ":material/smart_toy:"):
            st.markdown(m["content"])
    pregunta = st.chat_input("Escribe tu pregunta…") or st.session_state.pop("chat_pendiente", None)
    if pregunta:
        historial.append({"role": "user", "content": pregunta})
        with st.chat_message("user", avatar=":material/person:"):
            st.markdown(pregunta)
        with st.chat_message("assistant", avatar=":material/smart_toy:"):
            try:
                with st.spinner("Pensando…"):
                    respuesta = ia.chat(ctx.api_key, contexto, historial[-12:], ctx.modelo)
            except ia.IAError as e:
                respuesta = f"No pude responder: {e}"
            st.markdown(respuesta)
        historial.append({"role": "assistant", "content": respuesta})
    if historial and st.button("Nueva conversación", icon=":material/refresh:", type="tertiary"):
        st.session_state["chat"] = []
        st.rerun()


def _informe(ctx, contexto):
    if not ctx.ia_activa:
        _sin_clave(ctx)
        return
    clave = f"informe_{ctx.periodo}"
    if st.button("Generar informe con Claude", type="primary", icon=":material/auto_awesome:", disabled=ctx.d.empty):
        try:
            with st.spinner("Analizando tus finanzas…"):
                st.session_state[clave] = ia.informe(ctx.api_key, contexto, ctx.modelo)
        except ia.IAError as e:
            st.error(f"No se pudo usar la IA: {e}")
    if clave in st.session_state:
        with ui.hoja(st):
            st.markdown(st.session_state[clave])


def render(ctx):
    ui.encabezado("Asistente financiero", f"Analizando: <b>{ui.esc(ctx.etiqueta)}</b>")
    proy = an.proyeccion_mes(ctx.d, ctx.periodo, ctx.hoy) if ctx.es_mes else None
    contexto = an.contexto_financiero(ctx.d, ctx.etiqueta, ctx.presupuestos, ctx.metas, ui.fmt)
    t1, t2, t3 = st.tabs([":material/monitor_heart: Diagnóstico", ":material/forum: Chat con IA",
                          ":material/description: Informe"])
    with t1:
        _diagnostico(ctx, proy)
    with t2:
        _chat(ctx, contexto)
    with t3:
        _informe(ctx, contexto)
