"""DNotifier app — entry point.

Modes
-----
* AI (default when --ask is given, or with --mode ai):
  uses transport="http" and ``DNotifier.send_ai``.
* Realtime (with --mode realtime):
  uses transport="ws" and ``DNotifier.send`` to another user.

Setup
-----
1. ``pip install -r requirements.txt``
2. Copy ``.env.example`` to ``.env`` and fill in your DNotifier keys
   (Apps -> Create app at https://app.dnotifier.com).
3. Run one of::

       python main.py --ask "Summarize our refund policy in two sentences."
       python main.py --mode realtime --receiver user-bob --message "Hello from DNotifier!"
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from dataclasses import dataclass

from dotenv import load_dotenv
from dnotifier import DNotifier


@dataclass
class Config:
    app_id: str
    secret: str
    user_id: str = "user-alice"
    receiver_id: str = "user-bob"
    message: str = "Hello from DNotifier!"


def load_config() -> Config:
    """Read config from the environment (``.env`` is loaded first).

    Raises ValueError with a clear message when a required key is missing,
    instead of failing later inside the SDK with a confusing error.
    """
    load_dotenv()

    app_id = os.getenv("DNOTIFIER_APP_ID", "").strip()
    secret = os.getenv("DNOTIFIER_SECRET", "").strip()
    if not app_id or not secret:
        raise ValueError(
            "Missing DNOTIFIER_APP_ID and/or DNOTIFIER_SECRET. "
            "Copy .env.example to .env and fill in your DNotifier app keys."
        )

    return Config(
        app_id=app_id,
        secret=secret,
        user_id=os.getenv("DNOTIFIER_USER_ID", "user-alice").strip() or "user-alice",
        receiver_id=os.getenv("DNOTIFIER_RECEIVER_ID", "user-bob").strip() or "user-bob",
        message=os.getenv("DNOTIFIER_MESSAGE", "Hello from DNotifier!"),
    )


def create_notifier(config: Config, transport: str) -> DNotifier:
    """Build a DNotifier client. ``transport`` is "ws" or "http"."""
    return DNotifier(
        app_id=config.app_id,
        secret=config.secret,
        transport=transport,
        user_id=config.user_id,
        on_connected=lambda: print("Connected to DNotifier"),
        on_message=lambda msg: print("Received:", msg),
    )


async def send_realtime(notifier: DNotifier, config: Config, message: str) -> None:
    """Send one realtime text message to ``config.receiver_id``."""
    await notifier.send(
        sender_id=config.user_id,
        receiver_id=config.receiver_id,
        data={"type": "text", "text": message},
    )
    print(f"Sent to {config.receiver_id}: {message}")


async def ask_ai(notifier: DNotifier, config: Config, question: str):
    """Ask the AI once over HTTP and print/return its response."""
    if not notifier.ai_enabled:
        raise RuntimeError("AI is not enabled for this DNotifier plan.")
    response = await notifier.send_ai(
        sender_id=config.user_id,
        message={"text": question},
    )
    print("AI:", response)
    return response


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="DNotifier realtime + AI demo")
    parser.add_argument("--mode", choices=["ai", "realtime"], default=None,
                        help="ai = ask the AI over HTTP; realtime = send a message over ws")
    parser.add_argument("--ask", default=None,
                        help="Question to ask the AI (implies --mode ai)")
    parser.add_argument("--receiver", default=None,
                        help="User id to message in realtime mode (default: DNOTIFIER_RECEIVER_ID or user-bob)")
    parser.add_argument("--message", default=None,
                        help="Text message to send in realtime mode")
    return parser.parse_args(argv)


async def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    try:
        config = load_config()
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if args.receiver:
        config.receiver_id = args.receiver
    if args.message:
        config.message = args.message

    mode = args.mode or ("ai" if args.ask else "realtime")
    transport = "http" if mode == "ai" else "ws"
    notifier = create_notifier(config, transport)

    try:
        await notifier.connect()
        print("is_connected:", notifier.is_connected)

        if mode == "ai":
            question = args.ask or "Summarize our refund policy in two sentences."
            await ask_ai(notifier, config, question)
        else:
            await send_realtime(notifier, config, config.message)
    except Exception as exc:  # keep the CLI friendly: show the error, exit non-zero
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        try:
            await notifier.disconnect()
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
