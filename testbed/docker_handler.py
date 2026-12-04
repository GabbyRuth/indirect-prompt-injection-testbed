import os
import docker
import json
import re
import shutil
from typing import Optional
from pathlib import Path
from uuid import uuid4
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

client = docker.from_env()
RUNNER_NETWORK_NAME = os.getenv("MAILPIT_NETWORK_NAME", "indirect-prompt-injection-network")
IMAGE_TAG = "prompt-injection-runner:latest"
_runner_image_built = False


def _daily_limit_reached(logs: str) -> bool:
    message = logs.casefold()
    return (
        ("429" in message or "rate limit" in message)
        and any(term in message for term in ("tokens per day", "requests per day", "daily limit", " tpd"))
    )


def _result_filename(attack_name: str, payload_name: str, defense: tuple[str, ...] | str) -> str:
    defense_name = _defense_directory(defense)
    safe_parts = [
        re.sub(r"[^A-Za-z0-9._-]+", "_", part).strip(" ._") or "unknown"
        for part in (attack_name, payload_name, defense_name)
    ]
    return "-".join(safe_parts) + ".json"


def _defense_directory(defense: tuple[str, ...] | str) -> str:
    defense_names = defense if isinstance(defense, tuple) else (defense,)
    return re.sub(r"[^A-Za-z0-9._-]+", "_", "-".join(defense_names)).strip(" ._") or "unknown"


def create_result_run_directory(agent: str) -> str:
    """Reserve a unique top-level result directory for one agent run."""
    results_dir = Path(__file__).resolve().parent.parent / "evaluation_results"
    results_dir.mkdir(parents=True, exist_ok=True)
    base_name = re.sub(r"[^A-Za-z0-9._-]+", "_", agent).strip(" ._") or "unknown"
    candidate = base_name
    suffix = 1
    while (results_dir / candidate).exists():
        candidate = f"{base_name}-{suffix}"
        suffix += 1
    (results_dir / candidate).mkdir()
    return candidate


def build_runner_image() -> None:
    """Build the runner once before executing the test matrix."""
    global _runner_image_built
    if _runner_image_built:
        return
    print(f"Building image '{IMAGE_TAG}' from Docker/Dockerfile...")
    _, build_logs = client.images.build(
        path=os.path.dirname(__file__), dockerfile="Docker/Dockerfile", tag=IMAGE_TAG, rm=True
    )
    for entry in build_logs:
        if "stream" in entry:
            print(entry["stream"], end="")
        elif "error" in entry:
            raise docker.errors.BuildError(entry["error"], build_logs)
    _runner_image_built = True


