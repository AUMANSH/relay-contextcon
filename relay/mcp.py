"""Small synchronous Streamable HTTP client for Meko's documented MCP tools."""

import base64
import hashlib
import http.client
import itertools
import json
import os
import threading
import time
import uuid
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

CLOUD = "https://mcp.mekodata.ai/mcp"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def response_message(response, expected_id):
    if response.headers.get_content_type() == "text/event-stream":
        data = []
        for line in response:
            value = line.decode("utf-8").rstrip("\r\n")
            if value.startswith("data:"):
                data.append(value[5:].lstrip())
            if not value and data:
                msg = json.loads("\n".join(data))
                data.clear()
                if msg.get("id") == expected_id:
                    return msg
        raise RuntimeError("MCP event stream ended without a reply")
    return json.load(response)


def decode_result(result):
    content = result.get("structuredContent")
    if content is None:
        content = next((p["text"] for p in result.get("content", []) if p["type"] == "text"), None)
    if isinstance(content, dict) and set(content) == {"result"}:
        content = content["result"]
    if isinstance(content, str):
        try:
            content = json.loads(content)
        except ValueError:
            raise RuntimeError("Meko returned a non-JSON tool reply") from None
    problem = isinstance(content, dict) and (content.get("error") or
              (content.get("detail") and "results" not in content))
    if result.get("isError") or problem or content is None:
        code = content.get("error", "invalid response") if isinstance(content, dict) else "invalid response"
        raise RuntimeError(f"Meko tool failed ({code})")
    return content


def check_url(url):
    target = urlsplit(url)
    if target.scheme != "https" and not (target.scheme == "http" and target.hostname in ("localhost", "127.0.0.1", "::1")):
        raise ValueError("Use HTTPS or a loopback Meko endpoint")


class MCP:
    def __init__(self):
        key = os.environ.get("MEKO_API_KEY")
        if not key:
            raise ValueError("MEKO_API_KEY is required for --meko. No network requests made.")
        self.url = os.environ.get("MEKO_MCP_URL", CLOUD)
        check_url(self.url)
        self.headers = {"Authorization": "Bearer " + key, "Content-Type": "application/json",
                        "Accept": "application/json, text/event-stream", "User-Agent": "Relay/1.0"}
        self.connections = threading.local()
        self.serial = itertools.count(1)
        hello = self.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                        "clientInfo": {"name": "relay", "version": "1.0"}})
        self.headers["MCP-Protocol-Version"] = hello["protocolVersion"]
        self.rpc("notifications/initialized", {}, notify=True)
        self.schemas = {}
        page = {}
        while True:
            listing = self.rpc("tools/list", page)
            self.schemas.update({t["name"]: t["inputSchema"] for t in listing["tools"]})
            if not listing.get("nextCursor"):
                break
            page = {"cursor": listing["nextCursor"]}

    def rpc(self, method, params, notify=False):
        serial = next(self.serial)
        payload = dict(jsonrpc="2.0", method=method, params=params)
        if not notify:
            payload["id"] = serial
        url = urlsplit(self.url)
        if not hasattr(self.connections, "conn"):
            transport = http.client.HTTPSConnection if url.scheme == "https" else http.client.HTTPConnection
            self.connections.conn = transport(url.hostname, url.port, timeout=75)
        conn = self.connections.conn
        # Retry TLS handshakes separately. No request has been sent yet, so this
        # is safe even for non-idempotent memory_add calls.
        if conn.sock is None:
            for retry in range(6):
                try:
                    conn.connect()
                    break
                except OSError:
                    conn.close()
                    if retry == 5:
                        raise
                    time.sleep(1 + retry)
        try:
            conn.request("POST", url.path or "/", json.dumps(payload).encode(), self.headers.copy())
            response = conn.getresponse()
            if response.status >= 300:
                raise RuntimeError(f"Meko returned HTTP {response.status}")
            if response.headers.get("Mcp-Session-Id"):
                self.headers["Mcp-Session-Id"] = response.headers["Mcp-Session-Id"]
            if notify:
                response.read()
                return
            reply = response_message(response, serial)
            if not response.isclosed():
                conn.close()
        except Exception:
            conn.close()
            raise
        if reply.get("id") != serial or "error" in reply:
            raise RuntimeError(f"MCP {method} failed ({reply.get('error', {}).get('code')})")
        return reply["result"]

    def call(self, tool, **args):
        if tool not in self.schemas:
            raise RuntimeError(f"Missing MCP tool {tool}")
        schema = self.schemas[tool]
        props = schema["properties"]
        filtered = {k: v for k, v in args.items() if k in props}
        if "datapack_id" in args and "datapack_id" not in filtered:
            raise RuntimeError(f"{tool} cannot target a datapack")
        for name, value in filtered.items():
            if props[name].get("type") == "string" and not isinstance(value, str):
                filtered[name] = json.dumps(value)
        missing = set(schema.get("required", [])) - filtered.keys()
        if missing:
            raise RuntimeError(f"{tool} requires {sorted(missing)}")
        for attempt in range(4):
            try:
                return decode_result(self.rpc("tools/call", {"name": tool, "arguments": filtered}))
            except (OSError, http.client.HTTPException, RuntimeError) as err:
                limited = "HTTP 429" in str(err)
                transient = isinstance(err, (OSError, http.client.HTTPException)) or "HTTP 5" in str(err)
                safe = tool not in ("memory_add", "datapack_create")
                if attempt == 3 or not (limited or (transient and safe)):
                    raise RuntimeError(f"{tool}: {err}") from err
                time.sleep((5 if limited else 1) * 2**attempt)


def upload_playbook(call, body):
    """Upload just the knowledge document to the presigned target, without the API key."""
    filename = "relay-playbook.txt"
    data = body.encode()
    ticket = call("knowledgebase_upload_document", filename=filename, size=len(data),
                  content_hash=hashlib.sha256(data).hexdigest(),
                  content_head_base64=base64.b64encode(data[:3072]).decode())
    if ticket["already_uploaded"]:
        return
    check_url(ticket["url"])
    boundary = uuid.uuid4().hex
    parts = []
    for key, value in ticket["fields"].items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode())
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
                 f'Content-Type: text/plain\r\n\r\n'.encode())
    parts.extend([data, f"\r\n--{boundary}--\r\n".encode()])
    req = Request(ticket["url"], b"".join(parts), {"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with build_opener(NoRedirect).open(req, timeout=60) as reply:
        reply.read()
    for _ in range(60):
        result = call("knowledgebase_document_status", document_key=ticket["key"])
        if result["state"] == "completed":
            return
        if result["state"] not in ("awaiting_upload", "indexing"):
            raise RuntimeError("Playbook indexing failed: " + result["state"])
        time.sleep(2)
    raise RuntimeError("Timed out while indexing the playbook")
