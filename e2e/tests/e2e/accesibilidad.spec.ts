/**
 * E2E-06: accesibilidad de las pantallas principales con axe (RNF-06).
 *
 * axe-core revisa la página ya renderizada en el navegador contra las reglas WCAG 2.1 A y AA
 * (contraste, nombres de botones y campos, jerarquía, ARIA...). Falla si encuentra alguna
 * violación grave o crítica, y el mensaje dice cuál, en qué elemento y cómo se llama la regla.
 */
import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'
import { reclamarPorApi, vecinoConSesion } from './vecino'

const OPERADORA = {
  dni: process.env.OPERADOR_DNI ?? '20999888',
  clave: process.env.OPERADOR_CLAVE ?? 'clave-de-prueba-1',
}

async function sinViolacionesGraves(page: Page, ruta: string) {
  await page.goto(ruta)
  // Que la pantalla haya terminado de cargar sus datos (sin esqueletos de carga).
  await expect(page.getByRole('heading', { level: 1 }).first()).toBeVisible()
  await page.waitForLoadState('networkidle')
  await expect(page.locator('.animate-pulse')).toHaveCount(0)

  const resultado = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
    .analyze()
  const graves = resultado.violations
    .filter((v) => v.impact === 'serious' || v.impact === 'critical')
    .map((v) => `${v.id} (${v.impact}): ${v.help} → ${v.nodes.map((n) => n.target).join(' | ')}`)
  expect(graves, `Violaciones de accesibilidad en ${ruta}`).toEqual([])
}

test('E2E-06 las pantallas públicas no tienen violaciones graves de accesibilidad (RNF-06)', async ({
  page,
}) => {
  for (const ruta of ['/', '/ingresar', '/registro', '/recuperar']) {
    await sinViolacionesGraves(page, ruta)
  }
})

test('E2E-06 las pantallas del vecino no tienen violaciones graves de accesibilidad (RNF-06)', async ({
  page,
  request,
}) => {
  await vecinoConSesion(page, request)
  const numero = await reclamarPorApi(page.request, {
    latitud: -31.2925,
    longitud: -64.2935,
    gravedad: 5,
    descripcion: 'Bache para la prueba de accesibilidad',
  })

  for (const ruta of [
    '/',
    '/reclamos/nuevo',
    '/mis-reclamos',
    '/mis-reclamos?ver=apoyados',
    `/reclamos/${numero}`,
    '/novedades',
  ]) {
    await sinViolacionesGraves(page, ruta)
  }
})

test('E2E-06 el back office no tiene violaciones graves de accesibilidad (RNF-06)', async ({
  browser,
  baseURL,
}) => {
  const compu = await browser.newContext({
    baseURL,
    viewport: { width: 1280, height: 800 },
    locale: 'es-AR',
    timezoneId: 'America/Argentina/Cordoba',
  })
  const page = await compu.newPage()
  const ingreso = await page.request.post('/api/auth/ingreso', {
    data: { identificador: OPERADORA.dni, password: OPERADORA.clave },
  })
  expect(ingreso.ok()).toBe(true)
  // Al menos un reclamo abierto, para revisar la cola, el mapa y el detalle con datos.
  const numero = await reclamarPorApi(page.request, {
    latitud: -31.2915,
    longitud: -64.2925,
    gravedad: 7,
    descripcion: 'Luminaria para la prueba de accesibilidad',
  })

  await sinViolacionesGraves(page, '/tablero')
  await sinViolacionesGraves(page, `/tablero/reclamos/${numero}`)
  await compu.close()
})
