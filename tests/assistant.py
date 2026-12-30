# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright 2026 Lucas Vivier
"""An assistant that uses the tools of the MCP server, for the tests."""

from __future__ import annotations

from typing import Any

import anyio
from mcp import Client

from reformlab.server.mcp import mcp


def ask(tool: str, server: Any = mcp, **arguments: Any) -> Any:
    """Return what the assistant reads: an answer, or the words of a refusal."""

    async def call() -> Any:
        async with Client(server) as client:
            answer = await client.call_tool(tool, arguments)
            return answer.content[0].text if answer.is_error else answer.structured_content

    return anyio.run(call)
