"""Module entry point: preserve bare-module MCP startup, route CLI arguments."""

import sys

if __name__ == "__main__":
    if len(sys.argv) > 1:
        from aicontrolbridge.cli import main
    else:
        from aicontrolbridge.server import main
    main()
