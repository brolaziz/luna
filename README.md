# Luna (Qween) — Telegram Assistant Bot

A production-oriented Telegram bot built with **aiogram 3.x**, **Alibaba Cloud Qwen** (OpenAI-compatible API), and optional **MongoDB** persistence. Luna answers in groups and private chat with MarkdownV2 formatting, configurable working hours, group allowlists, natural-language admin commands, and lightweight content moderation for group messages.

---

## Features

| Area | Description |
|------|-------------|
| **LLM** | Qwen via DashScope-compatible endpoint; configurable model per use case (chat, intent, social moderation). |
| **Memory** | Rolling conversation history (last 10 turns per chat), stored in MongoDB or in-memory fallback. |
| **Schedule** | Active hours window, deactivate / open-ended modes; persisted in `luna_state`. |
| **Admin NL commands** | Natural-language intents (allow/deny group, reset memory, schedule, deactivate, etc.) classified by a dedicated prompt and JSON output. |
| **Group whitelist** | Only chats in `allowed_groups` may use the bot (non-admins blocked; unauthorized groups get a notice and optional `leave_chat`). |
| **Group moderation** | Optional social gate: forbidden topics → no public reply + DM to admin; appreciative messages → short warm reply + reaction. |
| **Media policy** | Stickers and GIFs (`animation` / GIF documents) never receive replies or reactions. |
| **Tools** | URL fetching, PDF/plain text extraction (PyMuPDF), contextual reactions on normal replies. |

---

## Requirements

- **Python** 3.11+ (matches `Dockerfile`)
- **Telegram Bot Token** from [@BotFather](https://t.me/BotFather)
- **Qwen / DashScope API key** for the OpenAI-compatible API
- **MongoDB** (optional but recommended for persistence across restarts)

---

## Quick start (local)

```bash
cd qween
python -m venv .venv
.venv\Scripts\activate   # Windows
# source .venv/bin/activate  # Linux / macOS

pip install -r requirements.txt
# Create .env in this directory — see "Environment variables" below
python bot.py
```

Create a `.env` file in the project root (never commit secrets). Minimum variables:

```env
BOT_TOKEN=your_telegram_bot_token
ADMIN_ID=your_telegram_user_id
QWEN_API_KEY=your_dashscope_or_compatible_key
```

---

## Environment variables

| Variable | Required | Default | Purpose |
|----------|----------|---------|---------|
| `BOT_TOKEN` | Yes | — | Telegram bot token |
| `ADMIN_ID` or `ADMIN_USER_ID` | Yes | — | Telegram user ID of the bot owner / admin |
| `QWEN_API_KEY` | Yes* | — | Primary LLM key (`QWEEN_API_KEY` or `DASHSCOPE_API_KEY` accepted as aliases) |
| `QWEN_BASE_URL` | No | DashScope intl compatible URL | OpenAI-compatible base URL |
| `QWEN_MODEL` | No | `qwen-max` | Main conversation model |
| `QWEN_INTENT_MODEL` | No | same as `QWEN_MODEL` | Admin intent classification |
| `QWEN_SOCIAL_MODEL` | No | same as `QWEN_MODEL` | Group social / moderation gate |
| `INTENT_CONFIDENCE_MIN` | No | `0.42` | Minimum confidence to treat admin text as a command intent |
| `MONGO_URL` | No | — | MongoDB connection string (Motor) |
| `MONGO_DB_NAME` | No | `luna` | Database name |
| `MONGO_CHAT_HISTORY_COLLECTION` | No | `chat_history` | Per-chat message history |
| `MONGO_STATE_COLLECTION` | No | `luna_state` | Schedule / active state singleton |
| `MONGO_ALLOWED_GROUPS_COLLECTION` | No | `allowed_groups` | Group allowlist |
| `MONGO_BOT_STATE_COLLECTION` | No | `bot_state` | Last admin intent metadata |
| `LUNA_TIMEZONE` | No | `Asia/Tashkent` | Timezone for schedules and status |
| `LUNA_ADMIN_DISPLAY_NAME` | No | `Abdulaziz` | Display name in confirmation messages |
| `LUNA_ADMIN_USERNAME` | No | `coderceo` | Username mentioned in forbidden-content admin DMs |
| `TZ` | No | — | Process timezone (Dockerfile sets `Asia/Tashkent`) |

\*The application exits at startup if no Qwen key is configured.

---

## Docker

```bash
docker build -t luna-bot .
docker run --env-file .env luna-bot
```

The image uses Python 3.11 slim, installs dependencies from `requirements.txt`, and runs `python bot.py`.

---

## Architecture overview

```
bot.py                 # Entry: dispatcher, handlers, Luna conversation pipeline
filters_access.py      # Admin / group conversation filters; sticker & GIF exclusion
middleware_gate.py     # Working-hours gate (admin bypass)
middleware_group_whitelist.py
middleware_admin_intent.py   # Qwen JSON intents for admin natural language
luna_state.py          # Schedule & activity state (Mongo or memory)
luna_memory.py         # Chat history for LLM context
luna_groups.py         # Allowed groups store
luna_social.py         # Group tone gate (forbidden / appreciative / neutral)
luna_intents.py        # Admin intent classifier
luna_prompts.py        # System prompts (intents, social gate)
luna_tools.py          # URLs, PDFs, reactions
luna_db.py             # MongoDB init (Motor)
luna_format.py         # MarkdownV2 escaping
luna_bot_state.py      # Optional `bot_state` collection updates
```

Middleware order (outer → inner): **gate** → **group whitelist** → **admin intent** → handlers.

---

## Security & operations notes

- Keep `.env` out of version control; rotate `BOT_TOKEN` and API keys if leaked.
- **MongoDB offline**: the bot still runs with in-memory state only (session-scoped).
- Group moderation and intent rules are driven by prompts in `luna_prompts.py` — review and adjust for your community standards and legal requirements.
- For production, run behind a process manager or orchestrator, enable logging aggregation, and monitor API quotas (Qwen / Telegram).

---

## Development

Sanity-check the Qwen connection (if `test_qwen.py` is present):

```bash
python test_qwen.py
```

---

## License

No license file is bundled with this repository. Add a `LICENSE` if you distribute or open-source the project.
