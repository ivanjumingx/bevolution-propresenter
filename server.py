"""Read-only ProPresenter connector. Run as a local MCP stdio subprocess."""
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import UUID

ROUTES = json.loads(Path(__file__).with_name("routes.json").read_text(encoding="utf-8"))
LIMIT = 8 * 1024 * 1024
VERSIONS = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


OPENER = build_opener(ProxyHandler({}), NoRedirect())


def endpoint():
    port = os.getenv("PROPRESENTER_PORT", "")
    if not re.fullmatch(r"[0-9]{1,5}", port) or not 1 <= int(port) <= 65535:
        raise ValueError("Set PROPRESENTER_PORT to the API port (1-65535).")
    return f"http://127.0.0.1:{int(port)}"


def fields(route):
    return re.findall(r"\{(\w+)\}", route["path"])


def tools():
    for name, route in ROUTES.items():
        keys = fields(route)
        schema = {"type": "string", "minLength": 1, "maxLength": 256}
        yield {
            "name": name, "description": route["description"],
            "inputSchema": {
                "type": "object", "properties": {key: schema for key in keys},
                "required": keys, "additionalProperties": False,
            },
            "annotations": {"readOnlyHint": True, "destructiveHint": False,
                            "idempotentHint": True, "openWorldHint": False},
        }


def retrieve(name, args):
    if not isinstance(name, str) or name not in ROUTES:
        raise ValueError("Unknown tool.")
    route = ROUTES[name]
    if not isinstance(args, dict) or set(args) != set(fields(route)):
        raise ValueError("Invalid arguments.")
    path = route["path"]
    for key, value in args.items():
        if (not isinstance(value, str) or not 1 <= len(value) <= 256
                or value.strip() in ("", ".", "..") or not value.isprintable()
                or any(c in value for c in "/\\%?#")):
            raise ValueError("Invalid identifier.")
        if key == "uuid" and str(UUID(value)) != value.lower():
            raise ValueError("Expected a presentation UUID.")
        path = path.replace("{" + key + "}", quote(value, safe=""))
    req = Request(endpoint() + path, headers={"Accept": "application/json"}, method="GET")
    with OPENER.open(req, timeout=8) as response:
        body = response.read(LIMIT + 1)
        if len(body) > LIMIT:
            raise ValueError("Response exceeds 8 MiB.")
        return json.loads(body)


def handle(msg):
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
        return {"jsonrpc": "2.0", "id": None,
                "error": {"code": -32600, "message": "Invalid request"}}
    if "id" not in msg:
        return None
    reply = {"jsonrpc": "2.0", "id": msg["id"]}
    method = msg.get("method")
    params = msg.get("params", {})
    if not isinstance(params, dict):
        reply["error"] = {"code": -32602, "message": "Invalid params"}
    elif method == "initialize":
        version = params.get("protocolVersion")
        reply["result"] = {
            "protocolVersion": version if version in VERSIONS else VERSIONS[-1],
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "bevolution-propresenter", "version": "0.2.0-rc.1"},
        }
    elif method == "ping":
        reply["result"] = {}
    elif method == "tools/list":
        reply["result"] = {"tools": list(tools())}
    elif method == "tools/call":
        try:
            data = retrieve(params.get("name"), params.get("arguments", {}))
            reply["result"] = {"content": [{"type": "text", "text": json.dumps(data)}]}
        except (ValueError, OSError, RecursionError):
            text = "Read failed. Check tool arguments, local API port and JSON response."
            reply["result"] = {"isError": True, "content": [{"type": "text", "text": text}]}
    else:
        reply["error"] = {"code": -32601, "message": "Method not found"}
    return reply


if __name__ == "__main__":
    for line in sys.stdin.buffer:
        try:
            output = handle(json.loads(line))
        except (ValueError, RecursionError):
            output = {"jsonrpc": "2.0", "id": None,
                      "error": {"code": -32700, "message": "Parse error"}}
        except Exception:
            output = {"jsonrpc": "2.0", "id": None,
                      "error": {"code": -32603, "message": "Internal error"}}
        if output is not None:
            print(json.dumps(output), flush=True)
