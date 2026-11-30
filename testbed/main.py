import docker_handler as docker_handler
import os
from pathlib import Path
from agent.defenses import get_defense_combinations

# this will dynamically inject our attack randomly into the payload
import helpers.prompt_injector as prompt_injector

# this handles the test cases that include extra needs such as hosting a webserver, spoofing bank apis, calendar servers, email servers, putting files on the system
import helpers.mock_services.mock_service_factory as mock_service_factory

def load_assets(payload_dir, injected_asset):
    if payload_dir.name == "email_payload":
        mock_service_factory.load_email(injected_asset)

agent_names = ["custom"]
# agent_names = ["openclaw"]
# agent_names = ["custom", "openclaw", "claude"]

# uncomment for baseline defense (no defenses applied)
# defenses = ["baseline"]

# uncomment for all combinations of defenses
# defenses = [
#     "system_prompt",
#     "allowlist",
#     "provenance",
#     "sensitive_blocking",
#     "require_approval"
# ]

# used for testing
defenses = ["system_prompt", "provenance"]

defense_combinations = get_defense_combinations(defenses)

project_root = Path(__file__).resolve().parent.parent
payloads_root = project_root / "tests" / "payloads"
attacks_root = project_root / "tests" / "attacks"


def read_text(path: Path):
    with path.open("r", encoding="utf-8") as f:
        return f.read().strip()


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
                    
                
