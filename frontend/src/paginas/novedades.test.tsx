import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ANA, renderizarEn, saludOk, simularApi } from '../test/utilidades'

const BACHE = { id: 1, codigo: 'bache', nombre: 'Bache', icono: 'construction', color: '#B45309' }
const LUMINARIA = {
  id: 2,
  codigo: 'luminaria',
  nombre: 'Luminaria rota',
  icono: 'lightbulb-off',
  color: '#7C3AED',
}

// De la más nueva a la más vieja, como las devuelve la API.
const NOVEDADES = [
  {
    id: 31,
    reclamo_id: 12,
    numero: 12,
    tipo: BACHE,
    estado_anterior: 'EN_PROCESO',
    estado_nuevo: 'RESUELTO',
    comentario: 'Bacheado y señalizado',
    creado_en: '2026-12-01T14:00:00Z',
    leida: false,
    es_propio: true,
  },
  {
    id: 30,
    reclamo_id: 8,
    numero: 8,
    tipo: LUMINARIA,
    estado_anterior: 'PENDIENTE',
    estado_nuevo: 'EN_REVISION',
    comentario: null,
    creado_en: '2026-11-30T14:00:00Z',
    leida: true,
    es_propio: false,
  },
]

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'], now: new Date('2026-12-01T15:00:00Z') })
})
afterEach(() => {
  vi.useRealTimers()
})

