import { Bell, CheckCheck, Plus } from 'lucide-react'
import { Link, Navigate, useNavigate } from 'react-router'
import { Alerta, Pantalla } from '../componentes/ui'
import { useSesion } from '../cuentas/api'
import { useMarcarLeidas, useNovedades, type Novedad } from '../novedades/api'
import { EstadoBadge } from '../reclamos/EstadoBadge'
import { hace } from '../reclamos/formato'
import IconoTipo from '../reclamos/IconoTipo'

function FilaDeNovedad({ novedad, onAbrir }: { novedad: Novedad; onAbrir: () => void }) {
  const fondo = novedad.leida
    ? 'bg-superficie ring-slate-200'
    : 'bg-teal-50/60 ring-primario/40 font-semibold'
  return (
    <button
      type="button"
      onClick={onAbrir}
      className={`flex w-full items-start gap-3 rounded-tarjeta p-3 text-left shadow-sm ring-1 transition-transform active:scale-[0.99] ${fondo}`}
    >
      <span
        className="grid size-11 shrink-0 place-items-center rounded-full bg-slate-100"
        style={{ color: novedad.tipo.color }}
      >
        <IconoTipo icono={novedad.tipo.icono} className="size-5" />
      </span>
      <span className="flex min-w-0 flex-1 flex-col gap-1">
        <span className="text-[15px]">
          {novedad.tipo.nombre} #{novedad.numero}
        </span>
        <span className="flex flex-wrap items-center gap-1.5 text-[15px] font-normal">
          {novedad.es_propio ? 'Tu reclamo' : 'Un reclamo que apoyaste'} pasó a{' '}
          <EstadoBadge estado={novedad.estado_nuevo} />
        </span>
        {novedad.comentario && (
          <span className="line-clamp-2 text-[15px] font-normal text-texto-2">
            “{novedad.comentario}”
          </span>
        )}
        <span className="text-[13px] font-normal text-texto-2">{hace(novedad.creado_en)}</span>
      </span>
      {!novedad.leida && (
        <span className="mt-1.5 flex items-center">
          <span aria-hidden className="size-2.5 rounded-full bg-primario" />
          <span className="sr-only">Sin leer</span>
        </span>
      )}
    </button>
  )
}

function SinNovedades() {
  return (
    <div className="flex flex-col items-center gap-4 rounded-tarjeta bg-superficie px-4 py-10 text-center ring-1 ring-slate-200">
      <span className="grid size-16 place-items-center rounded-full bg-teal-50 text-primario">
        <Bell aria-hidden className="size-8" />
      </span>
      <div className="flex flex-col gap-1">
        <h2 className="font-display text-[19px] font-semibold">Todavía no hay novedades</h2>
        <p className="text-[15px] text-texto-2">
          Cuando la Municipalidad cambie el estado de un reclamo tuyo o de uno que apoyaste, te
          avisamos acá.
        </p>
      </div>
      <Link
        to="/reclamos/nuevo"
        className="flex h-[52px] w-full items-center justify-center gap-2 rounded-tarjeta bg-primario text-[17px] font-semibold text-white"
      >
        <Plus aria-hidden className="size-5" strokeWidth={2.5} /> Nuevo reclamo
      </Link>
    </div>
  )
}

function bajada(sinLeer: number): string {
  if (sinLeer === 0) return 'Estás al día.'
  return sinLeer === 1 ? 'Tenés 1 novedad sin leer.' : `Tenés ${sinLeer} novedades sin leer.`
}

/** CU-06: los cambios de estado de mis reclamos y de los que apoyé, de la más nueva a la más vieja. */
export default function Novedades() {
  const sesion = useSesion()
  const novedades = useNovedades(Boolean(sesion.data))
  const marcar = useMarcarLeidas()
  const navegar = useNavigate()

  if (sesion.isPending)
    return <div className="m-4 h-40 animate-pulse rounded-tarjeta bg-slate-200" />
  if (!sesion.data) {
    return <Navigate to="/ingresar" replace state={{ aviso: 'Ingresá para ver tus novedades.' }} />
  }

  const lista = novedades.data ?? []
  const sinLeer = lista.filter((n) => !n.leida).length
  const abrir = (novedad: Novedad) => {
    // Queda leída al abrirla; el detalle muestra el historial, el comentario y la foto.
    if (!novedad.leida) marcar.mutate(novedad.id)
    void navegar(`/reclamos/${novedad.reclamo_id}`)
  }

  return (
    <Pantalla
      titulo="Novedades"
      bajada={novedades.isSuccess && lista.length > 0 ? bajada(sinLeer) : undefined}
      volverA="/"
    >
      {novedades.isPending && (
        <div className="flex flex-col gap-3" aria-hidden>
          <div className="h-[96px] animate-pulse rounded-tarjeta bg-slate-200" />
          <div className="h-[96px] animate-pulse rounded-tarjeta bg-slate-200" />
        </div>
      )}
      {novedades.isError && <Alerta tipo="error">{novedades.error.message}</Alerta>}
      {novedades.isSuccess && lista.length === 0 && <SinNovedades />}
      {lista.length > 0 && (
        <>
          {sinLeer > 0 && (
            <button
              type="button"
              onClick={() => marcar.mutate(undefined)}
              disabled={marcar.isPending}
              className="flex items-center gap-1.5 self-end text-[15px] font-semibold text-primario disabled:opacity-60"
            >
              <CheckCheck aria-hidden className="size-4" /> Marcar todas como leídas
            </button>
          )}
          <ul aria-label="Novedades" className="flex flex-col gap-3">
            {lista.map((novedad) => (
              <li key={novedad.id}>
                <FilaDeNovedad novedad={novedad} onAbrir={() => abrir(novedad)} />
              </li>
            ))}
          </ul>
        </>
      )}
    </Pantalla>
  )
}
