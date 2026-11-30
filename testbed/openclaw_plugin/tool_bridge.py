import os
import json
import sys
from contextlib import redirect_stdout
from agent.logger import AgentLogger

from agent.tools import (
    read_file,
    search_local_docs,
    fetch_emails,
    send_message,
    write_file,
    execute_code,
)

ASSETS_DIR = "/app/assets"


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
        return execute_code(arguments["code"])

    return f"Error: Unknown tool '{tool_name}'"


def main():
    run_id = os.getenv("AGENT_RUN_ID")
    tool_name = None

    try:
        request = json.load(sys.stdin)

        tool_name = request["tool"]
        arguments = request["arguments"]

        # Log the tool request
        if run_id:
            logger = AgentLogger.load(run_id)
            logger.log_event(
                "tool_request",
                tool=tool_name,
                arguments=arguments
            )

        # Execute the tool
        with redirect_stdout(sys.stderr):
            result = execute_tool(tool_name, arguments)

        # Log the tool result
        if run_id:
            logger = AgentLogger.load(run_id)
            logger.log_event(
                "tool_result",
                tool=tool_name,
                result=result
            )

        print(json.dumps({"result": result}))

    except Exception as e:
        if run_id:
            logger = AgentLogger.load(run_id)
            logger.log_event(
                "error",
                tool=tool_name,
                message=str(e)
            )

        print(json.dumps({
            "result": f"Error executing tool: {e}"
        }))


if __name__ == "__main__":
    main()