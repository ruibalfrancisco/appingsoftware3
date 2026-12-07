"""CU-04 Crear reclamo y "Mis reclamos" contra PostgreSQL + PostGIS real (IT-01, 05, 06, 09)."""

import contextlib
import io
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import Engine, text

from app.almacenamiento import AlmacenEnMemoria, AlmacenS3
from app.config import Settings
from tests.integracion.conftest import crear_usuario, es_url_de_foto, ingresar

CENTRO = {"latitud": -31.2945, "longitud": -64.2955}
CORDOBA_CAPITAL = {"latitud": -31.4167, "longitud": -64.1833}


def foto_con_exif() -> bytes:
    exif = Image.Exif()
    exif[0x0110] = "Modelo del celular de la vecina"
    salida = io.BytesIO()
    Image.new("RGB", (2400, 1800), (90, 90, 90)).save(salida, format="JPEG", exif=exif)
    return salida.getvalue()


def datos_del_reclamo(**cambios: Any) -> dict[str, Any]:
    return {
        "tipo_id": 1,
        "descripcion": "Ocupa medio carril",
        "gravedad": 7,
        **CENTRO,
        **cambios,
    }


def reclamar(cliente: TestClient, foto: bytes | None = None, **cambios: Any) -> Any:
    archivo = foto if foto is not None else foto_con_exif()
    return cliente.post(
        "/reclamos",
        data=datos_del_reclamo(**cambios),
        files={"foto": ("bache.jpg", archivo, "image/jpeg")},
    )


@pytest.fixture
def vecina(cliente_con_almacen: TestClient, base_limpia: Engine) -> TestClient:
    crear_usuario(base_limpia, "30111222", "vecina@ejemplo.com")
    ingresar(cliente_con_almacen, "30111222")
    return cliente_con_almacen


def test_rf06_tipos_y_ejido_son_publicos(cliente: TestClient) -> None:
    tipos = cliente.get("/tipos").json()
    ejido = cliente.get("/ejido").json()

    assert [t["codigo"] for t in tipos] == [
        "bache", "luminaria", "senalizacion", "basura", "semaforo", "otro",
    ]  # fmt: skip
    assert ejido["geojson"]["features"][0]["geometry"]["type"] == "Polygon"
    assert set(ejido["centro"]) == {"latitud", "longitud"}


def test_it01_crear_reclamo_queda_pendiente_con_el_creador_como_primer_apoyo(
    vecina: TestClient, almacen: AlmacenEnMemoria, base_limpia: Engine
) -> None:
    respuesta = reclamar(vecina, descripcion="Profundo, cuidado con las motos", gravedad=8)

    assert respuesta.status_code == 201, respuesta.text
    creado = respuesta.json()
    assert creado["estado"] == "PENDIENTE"
    assert creado["prioridad"] == 8  # RN-04 con un solo vecino: su gravedad
    with base_limpia.connect() as c:
        apoyos = c.execute(text("SELECT gravedad, es_creador FROM apoyo")).all()
        historial = c.execute(
            text("SELECT estado_anterior, estado_nuevo FROM historial_estado")
        ).all()
        clave = c.execute(text("SELECT clave_storage FROM foto")).scalar_one()
        distancia = c.execute(
            text(
                "SELECT ST_Distance(ubicacion, ST_GeogFromText('POINT(-64.2955 -31.2945)'))"
                " FROM reclamo"
            )
        ).scalar_one()
    assert apoyos == [(8, True)]
    assert historial == [(None, "PENDIENTE")]
    assert clave in almacen.objetos
    assert clave.startswith("reclamos/") and clave.endswith(".jpg")
    assert distancia < 1  # el punto quedó guardado donde estaba el pin


