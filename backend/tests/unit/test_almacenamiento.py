"""URLs firmadas de las fotos. Firmar no consulta al bucket: estas pruebas no necesitan red."""

from urllib.parse import urlparse

from app.almacenamiento import AlmacenS3
from app.config import Settings

BUCKET = {
    "aws_access_key_id": "clave",
    "aws_secret_access_key": "secreto",
    "aws_s3_bucket_name": "fotos",
    "aws_s3_addressing_style": "path",
}


def test_la_url_firmada_apunta_al_endpoint_del_bucket() -> None:
    almacen = AlmacenS3(Settings(aws_endpoint_url="http://127.0.0.1:9000", **BUCKET))

    url = urlparse(almacen.url_firmada("reclamos/1.jpg"))

    assert url.netloc == "127.0.0.1:9000"
    assert url.path == "/fotos/reclamos/1.jpg"
    assert "X-Amz-Signature" in url.query


def test_con_fotos_url_publica_la_url_se_firma_para_el_navegador() -> None:
    """En Docker la api llega al bucket por la red interna y el navegador, por localhost."""
    almacen = AlmacenS3(
        Settings(
            aws_endpoint_url="http://fotos:9000",
            fotos_url_publica="http://localhost:9000",
            **BUCKET,
        )
    )

    url = urlparse(almacen.url_firmada("reclamos/1.jpg"))

    assert url.netloc == "localhost:9000"
    assert url.path == "/fotos/reclamos/1.jpg"
    assert "X-Amz-Signature" in url.query
