# ---------- Frontend: static HTML/CSS/JS served by nginx ----------
FROM nginx:1.27-alpine

# Where nginx forwards /api/... requests. "backend" is the service name in
# docker-compose and in Kubernetes; can be overridden with -e BACKEND_URL=...
ENV BACKEND_URL=http://backend:5000

# nginx image turns templates/*.template into conf.d/*.conf at startup (envsubst)
RUN rm /etc/nginx/conf.d/default.conf
COPY nginx.conf.template /etc/nginx/templates/default.conf.template

# The website itself
COPY html/ /usr/share/nginx/html/

EXPOSE 80

HEALTHCHECK --interval=15s --timeout=3s --start-period=5s --retries=3 \
  CMD wget -qO- http://127.0.0.1/healthz || exit 1