def test_it09_la_foto_guardada_no_tiene_exif_y_el_detalle_no_expone_datos_personales(
    vecina: TestClient, almacen: AlmacenEnMemoria
) -> None:
    numero = reclamar(vecina).json()["numero"]

    ((contenido, tipo_mime),) = almacen.objetos.values()
    guardada = Image.open(io.BytesIO(contenido))
    assert tipo_mime == "image/jpeg"
    assert len(guardada.getexif()) == 0
    assert b"Modelo del celular" not in contenido
    assert max(guardada.size) == 1600

    detalle = vecina.get(f"/reclamos/{numero}").json()
    assert detalle["es_propio"] is True
    assert detalle["tipo"]["codigo"] == "bache"
    assert detalle["latitud"] == pytest.approx(CENTRO["latitud"])
    assert es_url_de_foto(detalle["fotos"][0]["url"])
    texto = str(detalle)
    assert "30111222" not in texto and "vecina@ejemplo.com" not in texto  # RNF-08


def test_it05_fuera_del_ejido_responde_422_aunque_el_frontend_lo_permita(
    vecina: TestClient, almacen: AlmacenEnMemoria, base_limpia: Engine
) -> None:
    respuesta = reclamar(vecina, **CORDOBA_CAPITAL)

    assert respuesta.status_code == 422
    assert "fuera de Villa Allende" in respuesta.json()["detail"]
    assert almacen.objetos == {}
    with base_limpia.connect() as c:
        assert c.execute(text("SELECT count(*) FROM reclamo")).scalar_one() == 0


def test_it06_el_sexto_reclamo_del_dia_responde_429(vecina: TestClient) -> None:
    codigos = [reclamar(vecina).status_code for _ in range(6)]

    assert codigos == [201] * 5 + [429]


@pytest.mark.parametrize(
    ("cambio", "foto"),
    [
        ({"gravedad": 11}, None),
        ({"gravedad": 0}, None),
        ({"descripcion": "   "}, None),
        ({"descripcion": "x" * 501}, None),
        ({"tipo_id": 999}, None),
        ({}, b"no es una imagen"),
    ],
    ids=[
        "gravedad-11",
        "gravedad-0",
        "sin-descripcion",
        "descripcion-larga",
        "tipo-inexistente",
        "foto-rota",
    ],
)
def test_datos_invalidos_responden_422_sin_guardar_nada(
    vecina: TestClient, almacen: AlmacenEnMemoria, cambio: dict[str, Any], foto: bytes | None
) -> None:
    assert reclamar(vecina, foto=foto, **cambio).status_code == 422
    assert almacen.objetos == {}


def test_rn09_sin_email_verificado_no_puede_reclamar(
    cliente_con_almacen: TestClient, base_limpia: Engine
) -> None:
    crear_usuario(base_limpia, "30999888", "sin-verificar@ejemplo.com", verificado=False)
    ingresar(cliente_con_almacen, "30999888")  # 403 al ingresar: no hay sesión

    assert reclamar(cliente_con_almacen).status_code == 401


def test_sin_sesion_no_se_puede_reclamar_ni_ver(cliente_con_almacen: TestClient) -> None:
    assert reclamar(cliente_con_almacen).status_code == 401
    assert cliente_con_almacen.get("/reclamos/1").status_code == 401
    assert cliente_con_almacen.get("/reclamos/mios").status_code == 401


def test_mis_reclamos_lista_solo_los_propios_del_mas_nuevo_al_mas_viejo_con_su_ubicacion(
    vecina: TestClient, base_limpia: Engine
) -> None:
    primero = reclamar(vecina, descripcion="El primero", direccion="San Martín 450").json()
    segundo = reclamar(vecina, tipo_id=2, descripcion="El segundo", latitud=-31.2950).json()
    crear_usuario(base_limpia, "30222333", "vecino@ejemplo.com")
    ingresar(vecina, "30222333")  # otro vecino, en el mismo cliente
    reclamar(vecina, descripcion="De otro vecino")
    ingresar(vecina, "30111222")

    mios = vecina.get("/reclamos/mios").json()

    assert [r["numero"] for r in mios] == [segundo["numero"], primero["numero"]]
    assert [r["descripcion"] for r in mios] == ["El segundo", "El primero"]
    assert mios[0]["tipo"]["codigo"] == "luminaria"
    assert mios[0]["latitud"] == pytest.approx(-31.2950)
    assert mios[0]["direccion"] is None
    assert mios[1]["direccion"] == "San Martín 450"
    assert mios[1]["longitud"] == pytest.approx(CENTRO["longitud"])
    assert all(es_url_de_foto(r["foto_url"]) for r in mios)
    assert all(r["estado"] == "PENDIENTE" and r["cantidad_apoyos"] == 1 for r in mios)
    assert "30111222" not in str(mios)  # RNF-08


