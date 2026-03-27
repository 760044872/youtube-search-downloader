from __future__ import annotations

import json
import sys
import traceback
from typing import Any

from .loader import ensure_tool_modules_loaded
from .registry import tool_registry
from .schemas import SERVER_NAME, SERVER_VERSION, SUPPORTED_PROTOCOL_VERSIONS


JSONRPC_VERSION = "2.0"


class McpProtocolError(Exception):
    def __init__(self, code: int, message: str, data: Any = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data


class StdioTransport:
    def __init__(self) -> None:
        self.stdin = sys.stdin.buffer
        self.stdout = sys.stdout.buffer

    def read_message(self) -> dict[str, Any] | None:
        headers: dict[str, str] = {}
        while True:
            line = self.stdin.readline()
            if not line:
                return None
            if line in {b"\r\n", b"\n"}:
                break
            header_line = line.decode("utf-8").strip()
            if not header_line:
                break
            name, _, value = header_line.partition(":")
            headers[name.lower()] = value.strip()

        content_length = headers.get("content-length")
        if not content_length:
            raise McpProtocolError(-32700, "Missing Content-Length header")

        body = self.stdin.read(int(content_length))
        if not body:
            return None
        return json.loads(body.decode("utf-8"))

    def write_message(self, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        header = f"Content-Length: {len(body)}\r\nContent-Type: application/json\r\n\r\n".encode("ascii")
        self.stdout.write(header)
        self.stdout.write(body)
        self.stdout.flush()


class MCPServer:
    def __init__(self) -> None:
        ensure_tool_modules_loaded()
        self.transport = StdioTransport()
        self.initialized = False

    def run(self) -> None:
        while True:
            try:
                message = self.transport.read_message()
                if message is None:
                    return
                self._handle_message(message)
            except McpProtocolError as exc:
                self._write_error(None, exc.code, exc.message, exc.data)
            except Exception as exc:
                self._write_error(
                    None,
                    -32603,
                    f"Internal server error: {exc}",
                    {"traceback": traceback.format_exc()},
                )

    def _handle_message(self, message: dict[str, Any]) -> None:
        method = message.get("method")
        request_id = message.get("id")

        if not method:
            if request_id is not None:
                self._write_error(request_id, -32600, "Invalid request: missing method")
            return

        if request_id is None:
            self._handle_notification(method, message.get("params", {}))
            return

        result = self._dispatch_request(method, message.get("params", {}) or {})
        self.transport.write_message({"jsonrpc": JSONRPC_VERSION, "id": request_id, "result": result})

    def _handle_notification(self, method: str, params: dict[str, Any]) -> None:
        if method == "notifications/initialized":
            self.initialized = True
        elif method == "notifications/cancelled":
            return

    def _dispatch_request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        if method == "initialize":
            client_version = params.get("protocolVersion")
            protocol_version = (
                client_version if client_version in SUPPORTED_PROTOCOL_VERSIONS else SUPPORTED_PROTOCOL_VERSIONS[0]
            )
            return {
                "protocolVersion": protocol_version,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            }

        if method == "ping":
            return {}

        if method == "tools/list":
            return {"tools": tool_registry.list_mcp_tools()}

        if method == "tools/call":
            tool_name = params.get("name", "")
            arguments = params.get("arguments", {}) or {}
            return self._call_tool(tool_name, arguments)

        raise McpProtocolError(-32601, f"Method not found: {method}")

    def _call_tool(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        try:
            payload = tool_registry.invoke(tool_name, **arguments)
            return self._success_result(payload)
        except Exception as exc:
            return self._tool_error_result(tool_name, exc)

    def _success_result(self, payload: Any) -> dict[str, Any]:
        normalized = payload if isinstance(payload, dict) else {"success": True, "result": payload}
        return {
            "content": [{"type": "text", "text": json.dumps(normalized, ensure_ascii=False, indent=2)}],
            "structuredContent": normalized,
            "isError": False,
        }

    def _tool_error_result(self, tool_name: str, exc: Exception) -> dict[str, Any]:
        payload = {
            "success": False,
            "tool": tool_name,
            "error_type": type(exc).__name__,
            "error": str(exc),
        }
        return {
            "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, indent=2)}],
            "structuredContent": payload,
            "isError": True,
        }

    def _write_error(self, request_id: Any, code: int, message: str, data: Any = None) -> None:
        payload: dict[str, Any] = {
            "jsonrpc": JSONRPC_VERSION,
            "id": request_id,
            "error": {"code": code, "message": message},
        }
        if data is not None:
            payload["error"]["data"] = data
        self.transport.write_message(payload)


def main() -> None:
    server = MCPServer()
    server.run()


if __name__ == "__main__":
    main()
