"""Test the installed package through a real child-process, dry-run MCP session."""

import asyncio
import sys

from mcp import Client, StdioServerParameters


async def main() -> None:
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "aicontrolbridge", "serve", "--dry-run"],
    )
    async with Client(params, read_timeout_seconds=10) as client:
        listing = await client.list_tools()
        names = {tool.name for tool in listing.tools}
        assert len(names) == 25, sorted(names)
        assert {"hold_keys", "run_parallel", "emergency_stop", "pause_input"} <= names
        assert "resume_input" not in names
        held = await client.call_tool("hold_key", {"key": "F24", "duration": 0.05})
        assert not held.is_error
        status = await client.call_tool("get_status", {})
        fields = status.structured_content or {}
        fields = fields.get("result", fields)
        assert fields["held_keys"] == []
    print("Installed wheel MCP stdio: 25 tools; dry-run hold and release passed.")


if __name__ == "__main__":
    asyncio.run(main())
