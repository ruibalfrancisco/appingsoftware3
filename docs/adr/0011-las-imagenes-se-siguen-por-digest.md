# 0011 · Las imágenes se prueban y se despliegan por digest

- **Estado:** aceptada · 2026-12-07 · precisa el ADR 0009 y el 0010

## Contexto

Desde el ADR 0009, cada imagen se publica en GHCR con el commit como tag
(`reclamos-api:<sha>`). Las pruebas sobre la imagen (ADR 0010), QA y producción usaban ese tag.

Un tag es un nombre que se puede mover. Si el job `imagenes` se vuelve a correr sobre el mismo
commit, construye otra imagen (no sale idéntica byte por byte: cambian fechas y la imagen base
puede haber recibido parches) y el tag pasa a apuntar a ella. Un job que corra después, por
ejemplo producción al reintentarse, bajaría una imagen que nadie probó.

El **digest** (`sha256:…`) se calcula sobre el contenido de la imagen: nombra una sola imagen y
no se puede mover.

## Decisión

- El job `imagenes`, al publicar, informa cada imagen por digest
  (`ghcr.io/ruibalfrancisco/reclamos-api@sha256:…`) como salida del workflow `ci.yml`.
- `deploy.yml` pasa esa salida a todos los pasos que siguen:
  - las pruebas sobre la imagen la bajan por digest;
  - QA y producción la reciben en `IMAGEN_API` e `IMAGEN_WEB` y `railway config apply` le dice
    a Railway que descargue esa imagen por digest;
  - el tag de versión `:X.Y.Z` se crea sobre ese digest.
- Las acciones `levantar-imagen` y `desplegar` rechazan una imagen que no venga por digest.
- El tag `:<sha>` se sigue publicando: sirve para buscar la imagen de un commit, pero el
  pipeline ya no depende de él.

## Alternativas descartadas

- **Seguir con el tag del commit:** en la práctica no cambia dentro de una corrida, pero la
  garantía depende de que nadie reconstruya el commit.
- **Comparar al final el digest que corre en Railway con el de GHCR:** detecta el problema
  después de desplegar, y necesita leer la API de Railway. Desplegar por digest lo evita desde
  el principio.

## Consecuencias

- Lo que pasa las pruebas sobre la imagen es, por construcción, lo que corre en QA y en
  producción: el mismo digest viaja de un paso al otro.
- Cada paso anota en el resumen de la corrida el digest que probó o desplegó.
- Antes de cambiar, `railway config plan` confirmó que Railway acepta la referencia por digest.
- El `plan` local necesita el digest de la imagen desplegada (ver `.railway/README.md`).
