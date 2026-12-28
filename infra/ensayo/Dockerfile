# Compilar el frontend de ensayo sin acceder a secretos de runtime.
FROM node:24-bookworm-slim AS frontend
WORKDIR /src/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN VITE_API_BASE_URL=/api npm run build -- --mode ensayo

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHON_DOTENV_DISABLED=1 DJANGO_SETTINGS_MODULE=config.settings_ensayo RFM_ENSAYO_MODE=cloud
WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 10001 --create-home rfm
COPY --chown=rfm:rfm backend/ ./
COPY --chown=rfm:rfm --from=frontend /src/frontend/dist/ /app/frontend/dist/
COPY --chown=rfm:rfm infra/ensayo/start-cloud.sh /app/start-cloud.sh
RUN mkdir -p /app/backend/staticfiles && chown rfm:rfm /app/backend/staticfiles
USER rfm
CMD ["sh","/app/start-cloud.sh"]
