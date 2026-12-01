"""Novedades del vecino (RF-20, CU-06): cambios de estado de sus reclamos y de los que apoyó.

Las genera el back office en cada cambio de estado (RN-07, ver app/rutas/gestion.py). Acá solo
se leen y se marcan como leídas; cada vecino ve únicamente las suyas.
"""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select, update

from app.esquemas import Novedad, NovedadesSinLeer
from app.modelos import HistorialEstado, Notificacion, Reclamo, TipoReclamo
from app.rutas.reclamos import a_tipo_publico
from app.seguridad import ahora
from app.sesion import DbDep, UsuarioActual

router = APIRouter(prefix="/novedades", tags=["novedades"])

# Las más nuevas alcanzan: nadie scrollea cientos de avisos viejos.
MAX_NOVEDADES = 100


@router.get("")
def listar_novedades(usuario: UsuarioActual, db: DbDep) -> list[Novedad]:
    """De la más nueva a la más vieja (CU-06)."""
    filas = db.execute(
        select(Notificacion, HistorialEstado, Reclamo, TipoReclamo)
        .join(HistorialEstado, HistorialEstado.id == Notificacion.historial_id)
        .join(Reclamo, Reclamo.id == Notificacion.reclamo_id)
        .join(TipoReclamo, TipoReclamo.id == Reclamo.tipo_id)
        .where(Notificacion.usuario_id == usuario.id)
        .order_by(Notificacion.creado_en.desc(), Notificacion.id.desc())
        .limit(MAX_NOVEDADES)
    ).all()
    return [
        Novedad(
            id=notificacion.id,
            reclamo_id=reclamo.id,
            numero=reclamo.id,
            tipo=a_tipo_publico(tipo),
            estado_anterior=historial.estado_anterior,
            estado_nuevo=historial.estado_nuevo,
            comentario=historial.comentario,
            creado_en=historial.creado_en,
            leida=notificacion.leida_en is not None,
            es_propio=reclamo.usuario_id == usuario.id,
        )
        for notificacion, historial, reclamo, tipo in filas
    ]


@router.get("/sin-leer")
def contar_sin_leer(usuario: UsuarioActual, db: DbDep) -> NovedadesSinLeer:
    """El contador de RF-20 (usa el índice por usuario y leida_en)."""
    cantidad = db.scalar(
        select(func.count())
        .select_from(Notificacion)
        .where(Notificacion.usuario_id == usuario.id, Notificacion.leida_en.is_(None))
    )
    return NovedadesSinLeer(cantidad=cantidad or 0)


@router.post("/leidas", status_code=status.HTTP_204_NO_CONTENT)
def marcar_todas_leidas(usuario: UsuarioActual, db: DbDep) -> None:
    db.execute(
        update(Notificacion)
        .where(Notificacion.usuario_id == usuario.id, Notificacion.leida_en.is_(None))
        .values(leida_en=ahora())
    )
    db.commit()


@router.post("/{novedad_id}/leida", status_code=status.HTTP_204_NO_CONTENT)
def marcar_leida(novedad_id: int, usuario: UsuarioActual, db: DbDep) -> None:
    """CU-06: al abrir una novedad, queda leída. La de otro vecino responde 404, como si no
    existiera, para no revelar nada."""
    notificacion = db.get(Notificacion, novedad_id)
    if notificacion is None or notificacion.usuario_id != usuario.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="No existe esa novedad")
    if notificacion.leida_en is None:
        notificacion.leida_en = ahora()
        db.commit()
