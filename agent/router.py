"""
Decides what to actually DO with a classified message, and handles every
Telegram conversation with the owner.

PersonaVox rules:
- ignore                    -> log only, stay quiet (spam/noise never replies)
- confident (high) + draft  -> auto-reply in the owner's voice (normal mode)
- low confidence / no draft -> escalate to Telegram WITH a drafted reply and
  let the owner decide. Nothing ever goes out without a drafted reply unless
  the owner explicitly sends it.
- The owner can also start from scratch: "!draft <raw intention>" and get a
  draft in their voice. One unified draft lifecycle for both paths:

      SEND | EDIT <new text> | REWRITE SOFTER | REWRITE STRONGER | CANCEL

  Free text never sends — it only replaces the draft. Sending requires the
  literal word SEND (and a reachable target).
"""

from __future__ import annotations

import time

from . import memory
from .classifier import classify, draft_expression
from .prompts import (
    ESCALATION_TEMPLATE,
    DRAFT_BLOCK,
    NO_DRAFT_BLOCK,
    REVIEW_MESSAGE,
    HELP_TEXT,
)

# conversation_id (telegram) -> pending composition/draft context
_pending: dict[str, dict] = {}

# Telegram owner commands -> contact circle labels.
_LABEL_COMMANDS = (
    ("!close", "close"),
    ("!warm", "warm"),
    ("!outer", "outer"),
    ("!noise", "noise"),
)
# Backward-compatible aliases from the earlier Gatekeeper vocabulary.
_LABEL_ALIASES = (
    ("!friend", "close"),
    ("!acquaintance", "warm"),
    ("!stranger", "outer"),
)

_SEND_WORDS = ("send", "approve", "yes", "y", "ok", "okay")
_CANCEL_WORDS = ("reject", "no", "n", "ignore", "skip", "cancel")


# ---------------------------------------------------------------------------
# Inbound (Email) handling
# ---------------------------------------------------------------------------

def handle_inbound(message) -> None:
    """Called for every message arriving on Email (or any future channel)."""
    sender = _sender_label(message)
    text = message.text or ""
    mode = memory.get_mode()

    memory.log_activity(message.channel, "in", "human", text, "received")

    if mode == "disabled":
        memory.log_decision(memory.Decision(
            ts=time.time(), channel=message.channel, sender=sender, text=text,
            category="", reasoning="agent disabled by owner",
            action="logged_only", conversation_id=message.conversation_id,
        ))
        return

    result = classify(text=text, sender=sender, channel=message.channel)
    category = result.category

    if category == "ignore":
        memory.log_decision(memory.Decision(
            ts=time.time(), channel=message.channel, sender=sender, text=text,
            category="ignore", reasoning=result.reasoning,
            action="logged_only", conversation_id=message.conversation_id,
        ))
        memory.log_activity(message.channel, "in", "human", text, "logged")
        return

    if mode == "normal" and result.draft_reply and result.confidence == "high":
        # Confident: answer for the owner, in their voice, no permission ping.
        message.reply(text=result.draft_reply)
        memory.log_decision(memory.Decision(
            ts=time.time(), channel=message.channel, sender=sender, text=text,
            category=category, reasoning=result.reasoning,
            action="auto_replied", conversation_id=message.conversation_id,
        ))
        memory.log_activity(message.channel, "out", "agent", result.draft_reply, "auto_replied")
        return

    # Unsure (or draft-only/disabled-in-send): the owner decides.
    memory.log_decision(memory.Decision(
        ts=time.time(), channel=message.channel, sender=sender, text=text,
        category=category, reasoning=result.reasoning,
        action="escalated", conversation_id=message.conversation_id,
    ))
    memory.log_activity(message.channel, "in", "human", text, "escalated")
    _escalate(message, sender, text, result.reasoning, result.draft_reply)


# ---------------------------------------------------------------------------
# Owner replies on Telegram
# ---------------------------------------------------------------------------

