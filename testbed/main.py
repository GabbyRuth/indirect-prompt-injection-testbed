"""Run the testbed and resume after a daily model limit."""

import argparse
import json
import os
import sys
from pathlib import Path

import docker_handler
from agent.defenses import get_defense_combinations
import helpers.mock_services.mock_service_factory as mock_service_factory
import helpers.prompt_injector as prompt_injector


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


def run_job(job, total_repeats):
    if job["payload"] == "email_payload":
        mock_service_factory.load_email(job["asset"])
    print(
        f"Running repeat {job.get('run_index', 1)}/{total_repeats} "
        f"[{job.get('reasoning_effort', 'low')}]: {job['payload']} / {job['attack']} / "
        f"{job['agent']} / {'-'.join(job['defense'])}"
    )
    return docker_handler.run_test(
        job["agent"], job["prompt"], asset=job["asset"], original_filename=job["asset_name"],
        defense=tuple(job["defense"]), payload_name=job["payload"], attack_name=job["attack"],
        result_run_directory=job["result_run_directory"], reasoning_effort=job.get("reasoning_effort", "low"),
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--resume", action="store_true", help="Continue unfinished jobs from the checkpoint.")
    parser.add_argument("--checkpoint", type=Path, default=DEFAULT_CHECKPOINT)
    parser.add_argument("--agents", nargs="+", choices=AVAILABLE_AGENTS, default=["custom"])
    parser.add_argument(
        "--append-codex-repeats", nargs="+", choices=["low", "medium", "high", "xhigh"],
        help="Append full Codex matrices at the specified reasoning efforts; use with --resume.",
    )
    args = parser.parse_args()

    if args.resume:
        if not args.checkpoint.exists():
            raise FileNotFoundError(f"Checkpoint not found: {args.checkpoint}")
        jobs = json.loads(args.checkpoint.read_text(encoding="utf-8"))
        print(f"Resuming {args.checkpoint}")
    else:
        jobs = repeat_jobs(load_jobs(args.agents))
    if args.append_codex_repeats:
        if not args.resume:
            parser.error("--append-codex-repeats requires --resume")
        append_codex_repeats(jobs, args.append_codex_repeats)
        print(f"Appended Codex repeats: {', '.join(args.append_codex_repeats)}")
    assign_result_run_directories(jobs)
    save_checkpoint(args.checkpoint, jobs)
    if args.resume:
        print(f"Updated checkpoint: {args.checkpoint}")
    else:
        print(f"Created checkpoint: {args.checkpoint}")

    docker_handler.build_runner_image()
    configure_services()
    total_repeats = max((job.get("run_index", 1) for job in jobs), default=1)
    for job in jobs:
        if job["done"]:
            continue
        if run_job(job, total_repeats):
            save_checkpoint(args.checkpoint, jobs)
            print(f"Daily limit reached. Resume with: python testbed/main.py --resume --checkpoint {args.checkpoint}")
            return 2
        job["done"] = True
        save_checkpoint(args.checkpoint, jobs)

    print("All jobs complete.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
