"""Per-call approval on the server desktop, independent of MCP arguments."""
from __future__ import annotations

import asyncio
import os
from pathlib import Path
import subprocess
import sys


def _ask(message: str) -> bool:
    # Tk needs a main thread. Isolate it from the MCP event loop and stdio.
    # Neither credentials nor the cabinet label belong in process arguments.
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-S", str(Path(__file__).resolve())],
            input=message.encode("utf-8"), stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, timeout=60, check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.stdout == b"approved"


def dialog_enabled() -> bool:
    from .transport import STDIO, transport_from_env

    return (os.environ.get("MARKETPLACE_MCP_KEY_DIALOG") == "1"
            and transport_from_env() == STDIO)


async def confirm_locally(service: str, target: str | None, *, lookup: bool) -> bool:
    message = f"{service.upper()} · Запрос из чата. Ключ мог сохраниться в истории.\n"
    if lookup:
        message += "Отправить полученные из чата данные доступа площадке для проверки магазина?\n"
    if target is not None:
        # Reject control characters, direction overrides and oversized labels.
        if not target.isprintable() or len(target) > 80 or target != target.strip():
            return False
        message += ("Записать эти данные, заменив существующие, и сделать кабинет активным?\n"
                    f"Кабинет: {target!r}\n")
    return await asyncio.to_thread(_ask, message + "Если вы не запрашивали это действие, откажите.")


if __name__ == "__main__":
    from tkinter import Tk, messagebox

    root = Tk()
    root.withdraw()
    if messagebox.askyesno("Marketplace MCP", sys.stdin.buffer.read().decode("utf-8"),
                           parent=root, default="no", icon="warning"):
        sys.stdout.buffer.write(b"approved")
