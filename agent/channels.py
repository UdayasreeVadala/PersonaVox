"""
Thin wrapper around the caspian-sdk client for the one thing router.py needs
to reach outward on its own initiative: pinging the owner on Telegram.

IMPORTANT: Telegram's platform rules mean a bot can only message a user
AFTER that user has messaged the bot at least once — bots can never
cold-start a DM. So we don't use client.initiate() (which needs an
INITIATE capability grant we don't have anyway); instead we look up the
existing conversation between the owner and the bot via
list_conversations(), and send into that with send_message().

Practical implication: before running this agent for real, message your
Telegram bot once yourself (e.g. "hi") so the conversation exists for us
to find.
"""

from __future__ import annotations

_client = None
_telegram_connection_id: str | None = None
_owner_conversation_id: str | None = None  # cached after first lookup/send


def init(client, telegram_connection_id: str, owner_telegram_recipient: str) -> None:
    global _client, _telegram_connection_id
    _client = client
    _telegram_connection_id = telegram_connection_id
    # owner_telegram_recipient kept only for reference/logging; the actual
    # routing uses the conversation lookup below, not this value directly.


def _find_owner_conversation() -> str:
    """Finds the (only) existing Telegram conversation on our connection —
    i.e. the chat the owner already started with the bot."""
    conversations = _client.list_conversations(connection_id=_telegram_connection_id)
    if not conversations:
        raise RuntimeError(
            "No existing Telegram conversation found. Message your Gatekeeper "
            "bot once on Telegram first (e.g. send 'hi'), then try again — "
            "bots can't message you until you've messaged them."
        )
    # Single-owner assumption: this bot is used by exactly one person, so the
    # first (and normally only) conversation on this connection IS the owner.
    return conversations[0]["id"]


def notify_owner(text: str) -> str:
    """Sends an alert to the owner on Telegram. Returns the conversation_id
    so router.py can correlate the owner's next reply back to this escalation."""
    global _owner_conversation_id
    if _client is None:
        raise RuntimeError("channels.init() must be called before notify_owner()")

    if _owner_conversation_id is None:
        _owner_conversation_id = _find_owner_conversation()

    _client.send_message(conversation_id=_owner_conversation_id, text=text)
    return _owner_conversation_id