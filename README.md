# Tachy

A Discord bot for Arcaea: Best 50 poster generation, personalized chart
recommendations, and account management against a private Arcaea server.

## Features

### Best 50 Poster (`/b50`)

Renders your best 50 records as a single landscape image in the style of the
official Arcaea best-record poster:

- Header with the series wordmark, your banner ribbon, diamond partner avatar
  and potential plate (tier selected from the rating bands).
- A card grid where each record shows rank, chart level badge, achieved
  potential (three decimals), clear-grade glyph, score overlaid on the album
  art, and the song title band beneath.
- Album jackets when available, designed placeholder covers otherwise;
  background plate chosen from your current world map theme.

### Personalized Recommendations (`/recommendations`)

Builds a player profile from B50 records, recent plays (R30) and official PTT,
estimates warm-up / base / challenge chart constants, then selects one chart
per bucket with score-weighted random selection (deterministic fallback). An
OpenAI-compatible endpoint can replace the selector when configured; song
metadata always comes from the song list and server database.

### Account Management

- `/link <username>` binds a Discord account to an Arcaea account, stored in a
  local SQLite link database.
- `/changemem <memory>` updates the linked account's memory value.
- `/ping` reports gateway latency and response time.

## Commands

| Command | Description |
|---------|-------------|
| `/link <username>` | Link your Discord account to an Arcaea account. |
| `/b50` | Generate your Best 50 poster image. |
| `/recommendations` | Get three personalized chart recommendations. |
| `/changemem <memory>` | Change the linked account's memory value. |
| `/ping` | Check bot latency. |

Account-specific commands require a linked Arcaea account.

## Project Structure

```
api/            Arcaea server API client and song metadata indexes
bot.py          Bot factory, cog registration and startup warm-up
cogs/           Slash command cogs (account, b50, recommendations, general)
config/         Environment-backed configuration with validation
constants.py    Shared domain constants (record counts, difficulty names)
database/       SQLite access: server database queries and link storage
recommendation/ Profile building, candidate scoring and chart selection
render/         B50 poster renderer, layout math and visual-kit resolution
files/          Runtime assets (untracked; see files/README.md manifest)
```

## Configuration

Copy `.env` values into your environment or a local `.env` file:

| Variable | Purpose |
|----------|---------|
| `TACHY_DISCORD_BOT_TOKEN` | Discord bot token. |
| `TACHY_SERVER_URL` / `TACHY_API_TOKEN` | Arcaea server API endpoint and token. |
| `TACHY_DB_PATH` | Server SQLite database (chart constants, user rows). |
| `TACHY_LINK_DB_PATH` | Local Discord ↔ Arcaea link database. |
| `TACHY_SONGLIST_PATH` | Song list JSON for metadata and search. |
| `TACHY_JACKET_PATH` | Album jacket directory (optional). |
| `TACHY_FONT_PATH` | Body font file. |
| `TACHY_CHART_CONSTANT_SCALE` | Override chart constant scaling (0 = auto-detect). |
| `OPENAI_BASE_URL` / `OPENAI_API_KEY` / `OPENAI_MODEL` | Optional LLM selector for recommendations. |

## Runtime Assets

Game-derived assets under `files/` are user-provided and not tracked in git;
the expected layout, filename patterns and fallback behaviour are documented in
[`files/README.md`](files/README.md). Missing groups degrade gracefully except
for the wordmark logo and fonts.

## Requirements

- Python 3.10+ with `discord.py`, `requests` and `Pillow` (optional:
  `python-dotenv`).
- An accessible Arcaea server exposing the API endpoints used by Tachy, plus
  its SQLite database and song list.
- An OpenAI-compatible endpoint for LLM-backed recommendations (optional).

## Running

```bash
cd Tachy
python main.py
```

Configuration is validated at startup; missing required settings abort with a
listed report instead of failing inside commands.