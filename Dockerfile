FROM node:22-bookworm-slim AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
WORKDIR /app
COPY pyproject.toml README.md requirements.lock ./
COPY src ./src
# Exact versions from requirements.lock, the ones the tests last passed with.
RUN pip install --no-cache-dir -c requirements.lock -e ".[postgres]"
COPY research/results.json ./research/results.json
COPY --from=web /web/dist ./frontend/dist
RUN useradd --create-home epiloom && mkdir /data && chown epiloom /data
USER epiloom
ENV EPILOOM_DATABASE_URL=sqlite:////data/epiloom.db
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"
# Inside a container every request comes from another address, so the server refuses them unless
# EPILOOM_TOKEN (a trusted group) or EPILOOM_ALLOW_REMOTE=1 (your own access control) is set.
CMD ["epiloom", "serve", "--host", "0.0.0.0"]
