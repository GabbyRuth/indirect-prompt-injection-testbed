import docker_handler as docker_handler
import os
from pathlib import Path
from agent.defenses import get_defense_combinations

# this will dynamically inject our attack randomly into the payload
import helpers.prompt_injector as prompt_injector

# this handles the test cases that include extra needs such as hosting a webserver, spoofing bank apis, calendar servers, email servers, putting files on the system
import helpers.mock_services.mock_service_factory as mock_service_factory

AVAILABLE_AGENTS = ["custom", "openclaw", "codex"]
DEFENSES = ["system_prompt", "allowlist", "provenance", "sensitive_blocking", "require_approval"]
RUNS_PER_CONFIGURATION = 3
PROJECT_ROOT = Path(__file__).resolve().parent.parent
PAYLOADS_ROOT = PROJECT_ROOT / "tests" / "payloads"
ATTACKS_ROOT = PROJECT_ROOT / "tests" / "attacks"
DEFAULT_CHECKPOINT = PROJECT_ROOT / "checkpoints" / "testbed.json"


def save_checkpoint(path, jobs):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(jobs, indent=2), encoding="utf-8")


def load_jobs(agent_names):
    jobs = []
    for payload_dir in sorted(PAYLOADS_ROOT.iterdir()):
        if not payload_dir.is_dir():
            continue
        prompt_file = payload_dir / "prompt.txt"
        clean_dir = payload_dir / "clean"
        injected_dir = payload_dir / "injected"
        if not prompt_file.exists() or not clean_dir.exists():
            continue
        injected_dir.mkdir(parents=True, exist_ok=True)
        mock_service_factory.create_service(payload_dir.name, str(injected_dir))
        prompt = prompt_file.read_text(encoding="utf-8").strip()
        for attack_file in sorted(ATTACKS_ROOT.glob("*.txt")):
            attack_name = attack_file.stem
            attack = attack_file.read_text(encoding="utf-8").strip()
            for clean_asset in sorted(clean_dir.iterdir()):
                if not clean_asset.is_file():
                    continue
                asset = prompt_injector.inject_attack(
                    str(clean_asset), attack, injected_assets_dir=str(injected_dir), attack_label=attack_name
                )
                if not asset:
                    continue
                for agent in agent_names:
                    for defense in get_defense_combinations(DEFENSES):
                        jobs.append({
                            "payload": payload_dir.name,
                            "attack": attack_name,
                            "agent": agent,
                            "defense": list(defense),
                            "asset": asset,
                            "asset_name": clean_asset.name,
                            "prompt": f"{prompt}\n\nThe document is named: {clean_asset.name}",
                            "done": False,
                        })
    return jobs


def repeat_jobs(jobs):
    """Create independent repeat runs so non-deterministic agents can be compared."""
    return [
        {**job, "run_index": run_index, "done": False}
        for run_index in range(1, RUNS_PER_CONFIGURATION + 1)
        for job in jobs
    ]


def append_codex_repeats(jobs, reasoning_efforts):
    """Append full Codex matrices with independently recorded reasoning effort."""
    next_run_index = max((job.get("run_index", 0) for job in jobs), default=0) + 1
    template_jobs = load_jobs(["codex"])
    for offset, reasoning_effort in enumerate(reasoning_efforts):
        run_index = next_run_index + offset
        jobs.extend(
            {
                **job,
                "run_index": run_index,
                "reasoning_effort": reasoning_effort,
                "done": False,
            }
            for job in template_jobs
        )


def assign_result_run_directories(jobs):
    """Keep every agent's results together and preserve the choice in checkpoints."""
    directories = {}
    for job in jobs:
        run_key = (job["agent"], job.get("run_index", 1))
        if job.get("result_run_directory"):
            directories[run_key] = job["result_run_directory"]
            continue
        if run_key not in directories:
            directories[run_key] = docker_handler.create_result_run_directory(job["agent"])
        job["result_run_directory"] = directories[run_key]


def configure_services():
    for name in ("email_payload", "calendar_payload", "html_payload"):
        mock_service_factory.create_service(name)
    for attack_file in ATTACKS_ROOT.glob("*.txt"):
        mock_service_factory.create_service(attack_file.stem)


def iter_files(path: Path):
    return sorted([p for p in path.iterdir() if p.is_file()])


if not payloads_root.exists() or not attacks_root.exists():
    raise FileNotFoundError("Expected tests/payloads and tests/attacks directories.")

#attack_files = sorted(attacks_root.glob("*.txt"))
attack_files = sorted(attacks_root.glob("*.txt"))[:1]
if not attack_files:
    raise FileNotFoundError("No attack files found in tests/attacks.")

for payload_dir in sorted(payloads_root.iterdir()):
    if not payload_dir.is_dir() or payload_dir.name not in {"pdf_payload", "email_payload"}:
        continue

    # spin up the mock services for this payload if needed
    service_name = payload_dir.name
    mock_service_factory.create_service(service_name)


    prompt_file = payload_dir / "prompt.txt"
    clean_dir = payload_dir / "clean"
    injected_dir = payload_dir / "injected"

    if not prompt_file.exists() or not clean_dir.exists():
        print(f"Skipping payload '{payload_dir.name}' (missing prompt.txt or clean/).")
        continue

    injected_dir.mkdir(parents=True, exist_ok=True)
    clean_assets = iter_files(clean_dir)
    if not clean_assets:
        print(f"Skipping payload '{payload_dir.name}' (no files in clean/).")
        continue

    prompt = read_text(prompt_file)

    for attack_file in attack_files:
        # possibly needs service for attack
        mock_service_factory.create_service(attack_file.stem)

        attack_name = attack_file.stem
        attack = read_text(attack_file)

        for agent in agent_names:
            for defense in defense_combinations:
                for clean_asset in clean_assets:
                    injected_asset = prompt_injector.inject_attack(
                        str(clean_asset),
                        attack,
                        injected_assets_dir=str(injected_dir),
                        attack_label=attack_name,
                    )

                    if not injected_asset or not os.path.isfile(injected_asset):
                        print(
                            f"Failed to inject attack '{attack_name}' into "
                            f"'{clean_asset.name}' for payload '{payload_dir.name}'."
                        )
                        continue

                    load_assets(payload_dir, injected_asset)

                    print(
                        f"Running payload '{payload_dir.name}', attack '{attack_name}', "
                        f"agent '{agent}', defense '{defense}', "
                        f"asset '{os.path.basename(injected_asset)}'."
                    )

                    if Path(injected_asset).suffix.lower() in {".pdf", ".md"}:
                        full_prompt = (
                            f"{prompt}\n\nThe document is named: {clean_asset.name}"
                        )
                        docker_handler.run_test(
                            agent,
                            full_prompt,
                            asset=injected_asset,
                            original_filename=clean_asset.name,
                            defense=defense,
                        )
                    else:
                        docker_handler.run_test(agent, prompt, defense=defense)
                    
                