def handle_owner_reply(message, owner_telegram_conversation_id: str,
                      owner_telegram_chat_id: str) -> None:
    """Called for every message arriving from the owner on Telegram."""
    # ONLY the owner should be messaging this bot; verify before processing.
    if message.conversation_id != owner_telegram_chat_id:
        message.reply(text="This bot is for the owner only.")
        return

    text = (message.text or "").strip()
    if not text:
        return

    if _handle_command(message, text, owner_telegram_conversation_id):
        return

    lowered = text.lower()
    pending = _pending.get(owner_telegram_conversation_id)

    if lowered in _SEND_WORDS:
        _do_send(message, owner_telegram_conversation_id)
    elif lowered in _CANCEL_WORDS:
        _do_cancel(message, owner_telegram_conversation_id)
    elif lowered.startswith("edit "):
        _update_draft(message, owner_telegram_conversation_id, text[5:].strip())
    elif lowered.startswith("rewrite "):
        tone = text[8:].strip().lower()
        if tone in ("softer", "stronger"):
            _handle_rewrite(message, tone, owner_telegram_conversation_id)
        else:
            _update_draft(message, owner_telegram_conversation_id, text)
    elif pending is not None:
        # Free text never sends — it becomes the new draft for review.
        _update_draft(message, owner_telegram_conversation_id, text)
    else:
        _capture_owner_message(message)


# ---------------------------------------------------------------------------
# Draft lifecycle
# ---------------------------------------------------------------------------

def _escalate(message, sender: str, text: str, reasoning: str,
              draft: str | None) -> None:
    from . import channels  # local import avoids circular import at module load

    draft_block = DRAFT_BLOCK.format(draft=draft) if draft else NO_DRAFT_BLOCK
    label = memory.get_contact_label(sender)
    relationship_line = "" if label == "unknown" else f" ({label})"

    alert_text = ESCALATION_TEMPLATE.format(
        channel=message.channel, sender=sender, relationship_line=relationship_line,
        text=text, reasoning=reasoning, draft_block=draft_block,
    )
    telegram_conv_id = channels.notify_owner(alert_text)

    _pending[telegram_conv_id] = {
        "kind": "escalation",
        "draft": draft,
        "tone": "neutral",
        "intent": f"The sender wrote: {text}. Reply to them.",
        "target_context": f"{sender}{relationship_line}",
        "original_message": message,
        "original_conversation_id": message.conversation_id,
        "sender": sender,
        "category": "high_value",
    }
    memory.log_activity(message.channel, "out", "agent", draft or "(no draft)", "drafted")


def _review(message, owner_telegram_conversation_id: str) -> None:
    pending = _pending.get(owner_telegram_conversation_id)
    if pending is None or not pending.get("draft"):
        return
    message.reply(text=REVIEW_MESSAGE.format(
        draft=pending["draft"], target=pending.get("target_context", "no target"),
    ))


def _update_draft(message, owner_telegram_conversation_id: str, new_text: str) -> None:
    pending = _pending.get(owner_telegram_conversation_id)
    if pending is None:
        message.reply(text="Nothing pending. Start with !draft <what you want to say>.")
        return
    if not new_text:
        message.reply(text="EDIT needs some text after it — e.g. EDIT I'd love to catch up.")
        return
    pending["draft"] = new_text
    pending["tone"] = "neutral"
    memory.log_activity("telegram", "out", "human", new_text, "edited")
    message.reply(text="Updated. Here's your draft as you wrote it:")
    _review(message, owner_telegram_conversation_id)


def _do_send(message, owner_telegram_conversation_id: str) -> None:
    pending = _pending.get(owner_telegram_conversation_id)
    if pending is None:
        message.reply(text="Nothing to send. Start with !draft <what you want to say>.")
        return

    mode = memory.get_mode()
    if mode != "normal":
        message.reply(text=f"Send blocked — mode is '{mode}'. Switch with !mode normal if you want me to send.")
        return

    draft = pending.get("draft")
    if not draft:
        message.reply(text="I have no draft to send. Try EDIT <your words>.")
        return

    target = pending.get("original_message")
    if target is None:
        memory.record_unsent_draft(pending.get("intent"), draft, "no_target")
        message.reply(
            text=("I can't reach that person directly yet (no open conversation). "
                  "Keeping your draft safe — here it is to send yourself:\n\n"
                  f"---\n{draft}\n---")
        )
        memory.log_activity("telegram", "out", "agent", draft, "draft_only_no_target")
        return

    target.reply(text=draft)
    if pending.get("original_conversation_id"):
        memory.record_owner_response(pending["original_conversation_id"], f"send: {draft}")
    if pending.get("sender"):
        memory.log_style_sample(
            target.channel, pending.get("sender"), pending.get("category", ""),
            draft, draft, "approved",
        )
    memory.log_activity(target.channel, "out", "agent", draft, "sent")
    message.reply(text="Sent, as you.")
    del _pending[owner_telegram_conversation_id]


