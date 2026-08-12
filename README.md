# PersonaVox

An AI communication agent that learns how you communicate and helps represent you — without ever sending anything without your OK.

## The idea

You're introverted and often want to say something but don't. PersonaVox is the layer that bridges that gap:

- **It learns your style** from the messages you approve and the words you actually send, then drafts replies that sound like *you* — not a bot.
- **High confidence** → it replies on your behalf, in your voice, no ping required.
- **Low confidence** → it drafts a reply and asks you on Telegram: **SEND | EDIT | REWRITE SOFTER | REWRITE STRONGER | CANCEL**.
- **`!draft <raw intention>`** → it drafts a reply from your raw feeling, in your voice.
- You can also start from scratch or pause/resume at any time.

It only gets sharper the more you use it — and everything stays locally in SQLite. No cloud, no training on your messages, no credentials stored.

## How a user connects (no tokens, no credentials)

- **Telegram:** just message the bot. That conversation *is* your control channel — no bot token, no setup. (The provider runs the bot.)
- **Email:** you get a private PersonaVox inbox. To use your *existing* inbox, add one forwarding rule (Gmail: Settings → Filters → Forward to it) and the agent sees copies. It never touches your password.

## Architecture

```
Your email (forwarded) ─┐
                        ├─► caspian-sdk on_message handler
You on Telegram ────────┘        │
                                 ▼
                        Classifier (Groq LLM)
                       confidence: high | low
                                 │
              ┌──────────────────┴───────────────────┐
              ▼ high / confident                     ▼ low / unsure
   Auto-reply in the owner's voice          Telegram alert WITH a draft
   (logged, never touches the owner)          ── SEND / EDIT / REWRITE / CANCEL
                                            ── reply sent back on the
                                               original email thread
                                 │
                                 ▼
                    SQLite memory (local)
       decisions · style_samples · contacts · activity
```

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env
# fill in CASPIAN_API_KEY, TELEGRAM_BOT_TOKEN, LLM_API_KEY (or FEATHERLESS_API_KEY)
python main.py
```

On startup you'll see your private inbox. Message your bot `!help` to get started, and send `!consent` when you want it to learn your style.

> **Telegram cold-start:** a bot can only message you after you've messaged it once — so message your bot a "hi" before relying on alerts.

## Telegram commands

| Command | What it does |
| --- | --- |
| `!help` | Full help |
| `!draft <raw intention>` | Draft it in your voice |
| `SEND` / `EDIT <text>` / `REWRITE SOFTER` / `REWRITE STRONGER` / `CANCEL` | Draft lifecycle (nothing sends without SEND) |
| `!consent` | Let it learn your writing style (off by default) |
| `!close/!warm/!outer/!noise <name>` | Label a person into a relationship circle |
| `!contacts` | List labeled people |
| `!inbox` | Your private inbox + how to connect your real email |
| `!mode normal\|draft_only\|disabled` | Autonomy / always-ask / off |
| `!wipe` | Erase all learned style data |
| `!forget <name>` | Forget a person and their history |
| `!log` | Recent activity feed (time, direction, sent-by, status) |
| `!loops` | Things you drafted but never sent |

## What makes this different

1. **It answers for you, and only pings you when unsure.** The classifier grades its own confidence: high → reply in your voice; low → you get pinged.
2. **The draft lifecycle.** Every escalated message arrives with a draft in your voice. You never have to start from a blank page.
3. **Relationship circles.** `close / warm / outer / noise` steer triage — a stranger's "hey" stays silent, a close friend's message always reaches you.
4. **The memory loop.** Approved and edited replies feed a local style profile, so drafts get more "you" over time. Your messages never leave your machine.
5. **Transparency + control.** Every action is in the local activity log; you can wipe the style memory or forget specific people at any time.

## Live demo script (30 seconds)

1. Forward / send a real email to your PersonaVox inbox (a friend's casual "hey, you around this weekend?").
2. Watch it auto-reply in your voice — no ping.
3. Send a second one with money/sensitivity (e.g. "can you give us a price and timeline for the collab?") — it pings your Telegram with a drafted reply.
4. Hit `SEND` on Telegram; the reply lands back on the original email thread.
5. Type `!log` to show the full audit trail, then `!consent` + `!draft <raw intention>` to show the expression feature.

## Known platform constraints (honest)

- **Instagram / WhatsApp** aren't usable in this build ("no provider configured" from Caspian) — Email + Telegram is the live, tested path.
- **Connecting an existing Gmail/Outlook account** (OAuth/IMAP) isn't exposed by the SDK yet — the supported flow is the hosted inbox + one forwarding rule. This is deliberate on privacy too — no credentials are ever stored.
- Outbound email replies come **from the PersonaVox inbox**, not your personal address.

## Privacy & Trust

- **Consent & learning**
  - **Approved replies** (SEND on an escalation): Always become style memory. Explicit approval signals "this represents me," and the agent learns from it.
  - **!consent** (Telegram free-form messages): When enabled, the agent passively learns your writing style from your Telegram messages and approved replies. When disabled, no new style data is gathered from your messages.
  - **!wipe** erases all learned style data, resetting the voice profile to empty.
  - **!forget <name>** removes a person entirely — their label, history, and style samples are cleared.
- **Local-first design**
  - SQLite database stays on your device. The agent never sends raw user messages to external services without explicit approval.
  - The goal is to keep sensitive communication data under user control whenever possible.
- **📡 Communication Channels**
  - Email + Telegram (live, tested).
  - Instagram and WhatsApp were tested and confirmed NOT usable right now ("no provider configured" from Caspian's backend) — don't try to add them.
- **📡 Communication Channels (continued)**
  - Both channels are connected through Caspian SDK and handled by the same agent.
  - For this prototype, we intentionally prioritized a fully working end-to-end implementation over unreliable or unavailable integrations.
- **🛠️ Tech Stack**
  - Python
  - Caspian SDK — multi-channel communication
  - LLM — reasoning, classification, and response generation
  - Telegram — user approval and agent notifications
  - Email — conversation channel
  - Local storage — user preferences, conversation context, and activity history
- **🏗️ Architecture**
  - PersonaVox is a single-agent system with one `on_message` handler across Email and Telegram.
  - The agent runs confidence-based autonomy: high confidence → auto-reply; low confidence → escalate with draft for user approval.
  - Relationship circles (`close / warm / outer / noise`) steer triage — a stranger's "hey" stays silent, a close friend's message always reaches you.
  - The activity log records every action (time, channel, direction, sent-by, preview, status) for full transparency.
- **🚀 Getting Started**
  - Python 3.x
  - A Caspian account/configuration
  - An LLM key (Groq `LLM_API_KEY` or Featherless `FEATHERLESS_API_KEY`)
  - Telegram bot token from @BotFather
- **Installation**
  ```bash
  pip install -r requirements.txt
  cp .env.example .env
  # Fill in CASPIAN_API_KEY, TELEGRAM_BOT_TOKEN, and your LLM key
  python main.py
  ```
- **🎯 Hackathon Requirement**
  - PersonaVox was built for the Caspian Buildathon.
  - The project uses caspian-sdk, a single agent handler, multiple communication channels, and proactive communication with the user.
  - The current prototype demonstrates the agent operating across Email and Telegram.
  - The communication channels are not duplicated into separate agent implementations. They connect to the same PersonaVox agent logic.
- **🔭 Future Vision**
  - The current implementation is intentionally narrow.
  - The larger vision is a personal communication layer that can operate across the places where people communicate.
  - Future versions could include:
    - More communication channels
    - User account connection and OAuth
    - Stronger relationship modelling
    - Better long-term preference learning
    - Adjustable autonomy levels
    - More advanced activity auditing
    - Local/private model support
    - Richer human approval workflows
    - Additional safety boundaries for sensitive conversations
  - The goal is not to automate everything.
  - The goal is to let people decide how much of their communication they want to delegate.
- **📜 Hackathon Demo Script**
  1. Forward a real email to your PersonaVox inbox (a friend's casual "hey, you around this weekend?").
  2. Watch it auto-reply in your voice — no ping.
  3. Send a second one with money/sensitivity (e.g. "can you give us a price and timeline for the collab?") — it pings your Telegram with a drafted reply.
  3. Hit `SEND` on Telegram; the reply lands back on the original email thread.
  4. Type `!log` to show the full audit trail, then `!consent` + `!draft <raw intention>` to show the expression feature.
- **🔧 Known Issues**
  - Instagram and WhatsApp are not usable right now ("no provider configured" from Caspian's backend) — Email + Telegram is the live, tested path.
  - Connecting an existing Gmail/Outlook account (OAuth/IMAP) isn't exposed by the SDK yet — the supported flow is the hosted inbox + one forwarding rule. This is deliberate on privacy too — no credentials are ever stored.
  - Outbound email replies come **from the PersonaVox inbox**, not your personal address.