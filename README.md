# Translator v2 (extended)

A Discord bot that automatically translates foreign-language messages into your server's language, using any OpenAI-compatible chat-completions API. It works in many servers at once, each with its own settings.

> Free and open source, under the [GNU AGPL-3.0](LICENSE).

## Features

- **Auto-translation** of messages in chosen channels, with language detection (lingua and word lists) so messages already in the target language are left alone. Edits and deletions are followed.
- **On-demand translation** with `/translate message`, `/translate text` and `/translate range`; replies are ephemeral (only you see them). Reacting with the force-translate emoji posts the translation publicly, every time.
- **Per-server settings** with `/config show|set|reset`, with batching, context length, output channel and more.
- **Glossary** of terms that must never be translated (`/glossary add|remove|list`).
- **Moderation controls**: `/autotranslate server|channel|exclude|mute|unmute|list`.
- **Post locks**: with `/postlock`, people can lock their own forum posts, in the forums an administrator allows, so that only they, people they pick and server admins can write there. An administrator can also have every new post of a forum locked right away.
- **Several API keys** with failover and cooldowns, managed with `/apikey add|list|reset|remove` (owner only).
- **`/ask`**: a general AI chat for the owner and users the owner allows, with a daily quota; `/askusage` shows the owner how much it is used.
- **Stats and status**: `/stats`, `/status`; servers are activated with `/password`.

See `CHANGELOG.md` for the history.

## Setup

Requires Python 3.14 (the project is developed on 3.14.4).

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env     # then fill it in
```

Required in `.env`: `DISCORD_BOT_TOKEN`, `MASTER_PASSWORD`, `OWNER_USER_ID`, plus the translation API (`TRANSLATION_API_URL`, `TRANSLATION_API_KEY`, `TRANSLATION_MODEL`). Everything else is optional and is documented in `.env.example`; most settings can also be changed at runtime with `/config`.

Run the bot from the repository root:

```bash
.venv/bin/python main.py
```

Runtime state (API keys, per-server settings, glossary, stats) is stored as JSON in `data/`, or in `TRANSLATOR_DATA_DIR` if set.

**Never commit `.env` or `data/`.** Both are git-ignored, and `data/` contains live API keys.

## Layout

| Path | What |
|---|---|
| `main.py` | entry point |
| `translatebot/` | the package: `config`, `text`, `prompts`, `cache`, `context`, `app`, plus `stores/`, `api/`, `bot/`, `commands/` |
| `tests/` | offline test suite (fake Discord and a fake model server; no real API calls) |
| `fixtures/` | fake data for tests |
| `scripts/` | helper scripts: `check.sh` (tests), `setup.sh`, `make-deploy.sh` (builds a hosting-only copy in `discord-bot/`) |
| `plan.md`, `decisions.md`, `tasks/` | design contracts and development records |

## Tests

```bash
scripts/setup.sh
scripts/check.sh            # whole suite; prints PASS or FAIL
scripts/check.sh -k expr    # a subset
```

Tests are fully offline and never touch the live `.env` or `data/`.

## Deploying

`scripts/make-deploy.sh` builds `discord-bot/` containing only what a host needs (no tests, records, secrets or live data). Set the environment variables on the host.

## License

[GNU Affero General Public License v3.0](LICENSE) (AGPL-3.0). You may use, change and share the bot. If you share it, or let others use a changed version of it, for example as a bot in their server, you must offer them its source code under the same license.
