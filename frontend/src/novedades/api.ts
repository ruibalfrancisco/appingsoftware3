import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { pedir } from '../api'
import type { TipoReclamo } from '../reclamos/api'

/** RF-20: un cambio de estado de un reclamo propio o de uno que el vecino apoyó. */
export interface Novedad {
  id: number
  reclamo_id: number
  numero: number
  tipo: TipoReclamo
  estado_anterior: string | null
  estado_nuevo: string
  comentario: string | null
  creado_en: string
  leida: boolean
  es_propio: boolean
}

const CLAVE_NOVEDADES = ['novedades'] as const

export function useNovedades(habilitada: boolean) {
  return useQuery({
    queryKey: [...CLAVE_NOVEDADES, 'lista'],
    queryFn: ({ signal }) => pedir<Novedad[]>('/novedades', { signal }),
    enabled: habilitada,
  })
}

/** El contador de no leídas: se actualiza solo cada minuto, como el Tablero. */
export function useNovedadesSinLeer(habilitada: boolean) {
  return useQuery({
    queryKey: [...CLAVE_NOVEDADES, 'sin-leer'],
    queryFn: ({ signal }) => pedir<{ cantidad: number }>('/novedades/sin-leer', { signal }),
    select: (datos) => datos.cantidad,
    enabled: habilitada,
    refetchInterval: 60_000,
  })
}

/** CU-06: abrir una novedad la marca leída; también se pueden marcar todas juntas. */
export function useMarcarLeidas() {
  const clienteQuery = useQueryClient()
  return useMutation({
    mutationFn: (id?: number) =>
      pedir<void>(id === undefined ? '/novedades/leidas' : `/novedades/${id}/leida`, {
        metodo: 'POST',
      }),
    onSuccess: () => clienteQuery.invalidateQueries({ queryKey: CLAVE_NOVEDADES }),
  })
}
