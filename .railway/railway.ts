// Infraestructura de Railway como código (reemplaza a railway.toml, que Railway deja de leer
// el 2026-12-01). El mismo archivo describe los dos ambientes:
//
//   railway config plan  --environment staging      solo muestra qué cambiaría
//   railway config apply --environment staging      aplica después de confirmar
//
// IMPORTANTE: al aplicar, Railway BORRA todo recurso del proyecto que no esté declarado acá.
// No quitar PostGIS ni su volumen. Las variables no se manejan acá (variables.managed = false):
// se cargan en Railway y no se borran.
import { bucket, defineRailway, image, project, service, volume } from 'railway/iac'

// Una sola región: el plan Hobby no admite multirregión. US East es la más cercana a Argentina.
const SOLO_US_EAST = { 'us-east4-eqdc4a': 1 }

const REINICIO = { restartPolicyType: 'ON_FAILURE', restartPolicyMaxRetries: 3 } as const

// api y web no se construyen en Railway: el job `imagenes` del CI construye cada imagen una sola
// vez y la publica en GHCR con el commit como tag. El pipeline elige cuál desplegar con
// IMAGEN_API e IMAGEN_WEB, por digest (ghcr.io/...@sha256:...): así QA y producción corren
// exactamente la imagen que se probó, aunque el tag después apunte a otra.
function imagenDelPipeline(variable: 'IMAGEN_API' | 'IMAGEN_WEB') {
  const imagen = process.env[variable]
  if (!imagen) {
    throw new Error(
      `Falta ${variable} (ghcr.io/<dueño>/reclamos-...@sha256:...). La define el pipeline; ` +
        'para un plan local, ver .railway/README.md',
    )
  }
  return image(imagen)
}

export default defineRailway(() => {
  const postgisVolume = volume('postgis-volume', {
    alerts: { usage: { '100': {}, '80': {}, '95': {} } },
    allowOnlineResize: true,
    region: 'us-east4-eqdc4a',
    sizeMB: 5000,
  })

  // Misma imagen que infra/docker-compose.yml y el job de integración de ci.yml.
  const PostGIS = service('PostGIS', {
    source: image('postgis/postgis:17-3.5'),
    build: { buildEnvironment: 'V3', builder: 'RAILPACK' },
    replicas: SOLO_US_EAST,
    deploy: { requiredMountPath: '/var/lib/postgresql/data' },
    networking: { privateNetworkEndpoint: 'postgis', tcpProxies: { '5432': {} } },
    volumeMounts: { '/var/lib/postgresql/data': postgisVolume },
  })

  // Fotos de los reclamos (RN-10): privado, URLs firmadas. La región no se puede cambiar después.
  // Cada ambiente tiene su propio bucket. La api recibe las credenciales por referencia
  // (${{fotos.ENDPOINT}}, ${{fotos.BUCKET}}...), cargadas como variables en Railway.
  const fotos = bucket('fotos', { region: 'iad' })

  const api = service('api', {
    source: imagenDelPipeline('IMAGEN_API'),
    deploy: {
      // Migraciones antes de publicar la versión nueva; si fallan, sigue la anterior.
      preDeployCommand: ['alembic upgrade head'],
      healthcheckPath: '/health',
      healthcheckTimeout: 60,
      ...REINICIO,
    },
    replicas: SOLO_US_EAST,
  })

  const web = service('web', {
    source: imagenDelPipeline('IMAGEN_WEB'),
    deploy: { healthcheckPath: '/', healthcheckTimeout: 60, ...REINICIO },
    replicas: SOLO_US_EAST,
  })

  return project('reclamos-villa-allende', {
    variables: { managed: false },
    resources: [web, PostGIS, api, postgisVolume, fotos],
  })
})
