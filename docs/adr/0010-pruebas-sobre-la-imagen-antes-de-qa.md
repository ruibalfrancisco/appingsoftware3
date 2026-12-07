# 0010 · Integración, smoke y e2e sobre la imagen, antes de QA

- **Estado:** aceptada · 2026-12-07 · amplía el ADR 0009

## Contexto

Desde el ADR 0009, las imágenes de `api` y `web` se construyen una sola vez y Railway despliega
esas mismas en QA y en producción. Pero las pruebas de integración y los e2e corrían contra el
código, no contra esa imagen:

- la integración levantaba la api dentro de pytest (TestClient), con los emails y las fotos en
  memoria;
- los e2e levantaban la api con `uvicorn` y la web con `vite preview`, fuera de Docker.

La imagen recién se probaba a fondo en QA, ya desplegada. Un problema propio de la imagen (una
dependencia que falta, nginx mal configurado, un archivo que no se copia, una variable que el
contenedor no recibe) recién aparecía en QA, o no aparecía. El profesor pidió que, después de
lint y unitarias, se construya la imagen y las pruebas de integración y los e2e corran **sobre
esa imagen**, que es la que Railway usa para crear los contenedores.

## Decisión

El CI del PR (`ci.yml`) **no cambia**: prueba el código del PR, como hasta ahora.

En `deploy.yml`, cada push a `main`:

1. Corre lint, unitarias y seguridad sobre el commit exacto. `ci.yml` recibe
   `desde-deploy: true`, y sus jobs `integracion` y `e2e` no corren: corren en el paso 3,
   contra la imagen.
2. `imagenes` construye la api y la web y las publica en GHCR con el SHA como tag (ADR 0009).
3. Dos jobs en paralelo **bajan esas imágenes de GHCR** y las levantan con
   `infra/levantar-imagen.sh` (Docker Compose, con PostGIS, RustFS y Mailpit al lado). La imagen
   corre sus propias migraciones, como en el pre-deploy de Railway:
   - **`integracion (imagen)`**: las mismas pruebas de integración del PR, por HTTP contra la
     api del contenedor (`API_URL`). Los emails se leen de Mailpit y las fotos del bucket;
   - **`e2e (imagen)`**: el smoke y los e2e en Chromium contra la web del contenedor, que
     reenvía `/api` a la api del contenedor, como en Railway.
4. QA (`staging`) depende de esos dos jobs. Si fallan, no se despliega nada.

Para que una sola imagen sirva para todo, lo que cambia entre ambientes se configura al
**arrancar** el contenedor, no al construirlo:

- **`MAPA`** (web): `simulado` en las pruebas (el runner no tiene WebGL ni salida a los
  servidores de mapas) y vacío en Railway. nginx lo sirve en `/config.js`.
- **`FOTOS_URL_PUBLICA`** (api): dentro de Docker, la api llega al bucket como `fotos:9000` y
  el navegador como `127.0.0.1:9000`; las URLs firmadas se firman para el navegador. En
  Railway queda vacía.

## Alternativas descartadas

- **Probar solo en QA:** la imagen llegaba a un ambiente compartido sin haber pasado por las
  pruebas completas, y QA solo corre 10 pruebas que no ensucian el ambiente.
- **Construir otra imagen para las pruebas (por ejemplo, con el mapa simulado adentro):** sería
  probar algo distinto de lo que se despliega, justo lo que este cambio quiere evitar.
- **Correr integración y e2e sobre la imagen también en cada PR:** el profesor pidió no tocar el
  CI del PR, y en los PR no se publica la imagen. Además, las pruebas contra el código ya
  encuentran los errores de lógica antes de mergear.
- **Correr las pruebas dentro del contenedor de la api:** la imagen de producción no lleva
  pytest ni las pruebas, y no debería llevarlas.

## Consecuencias

- La imagen que llega a QA y a producción ya pasó la integración, el smoke y los e2e. El resumen
  de cada corrida anota el digest probado, que es el mismo que corre en Railway.
- 7 de las 77 pruebas de integración llevan la marca `solo_codigo` y no corren contra la
  imagen: miran el código por dentro (migraciones paso a paso, el script de alta de personal,
  Nominatim simulado). Corren en el CI de cada PR.
- Entre el merge y QA hay unos minutos más de pruebas.
- Las pruebas sobre la imagen se repiten en la compu con `infra/levantar-imagen.sh` y las
  mismas variables del job.