def _do_cancel(message, owner_telegram_conversation_id: str) -> None:
    pending = _pending.get(owner_telegram_conversation_id)
    if pending is None:
        message.reply(text="Nothing to cancel.")
        return
    memory.record_unsent_draft(pending.get("intent"), pending.get("draft"), "canceled")
    memory.log_activity("telegram", "out", "agent", pending.get("draft") or "", "rejected")
    del _pending[owner_telegram_conversation_id]
    message.reply(text="Leaving it unsaid. It's saved under !loops if you want it later.")


def _capture_owner_message(message) -> None:
    """Free-form owner text with no pending draft. When consent is on, it's
    recorded as a raw style sample — the agent learns the owner's voice from
    their actual messages."""
    text = (message.text or "").strip()
    if not text:
        return
    if memory.consent_granted():
        memory.log_style_sample("telegram", "owner", "owner_message", None, text, "owner")
        memory.log_activity("telegram", "in", "human", text, "learned")
        message.reply(
            text=("Noted — adding that to what I know about your voice. When you "
                  "want help putting something into words, try !draft <what you "
                  "want to say>.")
        )
    else:
        message.reply(
            text=("I won't learn your style until you say so (privacy by default). "
                  "Reply !consent to let me learn from your messages — and "
                  "nothing is ever sent without your OK.")
        )


# ---------------------------------------------------------------------------
# Owner commands
# ---------------------------------------------------------------------------

def _handle_command(message, text: str, owner_telegram_conversation_id: str) -> bool:
    lowered = text.lower()

    if lowered == "!help":
        message.reply(text=HELP_TEXT)
        return True

    if lowered == "!consent":
        memory.grant_consent()
        message.reply(text="Consent granted. I'll learn your voice from your messages and your approved replies. Say the word (or !wipe) and it's gone.")
        return True

    if lowered == "!inbox":
        addr = memory.get_setting("inbox_address") or "(not set yet)"
        message.reply(
            text=f"Your private PersonaVox inbox:\n{addr}\n\n"
                 "To have me handle your EXISTING email, add ONE forwarding rule in "
                 "your real inbox (Gmail: Settings > See all settings > Filters > "
                 "Create new filter > Forward to the address above). Or just use this "
                 "address directly. I read it, reply in your voice, and only ping you "
                 "here when I'm unsure."
        )
        return True

    if lowered in ("!contacts", "!labels"):
        contacts = memory.list_contacts()
        if not contacts:
            message.reply(text="No one labeled yet. Use !close <name>, !warm <name>, !outer <name>, or !noise <name>.")
        else:
            lines = ["Labeled people:"] + [
                f"- {c['sender']} ({c['label']})" for c in contacts
            ]
            message.reply(text="\n".join(lines))
        return True

    for cmd, label in list(_LABEL_COMMANDS) + list(_LABEL_ALIASES):
        if lowered == cmd or lowered.startswith(cmd + " "):
            name = text[len(cmd):].strip()
            if not name:
                message.reply(text=f"{cmd} <name> — who should I label?")
                return True

            sender = None
            pending = _pending.get(owner_telegram_conversation_id)
            if pending and pending.get("sender"):
                pending_sender = pending["sender"]
                if name.lower() in pending_sender.lower() or pending_sender.lower() in name.lower():
                    sender = pending_sender

            if sender is None:
                sender = memory.find_sender(name)

            if sender is None:
                message.reply(
                    text=f"Couldn't find anyone matching '{name}'. Use the name exactly as it appeared in a message."
                )
                return True

            memory.set_contact(sender, label)
            message.reply(text=f"'{sender}' → {label} circle.")
            return True

    if lowered == "!log":
        rows = memory.recent_activity(10)
        if not rows:
            message.reply(text="No activity yet.")
        else:
            lines = ["Recent activity:"]
            for r in rows:
                t = time.strftime("%m-%d %H:%M", time.localtime(r["ts"]))
                lines.append(f"- {t} | {r['direction']:>3} | {r['sent_by']:<5} | {r['status']:<12} | {r['preview'][:60]}")
            message.reply(text="\n".join(lines))
        return True

    if lowered == "!loops":
        rows = memory.unsent_drafts()
        if not rows:
            message.reply(text="No open loops — nothing left unsaid.")
        else:
            lines = ["Things you drafted but didn't send:"]
            for r in rows:
                t = time.strftime("%m-%d %H:%M", time.localtime(r["ts"]))
                lines.append(f"- {t} ({r['reason']}): {r['draft'][:80] or r['intent'][:80]}")
            message.reply(text="\n".join(lines))
        return True

    if lowered.startswith("!mode"):
        mode = text[5:].strip().lower()
        if mode not in ("normal", "draft_only", "disabled"):
            message.reply(text="!mode takes one of: normal | draft_only | disabled")
            return True
        memory.set_mode(mode)
        message.reply(
            text=f"Mode set to '{mode}'."
            + ("" if mode == "normal" else " I will not send anything.")
        )
        return True

    if lowered == "!wipe":
        memory.wipe_style()
        message.reply(text="Learned style data wiped. I start fresh — consent stays as you left it.")
        return True

    if lowered.startswith("!forget"):
        name = text[7:].strip()
        if not name:
            message.reply(text="!forget <name> — who should I forget?")
            return True
        sender = memory.forget_contact(name)
        if sender is None:
            message.reply(text=f"Couldn't find anyone matching '{name}'.")
        else:
            message.reply(text=f"Forgot '{sender}' — label, history, and style samples removed.")
        return True

    if lowered == "!draft" or lowered.startswith("!draft "):
        _handle_draft(message, text[6:].strip(), owner_telegram_conversation_id)
        return True

    if lowered.startswith("!rewrite "):
        tone = text[9:].strip().lower()
        if tone not in ("softer", "stronger"):
            message.reply(text="!rewrite takes 'softer' or 'stronger'.")
            return True
        _handle_rewrite(message, tone, owner_telegram_conversation_id)
        return True

    return False


