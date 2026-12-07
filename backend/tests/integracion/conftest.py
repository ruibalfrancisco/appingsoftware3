"""Las pruebas de integración corren contra PostgreSQL + PostGIS real.

En CI la base la levanta un contenedor de servicio; en local, `docker compose -f
infra/docker-compose.yml up -d`. Si no hay DATABASE_URL, se saltean en vez de fallar.

Las mismas pruebas corren de dos maneras:

- **Contra el código** (el CI del PR): la api corre dentro de pytest con TestClient, y los
  emails y las fotos quedan en memoria para leerlos.
- **Contra la imagen** (deploy.yml, con API_URL): van por HTTP a la api que corre en el
  contenedor de la imagen de Docker. Los emails se leen de Mailpit y las fotos del bucket
  (RustFS), igual que los vería un vecino. Las que prueban el código por dentro llevan la marca
  `solo_codigo` y se saltean.
"""

import os
import time
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import urlparse

import httpx2
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text

from app.almacenamiento import AlmacenEnMemoria, AlmacenS3, obtener_almacen
from app.config import Settings
from app.correo import EnviadorEnMemoria, Mensaje, obtener_enviador
from app.main import app
from app.seguridad import hashear_password

RAIZ_BACKEND = Path(__file__).resolve().parents[2]

API_URL = os.environ.get("API_URL", "").rstrip("/")
CONTRA_LA_IMAGEN = bool(API_URL)
MAILPIT_URL = os.environ.get("MAILPIT_URL", "http://localhost:8025").rstrip("/")


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    carpeta = Path(__file__).resolve().parent
    for item in items:
        if carpeta not in item.path.resolve().parents:
            continue
        item.add_marker(pytest.mark.integracion)
        if not os.environ.get("DATABASE_URL"):
            item.add_marker(pytest.mark.skip(reason="Falta DATABASE_URL con PostGIS"))
        elif CONTRA_LA_IMAGEN and item.get_closest_marker("solo_codigo"):
            item.add_marker(
                pytest.mark.skip(reason="Prueba el código por dentro: no corre contra la imagen")
            )


@pytest.fixture(autouse=True)
def sin_openstreetmap(monkeypatch: pytest.MonkeyPatch) -> None:
    """Las pruebas no consultan Nominatim; la que necesita una dirección la simula.

    Contra la imagen no hace falta: el contenedor arranca con GEOCODIFICAR=false.
    """
    monkeypatch.setattr("app.rutas.reclamos.direccion_de", lambda _lat, _lng: None)


@pytest.fixture(scope="session")
def url_base() -> str:
    return Settings().sqlalchemy_database_url


@pytest.fixture(scope="session")
def motor(url_base: str) -> Iterator[Engine]:
    motor = create_engine(url_base, connect_args={"connect_timeout": 10})
    yield motor
    motor.dispose()


