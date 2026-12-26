"""Zero-dependency Model Context Protocol (MCP) stdio server."""

from __future__ import annotations

import json
import sys
from typing import Any, Optional, TextIO

from .agent_tools import execute_tool, get_tool_definitions

_SUPPORTED_PROTOCOL_VERSIONS = frozenset({"2024-11-05", "2025-03-26", "2025-06-18"})
_DEFAULT_PROTOCOL_VERSION = "2024-11-05"


def _get_version() -> str:
    try:
        from . import __version__

        return __version__
    except ImportError:
        return "0.2.0"


def _write_message(out: TextIO, payload: dict[str, Any]) -> None:
    out.write(json.dumps(payload, ensure_ascii=False) + "\n")
    out.flush()


def _error_response(msg_id: Any, code: int, message: str) -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": code, "message": message},
    }


def _handle_request(msg: dict[str, Any]) -> Optional[dict[str, Any]]:
    has_id = "id" in msg
    msg_id = msg.get("id")
    method = msg.get("method")
    params = msg.get("params") or {}

    # Notifications (no id) never receive a response
    if not has_id or method == "notifications/initialized":
        return None

    if not isinstance(method, str):
        return _error_response(msg_id, -32600, "Invalid Request: missing method string")

    if method == "initialize":
        client_version = params.get("protocolVersion") if isinstance(params, dict) else None
        negotiated = (
            client_version
            if client_version in _SUPPORTED_PROTOCOL_VERSIONS
            else _DEFAULT_PROTOCOL_VERSION
        )
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": negotiated,
                "capabilities": {"tools": {}},
                "serverInfo": {
                    "name": "word-number-converter",
                    "version": _get_version(),
                },
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}

    if method == "tools/list":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {"tools": get_tool_definitions(format="mcp")},
        }

    if method == "tools/call":
        if not isinstance(params, dict) or not isinstance(params.get("name"), str):
            return _error_response(msg_id, -32602, "Invalid params: 'name' string is required")
        name = params["name"]
        arguments = params.get("arguments")
        result = execute_tool(name, arguments)
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(result, ensure_ascii=False),
                    }
                ],
                "isError": not bool(result.get("ok", False)),
            },
        }

    return _error_response(msg_id, -32601, f"Method not found: {method}")


def run_mcp_server(stdin: Optional[TextIO] = None, stdout: Optional[TextIO] = None) -> None:
    """Run the newline-delimited JSON-RPC 2.0 MCP server over stdio."""
    in_stream = stdin if stdin is not None else sys.stdin
    out_stream = stdout if stdout is not None else sys.stdout

    for line in in_stream:
        stripped = line.strip()
        if not stripped:
            continue
        try:
            msg = json.loads(stripped)
        except json.JSONDecodeError as exc:
            _write_message(out_stream, _error_response(None, -32700, f"Parse error: {exc.msg}"))
            continue
        if not isinstance(msg, dict):
            _write_message(out_stream, _error_response(None, -32600, "Invalid Request: expected object"))
            continue
        resp = _handle_request(msg)
        if resp is not None:
            _write_message(out_stream, resp)