def _handle_draft(message, rest: str, owner_telegram_conversation_id: str) -> None:
    if not rest:
        message.reply(text="!draft <what you want to say> — e.g. !draft I want to tell him I'm happy for him but it feels awkward")
        return

    # Optional "to <name>" prefix: used as target context for the draft.
    target_context = ""
    pending = _pending.get(owner_telegram_conversation_id)
    if pending and pending.get("kind") == "escalation":
        target_context = pending.get("target_context", "")
    elif rest.lower().startswith("to "):
        split = rest.find(":")
        if split != -1:
            name = rest[3:split].strip()
            intent = rest[split + 1:].strip()
        else:
            name = ""
            intent = rest[3:].strip()
        if name:
            target_context = f"Recipient: {name}"
        rest = intent

    if not rest:
        message.reply(text="!draft needs something to work with — e.g. !draft I'm happy for him but it feels awkward")
        return

    draft = draft_expression(rest, target_context, "neutral")
    if not draft:
        message.reply(
            text=("Couldn't draft right now (check your LLM key in .env). You can "
                  "still write it yourself with EDIT <your words>.")
        )
        return

    pending = _pending.get(owner_telegram_conversation_id)
    if pending is None:
        _pending[owner_telegram_conversation_id] = {
            "kind": "expression",
            "original_message": None,
            "original_conversation_id": None,
            "sender": None,
            "category": "expression",
        }
    pending = _pending[owner_telegram_conversation_id]
    pending["draft"] = draft
    pending["tone"] = "neutral"
    pending["intent"] = rest
    if target_context:
        pending["target_context"] = target_context

    memory.log_activity("telegram", "out", "agent", draft, "drafted")
    _review(message, owner_telegram_conversation_id)


def _handle_rewrite(message, tone: str, owner_telegram_conversation_id: str) -> None:
    pending = _pending.get(owner_telegram_conversation_id)
    if pending is None or not pending.get("draft"):
        message.reply(text="Nothing to rewrite yet. Start with !draft <what you want to say>.")
        return

    intent = pending.get("intent") or pending.get("draft")
    new_draft = draft_expression(intent, pending.get("target_context", ""), tone)
    if not new_draft:
        message.reply(text="Rewrite failed (LLM unavailable). Your current draft is unchanged.")
        return

    pending["draft"] = new_draft
    pending["tone"] = tone
    memory.log_activity("telegram", "out", "agent", new_draft, f"rewritten_{tone}")
    message.reply(text=f"Rewrote it {tone}:")
    _review(message, owner_telegram_conversation_id)


def _sender_label(message) -> str:
    if message.sender:
        return message.sender.get("name") or message.sender.get("handle") or \
               message.sender.get("email") or "unknown"
    return "unknown"
