FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN uv sync --frozen --no-dev
EXPOSE 8000
# Listens on all interfaces inside the container only. compose.yaml publishes the
# port on 127.0.0.1, as docs/adr/0001-localhost-only-no-auth.md requires.
# Do not run this image with a bare `docker run -p 8000:8000`: that exposes it
# to the network.
CMD ["uv", "run", "--no-dev", "uvicorn", "weather_bot.main:app", "--host", "0.0.0.0", "--port", "8000"]
