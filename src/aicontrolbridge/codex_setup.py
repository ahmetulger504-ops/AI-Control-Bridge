"""Opt-in setup for the standalone Windows Codex integration."""

from __future__ import annotations

import json
import locale
import os
import stat
import sys
import tempfile
import time
import tomllib
from codecs import BOM_UTF8
from pathlib import Path
from typing import Any

_NAME = "ai-control-bridge-windows"
_START = "# BEGIN AI Control Bridge Windows setup"
_END = "# END AI Control Bridge Windows setup"
_MAX_CONFIG_BYTES = 1_048_576
_TOOLS = ["get_status", "get_capabilities", "hold_key", "hold_keys", "emergency_stop",
          "pause_input"]


def _entry(exe: Path, real: bool) -> dict[str, Any]:
    args = ["serve", "--max-hold-seconds", "10"]
    args.append("--confirm-real" if real else "--dry-run")
    return {
        "command": exe.as_posix(),
        "args": args,
        "cwd": exe.parent.as_posix(),
        "enabled_tools": _TOOLS,
        "startup_timeout_sec": 90 if real else 20,
        "tool_timeout_sec": 20,
    }


def update_config(original: bytes, exe: Path, mode: str) -> bytes:
    """Edit only a marked entry previously created by this installer."""
    if mode not in {"simulate", "real", "remove"}:
        raise ValueError("Invalid setup mode.")
    # A BOM-only file places the first marker immediately after the BOM.
    # Treat the BOM as a file prefix, not part of that marker.
    bom = BOM_UTF8 if original.startswith(BOM_UTF8) else b""
    original = original[len(bom):]
    try:
        source = original.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError(
            "Codex settings are not valid UTF-8. No settings were changed.",
        ) from None
    try:
        current = tomllib.loads(source)
    except tomllib.TOMLDecodeError:
        raise ValueError(
            "Codex settings have invalid TOML syntax. No settings were changed.",
        ) from None
    current_servers = current.get("mcp_servers", {})
    if not isinstance(current_servers, dict):
        raise ValueError("Codex settings must define mcp_servers as a TOML table.")
    lines = original.splitlines(keepends=True)
    starts = [i for i, line in enumerate(lines) if line.rstrip(b"\r\n") == _START.encode()]
    ends = [i for i, line in enumerate(lines) if line.rstrip(b"\r\n") == _END.encode()]
    if starts or ends:
        if len(starts) != 1 or len(ends) != 1 or starts[0] >= ends[0]:
            raise ValueError("The installer markers in Codex settings are inconsistent.")
        section = b"".join(lines[starts[0] + 1:ends[0]])
        section_parsed = tomllib.loads(section.decode("utf-8"))
        existing = current_servers.get(_NAME)
        if section_parsed != {"mcp_servers": {_NAME: existing}} or existing not in (
            _entry(exe, False), _entry(exe, True)
        ):
            raise ValueError("The existing entry was edited; no Codex settings were changed.")
        base = b"".join(lines[:starts[0]] + lines[ends[0] + 1:])
    else:
        if _NAME in current_servers:
            raise ValueError("Codex already has a different server with this name.")
        base = original
    if mode == "remove":
        result = base
        replacement = None
    else:
        replacement = _entry(exe, mode == "real")
        block = [_START, f"[mcp_servers.{_NAME}]"]
        block.extend(f"{key} = {json.dumps(value, ensure_ascii=False)}"
                     for key, value in replacement.items())
        block.append(_END)
        # Match an existing Windows-style file rather than mixing line endings.
        # Keep LF for new files and configs that already use mixed endings.
        newline = b"\r\n" if b"\r\n" in base and b"\n" not in base.replace(
            b"\r\n", b"",
        ) else b"\n"
        prefix = b"" if not base or base.endswith(b"\n") else newline
        result = base + prefix + newline.join(line.encode("utf-8") for line in block) + newline
    parsed = tomllib.loads(result.decode("utf-8"))
    expected = current.copy()
    servers = expected.pop("mcp_servers", {}).copy()
    servers.pop(_NAME, None)
    if replacement is not None:
        servers[_NAME] = replacement
    if servers:
        expected["mcp_servers"] = servers
    if parsed.get("mcp_servers") == {} and "mcp_servers" not in expected:
        parsed.pop("mcp_servers")
    if parsed != expected:
        raise ValueError("The update would affect unrelated Codex settings.")
    return bom + result


def _read_config(path: Path) -> bytes | None:
    """Read at most the installer's limit plus one byte, including on a recheck."""
    try:
        mode = path.lstat().st_mode
        if not stat.S_ISREG(mode):
            raise ValueError("Codex settings must be a regular file, not a link or directory.")
        with path.open("rb") as file:
            data = file.read(_MAX_CONFIG_BYTES + 1)
    except FileNotFoundError:
        return None
    if len(data) > _MAX_CONFIG_BYTES:
        raise ValueError("Codex settings exceed the installer's 1 MiB limit.")
    return data


