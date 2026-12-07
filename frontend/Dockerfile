# Etapa 1: construir el build estático de Vite.
FROM node:26-alpine AS build
WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY . .

RUN npm run build

# Etapa 2: servir los archivos y hacer de proxy hacia la API con nginx.
FROM nginx:1.30-alpine
# La imagen oficial reemplaza ${VARIABLES} en las plantillas al arrancar.
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
COPY nginx-seguridad.conf /etc/nginx/snippets/seguridad.conf
COPY --from=build /app/dist /usr/share/nginx/html

# La imagen queda atada a su commit: el CI pasa VERSION y COMMIT y la web sirve
# /build_info.json (el deploy lo usa para saber que la web nueva ya está publicada).
ARG VERSION=""
ARG COMMIT=""
RUN if [ -n "$COMMIT" ]; then \
      printf '{"version": "%s", "commit": "%s"}\n' "$VERSION" "$COMMIT" \
        > /usr/share/nginx/html/build_info.json; \
    fi

# PORT lo define Railway. API_INTERNAL_URL apunta a la API por la red privada, por ejemplo
# http://api.railway.internal:8080 (en Railway es una referencia a las variables de api).
# MAPA=simulado solo en las pruebas sobre la imagen (deploy.yml); vacía, la web usa el mapa real.
ENV PORT=8080 \
    API_INTERNAL_URL=http://localhost:8000 \
    MAPA="" \
    NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1
EXPOSE 8080
