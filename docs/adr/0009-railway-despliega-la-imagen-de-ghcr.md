# 0009 · Build único: Railway despliega la imagen publicada en GHCR

- **Estado:** aceptada · 2026-12-06 · reemplaza el `railway up` del ADR 0003

## Contexto

Hasta la v1.0.3, el job `imagenes` del CI construía las imágenes de `api` y `web` solo para
probarlas y después las tiraba. Al desplegar, `railway up` subía el código y Railway construía
otra imagen en cada ambiente: una para QA y otra para producción. Salían del mismo commit, del
mismo Dockerfile y con los lockfiles fijos, pero no eran la misma imagen. Si entre un build y
otro cambiaba una imagen base (`python:3.12-slim`, `nginx:1.30-alpine`), producción podía
correr algo que QA nunca probó.

## Decisión

Las imágenes se construyen **una sola vez**, en el job `imagenes`, después de `lint-y-tipos` y
`unitarias`:

- Quedan **atadas al commit** por cuatro lados:
  - el tag es el SHA (`ghcr.io/ruibalfrancisco/reclamos-api:<sha>` y `reclamos-web:<sha>`);
  - los labels OCI `org.opencontainers.image.revision`, `source` y `version`;
  - la api informa versión y commit en `/health`, y la web en `/build_info.json`, porque se
    graban durante el build;
  - el digest, que GHCR calcula sobre el contenido.
- En `main` se publican en **GitHub Container Registry**. Los paquetes son públicos (heredan
  la visibilidad del repo) y no llevan secretos: las claves las inyecta Railway como variables
  al arrancar el contenedor.
- `railway.ts` declara `api` y `web` con `source: image(...)`. El pipeline elige la imagen con
  `IMAGEN_API` e `IMAGEN_WEB` y la aplica con `railway config apply` en cada ambiente. Railway
  ya no construye: descarga esa imagen, corre las migraciones y el healthcheck.
- Al aprobar producción, el mismo tag llega a producción. Con el tag de Git `vX.Y.Z`, las
  imágenes reciben también `:X.Y.Z` (`docker buildx imagetools create`, sin reconstruir).

## Alternativas descartadas

- **Seguir construyendo en Railway (`railway up`):** más simple, pero QA y producción corren
  imágenes distintas y no queda un artefacto guardado fuera de Railway.
- **Docker Hub:** otra cuenta y otro secreto. GHCR usa el `GITHUB_TOKEN` del workflow y muestra
  los paquetes en el repo.
- **Paquetes privados con credenciales en Railway (`registryCredentials`):** obliga a crear y
  renovar un token personal y suma un secreto que puede filtrarse, sin ganar nada: el código
  ya es público.
- **Tag `latest`:** cambia de commit en cada push y no dice qué está corriendo.

## Consecuencias

- Lo que pasa las pruebas de QA es byte a byte lo que llega a producción (mismo digest).
- Volver a una versión anterior es desplegar el tag de ese commit o de esa versión.
- El deploy ya no espera un build en Railway: es más rápido y no depende de los builders de
  Railway.
- `railway config plan` en local necesita `IMAGEN_API` e `IMAGEN_WEB` (ver `.railway/README.md`).
- El primer push de un paquete nuevo a GHCR falla una vez con `denied`: GHCR crea el paquete y
  le da acceso al repo en ese mismo push. Al reintentar el job, anda.
