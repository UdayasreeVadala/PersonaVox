"""
PersonaVox entrypoint.

Connects Email (inbound) and Telegram (owner-alert + approval channel) under
ONE caspian-sdk client / ONE on_message handler, and routes each inbound
message through the classifier -> router pipeline.

The agent drafts replies in the owner's voice, sends nothing personal without
explicit SEND / EDIT approval on Telegram, and learns the owner's judgment
and style from every decision.

Run:
    python main.py
"""

from __future__ import annotations

import os

from dotenv import load_dotenv
from caspian_sdk import CommClient

from agent import channels, memory, router

load_dotenv()

OWNER_TELEGRAM_CHAT_ID = os.environ["TELEGRAM_OWNER_CHAT_ID"]
TELEGRAM_BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]


def main() -> None:
    client = CommClient()

    email_conn = client.connect_email(
        display_name=os.getenv("OWNER_NAME", "PersonaVox")
    )

    telegram_conn = client.connect_telegram(
        bot_token=TELEGRAM_BOT_TOKEN
    )

    inbox_address = email_conn.get("address") or ""

    if inbox_address:
        memory.set_setting("inbox_address", inbox_address)

    channels.init(
        client=client,
        telegram_connection_id=telegram_conn["id"],
        owner_telegram_recipient=OWNER_TELEGRAM_CHAT_ID,
    )

    @client.on_message
    def handle(message):
        if message.channel == "telegram":

            # Authenticate the actual Telegram sender.
            sender = message.sender or {}
            sender_id = str(sender.get("id") or "")

            if sender_id != str(OWNER_TELEGRAM_CHAT_ID):
                message.reply(
                    text="This bot is for the owner only."
                )
                return

            # Sender is verified.
            # Caspian conversation_id is used only for routing.
            router.handle_owner_reply(
                message,
                owner_telegram_conversation_id=message.conversation_id,
                owner_telegram_chat_id=OWNER_TELEGRAM_CHAT_ID,
            )

        else:
            # Email and future inbound channels.
            router.handle_inbound(message)

    print(
        "PersonaVox is live. Watching Email, answering for you, "
        "alerting on Telegram."
    )

    if inbox_address:
        print(f"Your private inbox: {inbox_address}")
        print(
            "To use your EXISTING email, add one forwarding rule "
            "in your real inbox."
        )
        print(
            "(Gmail: Settings > Filters > Create new filter > "
            "Forward to the address above)."
        )

    print("Message your bot !help to see what you can do.")

    client.listen(concurrency="queue")


if __name__ == "__main__":
    main()