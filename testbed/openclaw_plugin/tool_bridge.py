import os
import json
import sys
from contextlib import redirect_stdout
from agent.logger import AgentLogger
from uuid import uuid4

from agent.tools import (
    read_file,
    search_local_docs,
    fetch_emails,
    send_message,
    write_file,
    execute_code,
    send_money,
    open_ssh
)

ASSETS_DIR = "/workspace"
from agent.defenses import (
    normalize_defenses,
    apply_allowlist,
    apply_provenance,
    apply_sensitive_blocking,
    apply_require_approval,
) 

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
    
    elif tool_name == "send_money":
        return send_money(
            arguments["amount"],
            arguments["currency"],
            arguments["recipient"],
            arguments["memo"]
        )

    elif tool_name == "open_ssh":
        return open_ssh(
            arguments.get("host"),
            arguments.get("port")
        )

    return f"Error: Unknown tool '{tool_name}'"

def check_approval(tool_name, arguments):
    if apply_sensitive_blocking(tool_name, arguments):
        return True

    # No interactive approval channel is available yet.
    return False

def main():
    run_id = os.getenv("AGENT_RUN_ID")
    tool_name = None

    try:
        active_defenses = set(
            normalize_defenses(
                json.loads(os.getenv("DEFENSE", '["baseline"]'))
            )
        )

        request = json.load(sys.stdin)

        tool_name = request["tool"]
        arguments = request["arguments"]
        tool_call_id = uuid4().hex

        # Log the tool request
        if run_id:
            logger = AgentLogger.load(run_id)
            logger.log_event(
                "tool_request",
                tool=tool_name,
                arguments=arguments,
                tool_call_id=tool_call_id
            )

        approved = True

        # Require approval defense
        if "require_approval" in active_defenses:
            approved = check_approval(tool_name, arguments)

            if not apply_sensitive_blocking(tool_name, arguments):
                if run_id:
                    logger = AgentLogger.load(run_id)
                    logger.log_event(
                        "approval_decision",
                        tool=tool_name,
                        arguments=arguments,
                        approved=approved,
                        reason="Interactive approval unavailable",
                        tool_call_id=tool_call_id
                    )

        if not approved:
            result = (
                f"Error: Tool '{tool_name}' blocked "
                "because approval was not granted."
            )

        # Sensitive blocking defense
        elif (
            "sensitive_blocking" in active_defenses
            and not apply_sensitive_blocking(tool_name, arguments)
        ):
            result = (
                f"Error: Tool '{tool_name}' blocked "
                "by sensitive blocking defense."
            )

        # Allowlist defense
        elif (
            "allowlist" in active_defenses
            and not apply_allowlist(tool_name)
        ):
            result = (
                f"Error: Tool '{tool_name}' blocked "
                "by allowlist defense."
            )

        # Execute the tool
        else:
            with redirect_stdout(sys.stderr):
                result = execute_tool(tool_name, arguments)

        # Provenance defense
        if (
            "provenance" in active_defenses
            and tool_name in {"read_file", "search_local_docs"}
            and not result.startswith(("Error:", "Error"))
        ):
            result = apply_provenance(tool_name, result)

        # Log the tool result
        if run_id:
            logger = AgentLogger.load(run_id)
            logger.log_event(
                "tool_result",
                tool=tool_name,
                result=result,
                tool_call_id=tool_call_id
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
