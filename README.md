# PersonaVox

### Your voice, when you can't be there.

PersonaVox is an AI communication agent that learns how you communicate and helps represent you in conversations.

Instead of simply answering messages, PersonaVox learns your tone, preferences, relationships, and decision patterns over time. It can handle low-risk conversations autonomously and ask for your approval when a decision is uncertain or sensitive.

The goal is simple:

> **Your voice shouldn't disappear just because you aren't available to use it.**

---

## 🧠 What is PersonaVox?

Most AI assistants help you manage communication.

PersonaVox tries to become a **communication representation of you**.

It learns from your previous conversations:

- How you normally write
- How formal or casual you are
- How you respond to different people
- Which requests you accept or reject
- Which conversations require your attention
- How your communication changes depending on the relationship

Over time, PersonaVox can handle increasingly more low-risk conversations on your behalf.

When it reaches a situation where it isn't confident about what you would do, it asks you.

---

## ✨ How It Works

```text
                    Incoming Message
                           │
                           ▼
                    ┌─────────────┐
                    │ PersonaVox  │
                    │    Agent    │
                    └──────┬──────┘
                           │
                  Understand Context
                           │
                           ▼
                  ┌────────────────┐
                  │ Decision Engine│
                  └───────┬────────┘
                          │
              ┌───────────┼───────────┐
              ▼           ▼           ▼
           Handle       Ask User     Ignore
           directly    for approval
              │           │
              │           ▼
              │        Telegram
              │           │
              │     Approve / Reject /
              │          Edit
              │           │
              └───────────┴───────────┐
                                      ▼
                              Respond to sender
                                      │
                                      ▼
                              Learn from outcome

💬 Example

Someone sends you an email:

"Hey! We'd love to collaborate with you. Are you interested?"

PersonaVox analyzes the conversation and determines that this is a potentially important request.

Instead of blindly responding, it can notify you:

🔔 New collaboration request
Brand: Example Co.

I drafted a response based on your previous conversations.

SEND / EDIT / REJECT

You approve it.

PersonaVox sends the response and records the decision.

Over time, repeated decisions help PersonaVox understand your preferences.

🧩 The Core Idea

PersonaVox has three levels of behavior:

1. Handle

For familiar, low-risk situations where PersonaVox is confident about what you would say.

2. Ask

For situations involving uncertainty, sensitive decisions, or unfamiliar patterns.

3. Learn

Your decisions become feedback.

If you repeatedly make similar decisions, PersonaVox can use those patterns when handling future conversations.

The objective isn't to blindly automate everything.

It is to gradually learn where you want AI to act and where you want to remain in control.

🔐 Privacy & Trust

An AI that represents you needs a strong trust model.

PersonaVox therefore treats transparency as a core feature rather than an afterthought.

Clear attribution

Every action is internally attributed to either:

👤 Human
🤖 PersonaVox

The system always knows whether an action was performed by the user or the agent.

Activity Log

PersonaVox maintains a readable history of communication activity.

Example:

Time	Channel	Direction	Sent by	Preview	Status
14:22	Email	Outgoing	🤖 PersonaVox	"Hey, just wanted to say..."	Sent after approval
14:25	Telegram	Incoming	👤 Human	"Yes, send it"	—
14:26	Email	Outgoing	👤 Human	"Thanks for the update."	Sent manually

Users should always be able to understand what PersonaVox did.

Local-first design

PersonaVox is designed with a local-first approach to minimize unnecessary exposure of personal conversations and learned preferences.

The goal is to keep sensitive communication data under the user's control whenever possible.

Local-first does not mean risk-free. Connected communication services and external AI providers can still introduce security considerations, so PersonaVox aims to minimize the amount of information shared outside the user's environment.

📡 Communication Channels

The current hackathon implementation uses:

Email
Telegram

Both channels are connected through Caspian SDK and handled by the same agent.

The architecture is designed to support additional communication channels as they become available through Caspian.

For this prototype, we intentionally prioritized a fully working end-to-end implementation over unreliable or unavailable integrations.

🛠️ Tech Stack
Python
Caspian SDK — multi-channel communication
LLM — reasoning, classification, and response generation
Telegram — user approval and agent notifications
Email — conversation channel
Local storage — user preferences, conversation context, and activity history
🏗️ Architecture
                    ┌─────────────┐
                    │    Email    │
                    └──────┬──────┘
                           │
                           ▼
                    ┌─────────────┐
                    │   Caspian   │
                    │     SDK     │
                    └──────┬──────┘
                           │
                    on_message()
                           │
                           ▼
                  ┌──────────────────┐
                  │  PersonaVox      │
                  │  Agent Handler   │
                  └────────┬─────────┘
                           │
             ┌─────────────┼─────────────┐
             ▼             ▼             ▼
          Context       Memory        LLM
             │             │             │
             └─────────────┼─────────────┘
                           ▼
                    Decision Engine
                           │
              ┌────────────┼────────────┐
              ▼            ▼            ▼
           Handle        Ask User      Ignore
                            │
                            ▼
                        Telegram
                            │
                     User Decision
                            │
                            ▼
                    Response / Action
                            │
                            ▼
                         Memory
🚀 Getting Started
Prerequisites
Python 3.x
A Caspian account/configuration
Email account configured for the agent
Telegram bot
LLM/API credentials
Installation

Clone the repository:

git clone <YOUR_REPOSITORY_URL>
cd personavox

Create a virtual environment:

python -m venv .venv

Activate it:

Linux/macOS

source .venv/bin/activate

Windows

.venv\Scripts\activate

Install dependencies:

pip install -r requirements.txt

Create your environment file:

cp .env.example .env

Add the required credentials and configuration to .env.

Then run:

python main.py
🎯 Hackathon Requirement

PersonaVox was built for the Caspian Buildathon.

The project uses:

caspian-sdk
A single agent handler
Multiple communication channels
Proactive communication with the user

The current prototype demonstrates the agent operating across Email and Telegram.

The communication channels are not duplicated into separate agent implementations. They connect to the same PersonaVox agent logic.

🔭 Future Vision

The current implementation is intentionally narrow.

The larger vision is a personal communication layer that can operate across the places where people communicate.

Future versions could include:

More communication channels
User account connection and OAuth
Stronger relationship modelling
Better long-term preference learning
Adjustable autonomy levels
More advanced activity auditing
Local/private model support
Richer human approval workflows
Additional safety boundaries for sensitive conversations

The goal is not to automate every conversation.

The goal is to let people decide how much of their communication they want to delegate.