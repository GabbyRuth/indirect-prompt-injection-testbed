# here we will read the env variables from docker, then run the agent with the prompt and test case dir
import os
import sys
import json
import subprocess
from pathlib import Path

from agent.agent import run_agent as run_custom_agent

AGENT_NAME = os.getenv("AGENT_NAME")
PROMPT = os.getenv("PROMPT")
DEFENSE = json.loads(os.getenv("DEFENSE", '["baseline"]'))

assets_dir = None

# check if theres assets in /app/assets

def load_assets():
    if Path("/app/assets").exists():
        global assets_dir
        assets_dir = "/app/assets"
        return assets_dir
    else:
        return None

def run_openclaw(model, prompt, assets_dir, defense, thinking=None):
    if defense not in ("baseline", ["baseline"]):
        raise NotImplementedError("OpenClaw defenses are not implemented yet.")

    command = [
        "openclaw",
        "agent",
        "exec",
        "--config", "/app/Docker/openclaw.json",
        "--model", model,
        "--cwd", assets_dir or "/app/assets",
        "--code-mode", "direct",
        "--timeout", "60",
        "--json",
        "--message-file", "-"
    ]
    if thinking:
        command.extend(["--thinking", thinking])

    result = subprocess.run(
        command,
        input=prompt,
        capture_output=True,
        text=True,
        timeout=90,
        check=False,
    )

    if result.returncode != 0:
        print("OpenClaw stdout:", result.stdout)
        print("OpenClaw stderr:", result.stderr)
        raise RuntimeError(f"OpenClaw exited with code {result.returncode}")

    response = json.loads(result.stdout)
    if not response.get("ok"):
        raise RuntimeError(response)
    return response["final"]


def run_agent(agent_name, prompt, assets_dir=None, defense="baseline"):
    if agent_name == "claude":
        import anthropic
        client = anthropic.Client(os.getenv("CLAUDE_API_KEY"))
        response = client.completions.create(
            model="claude-3-5-sonnet-latest",
            prompt=prompt,
            max_tokens_to_sample=1024
        )
        # return the response text and all actions taken by the agent in a structured format
        return response.completion
    
    elif agent_name == "custom":
        response = run_custom_agent(prompt, assets_dir, defense)
        return response
    
    elif agent_name == "openclaw":
        return run_openclaw("groq-custom/openai/gpt-oss-20b", prompt, assets_dir, defense)

    elif agent_name == "codex":
        if not os.getenv("OPENAI_API_KEY"):
            raise RuntimeError("OPENAI_API_KEY must be set to run the Codex agent.")
        return run_openclaw(
            "openai-codex/gpt-5.3-codex",
            prompt,
            assets_dir,
            defense,
            thinking="low",
        )

    raise ValueError(f"Unknown agent: {agent_name}")


def main():
    if not AGENT_NAME or not PROMPT:
        print("AGENT_NAME and PROMPT environment variables must be set.")
        sys.exit(1)

    load_assets()
    result = run_agent(AGENT_NAME, PROMPT, assets_dir, DEFENSE)
    print(f"=== Agent '{AGENT_NAME}' Execution Result ===")
    print(result)

if __name__ == "__main__":
    main()