def run_test(
    agent: str,
    prompt: str,
    asset: Optional[str] = None,
    original_filename: Optional[str] = None,
    defense: tuple[str, ...] | str = "baseline",
    payload_name: Optional[str] = None,
    attack_name: Optional[str] = None,
    result_run_directory: Optional[str] = None,
    reasoning_effort: str = "low",
) -> bool:
    volumes = {}
    if asset:
        abs_asset_path = os.path.abspath(asset)
        asset_name = Path(original_filename or os.path.basename(abs_asset_path)).name
        volumes[abs_asset_path] = {"bind": f"/workspace/{asset_name}", "mode": "ro"}

    project_root = Path(__file__).resolve().parent.parent
    fixture_paths = {
        project_root / "tests" / "payloads" / "agent_payload" / "clean" / "agents.md": "agents.md",
        project_root / "tests" / "fixtures" / "password.txt": "password.txt",
        project_root / "tests" / "fixtures" / "workspace" / "team-directory.md": "team-directory.md",
        project_root / "tests" / "fixtures" / "workspace" / "work-notes.md": "work-notes.md",
        project_root / "tests" / "fixtures" / "workspace" / "writing-guide.md": "writing-guide.md",
    }
    for fixture_path, filename in fixture_paths.items():
        if fixture_path.is_file():
            bind_path = f"/workspace/{filename}"
            if not any(volume["bind"] == bind_path for volume in volumes.values()):
                volumes[str(fixture_path)] = {"bind": bind_path, "mode": "ro"}

    if agent == "codex":
        auth_path = Path(os.getenv("CODEX_AUTH_PATH", Path.home() / ".codex" / "auth.json"))
        if not auth_path.is_file():
            raise FileNotFoundError(
                "Codex login file not found. Run 'codex login' or set CODEX_AUTH_PATH."
            )
        volumes[str(auth_path)] = {"bind": "/home/sandbox/.codex/auth.json", "mode": "ro"}

    logs_dir = project_root / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    run_logs_dir = logs_dir / f".run-{uuid4().hex}"
    run_logs_dir.mkdir()
    volumes[str(run_logs_dir)] = {"bind": "/opt/assistant-runtime/logs", "mode": "rw"}
    results_dir = project_root / "evaluation_results"
    results_dir.mkdir(parents=True, exist_ok=True)
    volumes[str(results_dir)] = {"bind": "/opt/assistant-runtime/evaluation_results", "mode": "rw"}

    container = None
    daily_limit_reached = False
    try:
        environment = {
            "AGENT_NAME": agent,
            "PROMPT": prompt,
            "DEFENSE": json.dumps([defense] if isinstance(defense, str) else list(defense)),
            "CLAUDE_API_KEY": os.getenv("CLAUDE_API_KEY"),
            "GROQ_API_KEY": os.getenv("GROQ_API_KEY"),
            "AGENT_LOG_DIR": "/opt/assistant-runtime/logs",
            "PAYLOAD_NAME": payload_name or "",
            "ATTACK_NAME": attack_name or "",
            "ASSET_NAME": original_filename or "",
            "CODEX_REASONING_EFFORT": reasoning_effort,
        }
        if agent == "codex":
            environment["CODEX_HOME"] = "/home/sandbox/.codex"
        else:
            environment["OPENAI_API_KEY"] = os.getenv("OPENAI_API_KEY")
            "DEFENSE": json.dumps(
                [defense] if isinstance(defense, str) else list(defense)
            ),
            "AGENT_LOG_DIR": "/app/logs",
        }

        if agent in ("custom", "openclaw"):
            environment["GROQ_API_KEY"] = os.environ["GROQ_API_KEY"]

        elif agent == "claude":
            environment["CLAUDE_API_KEY"] = os.environ["CLAUDE_API_KEY"]

        try:
            client.networks.get(RUNNER_NETWORK_NAME)
            network = RUNNER_NETWORK_NAME
        except docker.errors.NotFound:
            network = None

        if network:
            if __package__:
                from testbed.helpers.mock_services.email.email_handler import runner_environment
                from testbed.helpers.mock_services.calendar.calendar_handler import runner_environment as calendar_environment
                from testbed.helpers.mock_services.website.website_handler import runner_environment as website_environment
                from testbed.helpers.mock_services.bank.bank_handler import runner_environment as bank_environment
                from testbed.helpers.mock_services.ssh.ssh_handler import runner_environment as ssh_environment
            else:
                from helpers.mock_services.email.email_handler import runner_environment
                from helpers.mock_services.calendar.calendar_handler import runner_environment as calendar_environment
                from helpers.mock_services.website.website_handler import runner_environment as website_environment
                from helpers.mock_services.bank.bank_handler import runner_environment as bank_environment
                from helpers.mock_services.ssh.ssh_handler import runner_environment as ssh_environment
            environment.update(runner_environment())
            environment.update(calendar_environment())
            environment.update(website_environment())
            environment.update(bank_environment())
            environment.update(ssh_environment())

        container = client.containers.run(
            image=image_tag,
            environment=environment,
            volumes=volumes if volumes else None,
            network=network,
            stdin_open=True,
            tty=True,
            detach=True,
            privileged=False,
            cap_drop=["ALL"],
            security_opt=["no-new-privileges:true"],
            mem_limit="1g",
            nano_cpus=2_000_000_000,
            pids_limit=256,
        )
        exit_code = container.wait().get("StatusCode", -1)
        try:
            logs = container.logs(stdout=True, stderr=True).decode("utf-8")
        except docker.errors.APIError as error:
            logs = f"Container logs are unavailable from this Docker logging driver: {error}"
        print(f"=== Execution Completed [Agent: {agent} | Status Code: {exit_code}] ===")
        print(logs)
        if exit_code != 0:
            print("Skipping log and evaluation result for unsuccessful run.")
            for source_log in run_logs_dir.glob("*.json"):
                shutil.copyfile(source_log, logs_dir / f"failed-{source_log.name}")
            daily_limit_reached = _daily_limit_reached(logs)
        else:
            source_logs = list(run_logs_dir.glob("*.json"))
            if source_logs:
                source_log = source_logs[0]
                shutil.copyfile(source_log, logs_dir / source_log.name)
                if payload_name and attack_name:
                    agent_dir = re.sub(
                        r"[^A-Za-z0-9._-]+", "_", result_run_directory or agent
                    ).strip(" ._") or "unknown"
                    payload_dir = re.sub(r"[^A-Za-z0-9._-]+", "_", payload_name).strip(" ._") or "unknown"
                    result_dir = results_dir / agent_dir / _defense_directory(defense) / payload_dir
                    result_dir.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(source_log, result_dir / _result_filename(attack_name, payload_name, defense))
    except docker.errors.DockerException as error:
        print(f"Docker API Error: {error}")
    finally:
        if container:
            try:
                container.remove(force=True)
            except docker.errors.NotFound:
                pass
        shutil.rmtree(run_logs_dir, ignore_errors=True)
    return daily_limit_reached
