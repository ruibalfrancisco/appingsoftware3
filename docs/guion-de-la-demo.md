# Guion de la demo y métricas del pipeline

Paso a paso para la defensa del TP integrador: las dos validaciones que pide la consigna, un
recorrido corto de la app y los números del pipeline. Los comandos son de PowerShell, desde la
raíz del repositorio.

## Antes de empezar (10 minutos antes)

- [ ] Pestañas abiertas: el repo en *Actions*, la lista de PRs, QA
      (https://web-staging-c24ee5fe.up.railway.app) y producción
      (https://web-production-6fad12ff.up.railway.app).
- [ ] `/api/health` de QA y de producción responden `ok`. Anotar el commit de cada uno.
- [ ] En *Actions* no hay aprobaciones de producción pendientes. Si hay, **Reject**.
- [ ] El celular tiene la app de producción instalada ("Agregar a la pantalla de inicio") y la
      sesión de vecino iniciada.
- [ ] En la compu, la sesión de la operadora. Las credenciales las tiene el alumno: no están
      en el repo.
- [ ] `git switch main; git pull` y `gh auth status` en verde.

---

## Validación 1: un cambio en el código llega a producción

Lo que pide la consigna: que se vean el informe de las unitarias, el build, el deploy a QA, el
cambio en QA, el informe de las pruebas de integración y la aprobación manual para producción.

```powershell
git switch main; git pull
git switch -c demo/cambio-pedido
# Hacer el cambio que pida el profesor. Si es un texto visible, por ejemplo la bajada del
# inicio: frontend/src/paginas/Inicio.tsx ("Reportá baches, luminarias rotas...").
# Subir también VERSION (por ejemplo, de 1.0.1 a 1.0.2): al aprobar se crea el tag nuevo.
git commit -am "feat: <el cambio pedido>"
git push -u origin demo/cambio-pedido
gh pr create --fill
```

| Paso | Qué mostrar | Dónde | Tiempo |
| --- | --- | --- | --- |
| 1. CI del PR | Los 6 checks y **"Informe · pruebas unitarias"**, con cada prueba y la cobertura | Pestaña *Checks* del PR, o *Summary* de la corrida | ~2,5 min |
| 2. Merge | *Squash and merge*. Arranca `deploy` solo | *Actions* → deploy | — |
| 3. Build | Job `imagenes`: después de lint y unitarias, construye las imágenes Docker **una sola vez** y las publica en GHCR con el commit como tag (el resumen del job muestra cada imagen con su digest) | Corrida de deploy → `ci / imagenes`; perfil → *Packages* | ~2,5 min (CI) |
| 4. Pruebas sobre la imagen | Jobs **`integracion (imagen)`** y **`e2e (imagen)`**: bajan esa imagen de GHCR, la levantan con PostGIS, RustFS y Mailpit, y le corren la integración (70 pruebas), el smoke (5) y los e2e (11). Informes **"Informe · integración sobre la imagen"** e **"Informe · smoke y e2e sobre la imagen"**; el resumen muestra el digest probado | Corrida de deploy | ~2,5 min |
| 5. Deploy a QA | Job **"QA (staging)"**: infraestructura con la imagen de ese commit **por digest** (Railway descarga exactamente la del paso 4, no construye; el resumen muestra el digest desplegado), espera del commit nuevo en `/health` y `/build_info.json` | Corrida de deploy; en Railway, *Deployments* del servicio | ~5 min |
| 6. QA refleja el cambio | El cambio en la web de QA y el commit nuevo en `/api/health` | URL de QA | — |
| 7. Pruebas de integración en QA | **"Informe · QA (smoke + integración)"** (10 pruebas) y el artefacto `informe-qa` (HTML de Playwright) | *Summary* de la corrida | incluido en el paso 5 |
| 8. Aprobación manual | **Review deployments** → `production` → comentario → **Approve and deploy** | Corrida de deploy (*Waiting*) | — |
| 9. Producción | Job "Producción", **"Informe · producción (smoke)"** (5 pruebas), el tag nuevo y el cambio en la URL de producción | Corrida, *Tags* y URL | ~1,5 min |

Si el texto cambiado lo verifica alguna prueba, el CI del PR falla: es lo esperado. Se
actualiza la prueba en el mismo PR y se muestra que el pipeline lo detectó.

## Validación 2: una prueba unitaria rota aborta el build

```powershell
git switch main; git pull
git switch -c demo/prueba-rota
# backend/tests/unit/test_prioridad.py, en test_ut02: cambiar 27.5 por 28
git commit -am "test: rompo UT-02 a propósito"
git push -u origin demo/prueba-rota
gh pr create --fill
```

Qué se ve:

1. `unitarias` falla en ~1 minuto. El check **"Informe · pruebas unitarias"** marca
   `test_ut02_doce_vecinos_con_gravedad_6_da_27_5` con lo esperado (28) y lo obtenido (27,5).
2. `integracion`, `e2e` e **`imagenes` (el build)** quedan **skipped**: dependen de las
   unitarias (`needs`).
3. El botón de merge queda bloqueado por los checks obligatorios: no hay deploy a QA ni a
   producción.

Para limpiar: cerrar el PR y borrar la rama (`git switch main; git branch -D demo/prueba-rota`).

---

## Recorrido de la app (3 minutos)

1. **Celular (vecino):** Nuevo reclamo → tipo → foto → ubicación en el mapa → detalles →
   "¡Reclamo enviado!".
2. **Similares:** al cargar otro reclamo del mismo tipo a menos de 50 m, aparece el existente y
   se apoya con "Yo también lo vi". La prioridad sube (RN-04).
3. **Compu (operadora):** Tablero ordenado por prioridad, con filtros y mapa → detalle →
   "Pasar a En revisión" → "Resolver" con comentario y foto del después.
4. **Celular:** el inicio muestra "Novedades" con el contador. Al abrir la novedad se ve el
   detalle con el comentario y la foto del después.

## Si algo sale mal en vivo

| Qué pasa | Qué hacer |
| --- | --- |
| En QA, QA-05 aparece *skipped* | La cuenta de prueba ya cargó 5 reclamos ese día (RN-08). Explicarlo: el motivo está en el informe. |
| Producción espera detrás de otra aprobación | Rechazar la aprobación vieja (*Reject*); la nueva ya incluye todo. |
| Railway o GitHub lentos | Mostrar la última corrida completa en *Actions* y sus informes. |
| Hay que volver atrás | Revertir el commit con un PR (`git revert`) y seguir el pipeline. En una urgencia: en Railway, el deployment anterior → *Redeploy*. Sirve si no hubo migraciones en el medio (ver `decisiones.md`, 4.2). |
| En el smoke falla "la API llega al bucket de fotos" | Ese ambiente no tiene el bucket desplegado. En Railway: elegir el ambiente → *Sync* desde staging → dejar solo el bucket `fotos` → *Deploy*. Después, volver a correr el deploy. |

---

## Métricas del pipeline

CI medido el 1/12/2026 (promedio de las últimas corridas); CD medido en la corrida de la v1.2.0
(7/12/2026).

**Tiempos por job**

| Etapa | Job | Duración |
| --- | --- | ---: |
| CI | `seguridad` | ~20 s |
| CI | `lint-y-tipos` | ~40 s |
| CI | `unitarias` | ~45 s |
| CI | `integracion` (después de las unitarias) | ~60 s |
| CI | `imagenes` (después de las unitarias) | ~60 s |
| CI | `e2e` (después de las unitarias) | ~1,5 min |
| CI | **Total** (los jobs corren en paralelo) | **~2,5 min** |
| CD | `integracion (imagen)` | ~2,5 min |
| CD | `e2e (imagen)` (en paralelo con la anterior) | ~2 min |
| CD | QA (staging): deploy + smoke + integración | ~5 min |
| CD | Producción: deploy + smoke + tag | ~1,5 min |

**Merge → QA probado:** ~10 minutos. **Aprobación → producción:** ~1,5 minutos.

**Pruebas y cobertura**

| | Cantidad | Cobertura |
| --- | ---: | --- |
| Unitarias backend | 162 | 100 % del dominio (umbral 80 %); 67 % de todo el backend |
| Unitarias frontend | 106 | 94 % de líneas (umbral 70 %) |
| Integración backend | 77 (70 de ellas también sobre la imagen) | 90 % de todo el backend |
| E2E (incluye accesibilidad) | 11 | 12 pantallas revisadas con axe |
| Smoke (imagen, QA y producción) | 5 | — |
| Integración en QA | 5 | — |

**Historia del repositorio** (al 1/12/2026): 26 PRs mergeados, todos con el CI en verde;
14 corridas completas del pipeline hasta producción; versiones `v0.1.0` a `v1.0.1`. Las
corridas que no llegaron a producción son, en su mayoría, aprobaciones rechazadas a propósito o
reemplazadas por una corrida más nueva (*cancelled*), para juntar varios PRs en una sola versión.
