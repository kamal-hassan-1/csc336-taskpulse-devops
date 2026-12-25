FROM nginx:1.27-alpine

ENV APP_VERSION=1.0.0 \
    AUTH_SERVICE_URL=http://auth-service:5001 \
    TASK_SERVICE_URL=http://task-service:5002 \
    ANALYTICS_SERVICE_URL=http://analytics-service:5003 \
    NGINX_ENVSUBST_FILTER="APP_VERSION|AUTH_SERVICE_URL|TASK_SERVICE_URL|ANALYTICS_SERVICE_URL"

COPY nginx.conf.template /etc/nginx/templates/default.conf.template
COPY public/ /usr/share/nginx/html/

EXPOSE 8080

HEALTHCHECK --interval=15s --timeout=3s --start-period=5s --retries=3 \
  CMD wget -q -O /dev/null http://127.0.0.1:8080/health || exit 1
