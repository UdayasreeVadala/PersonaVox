# PersonaVox: Your AI communication twin

PersonaVox is an AI agent that learns how you communicate and represents you — only reaching out when it's truly needed.

**High confidence → auto-reply in your voice. Low confidence → you get a draft on Telegram to review.**

## The problem it solves

You're busy (or introverted). You get messages you don't want to reply to, and when you do reply, you hate starting from a blank page. PersonaVox learns your style and only bothers you when it can't speak for you confidently.

## How it works

1. **Forward email** to your PersonaVox inbox (one forwarding rule in Gmail/Outlook)
2. **Message the bot on Telegram** — your control channel, no bot token needed
3. PersonaVox classifies each message and decides:
   - **High confidence** → replies in your voice, no ping
   - **Low confidence** → sends a drafted reply to your Telegram for SEND/EDIT/REWRITE
4. **Relationship circles** (`close / warm / outer / noise`) steer triage
5. **Style memory** sharpens over time as you approve/ edit replies

## Quick start

```bash
pip install -r requirements.txt
cp .env.example .env
# Fill in CASPIAN_API_KEY, TELEGRAM_BOT_TOKEN, LLM_API_KEY (or FEATHERLESS_API_KEY)
python main.py
```

Message your bot `!help` to get started, and send `!consent` when you want it to learn your style.

> **Telegram cold-start:** message your bot "hi" first — bots can't message you until you've messaged them.

## Demo (30 seconds)

1. Forward a real email to your PersonaVox inbox (e.g. "hey, you around this weekend?")
2. Watch it auto-reply in your voice — no ping
3. Send a sensitive one (e.g. "can you give us a price and timeline?") — it pings Telegram with a draft
4. Hit **SEND** on Telegram; the reply lands on the original email thread
5. Type `!log` to see the audit trail, then `!consent` + `!draft <raw intention>` to test expression

## What makes it different

| Feature | Why it matters |
|---|---|
| **Answer for me, ping only when unsure** | High confidence → auto-reply in your voice; low → you review |
| **Draft lifecycle** | SEND \| EDIT \| REWRITE SOFTER \| REWRITE STRONGER \| CANCEL — never start from blank |
| **Relationship circles** | `close / warm / outer / noise` steer who gets priority |
| **Memory loop** | Approved/edited replies sharpen your voice profile over time |
| **Local-first & private** | SQLite stays on your device; no credentials stored; explicit consent |

## Privacy & trust

- **Consent is off by default** — nothing is learned until you say `!consent`
- **`!wipe`** erases all learned style data; **`!forget <name>`** removes a person entirely
- **Outbound email replies come from the PersonaVox inbox**, not your personal address
- **SQLite database stays local** — your communication data stays under your control

## Known constraints

- **Email + Telegram** is the live, tested path
- Instagram/WhatsApp: "no provider configured" from Caspian's backend — not usable in this build
- Connecting existing Gmail/Outlook via OAuth/IMAP isn't exposed by the SDK yet — the supported flow is the hosted inbox + one forwarding rule

## Telegram commands

| Command | What it does |
|---|---|
| `!help` | Full help |
| `!draft <raw intention>` | Draft it in your voice |
| `SEND` / `EDIT <text>` / `REWRITE SOFTER` / `REWRITE STRONGER` / `CANCEL` | Draft lifecycle |
| `!consent` | Let it learn your writing style |
| `!close/!warm/!outer/!noise <name>` | Label a person into a relationship circle |
| `!contacts` | List labeled people |
| `!inbox` | Your private inbox + how to connect real email |
| `!mode normal\|draft_only\|disabled` | Autonomy control |
| `!wipe` | Erase all learned style data |
| `!forget <name>` | Forget a person and their history |
| `!log` | Recent activity feed |
| `!loops` | Things you drafted but never sent |

## Hackathon requirement

Built for the Caspian Buildathon. Uses caspian-sdk, a single agent handler, multiple communication channels, and proactive communication with the user. The prototype demonstrates the agent operating across Email and Telegram with one unified logic — not duplicated implementations.

## Future vision

More channels, OAuth account connection, stronger relationship modelling, better long-term preference learning, adjustable autonomy levels, local/private model support, richer approval workflows, and additional safety boundaries. The goal is not to automate everything — but to let people decide how much of their communication they want to delegate.