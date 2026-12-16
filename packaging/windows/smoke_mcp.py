"""Check the installed EXE through actual MCP stdio, simulation only."""

import argparse
import asyncio
from pathlib import Path

from mcp import Client, StdioServerParameters


async def verify(executable: Path) -> None:
    params = StdioServerParameters(command=str(executable), args=["serve", "--dry-run"])
    async with Client(params, read_timeout_seconds=20) as client:
        names = {tool.name for tool in (await client.list_tools()).tools}
        assert {"hold_key", "get_status", "pause_input", "emergency_stop"} <= names
        assert "resume_input" not in names
        status = await client.call_tool("get_status", {})
        data = status.structured_content or {}
        assert data.get("result", data)["platform_backend"] == "RecordingBackend"
        assert not (await client.call_tool("hold_key", {"key": "F24", "duration": 0.05})).is_error
        status = await client.call_tool("get_status", {})
        data = status.structured_content or {}
        assert data.get("result", data)["held_keys"] == []
    print(f"Packaged executable: {len(names)} MCP tools, dry-run release verified.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("executable", type=Path)
    asyncio.run(verify(parser.parse_args().executable.resolve(strict=True)))
