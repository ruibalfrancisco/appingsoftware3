import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.almacenamiento import AlmacenEnMemoria
from app.build_info import obtener_build_info
from app.config import Settings
from app.main import app


def test_health_responde_ok_con_version_y_ambiente() -> None:
    respuesta = TestClient(app).get("/health")

    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["status"] == "ok"
    assert set(cuerpo) == {"status", "version", "commit", "ambiente"}


def test_health_fotos_responde_ok_si_llega_al_bucket(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.main.obtener_almacen", AlmacenEnMemoria)

    respuesta = TestClient(app).get("/health/fotos")

    assert respuesta.status_code == 200
    assert respuesta.json() == {"status": "ok"}


def test_health_fotos_responde_503_si_el_bucket_no_esta_configurado(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """El caso real del 1/12/2026: sin bucket en el ambiente, las referencias quedan vacías."""

    def sin_bucket() -> AlmacenEnMemoria:
        raise ValueError("Invalid endpoint: https://s3..amazonaws.com")

    monkeypatch.setattr("app.main.obtener_almacen", sin_bucket)

    respuesta = TestClient(app).get("/health/fotos")

    assert respuesta.status_code == 503
    assert respuesta.json() == {"detail": "El bucket de fotos no está disponible"}


def test_cors_permite_el_frontend_y_rechaza_otros_origenes() -> None:
    cliente = TestClient(app)

    permitido = cliente.get("/health", headers={"Origin": "http://localhost:5173"})
    ajeno = cliente.get("/health", headers={"Origin": "https://sitio-ajeno.example"})

    assert permitido.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "access-control-allow-origin" not in ajeno.headers


def test_build_info_lee_el_archivo_del_pipeline(tmp_path: Path) -> None:
    ruta = tmp_path / "build_info.json"
    ruta.write_text(json.dumps({"version": "1.2.3", "commit": "abc1234"}), encoding="utf-8")

    info = obtener_build_info.__wrapped__(ruta)

    assert (info.version, info.commit) == ("1.2.3", "abc1234")


def test_build_info_sin_archivo_usa_valores_de_desarrollo(tmp_path: Path) -> None:
    info = obtener_build_info.__wrapped__(tmp_path / "no-existe.json")

    assert (info.version, info.commit) == ("0.0.0-dev", "local")


def test_convierte_la_url_de_railway_para_psycopg() -> None:
    railway = Settings(_env_file=None, database_url="postgresql://u:p@host:5432/db")
    heroku = Settings(_env_file=None, database_url="postgres://u:p@host:5432/db")

    assert railway.sqlalchemy_database_url == "postgresql+psycopg://u:p@host:5432/db"
    assert heroku.sqlalchemy_database_url == "postgresql+psycopg://u:p@host:5432/db"


def test_lista_de_origenes_cors() -> None:
    settings = Settings(_env_file=None, cors_origins=" https://a.example ,https://b.example,, ")

    assert settings.lista_cors_origins == ["https://a.example", "https://b.example"]


def test_en_railway_la_api_no_arranca_sin_jwt_secret() -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        Settings(_env_file=None, railway_environment_name="production")
    with pytest.raises(ValidationError, match="32 caracteres"):
        Settings(_env_file=None, railway_environment_name="staging", jwt_secret="corto")


def test_en_railway_la_cookie_es_segura_y_en_local_no() -> None:
    railway = Settings(_env_file=None, railway_environment_name="staging", jwt_secret="x" * 64)

    assert railway.cookie_segura
    assert not Settings(_env_file=None).cookie_segura


def test_resend_necesita_api_key() -> None:
    with pytest.raises(ValidationError, match="RESEND_API_KEY"):
        Settings(_env_file=None, email_backend="resend")
