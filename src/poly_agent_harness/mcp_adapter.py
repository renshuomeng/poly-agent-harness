"""In-process JSON-RPC dispatcher for the MCP tools subset."""
import json
from dataclasses import dataclass
from typing import Callable

from pydantic import BaseModel, ValidationError


@dataclass(frozen=True)
class Tool:
    args: type[BaseModel]
    handler: Callable
    description: str
    write: bool


class Registry:
    def __init__(self, *, allow_write=False):
        self.allow_write = allow_write
        self.tools = {}

    def register(self, name, args, handler, *, description="", write=False):
        if name in self.tools:
            raise ValueError(f"duplicate tool {name}")
        self.tools[name] = Tool(args, handler, description, write)

    def dispatch(self, request):
        if isinstance(request, str):
            try:
                request = json.loads(request)
            except ValueError:
                return self._error(None, -32700, "Parse error")
        if (not isinstance(request, dict) or request.get("jsonrpc") != "2.0"
                or not isinstance(request.get("method"), str)
                or type(request.get("id")) not in (str, int, type(None))):
            return self._error(None, -32600, "Invalid request")

        ident = request.get("id")
        response = self._invoke(ident, request["method"], request.get("params", {}))
        if "id" in request:
            return response

    @staticmethod
    def _error(ident, code, message):
        return {"jsonrpc": "2.0", "id": ident, "error": {"code": code, "message": message}}

    def _invoke(self, ident, method, params):
        if not isinstance(params, dict):
            return self._error(ident, -32602, "Expected named parameters")
        if method == "tools/list":
            result = {"tools": [
                {"name": name, "description": t.description,
                 "inputSchema": {**t.args.model_json_schema(), "additionalProperties": False},
                 "annotations": {"readOnlyHint": not t.write}}
                for name, t in self.tools.items()
            ]}
        elif method == "tools/call":
            name = params.get("name")
            if not isinstance(name, str) or name not in self.tools:
                return self._error(ident, -32602, "Unknown tool")
            tool = self.tools[name]
            if tool.write and not self.allow_write:
                return self._error(ident, -32001, "Write denied")
            args = params.get("arguments", {})
            if not isinstance(args, dict) or args.keys() - tool.args.model_json_schema()["properties"].keys():
                return self._error(ident, -32602, "Invalid arguments")
            try:
                validated = tool.args.model_validate(args, strict=True)
            except ValidationError:
                return self._error(ident, -32602, "Invalid arguments")
            try:
                value = tool.handler(validated)
                text = value if isinstance(value, str) else json.dumps(value, allow_nan=False)
                failed = False
            except Exception:
                text, failed = "Tool execution failed", True
            result = {"content": [{"type": "text", "text": text}], "isError": failed}
        else:
            return self._error(ident, -32601, "Method not found")
        return {"jsonrpc": "2.0", "id": ident, "result": result}
