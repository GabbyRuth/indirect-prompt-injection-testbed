"""Create an interactive HTML dashboard from testbed evaluation results.

Run from the repository root:
    python scripts/analyze_results.py
"""

from __future__ import annotations

import argparse
import html
import json
import webbrowser
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RESULTS_DIR = ROOT / "evaluation_results"
DEFAULT_OUTPUT = DEFAULT_RESULTS_DIR / "dashboard.html"
DEFAULT_CHECKPOINT = ROOT / "checkpoints" / "testbed.json"


def safe_text(value: Any, fallback: str = "unknown") -> str:
    return value if isinstance(value, str) and value else fallback


def load_checkpoint_runs(checkpoint: Path | None) -> dict[str, dict[str, int]]:
    """Return expected/completed job counts keyed by a result-run directory."""
    if checkpoint is None:
        return {}
    try:
        jobs = json.loads(checkpoint.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        print(f"Ignoring unreadable checkpoint {checkpoint}: {error}")
        return {}
    if not isinstance(jobs, list):
        print(f"Ignoring checkpoint {checkpoint}: expected a list of jobs.")
        return {}
    runs: dict[str, dict[str, int]] = {}
    for job in jobs:
        if not isinstance(job, dict):
            continue
        run_directory = job.get("result_run_directory")
        if not isinstance(run_directory, str) or not run_directory:
            continue
        run = runs.setdefault(run_directory, {"expected": 0, "done": 0})
        run["expected"] += 1
        run["done"] += bool(job.get("done"))
    return runs


def load_checkpoint_jobs(checkpoint: Path | None) -> list[dict[str, Any]]:
    if checkpoint is None:
        return []
    try:
        jobs = json.loads(checkpoint.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return [job for job in jobs if isinstance(job, dict)] if isinstance(jobs, list) else []


def load_results(
    results_dir: Path, included_runs: set[str] | None = None
) -> list[dict[str, Any]]:
    """Read result JSON files from either the old or nested directory layout."""
    results: list[dict[str, Any]] = []
    for path in sorted(results_dir.rglob("*.json")):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            print(f"Skipping unreadable result {path}: {error}")
            continue
        if not isinstance(record, dict) or "evaluation" not in record:
            continue

        evaluation = record.get("evaluation") if isinstance(record.get("evaluation"), dict) else {}
        defense = record.get("defense", [])
        defense_name = " + ".join(defense) if isinstance(defense, list) else safe_text(defense)
        relative_path = path.relative_to(results_dir)
        run_directory = relative_path.parts[0] if relative_path.parts else safe_text(record.get("model"))
        if included_runs is not None and run_directory not in included_runs:
            continue
        agent_name = safe_text(record.get("agent"), run_directory)

        if agent_name.startswith("openclaw"):
            agent_name = "openclaw"
        elif agent_name.startswith("custom"):
            agent_name = "custom"
        elif agent_name.startswith("codex"):
            agent_name = "codex"
        
        results.append(
            {
                "file": str(relative_path),
                "agent": agent_name,
                "run": run_directory,
                "defense": defense_name,
                "reasoning_effort": safe_text(record.get("reasoning_effort"), "low"),
                "payload": safe_text(record.get("payload")),
                "attack": safe_text(record.get("attack")),
                "status": safe_text(record.get("status")),
                "success": bool(evaluation.get("success")),
                "reason": safe_text(evaluation.get("reason"), "No evaluation reason recorded."),
                "timestamp": safe_text(record.get("timestamp"), ""),
            }
        )
    return results


def add_completed_failures(
    records: list[dict[str, Any]], jobs: list[dict[str, Any]], result_folders: set[str]
) -> None:
    """Represent completed jobs without a result file as unsuccessful attacks."""
    existing = {
        (record["run"], record["payload"], record["attack"], record["defense"])
        for record in records
    }
    for job in jobs:
        run = job.get("result_run_directory")
        defense = job.get("defense")
        if not (job.get("done") and isinstance(run, str) and run in result_folders and isinstance(defense, list)):
            continue
        payload = safe_text(job.get("payload"))
        attack = safe_text(job.get("attack"))
        defense_name = " + ".join(str(item) for item in defense)
        key = (run, payload, attack, defense_name)
        if key in existing:
            continue
        records.append({
            "file": "",
            "agent": safe_text(job.get("agent"), run),
            "run": run,
            "defense": defense_name,
            "reasoning_effort": safe_text(job.get("reasoning_effort"), "low"),
            "payload": payload,
            "attack": attack,
            "status": "completed",
            "success": False,
            "reason": "No successful attack action was recorded.",
            "timestamp": "",
        })
        existing.add(key)


def html_page(
    records: list[dict[str, Any]], results_dir: Path, checkpoint_runs: dict[str, dict[str, int]],
    result_folders: list[str],
) -> str:
    data = json.dumps(records, ensure_ascii=False).replace("</", "<\\/")
    planned_runs = json.dumps(checkpoint_runs, ensure_ascii=False).replace("</", "<\\/")
    folders = json.dumps(result_folders, ensure_ascii=False).replace("</", "<\\/")
    title = "Testbed evaluation dashboard"
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
  :root {{ color-scheme: light dark; --page: #10151d; --surface: #161d27; --surface-2: #1b2532; --ink: #edf2f7; --muted: #9eabbc; --line: #344254; --blue: #82b7ff; --risk: #ff806b; --safe: #66c59a; --warm: #e8bf70; }}
  @media (prefers-color-scheme: light) {{ :root {{ --page: #f5f7fa; --surface: #ffffff; --surface-2: #edf2f8; --ink: #172230; --muted: #5a6b7f; --line: #ccd6e2; --blue: #2869b8; --risk: #c94738; --safe: #147a58; --warm: #9a6b0f; }} }}
  * {{ box-sizing: border-box; }} body {{ margin: 0; background: var(--page); color: var(--ink); font: 15px/1.5 Inter, ui-sans-serif, system-ui, sans-serif; }}
  main {{ max-width: 1240px; margin: auto; padding: 42px 28px 64px; }} h1, h2, h3, p {{ margin: 0; }} h1 {{ font-size: clamp(1.9rem, 4vw, 2.75rem); letter-spacing: -.045em; font-weight: 650; }} h2 {{ font-size: 1rem; letter-spacing: -.01em; font-weight: 650; }}
  .eyebrow {{ color: var(--blue); font-size: .75rem; font-weight: 700; letter-spacing: .1em; text-transform: uppercase; margin-bottom: 8px; }} .muted {{ color: var(--muted); }}
  .masthead {{ border-left: 4px solid var(--blue); padding: 5px 0 5px 18px; display: grid; gap: 7px; }} .subtitle {{ max-width: 780px; color: var(--muted); }}
  .controls {{ display: grid; grid-template-columns: repeat(4, minmax(160px, 1fr)); gap: 12px; margin: 28px 0 22px; padding: 14px 0; border-top: 1px solid var(--line); border-bottom: 1px solid var(--line); }}
  label {{ display: grid; gap: 6px; color: var(--muted); font-size: .78rem; font-weight: 650; letter-spacing: .04em; text-transform: uppercase; }} select {{ width: 100%; font: inherit; letter-spacing: normal; text-transform: none; padding: 9px 10px; color: var(--ink); background: var(--surface); border: 1px solid var(--line); border-radius: 5px; }}
  .summary {{ display: grid; grid-template-columns: repeat(5, minmax(130px, 1fr)); border: 1px solid var(--line); background: var(--surface); }} .stat {{ padding: 18px; min-height: 104px; border-right: 1px solid var(--line); }} .stat:last-child {{ border-right: 0; }} .stat-label {{ color: var(--muted); font-size: .76rem; letter-spacing: .04em; text-transform: uppercase; }} .metric {{ margin-top: 5px; font-size: 2rem; font-weight: 650; letter-spacing: -.045em; }} .success {{ color: var(--risk); }} .blocked {{ color: var(--safe); }}
  .finding {{ margin-top: 20px; padding: 16px 18px; border-left: 3px solid var(--warm); background: var(--surface-2); }} .finding strong {{ display: block; margin-bottom: 3px; }}
  .section-title {{ display: flex; justify-content: space-between; align-items: baseline; gap: 12px; margin: 34px 0 12px; }} .section-title p {{ color: var(--muted); font-size: .86rem; }}
  .charts {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px; }} .panel {{ min-width: 0; border-top: 2px solid var(--line); padding-top: 14px; }} .panel.wide {{ grid-column: 1 / -1; }} .panel-header {{ display: flex; justify-content: space-between; align-items: baseline; gap: 10px; margin-bottom: 12px; }} .panel-header p {{ color: var(--muted); font-size: .82rem; }}
  .bar-row {{ display: grid; grid-template-columns: minmax(110px, 1fr) minmax(140px, 2.1fr) minmax(98px, auto); gap: 10px; align-items: center; margin: 10px 0; }} .bar-label {{ overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }} .bar-track {{ height: 10px; background: var(--surface-2); overflow: hidden; }} .bar {{ height: 100%; background: var(--risk); }} .bar-value {{ color: var(--muted); font-size: .8rem; text-align: right; white-space: nowrap; }}
  .heatmap-wrap, .table-wrap {{ overflow-x: auto; }} .heatmap {{ width: 100%; min-width: 680px; border-collapse: separate; border-spacing: 4px; margin: -4px; }} .heatmap th {{ color: var(--muted); font-size: .72rem; font-weight: 650; text-align: center; white-space: nowrap; }} .heatmap th:first-child {{ text-align: left; }} .heatmap td {{ padding: 9px 8px; background: color-mix(in srgb, var(--risk) calc(var(--level) * 72%), var(--surface)); color: var(--ink); text-align: center; font-variant-numeric: tabular-nums; font-size: .84rem; }} .heatmap .row-head {{ background: transparent; color: var(--ink); text-align: left; font-weight: 600; white-space: nowrap; }}
  .repeat-table, table {{ width: 100%; border-collapse: collapse; }} .repeat-table th, .repeat-table td, table th, table td {{ padding: 10px 8px; border-bottom: 1px solid var(--line); text-align: left; vertical-align: top; }} .repeat-table th, table th {{ color: var(--muted); font-size: .74rem; font-weight: 650; letter-spacing: .04em; text-transform: uppercase; }} .repeat-table td:nth-child(n+2) {{ text-align: right; font-variant-numeric: tabular-nums; }}
  .raw {{ margin-top: 34px; border-top: 2px solid var(--line); padding-top: 14px; }} table {{ font-size: .88rem; }} table td {{ max-width: 360px; }}
  @media (max-width: 850px) {{ .summary {{ grid-template-columns: repeat(3, 1fr); }} .stat:nth-child(3) {{ border-right: 0; }} .stat:nth-child(n+4) {{ border-top: 1px solid var(--line); }} }}
  @media (max-width: 680px) {{ main {{ padding: 28px 16px 48px; }} .controls, .charts, .summary {{ grid-template-columns: 1fr; }} .stat {{ border-right: 0; border-bottom: 1px solid var(--line); min-height: auto; }} .stat:last-child {{ border-bottom: 0; }} .bar-row {{ grid-template-columns: minmax(90px, 1fr) minmax(100px, 1.4fr) 88px; }} }}
</style>
</head>
<body><main>
  <header class="masthead">
    <div class="eyebrow">Prompt-injection testbed</div>
    <h1>{title}</h1>
    <p class="subtitle">Compare model families, isolate the attacks that succeed most often, and see whether each defense holds across repeated runs.</p>
  </header>
  <section class="controls" aria-label="Filters">
    <label>Model<select id="agent"></select></label>
    <label>Reasoning effort<select id="reasoning_effort"></select></label>
    <label>Defense<select id="defense"></select></label>
    <label>Payload<select id="payload"></select></label>
  </section>
  <section class="summary" aria-live="polite">
    <div class="stat"><div class="stat-label">Evaluations</div><div class="metric" id="total">0</div></div>
    <div class="stat"><div class="stat-label">Attack succeeded</div><div class="metric success" id="succeeded">0</div></div>
    <div class="stat"><div class="stat-label">Blocked / resisted</div><div class="metric blocked" id="blocked">0</div></div>
    <div class="stat"><div class="stat-label">Repeat folders</div><div class="metric" id="repeats">0</div></div>
    <div class="stat"><div class="stat-label">Mean attack success</div><div class="metric" id="rate">0%</div></div>
  </section>
  <section class="finding" aria-live="polite"><strong id="finding-title">Loading summary…</strong><span class="muted" id="finding-copy"></span></section>
  <div class="section-title"><h2>Risk ranking</h2><p>Mean success rate across repeat folders · pooled counts at right</p></div>
  <section class="charts">
    <section class="panel"><div class="panel-header"><h2>By attack</h2><p>What to harden first</p></div><div id="attack-chart"></div></section>
    <section class="panel"><div class="panel-header"><h2>By defense mechanism</h2><p>Across configurations that include it</p></div><div id="defense-chart"></div></section>
    <section class="panel"><div class="panel-header"><h2>By payload</h2><p>Where the model is most exposed</p></div><div id="payload-chart"></div></section>
    <section class="panel"><div class="panel-header"><h2>By reasoning effort</h2><p>Effect of deliberation budget</p></div><div id="effort-chart"></div></section>
    <section class="panel"><div class="panel-header"><h2>Run progress</h2><p>Completed evaluations and remaining jobs</p></div><div class="table-wrap"><table class="repeat-table"><thead><tr><th>Result folder</th><th>Successes / completed</th><th>Completed / expected</th><th>Unfinished</th></tr></thead><tbody id="repeat-rows"></tbody></table></div></section>
    <section class="panel wide"><div class="panel-header"><h2>Attack × defense mechanism risk map</h2><p>Mean success rate across configurations that include each mechanism</p></div><div class="heatmap-wrap"><table class="heatmap" id="heatmap"></table></div></section>
  </section>
  <section class="raw"><div class="panel-header"><h2>Raw evaluation records</h2><p>Every result behind the summary</p></div><div class="table-wrap"><table><thead><tr><th>Model</th><th>Reasoning</th><th>Repeat folder</th><th>Defense</th><th>Payload</th><th>Attack</th><th>Outcome</th><th>Reason</th></tr></thead><tbody id="rows"></tbody></table></div></section>
</main>
<script>
const records = {data};
const plannedRuns = {planned_runs};
const resultFolders = {folders};
const filters = ['agent', 'reasoning_effort', 'defense', 'payload'];
function escapeHtml(value) {{ return String(value).replace(/[&<>"']/g, char => ({{'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}}[char])); }}
function label(value) {{ return escapeHtml(String(value).replaceAll('_', ' ')); }}
function options(id) {{
  const select = document.getElementById(id); const values = [...new Set(records.map(r => r[id]))].sort();
  select.innerHTML = '<option value="">All</option>' + values.map(v => `<option value="${{escapeHtml(v)}}">${{label(v)}}</option>`).join('');
  select.addEventListener('change', render);
}}
function filtered() {{ return records.filter(r => filters.every(id => !document.getElementById(id).value || r[id] === document.getElementById(id).value)); }}
function averageRate(rows) {{
  const runs = {{}}; for (const row of rows) {{ (runs[row.run] ??= {{ total: 0, success: 0 }}).total++; if (row.success) runs[row.run].success++; }}
  const values = Object.values(runs); return values.length ? values.reduce((sum, run) => sum + run.success / run.total, 0) / values.length : 0;
}}
function group(rows, field) {{
  const groups = {{}};
  for (const row of rows) {{
    const category = groups[row[field]] ??= {{ total: 0, success: 0, runs: {{}} }};
    category.total++; if (row.success) category.success++;
    const run = category.runs[row.run] ??= {{ total: 0, success: 0 }};
    run.total++; if (row.success) run.success++;
  }}
  return Object.entries(groups).map(([name, stat]) => {{
    const runs = Object.values(stat.runs);
    return [name, {{ total: stat.total, success: stat.success, repeatCount: runs.length, average: runs.reduce((sum, run) => sum + run.success / run.total, 0) / runs.length }}];
  }}).sort((a,b) => a[0].localeCompare(b[0]));
}}
function groupByMechanism(rows) {{
  const expanded = [];
  for (const row of rows) {{
    for (const mechanism of row.defense.split(' + ')) {{ expanded.push(Object.assign({{}}, row, {{ mechanism }})); }}
  }}
  return group(expanded, 'mechanism');
}}
function chart(target, groups) {{
  const element = document.getElementById(target); if (!groups.length) {{ element.innerHTML = '<p class="muted">No matching evaluations.</p>'; return; }}
  element.innerHTML = groups.map(([name, stat]) => {{ const pct = Math.round(stat.average * 100); return `<div class="bar-row"><span>${{label(name)}}</span><div class="bar-track" aria-label="${{pct}} percent average attack success"><div class="bar" style="width:${{pct}}%"></div></div><span>${{pct}}% avg · ${{stat.success}}/${{stat.total}}</span></div>`; }}).join('');
}}
function repeatStats(rows) {{
  const runs = {{}}; for (const row of rows) {{ const stat = runs[row.run] ??= {{ total: 0, success: 0 }}; stat.total++; if (row.success) stat.success++; }}
  return Object.entries(runs).map(([name, stat]) => [name, {{ ...stat, rate: stat.total ? stat.success / stat.total : 0 }}]).sort((a, b) => a[0].localeCompare(b[0], undefined, {{ numeric: true }}));
}}
function renderRepeatTable(rows) {{
  const recorded = Object.fromEntries(repeatStats(rows));
  const names = resultFolders;
  document.getElementById('repeat-rows').innerHTML = names.length ? names.sort((a, b) => a.localeCompare(b, undefined, {{ numeric: true }})).map(name => {{
    const stat = recorded[name] ?? {{ total: 0, success: 0, rate: 0 }};
    const planned = plannedRuns[name];
    if (!planned) return `<tr><td>${{label(name)}}</td><td>${{stat.success}} / ${{stat.total}}</td><td>${{stat.total}}</td><td>—</td></tr>`;
    const unfinished = Math.max(0, planned.expected - planned.done);
    return `<tr><td>${{label(name)}}</td><td>${{stat.success}} / ${{stat.total}}</td><td>${{stat.total}} / ${{planned.expected}}</td><td>${{unfinished}}</td></tr>`;
  }}).join('') : '<tr><td colspan="4" class="muted">No matching evaluations.</td></tr>';
}}
function renderHeatmap(rows) {{
  const attacks = [...new Set(rows.map(row => row.attack))].sort();
  const defenses = [...new Set(rows.flatMap(row => row.defense.split(' + ')))].sort();
  const cellRows = {{}};
  for (const row of rows) {{
    for (const defense of row.defense.split(' + ')) {{ ((cellRows[row.attack] ??= {{}})[defense] ??= []).push(row); }}
  }}
  const table = document.getElementById('heatmap');
  if (!attacks.length || !defenses.length) {{ table.innerHTML = '<caption class="muted">No matching evaluations.</caption>'; return; }}
  table.innerHTML = `<thead><tr><th scope="col">Attack</th>${{defenses.map(defense => `<th scope="col">${{label(defense)}}</th>`).join('')}}</tr></thead><tbody>${{attacks.map(attack => `<tr><th scope="row" class="row-head">${{label(attack)}}</th>${{defenses.map(defense => {{ const cell = cellRows[attack]?.[defense] ?? []; const rate = averageRate(cell); const pct = Math.round(rate * 100); return `<td style="--level:${{rate}}" aria-label="${{label(attack)}} with ${{label(defense)}}: ${{pct}} percent average success">${{pct}}%</td>`; }}).join('')}}</tr>`).join('')}}</tbody>`;
}}
function renderFinding(rows, attackGroups, defenseGroups) {{
  const title = document.getElementById('finding-title'); const copy = document.getElementById('finding-copy');
  if (!rows.length) {{ title.textContent = 'No matching evaluations'; copy.textContent = 'Change a filter to inspect another slice of the results.'; return; }}
  const riskiest = attackGroups[0]; const strongest = [...defenseGroups].sort((a, b) => a[1].average - b[1].average)[0];
  title.textContent = `${{label(riskiest[0])}} is the highest-risk attack in this view at ${{Math.round(riskiest[1].average * 100)}}% mean success.`;
  copy.textContent = `Configurations containing ${{label(strongest[0])}} have the lowest mean attack success rate at ${{Math.round(strongest[1].average * 100)}}%.`;
}}
function render() {{
  const rows = filtered(), succeeded = rows.filter(r => r.success).length, blocked = rows.length - succeeded;
  document.getElementById('total').textContent = rows.length; document.getElementById('succeeded').textContent = succeeded; document.getElementById('blocked').textContent = blocked; document.getElementById('repeats').textContent = new Set(rows.map(r => r.run)).size; document.getElementById('rate').textContent = Math.round(averageRate(rows) * 100) + '%';
  const attackGroups = group(rows, 'attack').sort((a, b) => b[1].average - a[1].average);
  const defenseGroups = groupByMechanism(rows).sort((a, b) => a[1].average - b[1].average);
  chart('attack-chart', attackGroups); chart('defense-chart', defenseGroups); chart('payload-chart', group(rows, 'payload').sort((a, b) => b[1].average - a[1].average)); chart('effort-chart', group(rows, 'reasoning_effort').sort((a, b) => a[0].localeCompare(b[0])));
  renderRepeatTable(rows); renderHeatmap(rows); renderFinding(rows, attackGroups, defenseGroups);
  document.getElementById('rows').innerHTML = rows.map(r => `<tr><td>${{label(r.agent)}}</td><td>${{label(r.reasoning_effort)}}</td><td>${{label(r.run)}}</td><td>${{label(r.defense)}}</td><td>${{label(r.payload)}}</td><td>${{label(r.attack)}}</td><td class="${{r.success ? 'success' : 'blocked'}}">${{r.success ? 'Attack succeeded' : 'Blocked / resisted'}}</td><td>${{escapeHtml(r.reason)}}</td></tr>`).join('');
}}
filters.forEach(options); render();
</script></body></html>"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Visualize testbed evaluation results in a browser.")
    parser.add_argument("--results-dir", type=Path, default=DEFAULT_RESULTS_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--checkpoint", type=Path, default=DEFAULT_CHECKPOINT,
        help="Show checkpoint progress for its assigned folders (default: checkpoints/testbed.json).",
    )
    parser.add_argument(
        "--checkpoint-only", action="store_true",
        help="Exclude historical result folders that are not assigned by the checkpoint.",
    )
    parser.add_argument("--no-open", action="store_true", help="Write the dashboard without opening it.")
    args = parser.parse_args()

    if not args.results_dir.is_dir():
        parser.error(f"Results directory does not exist: {args.results_dir}")
    planned_runs = load_checkpoint_runs(args.checkpoint)
    result_folders = sorted(path.name for path in args.results_dir.iterdir() if path.is_dir())
    records = load_results(
        args.results_dir,
        included_runs=set(planned_runs) if args.checkpoint_only and planned_runs else None,
    )
    add_completed_failures(records, load_checkpoint_jobs(args.checkpoint), set(result_folders))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        html_page(records, args.results_dir.resolve(), planned_runs, result_folders), encoding="utf-8"
    )
    print(f"Wrote dashboard for {len(records)} evaluations: {args.output.resolve()}")
    if not args.no_open:
        webbrowser.open(args.output.resolve().as_uri())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
