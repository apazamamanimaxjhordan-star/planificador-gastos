from datetime import date
from types import SimpleNamespace

import pytest
import requests

from planificador import config, ia


def test_cargar_env_y_config_pasarela(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# comentario\n"
        "RAIZ_MOCK_AI=false\n"
        "ANTHROPIC_API_KEY=sk-test-123\n"
        "RAIZ_ANTHROPIC_BASE_URL=https://gpt.teamsoclo.site\n"
        "RAIZ_TIEMPO_LIMITE_MS=90000\n",
        encoding="utf-8",
    )
    for var in ("RAIZ_MOCK_AI", "ANTHROPIC_API_KEY", "RAIZ_ANTHROPIC_BASE_URL", "ANTHROPIC_BASE_URL", "RAIZ_TIEMPO_LIMITE_MS"):
        monkeypatch.delenv(var, raising=False)

    ia.cargar_env(env_file)
    assert ia.clave_entorno() == "sk-test-123"
    assert ia.ia_activa("") is True
    assert ia.endpoint_mensajes() == "https://gpt.teamsoclo.site/v1/messages"
    assert ia.tiempo_limite_ms() == 90000


def test_modo_simulado_y_url_oficial(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-123")
    monkeypatch.setenv("RAIZ_MOCK_AI", "true")
    monkeypatch.setenv("RAIZ_ANTHROPIC_BASE_URL", "")
    assert ia.clave_entorno() == ""
    assert ia.ia_activa("") is False
    assert ia.ia_activa("sk-manual") is True
    assert ia.endpoint_mensajes() == "https://api.anthropic.com/v1/messages"

    monkeypatch.setenv("RAIZ_ANTHROPIC_BASE_URL", "https://gpt.teamsoclo.site/v1/")
    assert ia.endpoint_mensajes() == "https://gpt.teamsoclo.site/v1/messages"


def test_resuelve_modelo_y_clave_antigua_gemini(monkeypatch):
    monkeypatch.setenv("RAIZ_MOCK_AI", "false")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-claude-real")
    assert ia.resolver_modelo("gemini-2.5-flash") == config.MODELO_CLAUDE
    assert ia.resolver_modelo("claude-haiku-4-5") == "claude-haiku-4-5"
    assert ia.resolver_clave("AIzaSyAntigua") == "sk-claude-real"
    assert ia.resolver_clave("sk-manual") == "sk-manual"


def test_normalizar_historial_alterna_roles():
    msgs = ia._normalizar_historial([
        {"role": "assistant", "content": "Hola"},
        {"role": "user", "content": "Uno"},
        {"role": "user", "content": "Dos"},
        {"role": "model", "content": "Tres"},
    ])
    assert msgs == [
        {"role": "user", "content": "Uno\n\nDos"},
        {"role": "assistant", "content": "Tres"},
    ]


def test_chat_e_informe_con_pasarela(monkeypatch):
    capturado = {}

    def fake_post(url, headers, json, timeout):
        capturado.update({"url": url, "headers": headers, "json": json, "timeout": timeout})
        return SimpleNamespace(
            ok=True,
            status_code=200,
            json=lambda: {"content": [{"type": "text", "text": "Diagnóstico breve"}]},
        )

    monkeypatch.setenv("RAIZ_MOCK_AI", "false")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-pasarela")
    monkeypatch.setenv("RAIZ_ANTHROPIC_BASE_URL", "https://gpt.teamsoclo.site")
    monkeypatch.setenv("RAIZ_TIEMPO_LIMITE_MS", "90000")
    monkeypatch.setattr(ia.requests, "post", fake_post)

    texto = ia.informe("", "Ingresos: S/ 2000")
    assert texto == "Diagnóstico breve"
    assert capturado["url"] == "https://gpt.teamsoclo.site/v1/messages"
    assert capturado["headers"]["x-api-key"] == "sk-pasarela"
    assert capturado["headers"]["anthropic-version"] == ia.VERSION_ANTHROPIC
    assert capturado["json"]["model"] == config.MODELO_CLAUDE
    assert capturado["timeout"] == 90.0

    resp = ia.chat("", "Ingresos: S/ 2000", [{"role": "user", "content": "¿Cómo voy?"}])
    assert resp == "Diagnóstico breve"


def test_json_con_bloques_markdown_en_movimientos_y_lista(monkeypatch):
    monkeypatch.setenv("RAIZ_MOCK_AI", "false")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-pasarela")

    monkeypatch.setattr(
        ia.requests, "post",
        lambda *a, **kw: SimpleNamespace(
            ok=True, status_code=200,
            json=lambda: {"content": [{"type": "text", "text": '```json\n[{"producto": "Arroz 1kg", "cantidad": 2}]\n```'}]},
        ),
    )
    assert ia.sugerir_lista("", 2, "S/ 100", "", "Perú") == [("Arroz 1kg", 2)]

    monkeypatch.setattr(
        ia.requests, "post",
        lambda *a, **kw: SimpleNamespace(
            ok=True, status_code=200,
            json=lambda: {"content": [{"type": "text", "text": 'Aquí está:\n[{"fecha": "2026-12-19", "tipo": "Gasto", "categoria": "Alimentación", "monto": 15.0, "descripcion": "Almuerzo", "medio": "Yape"}]'}]},
        ),
    )
    movs = ia.interpretar_movimientos("", "almuerzo 15 yape", date(2026, 12, 19), config.CATEGORIAS)
    assert movs[0]["categoria"] == "Alimentación" and movs[0]["monto"] == 15.0


def test_buscar_precios_web_extrae_fuentes_unicas(monkeypatch):
    monkeypatch.setenv("RAIZ_MOCK_AI", "false")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-pasarela")
    payload = {
        "content": [
            {
                "type": "web_search_tool_result",
                "content": [
                    {"type": "web_search_result", "title": "Plaza Vea", "url": "https://plazavea.com.pe/arroz"},
                    {"type": "web_search_result", "title": "Plaza Vea dup", "url": "https://plazavea.com.pe/arroz"},
                ],
            },
            {
                "type": "text",
                "text": "| Arroz 1kg | Plaza Vea | S/ 4.50 | - |",
                "citations": [{"title": "Wong", "url": "https://wong.pe/arroz"}],
            },
        ]
    }
    monkeypatch.setattr(
        ia.requests, "post",
        lambda *a, **kw: SimpleNamespace(ok=True, status_code=200, json=lambda: payload),
    )
    texto, fuentes = ia.buscar_precios_web("", [("Arroz 1kg", 1)], "Lima", "Perú", "S/ 50.00")
    assert "Plaza Vea" in texto
    assert fuentes == [("Plaza Vea", "https://plazavea.com.pe/arroz"), ("Wong", "https://wong.pe/arroz")]


def test_errores_red_y_http_lanzan_iaerror(monkeypatch):
    monkeypatch.setenv("RAIZ_MOCK_AI", "false")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-pasarela")

    def raise_timeout(*a, **kw):
        raise requests.Timeout("timed out")

    monkeypatch.setattr(ia.requests, "post", raise_timeout)
    with pytest.raises(ia.IAError, match="tardó más"):
        ia.informe("", "ctx")

    monkeypatch.setattr(
        ia.requests, "post",
        lambda *a, **kw: SimpleNamespace(
            ok=False, status_code=401, text="Unauthorized", reason="Unauthorized",
            json=lambda: {"error": {"message": "Invalid API key"}},
        ),
    )
    with pytest.raises(ia.IAError, match="401.*Invalid API key"):
        ia.informe("", "ctx")
