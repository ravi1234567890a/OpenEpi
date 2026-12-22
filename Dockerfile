FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir -e ".[postgres]"
COPY research/results.json ./research/results.json
COPY --from=web /web/dist ./frontend/dist
RUN useradd --create-home openepi && mkdir /data && chown openepi /data
USER openepi
ENV OPENEPI_DATABASE_URL=sqlite:////data/openepi.db
EXPOSE 8000
CMD ["openepi", "serve", "--host", "0.0.0.0"]
