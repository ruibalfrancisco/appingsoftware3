"""Seguimiento del vecino contra PostgreSQL + PostGIS real (RF-18 a RF-20, CU-06, IT-08)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from tests.integracion.conftest import crear_usuario, ingresar
from tests.integracion.test_gestion_api import ANA, BETO, OPERADORA, cambiar
from tests.integracion.test_reclamos_api import reclamar

CARLA = "30333444"


@pytest.fixture
def barrio(cliente_con_almacen: TestClient, base_limpia: Engine) -> TestClient:
    """Tres vecinos y una operadora; se cambia de uno a otro con ingresar(cliente, dni)."""
    crear_usuario(base_limpia, ANA, "ana@ejemplo.com")
    crear_usuario(base_limpia, BETO, "beto@ejemplo.com")
    crear_usuario(base_limpia, CARLA, "carla@ejemplo.com")
    crear_usuario(base_limpia, OPERADORA, "operadora@villaallende.gob.ar", rol="operador")
    ingresar(cliente_con_almacen, ANA)
    return cliente_con_almacen


def sin_leer(cliente: TestClient) -> int:
    cantidad: int = cliente.get("/novedades/sin-leer").json()["cantidad"]
    return cantidad


def test_it08_el_creador_y_el_que_apoyo_ven_las_novedades_de_la_mas_nueva_a_la_mas_vieja(
    barrio: TestClient,
) -> None:
    numero = reclamar(barrio).json()["numero"]
    ingresar(barrio, BETO)
    barrio.post(f"/reclamos/{numero}/apoyos", json={"gravedad": 8})
    ingresar(barrio, OPERADORA)
    cambiar(barrio, numero, "EN_REVISION")
    cambiar(barrio, numero, "RECHAZADO", comentario="Es una calle privada")

    ingresar(barrio, ANA)
    novedades = barrio.get("/novedades").json()
    assert sin_leer(barrio) == 2
    assert [(n["estado_anterior"], n["estado_nuevo"]) for n in novedades] == [
        ("EN_REVISION", "RECHAZADO"),
        ("PENDIENTE", "EN_REVISION"),
    ]
    assert novedades[0]["comentario"] == "Es una calle privada"
    assert novedades[0]["numero"] == numero
    assert novedades[0]["tipo"]["nombre"] == "Bache"
    assert novedades[0]["es_propio"] is True
    assert novedades[0]["leida"] is False
    assert {"dni", "email", "autor"}.isdisjoint(novedades[0])  # RNF-08

    ingresar(barrio, BETO)
    assert sin_leer(barrio) == 2
    assert all(n["es_propio"] is False for n in barrio.get("/novedades").json())

    # RN-07: quien hizo el cambio no se avisa a sí mismo, y un vecino ajeno no ve nada.
    ingresar(barrio, OPERADORA)
    assert barrio.get("/novedades").json() == []
    ingresar(barrio, CARLA)
    assert barrio.get("/novedades").json() == []
    assert sin_leer(barrio) == 0


def test_cu06_abrir_una_novedad_la_marca_leida_y_tambien_todas_juntas(
    barrio: TestClient,
) -> None:
    numero = reclamar(barrio).json()["numero"]
    ingresar(barrio, OPERADORA)
    cambiar(barrio, numero, "EN_REVISION")
    cambiar(barrio, numero, "EN_PROCESO", area_id=2)
    cambiar(barrio, numero, "RESUELTO", comentario="Bacheado")
    ingresar(barrio, ANA)
    ultima, *anteriores = barrio.get("/novedades").json()

    assert barrio.post(f"/novedades/{ultima['id']}/leida").status_code == 204
    assert barrio.post(f"/novedades/{ultima['id']}/leida").status_code == 204  # idempotente

    assert sin_leer(barrio) == 2
    leidas = {n["id"]: n["leida"] for n in barrio.get("/novedades").json()}
    assert leidas == {ultima["id"]: True, **{n["id"]: False for n in anteriores}}

    assert barrio.post("/novedades/leidas").status_code == 204
    assert sin_leer(barrio) == 0


def test_la_novedad_de_otro_vecino_responde_404_y_no_se_toca(barrio: TestClient) -> None:
    numero = reclamar(barrio).json()["numero"]
    ingresar(barrio, OPERADORA)
    cambiar(barrio, numero, "EN_REVISION")
    ingresar(barrio, ANA)
    [novedad] = barrio.get("/novedades").json()

    ingresar(barrio, CARLA)
    assert barrio.post(f"/novedades/{novedad['id']}/leida").status_code == 404
    assert barrio.post("/novedades/999999/leida").status_code == 404
    barrio.post("/novedades/leidas")  # "todas" son solo las propias

    ingresar(barrio, ANA)
    assert sin_leer(barrio) == 1


def test_sin_sesion_no_hay_novedades_ni_apoyados(cliente: TestClient) -> None:
    assert cliente.get("/novedades").status_code == 401
    assert cliente.get("/novedades/sin-leer").status_code == 401
    assert cliente.post("/novedades/leidas").status_code == 401
    assert cliente.post("/novedades/1/leida").status_code == 401
    assert cliente.get("/reclamos/apoyados").status_code == 401


def test_rf19_reclamos_que_apoye_del_apoyo_mas_nuevo_al_mas_viejo_sin_los_propios(
    barrio: TestClient,
) -> None:
    primero = reclamar(barrio).json()["numero"]
    segundo = reclamar(barrio, latitud=-31.2960).json()["numero"]
    ingresar(barrio, BETO)
    propio = reclamar(barrio, latitud=-31.2970).json()["numero"]
    barrio.post(f"/reclamos/{segundo}/apoyos", json={"gravedad": 5})
    barrio.post(f"/reclamos/{primero}/apoyos", json={"gravedad": 7})

    apoyados = barrio.get("/reclamos/apoyados").json()

    assert [r["numero"] for r in apoyados] == [primero, segundo]
    assert propio not in [r["numero"] for r in apoyados]
    assert apoyados[0]["cantidad_apoyos"] == 2
    assert apoyados[0]["foto_url"].startswith("https://fotos.example/reclamos/")
    assert {"latitud", "longitud", "estado"} <= set(apoyados[0])
    assert [r["numero"] for r in barrio.get("/reclamos/mios").json()] == [propio]
    ingresar(barrio, ANA)
    assert barrio.get("/reclamos/apoyados").json() == []
