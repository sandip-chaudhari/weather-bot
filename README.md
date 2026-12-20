# weather-bot

<p align="center">
  <img src="src/weather_bot/static/sky.svg" alt="A sunny sky with soft clouds over green hills" width="400">
</p>

A chat page where a small group asks weather questions in plain words and Claude answers. It runs only on the owner's laptop (see `docs/adr/0001-localhost-only-no-auth.md`).

## Set up

1. **Cap the spend first.** In the Anthropic Console, set a monthly spend limit for the organization the API key belongs to. Nothing else in weather-bot limits spending.
2. Copy `.env.example` to `.env` and set `ANTHROPIC_API_KEY`. Optionally set `WEATHER_BOT_MODEL` to `claude-sonnet-5-5`; the default is `claude-haiku-5-5`. Set `TZ` to the laptop's time zone (for example `Asia/Kolkata`) so "today" and "tomorrow" mean the right days; inside Docker the clock is otherwise UTC.

## Run

```sh
docker compose up --build
```

Open http://localhost:8000. The port is bound to 127.0.0.1, so other devices on the network can't reach it.

Without Docker:

```sh
uv sync
bin/start          # starts in the background; run it again to restart
bin/start --stop   # stops it
```

The log is in `.run/weather-bot.log`.

## Test

```sh
uv sync
uv run playwright install chromium   # once, for the browser tests
uv run pytest                        # endpoint and browser tests
uv run mypy                          # typecheck
```

The tests never call Claude or Open-Meteo: a scripted fake Claude and fake Open-Meteo responses stand in for them.