@pytest.fixture
def config_alembic(url_base: str) -> Config:
    config = Config(str(RAIZ_BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(RAIZ_BACKEND / "alembic"))
    config.set_main_option("sqlalchemy.url", url_base.replace("%", "%%"))
    return config


@pytest.fixture
def base_limpia(config_alembic: Config, motor: Engine) -> Engine:
    """Esquema al día y tablas vacías: cada prueba crea sus propios datos.

    Contra la imagen, las migraciones ya las corrió la imagen, como el pre-deploy de Railway.
    """
    if not CONTRA_LA_IMAGEN:
        command.upgrade(config_alembic, "head")
    with motor.begin() as conexion:
        conexion.execute(text("TRUNCATE usuario, token RESTART IDENTITY CASCADE"))
    return motor


class BandejaMailpit:
    """Los emails que mandó la api de la imagen, con la misma forma que EnviadorEnMemoria."""

    def __init__(self) -> None:
        self.http = httpx2.Client(base_url=MAILPIT_URL, timeout=10)
        # Que no se cuele un email atrasado de la prueba anterior.
        self._esperar_que_dejen_de_llegar(vacia_al_menos=0)
        self.http.delete("/api/v1/messages").raise_for_status()

    def _cantidad(self) -> int:
        respuesta = self.http.get("/api/v1/messages", params={"limit": 1})
        respuesta.raise_for_status()
        return int(respuesta.json()["total"])

    def _esperar_que_dejen_de_llegar(self, vacia_al_menos: float) -> None:
        """La api manda los emails en segundo plano, después de responder.

        Espera medio segundo sin cambios y, si la bandeja sigue vacía, `vacia_al_menos`
        segundos en total: por si el email todavía no salió.
        """
        inicio = time.monotonic()
        vistas = [self._cantidad()]
        while time.monotonic() - inicio < 5:
            time.sleep(0.25)
            vistas.append(self._cantidad())
            quieta = len(vistas) >= 3 and vistas[-1] == vistas[-2] == vistas[-3]
            if quieta and (vistas[-1] > 0 or time.monotonic() - inicio >= vacia_al_menos):
                return

    @property
    def enviados(self) -> list[Mensaje]:
        self._esperar_que_dejen_de_llegar(vacia_al_menos=1.5)
        respuesta = self.http.get("/api/v1/messages", params={"limit": 200})
        respuesta.raise_for_status()
        mensajes = []
        # Mailpit lista del más nuevo al más viejo; EnviadorEnMemoria, al revés.
        for resumen in reversed(respuesta.json()["messages"]):
            detalle = self.http.get(f"/api/v1/message/{resumen['ID']}").json()
            mensajes.append(
                Mensaje(
                    para=detalle["To"][0]["Address"],
                    asunto=detalle["Subject"],
                    texto=detalle["Text"],
                    html=detalle["HTML"],
                )
            )
        return mensajes


class BucketDePrueba:
    """Las fotos que guardó la api de la imagen, con la misma forma que AlmacenEnMemoria."""

    def __init__(self) -> None:
        self.s3 = AlmacenS3(Settings())
        for clave in self._claves():
            self.s3.borrar(clave)

    def _claves(self) -> list[str]:
        respuesta = self.s3.cliente.list_objects_v2(Bucket=self.s3.bucket)
        return [objeto["Key"] for objeto in respuesta.get("Contents", [])]

    @property
    def objetos(self) -> dict[str, tuple[bytes, str]]:
        objetos = {}
        for clave in self._claves():
            objeto = self.s3.cliente.get_object(Bucket=self.s3.bucket, Key=clave)
            objetos[clave] = (objeto["Body"].read(), objeto["ContentType"])
        return objetos


def nuevo_cliente() -> httpx2.Client:
    """Un navegador nuevo, con sus propias cookies: contra el código o contra la imagen."""
    if CONTRA_LA_IMAGEN:
        return httpx2.Client(base_url=API_URL, follow_redirects=True, timeout=30)
    return TestClient(app)


@pytest.fixture
def correos() -> EnviadorEnMemoria | BandejaMailpit:
    return BandejaMailpit() if CONTRA_LA_IMAGEN else EnviadorEnMemoria()


@pytest.fixture
def cliente(
    base_limpia: Engine, correos: EnviadorEnMemoria | BandejaMailpit
) -> Iterator[httpx2.Client]:
    if not CONTRA_LA_IMAGEN:
        app.dependency_overrides[obtener_enviador] = lambda: correos
    with nuevo_cliente() as cliente:
        yield cliente
    app.dependency_overrides.clear()


@pytest.fixture
def almacen() -> AlmacenEnMemoria | BucketDePrueba:
    return BucketDePrueba() if CONTRA_LA_IMAGEN else AlmacenEnMemoria()


@pytest.fixture
def cliente_con_almacen(
    cliente: httpx2.Client, almacen: AlmacenEnMemoria | BucketDePrueba
) -> httpx2.Client:
    if not CONTRA_LA_IMAGEN:
        app.dependency_overrides[obtener_almacen] = lambda: almacen
    return cliente


def es_url_de_foto(url: str) -> bool:
    """La URL de una foto de reclamo: la falsa de AlmacenEnMemoria o una firmada del bucket."""
    if not CONTRA_LA_IMAGEN:
        return url.startswith("https://fotos.example/reclamos/")
    partes = urlparse(url)
    bucket = Settings().aws_s3_bucket_name
    return partes.path.startswith(f"/{bucket}/reclamos/") and "X-Amz-Signature" in partes.query


def crear_usuario(
    motor: Engine, dni: str, email: str, *, verificado: bool = True, rol: str = "vecino"
) -> None:
    with motor.begin() as conexion:
        conexion.execute(
            text(
                "INSERT INTO usuario (dni, nombre, apellido, email, password_hash, rol,"
                " acepto_terminos_en, email_verificado_en)"
                " VALUES (:dni, 'Vecina', 'De Prueba', :email, :hash, :rol, now(),"
                " CASE WHEN :verificado THEN now() END)"
            ),
            {
                "dni": dni,
                "email": email,
                "hash": hashear_password(CLAVE_DE_PRUEBA),
                "rol": rol,
                "verificado": verificado,
            },
        )


def ingresar(cliente: httpx2.Client, dni: str) -> None:
    respuesta = cliente.post(
        "/auth/ingreso", json={"identificador": dni, "password": CLAVE_DE_PRUEBA}
    )
    assert respuesta.status_code in (200, 403), respuesta.text


CLAVE_DE_PRUEBA = "clave-de-prueba-1"