def save_config(path: Path, exe: Path, mode: str) -> bool:
    """Write a backup and replace settings atomically without discarding concurrent edits."""
    original = _read_config(path)
    result = update_config(original or b"", exe, mode)
    if len(result) > _MAX_CONFIG_BYTES:
        raise ValueError("The updated Codex settings would exceed the installer's 1 MiB limit.")
    if result == (original or b""):
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    if original is not None:
        backup = path.with_name(f"config.toml.bridge-backup-{time.time_ns()}")
        # Settings can include credentials for unrelated integrations. On
        # POSIX, create backups owner-only from the outset, regardless of umask.
        # On Windows, file permissions inherit the user directory's ACL.
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
        backup_fd = os.open(backup, flags, 0o600)
        with os.fdopen(backup_fd, "wb") as file:
            file.write(original)
    fd, name = tempfile.mkstemp(prefix=".bridge-", dir=path.parent)
    temp = Path(name)
    try:
        with os.fdopen(fd, "wb") as file:
            file.write(result)
            file.flush()
            os.fsync(file.fileno())
        if _read_config(path) != original:
            raise ValueError("Codex settings changed during setup; try the setup again.")
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)
    return True


# Keep the consent wording and setup choices in sync across languages.
_EN = {
    "title": "AI Control Bridge | Codex Setup",
    "intro": (
        "Add local keyboard tools to Codex. Simulation is the safe default.\n"
        "Real keyboard input requires your approval each time Codex starts the server."
    ),
    "simulation": "Connect to Codex (simulation)",
    "real": "Connect with real-key approval prompts",
    "remove": "Remove this Codex connection",
    "enable_title": "Enable keyboard approval prompts?",
    "enable": (
        "Codex may ask to hold real keys for up to 10 seconds per hold. "
        "You must approve the local prompt before real input is available. Continue?"
    ),
    "consent": (
        "Allow Codex to send real keyboard input in this session?\n\n"
        "This affects the active window. Use only a non-sensitive window. "
        "Individual holds are limited to 10 seconds. "
        "If unsure, choose No (simulation)."
    ),
    "error": "Could not safely update Codex settings. No change was applied.",
    "restart": "Restart Codex to apply the change.",
}

_TR = {
    "title": "AI Control Bridge | Codex Kurulumu",
    "intro": (
        "Codex'e yerel klavye araçlarını ekle. Güvenli varsayılan simülasyondur.\n"
        "Gerçek klavye girişi için Codex sunucuyu her başlattığında onayın gerekir."
    ),
    "simulation": "Codex'e bağlan (simülasyon)",
    "real": "Gerçek tuş girişi için onay sor",
    "remove": "Bu Codex bağlantısını kaldır",
    "enable_title": "Klavye girişi için onay sorulsun mu?",
    "enable": (
        "Codex gerçek tuşları en fazla 10 saniye basılı tutmayı isteyebilir. "
        "Gerçek giriş kullanılmadan önce yerel onay vermen gerekir. Devam edilsin mi?"
    ),
    "consent": (
        "Codex'in bu oturumda gerçek klavye girişi göndermesine izin verilsin mi?\n\n"
        "Bu işlem etkin pencereyi etkiler. Yalnızca hassas olmayan bir pencere kullan. "
        "Her tuş tutma işlemi en fazla 10 saniye sürer. "
        "Emin değilsen Hayır'ı seç (simülasyon)."
    ),
    "error": "Codex ayarları güvenle güncellenemedi. Değişiklik uygulanmadı.",
    "restart": "Değişikliği uygulamak için Codex'i yeniden başlat.",
}


def _ui_text() -> dict[str, str]:
    try:
        language = (locale.getlocale()[0] or "").partition("_")[0].partition("-")[0]
    except (ValueError, TypeError):
        language = ""
    return _TR if language.lower() in {"tr", "turkish"} else _EN


def confirm_real() -> bool:
    """Require fresh local permission before a bundled real-input server starts."""
    if sys.platform != "win32":
        return False
    import tkinter as tk
    from tkinter import messagebox

    messages = _ui_text()
    try:
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        try:
            return bool(messagebox.askyesno(
                "AI Control Bridge",
                messages["consent"],
                default=messagebox.NO, parent=root,
            ))
        finally:
            root.destroy()
    except tk.TclError:
        return False


def launch_setup() -> None:
    """Offer an interactive, simulation-first Codex registration dialog."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        raise ValueError("Open Codex Setup from the installed Windows package.")
    import tkinter as tk
    from tkinter import messagebox, ttk

    exe = Path(sys.executable).resolve(strict=True)
    path = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "config.toml"
    root = tk.Tk()
    messages = _ui_text()
    root.title(messages["title"])
    frame = ttk.Frame(root, padding=20)
    frame.pack()
    ttk.Label(
        frame,
        text=messages["intro"],
        justify="left",
    ).pack(anchor="w", pady=(0, 12))

    def apply(mode: str) -> None:
        if mode == "real" and not messagebox.askyesno(
            messages["enable_title"],
            messages["enable"],
            default=messagebox.NO, parent=root,
        ):
            return
        try:
            save_config(path, exe, mode)
        except (OSError, ValueError) as exc:
            # TOML errors and OS exceptions can contain unrelated config or user paths.
            message = messages["error"]
            if type(exc) is ValueError:
                message += "\n\n" + str(exc)
            messagebox.showerror(messages["title"], message, parent=root)
            return
        messagebox.showinfo(messages["title"], messages["restart"], parent=root)
        root.destroy()

    ttk.Button(frame, text=messages["simulation"],
               command=lambda: apply("simulate")).pack(fill="x")
    ttk.Button(frame, text=messages["real"],
               command=lambda: apply("real")).pack(fill="x", pady=5)
    ttk.Button(frame, text=messages["remove"],
               command=lambda: apply("remove")).pack(fill="x")
    root.mainloop()
