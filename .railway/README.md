# Infraestructura de Railway como código

`railway.ts` describe el proyecto de Railway: servicios, base PostGIS con su volumen, regiones,
builder, pre-deploy de migraciones y healthchecks. El mismo archivo vale para `staging` y
`production`. Las variables de entorno **no** se manejan acá: se cargan en Railway.

`deploy.yml` lo aplica en cada despliegue, primero en staging y después de la aprobación en
producción. Si el plan incluye algo destructivo (borrar un servicio o un volumen), el pipeline
falla en lugar de borrarlo.

## Comandos (desde la raíz del repo)

```bash
cd .railway && npm ci && cd ..                     # una vez: instala el SDK de Railway
railway config plan  --environment staging        # muestra qué cambiaría (no toca nada)
railway config apply --environment staging        # aplica después de confirmar
```

> **Cuidado:** al aplicar, Railway borra todo recurso del proyecto que no esté declarado en
> `railway.ts`. Nunca quites `PostGIS` ni `postgis-volume`.

`api` y `web` no se construyen en Railway: despliegan la imagen que el CI publicó en GHCR
(ADR 0009), nombrada por su digest (`ghcr.io/...@sha256:...`, ADR 0011). El pipeline la elige
con `IMAGEN_API` e `IMAGEN_WEB`. Para un `plan` local, definilas con el commit que está
desplegado (lo dice `/api/health`); si no, el plan se corta. Este bloque busca el digest de cada
imagen en GHCR:

```powershell
$sha = "<commit completo>"
foreach ($s in "api", "web") {
  $img = "ghcr.io/ruibalfrancisco/reclamos-$s"
  Set-Item "env:IMAGEN_$($s.ToUpper())" ("$img@" + (docker buildx imagetools inspect "${img}:$sha" --format '{{.Manifest.Digest}}'))
}
```

No apliques a mano: un `apply` cambia la imagen que corre en ese ambiente. Eso lo hace el
pipeline.

**En Windows** el SDK busca el ejecutable `railway.exe` en la variable `_`. Si `plan` dice que
necesita una versión más nueva del CLI, en PowerShell corré antes:

```powershell
$env:_ = "$env:APPDATA\npm\node_modules\@railway\cli\bin\railway.exe"
```