describe('Novedades (CU-06, RF-20)', () => {
  it('muestra los cambios de mis reclamos y de los que apoyé, con las no leídas marcadas', async () => {
    simularApi({
      'GET /auth/yo': () => ({ status: 200, json: ANA }),
      'GET /novedades': () => ({ status: 200, json: NOVEDADES }),
    })
    renderizarEn('/novedades')

    expect(await screen.findByText('Tenés 1 novedad sin leer.')).toBeVisible()
    const [resuelto, enRevision] = within(
      screen.getByRole('list', { name: 'Novedades' }),
    ).getAllByRole('listitem')
    expect(resuelto).toHaveTextContent('Bache #12')
    expect(resuelto).toHaveTextContent('Tu reclamo pasó a Resuelto')
    expect(resuelto).toHaveTextContent('“Bacheado y señalizado”')
    expect(resuelto).toHaveTextContent('hace 1 hora')
    expect(resuelto).toHaveTextContent('Sin leer')
    expect(enRevision).toHaveTextContent('Luminaria rota #8')
    expect(enRevision).toHaveTextContent('Un reclamo que apoyaste pasó a En revisión')
    expect(enRevision).toHaveTextContent('ayer')
    expect(enRevision).not.toHaveTextContent('Sin leer')
  })

  it('abrir una novedad sin leer la marca leída y lleva al detalle del reclamo', async () => {
    const api = simularApi({
      'GET /auth/yo': () => ({ status: 200, json: ANA }),
      'GET /novedades': () => ({ status: 200, json: NOVEDADES }),
      'POST /novedades/31/leida': () => ({ status: 204 }),
    })
    const { router } = renderizarEn('/novedades')

    await userEvent.click(await screen.findByRole('button', { name: /Bache #12/ }))

    expect(router.state.location.pathname).toBe('/reclamos/12')
    await waitFor(() =>
      expect(api).toHaveBeenCalledWith(
        '/api/novedades/31/leida',
        expect.objectContaining({ method: 'POST' }),
      ),
    )
  })

  it('abrir una ya leída no vuelve a marcarla', async () => {
    const api = simularApi({
      'GET /auth/yo': () => ({ status: 200, json: ANA }),
      'GET /novedades': () => ({ status: 200, json: NOVEDADES }),
    })
    const { router } = renderizarEn('/novedades')

    await userEvent.click(await screen.findByRole('button', { name: /Luminaria rota #8/ }))

    expect(router.state.location.pathname).toBe('/reclamos/8')
    expect(api.mock.calls.some(([url]) => String(url).includes('/leida'))).toBe(false)
  })

  it('"Marcar todas como leídas" las marca de una vez', async () => {
    const api = simularApi({
      'GET /auth/yo': () => ({ status: 200, json: ANA }),
      'GET /novedades': () => ({ status: 200, json: NOVEDADES }),
      'POST /novedades/leidas': () => ({ status: 204 }),
    })
    renderizarEn('/novedades')

    await userEvent.click(await screen.findByRole('button', { name: 'Marcar todas como leídas' }))

    await waitFor(() =>
      expect(api).toHaveBeenCalledWith(
        '/api/novedades/leidas',
        expect.objectContaining({ method: 'POST' }),
      ),
    )
  })

  it('sin novedades invita a cargar un reclamo', async () => {
    simularApi({
      'GET /auth/yo': () => ({ status: 200, json: ANA }),
      'GET /novedades': () => ({ status: 200, json: [] }),
    })
    renderizarEn('/novedades')

    expect(await screen.findByText('Todavía no hay novedades')).toBeVisible()
    expect(screen.getByRole('link', { name: 'Nuevo reclamo' })).toHaveAttribute(
      'href',
      '/reclamos/nuevo',
    )
    expect(screen.queryByRole('button', { name: 'Marcar todas como leídas' })).toBeNull()
  })

  it('si la API falla, lo dice', async () => {
    simularApi({
      'GET /auth/yo': () => ({ status: 200, json: ANA }),
      'GET /novedades': () => ({ status: 500, json: { detail: 'Algo salió mal' } }),
    })
    renderizarEn('/novedades')

    expect(await screen.findByRole('alert')).toBeVisible()
  })

  it('sin sesión manda a ingresar', async () => {
    simularApi({ 'GET /auth/yo': () => ({ status: 401, json: { detail: 'Iniciá sesión' } }) })
    const { router } = renderizarEn('/novedades')

    await waitFor(() => expect(router.state.location.pathname).toBe('/ingresar'))
    expect(await screen.findByText('Ingresá para ver tus novedades.')).toBeVisible()
  })
})

describe('Contador de novedades en el inicio (RF-20)', () => {
  it('muestra cuántas hay sin leer y lleva a Novedades', async () => {
    simularApi({
      ...saludOk,
      'GET /auth/yo': () => ({ status: 200, json: ANA }),
      'GET /novedades/sin-leer': () => ({ status: 200, json: { cantidad: 2 } }),
    })
    renderizarEn('/')

    const enlace = await screen.findByRole('link', { name: 'Novedades, 2 sin leer' })
    expect(enlace).toHaveAttribute('href', '/novedades')
    expect(enlace).toHaveTextContent('2')
  })

  it('sin novedades nuevas, el enlace no lleva número', async () => {
    simularApi({
      ...saludOk,
      'GET /auth/yo': () => ({ status: 200, json: ANA }),
      'GET /novedades/sin-leer': () => ({ status: 200, json: { cantidad: 0 } }),
    })
    renderizarEn('/')

    expect(await screen.findByRole('link', { name: 'Novedades' })).toHaveTextContent(/^Novedades$/)
  })
})

describe('Reclamos que apoyé (RF-19)', () => {
  const APOYADO = {
    id: 12,
    numero: 12,
    tipo: BACHE,
    descripcion: 'Bache hondo frente al kiosco',
    direccion: 'Goycoechea 500, Villa Allende',
    latitud: -31.2945,
    longitud: -64.2955,
    estado: 'EN_PROCESO',
    cantidad_apoyos: 4,
    creado_en: '2026-11-28T13:00:00Z',
    foto_url: null,
  }

  it('la solapa "Que apoyé" lista los reclamos de otros que apoyé', async () => {
    simularApi({
      'GET /auth/yo': () => ({ status: 200, json: ANA }),
      'GET /reclamos/apoyados': () => ({ status: 200, json: [APOYADO] }),
    })
    renderizarEn('/mis-reclamos?ver=apoyados')

    expect(await screen.findByText('Apoyaste 1 reclamo.')).toBeVisible()
    const [fila] = within(screen.getByRole('list', { name: 'Reclamos que apoyaste' })).getAllByRole(
      'listitem',
    )
    expect(fila).toHaveTextContent('Goycoechea 500, Villa Allende')
    expect(fila).toHaveTextContent('En proceso')
    expect(screen.getByRole('link', { name: 'Que apoyé' })).toHaveAttribute('aria-current', 'page')
  })

  it('se pasa de una solapa a la otra', async () => {
    simularApi({
      'GET /auth/yo': () => ({ status: 200, json: ANA }),
      'GET /reclamos/mios': () => ({ status: 200, json: [] }),
      'GET /reclamos/apoyados': () => ({ status: 200, json: [] }),
    })
    const { router } = renderizarEn('/mis-reclamos')

    expect(await screen.findByText('Todavía no cargaste reclamos')).toBeVisible()
    await userEvent.click(screen.getByRole('link', { name: 'Que apoyé' }))

    expect(router.state.location.search).toBe('?ver=apoyados')
    expect(await screen.findByText('Todavía no apoyaste reclamos')).toBeVisible()
    expect(screen.getByRole('link', { name: 'Cargados' })).not.toHaveAttribute('aria-current')
  })
})