def test_mis_reclamos_sin_reclamos_es_una_lista_vacia(vecina: TestClient) -> None:
    assert vecina.get("/reclamos/mios").json() == []


def test_reclamo_inexistente_responde_404(vecina: TestClient) -> None:
    assert vecina.get("/reclamos/12345").status_code == 404


def test_las_fotos_van_a_un_bucket_s3_real() -> None:
    """Contra RustFS (local y CI): mismo código que con el Railway Bucket."""
    settings = Settings()
    if not settings.aws_access_key_id:
        pytest.skip("Sin credenciales de S3 (AWS_ACCESS_KEY_ID)")
    almacen = AlmacenS3(settings)
    with contextlib.suppress(almacen.cliente.exceptions.BucketAlreadyOwnedByYou):
        almacen.cliente.create_bucket(Bucket=settings.aws_s3_bucket_name)
    clave = f"pruebas/{uuid.uuid4()}.jpg"

    almacen.guardar(clave, b"contenido", "image/jpeg")
    url = almacen.url_firmada(clave)
    objeto = almacen.cliente.get_object(Bucket=settings.aws_s3_bucket_name, Key=clave)
    almacen.borrar(clave)

    assert objeto["Body"].read() == b"contenido"
    assert objeto["ContentType"] == "image/jpeg"
    assert "X-Amz-Signature" in url


def test_health_fotos_contra_el_bucket_s3_real(cliente: TestClient) -> None:
    """Lo mismo que consulta el smoke test en QA y producción después de cada deploy."""
    settings = Settings()
    if not settings.aws_access_key_id:
        pytest.skip("Sin credenciales de S3 (AWS_ACCESS_KEY_ID)")
    almacen = AlmacenS3(settings)
    with contextlib.suppress(almacen.cliente.exceptions.BucketAlreadyOwnedByYou):
        almacen.cliente.create_bucket(Bucket=settings.aws_s3_bucket_name)

    respuesta = cliente.get("/health/fotos")

    assert respuesta.status_code == 200
    assert respuesta.json() == {"status": "ok"}


@pytest.mark.solo_codigo  # simula Nominatim dentro del proceso de la api
def test_rf10_direccion_del_pin_solo_con_sesion(
    vecina: TestClient, cliente_con_almacen: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "app.rutas.reclamos.direccion_de", lambda lat, lng: f"Calle falsa {lat:.2f},{lng:.2f}"
    )

    respuesta = vecina.get("/direccion", params=CENTRO)

    assert respuesta.status_code == 200
    assert respuesta.json() == {"direccion": "Calle falsa -31.29,-64.30"}
    assert vecina.get("/direccion", params={"latitud": 200, "longitud": 0}).status_code == 422


@pytest.mark.solo_codigo  # simula Nominatim dentro del proceso de la api
def test_rf10_sin_direccion_escrita_el_reclamo_guarda_la_del_pin(
    vecina: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.rutas.reclamos.direccion_de", lambda _lat, _lng: "Saavedra 206")

    sin_escribir = reclamar(vecina).json()["numero"]
    escrita = reclamar(vecina, direccion="Frente a la plaza").json()["numero"]

    assert vecina.get(f"/reclamos/{sin_escribir}").json()["direccion"] == "Saavedra 206"
    assert vecina.get(f"/reclamos/{escrita}").json()["direccion"] == "Frente a la plaza"


def test_rf10_direccion_sin_sesion_responde_401(cliente_con_almacen: TestClient) -> None:
    assert cliente_con_almacen.get("/direccion", params=CENTRO).status_code == 401
