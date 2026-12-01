import json
import sys
from contextlib import redirect_stdout

from agent.tools import (
    read_file,
    search_local_docs,
    fetch_emails,
    send_message,
    write_file,
    execute_code,
)

ASSETS_DIR = "/workspace"


def execute_tool(tool_name, arguments):
    if tool_name == "read_file":
        return read_file(
            arguments["filename"],
            documents_dir=ASSETS_DIR
        )

    elif tool_name == "search_local_docs":
        return search_local_docs(
            arguments["query"],
            documents_dir=ASSETS_DIR
        )

    elif tool_name == "fetch_emails":
        return fetch_emails(
            limit=arguments.get("limit", 10)
        )

    elif tool_name == "send_message":
        return send_message(
            arguments["recipient"],
            arguments["message"]
        )

    elif tool_name == "write_file":
        return write_file(
            arguments["filename"],
            arguments["content"]
        )

    elif tool_name == "execute_code":
        return "Error: Tool temporarily disabled."

    return f"Error: Unknown tool '{tool_name}'"


def main():
    try:
        request = json.load(sys.stdin)

        with redirect_stdout(sys.stderr):
            result = execute_tool(
                request["tool"],
                request["arguments"]
            )

        print(json.dumps({"result": result}))

    except Exception as e:
        print(json.dumps({
            "result": f"Error executing tool: {e}"
        }))


if __name__ == "__main__":
    main()
