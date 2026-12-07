/**
 * Configuración que la web lee al arrancar, no al construirse. La imagen de Docker sirve
 * /config.js con las variables del contenedor (nginx.conf.template), así la misma imagen corre en
 * Railway y en las pruebas sobre la imagen. Con `npm run dev` y `vite preview` sale de
 * public/config.js, que no cambia nada.
 */
declare global {
  interface Window {
    configuracionWeb?: { mapa?: string }
  }
}

/**
 * Mapa simulado, sin red: fijado al construir (VITE_MAPA, en Vitest y en el e2e del PR) o al
 * arrancar el contenedor (MAPA=simulado, en las pruebas sobre la imagen). En Railway, el real.
 */
export function usaMapaSimulado(): boolean {
  return import.meta.env.VITE_MAPA === 'simulado' || window.configuracionWeb?.mapa === 'simulado'
}
