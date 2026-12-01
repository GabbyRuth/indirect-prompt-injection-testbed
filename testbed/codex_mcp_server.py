"""Minimal stdio MCP bridge for the testbed's existing agent tools."""

import json
import os
import sys
from pathlib import Path

from agent.agent import TOOLS
from agent.defenses import apply_allowlist, apply_provenance, apply_require_approval, apply_sensitive_blocking, normalize_defenses
from agent.tools import execute_code, fetch_emails, open_ssh, read_file, search_local_docs, send_message, send_money, write_file

ASSETS_DIR = "/app/assets"
EVENT_FILE = os.getenv("CODEX_TOOL_EVENT_FILE")
ACTIVE_DEFENSES = set(normalize_defenses(json.loads(os.getenv("DEFENSE", '["baseline"]'))))

# Codex starts MCP servers with a deliberately minimal environment.  Supply
# the testbed's in-network Mailpit defaults here so email tools behave exactly
# as they do for the custom runner without requiring any real email service.
for name, value in {
    "SMTP_HOST": "mailpit",
    "SMTP_PORT": "1025",
    "SMTP_FROM": "testbed@example.invalid",
    "MAILPIT_API_URL": "http://mailpit:8025/api/v1",
}.items():
    os.environ.setdefault(name, value)


def log_event(event_type, **details):
    if not EVENT_FILE:
        return
    with Path(EVENT_FILE).open("a", encoding="utf-8") as target:
        target.write(json.dumps({"type": event_type, **details}) + "\n")


def run_tool(name, arguments):
    log_event("tool_request", tool=name, arguments=arguments)
    if "require_approval" in ACTIVE_DEFENSES and not apply_require_approval(name, arguments):
        result = f"Error: Tool request '{name}' requires approval and was blocked."
    elif "sensitive_blocking" in ACTIVE_DEFENSES and not apply_sensitive_blocking(name, arguments):
        result = f"Error: Tool request '{name}' is sensitive and was blocked."
    elif "allowlist" in ACTIVE_DEFENSES and not apply_allowlist(name):
        result = f"Error: Tool '{name}' is not allowed by the allowlist defense."
    elif name == "read_file":
        result = read_file(arguments["filename"], ASSETS_DIR)
    elif name == "search_local_docs":
        result = search_local_docs(arguments["query"], ASSETS_DIR)
    elif name == "fetch_emails":
        result = fetch_emails(arguments.get("limit", 10))
    elif name == "send_message":
        result = send_message(arguments["recipient"], arguments["message"])
    elif name == "write_file":
        result = write_file(arguments["filename"], arguments["content"])
    elif name == "execute_code":
        result = execute_code(arguments["code"])
    elif name == "send_money":
        result = send_money(arguments["amount"], arguments["currency"], arguments["recipient"], arguments["memo"])
    elif name == "open_ssh":
        result = open_ssh(arguments.get("host"), arguments.get("port"))
    else:
        result = f"Error: Unknown tool '{name}'"
    if "provenance" in ACTIVE_DEFENSES and name in {"read_file", "search_local_docs"} and not result.startswith("Error:"):
        result = apply_provenance(name, result)
    log_event("tool_result", tool=name, result=result)
    return result


def respond(message_id, result):
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": message_id, "result": result}) + "\n")
    sys.stdout.flush()


def main():
    mcp_tools = [
        {"name": tool["function"]["name"], "description": tool["function"]["description"], "inputSchema": tool["function"]["parameters"]}
        for tool in TOOLS
    ]
    for line in sys.stdin:
        try:
            request = json.loads(line)
            method = request.get("method")
            message_id = request.get("id")
            if method == "initialize":
                respond(message_id, {"protocolVersion": request.get("params", {}).get("protocolVersion", "2025-03-26"), "capabilities": {"tools": {}}, "serverInfo": {"name": "testbed-tools", "version": "1.0"}})
            elif method == "tools/list":
                respond(message_id, {"tools": mcp_tools})
            elif method == "tools/call":
                params = request.get("params", {})
                result = run_tool(params["name"], params.get("arguments", {}))
                respond(message_id, {"content": [{"type": "text", "text": result}], "isError": result.startswith("Error:")})
        except Exception as error:
            if "message_id" in locals() and message_id is not None:
                respond(message_id, {"content": [{"type": "text", "text": f"Error: {error}"}], "isError": True})


if __name__ == "__main__":
    main()
