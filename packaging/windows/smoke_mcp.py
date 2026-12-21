"""Check the installed EXE through actual MCP stdio, simulation only."""

import argparse
import asyncio
import tempfile
import tomllib
from pathlib import Path

from mcp import Client, StdioServerParameters

from aicontrolbridge.codex_setup import save_config


async def verify(executable: Path) -> None:
    # Exercise the same file writer as Codex Setup, never a real Codex profile.
    original = b'# Unrelated settings\r\n[mcp_servers.other]\r\ncommand = "unrelated"\r\n'
    with tempfile.TemporaryDirectory(prefix="AICB isolated Codex settings ") as directory:
        config = Path(directory) / "config.toml"
        config.write_bytes(original)
        changed = save_config(config, executable, "simulate")
        assert changed
        installed = config.read_bytes()
        assert installed.startswith(original) and b"\n" not in installed.replace(b"\r\n", b"")
        servers = tomllib.loads(installed.decode("utf-8"))["mcp_servers"]
        assert servers["other"] == {"command": "unrelated"}
        entry = servers["ai-control-bridge-windows"]
        # Fail closed even if Python assertions are disabled.
        if (Path(entry["command"]) != executable or Path(entry["cwd"]) != executable.parent
                or entry["args"] != ["serve", "--max-hold-seconds", "10", "--dry-run"]):
            raise RuntimeError("Unexpected executable or arguments in the simulation entry.")
        changed = save_config(config, executable, "remove")
        assert changed
        assert config.read_bytes() == original
        backups = config.parent.glob("config.toml.bridge-backup-*")
        assert any(p.read_bytes() == original for p in backups)

    params = StdioServerParameters(command=entry["command"], args=entry["args"], cwd=entry["cwd"])
    async with Client(params, read_timeout_seconds=20) as client:
        names = {tool.name for tool in (await client.list_tools()).tools}
        assert {"hold_key", "get_status", "pause_input", "emergency_stop"} <= names
        assert set(entry["enabled_tools"]) <= names
        assert "resume_input" not in names
        status = await client.call_tool("get_status", {})
        data = status.structured_content or {}
        assert data.get("result", data)["platform_backend"] == "RecordingBackend"
        assert not (await client.call_tool("hold_key", {"key": "F24", "duration": 0.05})).is_error
        status = await client.call_tool("get_status", {})
        data = status.structured_content or {}
        assert data.get("result", data)["held_keys"] == []
    print(f"Isolated setup/removal and {len(names)} MCP tools verified; dry-run release passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("executable", type=Path)
    asyncio.run(verify(parser.parse_args().executable.resolve(strict=True)))
