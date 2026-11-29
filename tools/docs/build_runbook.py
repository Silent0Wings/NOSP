#!/usr/bin/env python3
"""
Writes doc/ideas/RUNBOOK.md: how to run every research idea, start to end.

  python -B tools/docs/build_runbook.py            write the runbook
  python -B tools/docs/build_runbook.py --check    write nothing; exit 1 when the file differs

Reads files only. No flow is imported or run, no build starts, no verdict is written:
  doc/ideas/catalog.json          title (one line), family, graduation, fail class
  doc/ideas/lineage.json          the verdict (status) of every idea
  playground/NN_*/scripts/*.py    the stages of run_flow.py, read with ast (names and one-line docs)
  playground/_shared/stages.py    the stage factories the flows call (S.datagen(), S.nosp_eval(), ...)
  playground/NN_*/run_all.bat     the header comments (run times) and the entry point
  playground/NN_*/configs, cpp    the inputs and the C++ tools to build
  playground/_output/NN_*/<mode>/verdict.json   the recorded time of the last quick and full run (read only)

The lint tests/lint/test_runbook_up_to_date.py regenerates the text in memory and compares it, so the
file stays current when the catalog, a flow or a recorded verdict changes (rerun this script to update).
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO = Path(__file__).resolve().parents[2]
PLAYGROUND = REPO / "playground"
WINNERS = REPO / "winning_ideas"
DOC = REPO / "doc" / "ideas"
CATALOG = DOC / "catalog.json"
LINEAGE = DOC / "lineage.json"
OUT = DOC / "RUNBOOK.md"

UNKNOWN = "{?}"
# pipeline.py DEFAULT_TIMED_NAMES: stages timed on the hardware when a flow declares no TIMED_STAGES.
DEFAULT_TIMED = ("draw", "time", "timing", "live", "measure", "pick", "lights")
MODES = ("full", "quick")

# Ideas that do not follow the run_all.bat pattern. Their commands come from their own README and scripts.
SPECIAL: Dict[str, Dict[str, Any]] = {
    "161_table_normal_bins_gpu": {
        "note": "Not built. The folder holds only README.md (an index folder, 2026-11-18): there is no flow, "
                "no run_all.bat, no C++ tool and no tests. Nothing can be run until the owner decides to build it "
                "(the README's pre-check found too little room).",
        "commands": [],
    },
    "172_onscreen_checks": {
        "note": "A check, not an idea: no gate, nothing timed, run by hand. Its README says the timed modes of its "
                "tools are not valid and must not be quoted. Build and run as the README and scripts say.",
        "commands": [
            "rem build the two tools (each builds into build-variants\\x172 or build-variants\\x172h)",
            "playground\\172_onscreen_checks\\cpp\\build_tool.bat",
            "playground\\172_onscreen_checks\\cpp_harness\\build_tool.bat",
            "rem the nine on-screen checks (3 meshes x 3 arms): Git Bash, from the repo root",
            "bash playground/172_onscreen_checks/scripts/run_onscreen_checks.sh",
            "rem the scene harness check: one scene and one camera path, 128 frames",
            "build-variants\\x172h\\bin\\nosp_x172_harness_checks.exe --mode harness_onscreen_check "
            "--scene <S10.scene.txt> --path <S10.mix_1.path.txt> "
            "--out playground\\_output\\172_onscreen_checks\\harness\\S10.mix_1.csv",
        ],
        "after": [
            "The scene and path files are read-only reuses of idea 171's source: "
            "winning_ideas\\_output\\171_scene_visibility_caches_fixed\\full\\01_source\\ (the README names them).",
            "Outputs: playground\\_output\\172_onscreen_checks\\ (logs, per-frame CSVs, harness\\, teeth\\).",
        ],
    },
    "176_ray_scene_shadow_count": {
        "note": "A count, not a flow: no run_all.bat, no run_flow.py, no gate, nothing timed, no network. "
                "Its scripts/run_count.py redoes the whole count.",
        "commands": [
            "rem build the x176 tools into build-variants\\x176 (standalone; does not touch build\\bin)",
            "playground\\176_ray_scene_shadow_count\\cpp\\build_tool.bat",
            "rem the whole count (reproduce, inputs, fit, panel, picks, count, selfcheck, report)",
            "tools\\training\\.venv\\Scripts\\python.exe playground\\176_ray_scene_shadow_count\\scripts\\run_count.py all",
            "rem the arithmetic tests (five)",
            "tools\\training\\.venv\\Scripts\\python.exe -m pytest playground\\176_ray_scene_shadow_count\\tests -q",
        ],
        "after": [
            "Other subcommands of run_count.py: reproduce, inputs, fit, panel, picks, count --size, selfcheck, report.",
            "Outputs: playground\\_output\\176_ray_scene_shadow_count\\ (count_report.md, count_summary.json, counts\\, "
            "reproduce\\, selfcheck\\).",
        ],
    },
}

PREFIX_NOTES = {
    "quick_rates": "The full run's time estimate reads the measured rates of the quick run, so run `--quick` first.",
}


# ---------------------------------------------------------------- reading the sources (no execution)

def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def parse_py(path: Path) -> Optional[ast.Module]:
    try:
        return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, SyntaxError, UnicodeDecodeError):
        return None


def call_name(call: ast.Call) -> Optional[str]:
    if isinstance(call.func, ast.Attribute):
        return call.func.attr
    if isinstance(call.func, ast.Name):
        return call.func.id
    return None


def text(node: Optional[ast.AST], env: Dict[str, str]) -> str:
    """The text an expression stands for: constants, f-strings and names bound in env. Anything else is {?}."""
    if node is None:
        return ""
    if isinstance(node, ast.Constant):
        return "" if node.value is None else str(node.value)
    if isinstance(node, ast.JoinedStr):
        parts = []
        for part in node.values:
            parts.append(text(part, env) if isinstance(part, ast.Constant) else text(part.value, env))
        return "".join(parts)
    if isinstance(node, ast.Name):
        return env.get(node.id, UNKNOWN)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return text(node.left, env) + text(node.right, env)
    if isinstance(node, ast.BoolOp) and isinstance(node.op, ast.Or):
        for value in node.values:
            got = text(value, env)
            if got and got != UNKNOWN:
                return got
        return ""
    return UNKNOWN


class Scope:
    """Function definitions visible to a flow, later sources win (the flow's own helpers over the shared stages)."""

    def __init__(self) -> None:
        self.funcs: Dict[str, ast.FunctionDef] = {}

    def add_module(self, tree: Optional[ast.Module]) -> None:
        if tree is None:
            return
        for node in tree.body:
            if isinstance(node, ast.FunctionDef):
                self.funcs[node.name] = node


def module_assigns(tree: ast.Module) -> Dict[str, ast.AST]:
    out: Dict[str, ast.AST] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            out[node.targets[0].id] = node.value
    return out


def module_env(assigns: Dict[str, ast.AST]) -> Dict[str, str]:
    env: Dict[str, str] = {}
    for name, value in assigns.items():
        if isinstance(value, (ast.Constant, ast.JoinedStr)):
            env[name] = text(value, env)
    return env


FLOW_ENV: Dict[str, str] = {}


def bind_params(fdef: ast.FunctionDef, call: ast.Call, env: Dict[str, str]) -> Dict[str, str]:
    """The factory's parameters as text: the call's arguments, else the defaults."""
    kw = {k.arg: k.value for k in call.keywords if k.arg}
    params = [a.arg for a in fdef.args.args] + [a.arg for a in fdef.args.kwonlyargs]
    defaults: Dict[str, ast.AST] = {}
    for arg, default in zip(fdef.args.args[len(fdef.args.args) - len(fdef.args.defaults):], fdef.args.defaults):
        defaults[arg.arg] = default
    for arg, default in zip(fdef.args.kwonlyargs, fdef.args.kw_defaults):
        if default is not None:
            defaults[arg.arg] = default
    fenv: Dict[str, str] = dict(FLOW_ENV)  # the flow's module-level constants are visible to its helpers
    for i, p in enumerate(params):
        if i < len(fdef.args.args) and i < len(call.args) and not isinstance(call.args[i], ast.Starred):
            fenv[p] = text(call.args[i], env)
        elif p in kw:
            fenv[p] = text(kw[p], env)
        elif p in defaults:
            fenv[p] = text(defaults[p], {})
    return fenv


def flatten_stages(node: ast.AST, assigns: Dict[str, ast.AST], scope: "Scope", env: Dict[str, str],
                   depth: int = 0) -> List[Tuple[str, Any, Dict[str, str]]]:
    """The entries of a stage list: ('call', ast.Call, env) for a stage factory, ('text', description, env).
    A helper that returns a list of stages (F.stages(...), declared_stages()) is expanded through its return."""
    if depth > 6:
        return [("text", UNKNOWN, env)]
    if isinstance(node, ast.Name) and node.id in assigns:
        return flatten_stages(assigns[node.id], assigns, scope, env, depth + 1)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return (flatten_stages(node.left, assigns, scope, env, depth + 1)
                + flatten_stages(node.right, assigns, scope, env, depth + 1))
    if isinstance(node, ast.Starred):
        return flatten_stages(node.value, assigns, scope, env, depth + 1)
    if isinstance(node, (ast.List, ast.Tuple)):
        out: List[Tuple[str, Any, Dict[str, str]]] = []
        for elt in node.elts:
            out += flatten_stages(elt, assigns, scope, env, depth + 1)
        return out
    if isinstance(node, ast.Call):
        fdef = scope.funcs.get(call_name(node) or "")
        ret = next((n for n in fdef.body if isinstance(n, ast.Return)), None) if fdef is not None else None
        if fdef is not None and ret is not None and isinstance(ret.value, (ast.List, ast.Tuple, ast.BinOp, ast.Name)):
            fenv = bind_params(fdef, node, env)
            local = module_assigns_in(fdef)
            return flatten_stages(ret.value, local, scope, fenv, depth + 1)
        return [("call", node, env)]
    if isinstance(node, ast.ListComp):
        return [("text", "stages built in a loop: see the flow", env)]
    return [("text", ast.unparse(node)[:80], env)]


def module_assigns_in(fdef: ast.FunctionDef) -> Dict[str, ast.AST]:
    out: Dict[str, ast.AST] = {}
    for node in fdef.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            out[node.targets[0].id] = node.value
    return out


def stage_from_call(call: ast.Call, env: Dict[str, str], scope: Scope, depth: int = 0) -> Dict[str, Any]:
    """Name and one-line doc of the Stage a stage factory call builds, followed through the factory's source."""
    fname = call_name(call) or "?"
    kw = {k.arg: k.value for k in call.keywords if k.arg}
    if fname == "Stage":
        name = text(call.args[0], env) if call.args else text(kw.get("name"), env)
        doc = text(call.args[2], env) if len(call.args) > 2 else text(kw.get("doc"), env)
        return {"name": name, "doc": doc, "factory": "Stage", "resolved": UNKNOWN not in name}
    fdef = scope.funcs.get(fname)
    if fdef is None or depth > 4:
        return {"name": fname, "doc": "defined in a module the runbook generator does not follow: see the flow",
                "factory": fname, "resolved": False}
    fenv = bind_params(fdef, call, env)
    inner = next((n for n in ast.walk(fdef) if isinstance(n, ast.Call) and call_name(n) == "Stage"), None)
    if inner is None:
        ret = next((n for n in ast.walk(fdef) if isinstance(n, ast.Return) and isinstance(n.value, ast.Call)), None)
        if ret is not None:
            return stage_from_call(ret.value, fenv, scope, depth + 1)
        return {"name": fname, "doc": "", "factory": fname, "resolved": False}
    name = text(inner.args[0], fenv) if inner.args else text(next((k.value for k in inner.keywords if k.arg == "name"),
                                                                  None), fenv)
    doc_node = inner.args[2] if len(inner.args) > 2 else next((k.value for k in inner.keywords if k.arg == "doc"), None)
    doc = text(doc_node, fenv)
    # a doc= the caller passed (run_script, repo_script) is the one the flow shows
    if "doc" in kw and kw["doc"] is not None and text(kw["doc"], env):
        doc = text(kw["doc"], env)
    return {"name": name, "doc": doc, "factory": fname, "resolved": UNKNOWN not in name}


_TOOL_INDEX: Dict[str, Path] = {}


def module_file(leaf: str, idea_dir: Path) -> Optional[Path]:
    """The source file of a helper module a flow imports: the idea's scripts, playground/_shared, then tools/ and
    the scripts of other ideas (a flow may put a sibling idea's scripts on sys.path)."""
    for base in (idea_dir / "scripts", PLAYGROUND / "_shared"):
        if (base / f"{leaf}.py").is_file():
            return base / f"{leaf}.py"
    if not _TOOL_INDEX:
        for path in sorted((REPO / "tools").rglob("*.py")) + sorted(PLAYGROUND.glob("*/scripts/*.py")):
            if ".venv" not in path.parts and path.stem != "run_flow":
                _TOOL_INDEX.setdefault(path.stem, path)
    return _TOOL_INDEX.get(leaf)


def read_flow(idea_dir: Path) -> Dict[str, Any]:
    """Stages, gate and timing of an idea's run_flow.py, read statically."""
    flow = idea_dir / "scripts" / "run_flow.py"
    tree = parse_py(flow)
    if tree is None:
        return {"error": "run_flow.py is missing or does not parse"}
    scope = Scope()
    shared = PLAYGROUND / "_shared" / "stages.py"
    scope.add_module(parse_py(shared))
    for other in sorted((idea_dir / "scripts").glob("*.py")):
        if other != flow:
            scope.add_module(parse_py(other))
    for node in ast.walk(tree):  # helper modules the flow imports (family_root as F, ...)
        names = [a.name for a in node.names] if isinstance(node, ast.Import) else             ([node.module] if isinstance(node, ast.ImportFrom) and node.module else [])
        for mod in names:
            found = module_file(mod.split(".")[-1], idea_dir)
            if found is not None:
                scope.add_module(parse_py(found))
    scope.add_module(tree)
    assigns = module_assigns(tree)
    env = module_env(assigns)
    FLOW_ENV.clear()
    FLOW_ENV.update(env)
    pipe = next((n for n in ast.walk(tree) if isinstance(n, ast.Call) and call_name(n) == "Pipeline"), None)
    if pipe is None:
        return {"error": "no Pipeline(...) call in run_flow.py"}
    kw = {k.arg: k.value for k in pipe.keywords if k.arg}
    entries = (flatten_stages(kw["stages"], assigns, scope, env) if "stages" in kw
               else [("text", "no stages= argument", env)])
    stages: List[Dict[str, Any]] = []
    for kind, value, entry_env in entries:
        if kind == "call":
            info = stage_from_call(value, entry_env, scope)
        else:
            info = {"name": "?", "doc": value, "factory": "?", "resolved": False}
        stages.append(info)
    declared = None
    timed_node = kw.get("timed_stages") or assigns.get("TIMED_STAGES")
    if timed_node is not None:
        if isinstance(timed_node, ast.Name) and timed_node.id in assigns:
            timed_node = assigns[timed_node.id]
        if isinstance(timed_node, (ast.List, ast.Tuple)):
            declared = [text(e, env) for e in timed_node.elts]
    for s in stages:
        s["timed"] = s["name"] in declared if declared is not None else s["name"] in DEFAULT_TIMED
    gate = text(kw.get("gate"), env) if "gate" in kw else ""
    uses_quick_rates = any(re.search(r"_quick_rates|rates_from|gpu_seconds_per_row", p.read_text(encoding="utf-8"))
                           for p in [flow, *sorted((idea_dir / "scripts").glob("*.py"))])
    return {"stages": stages, "gate": gate, "declared_timed": declared, "uses_quick_rates": uses_quick_rates}


def run_all_notes(idea_dir: Path) -> List[str]:
    """The run-time comments in an idea's run_all.bat header (e.g. 'full run (~1 h)'), as written there."""
    path = idea_dir / "run_all.bat"
    if not path.is_file():
        return []
    notes: List[str] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.lower().startswith("rem") and "(~" in line:
            clean = re.sub(r"\s+", " ", line[3:]).strip()
            if clean not in notes:
                notes.append(clean)
    return notes


def recorded_run(idea_id: str, mode: str) -> Optional[Dict[str, Any]]:
    """The verdict.json of the last run (playground first, else the frozen winner copy). Read only."""
    for root in (PLAYGROUND / "_output", WINNERS / "_output"):
        path = root / idea_id / mode / "verdict.json"
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return None
            data["_where"] = "playground" if root.parent == PLAYGROUND else "winning_ideas"
            return data
    return None


def other_ideas_named(idea_dir: Path, ids: List[str]) -> List[str]:
    """Other catalog ideas whose id appears in the idea's own code, configs or launcher (may be a comment)."""
    own = idea_dir.name
    files = [*(idea_dir / "scripts").glob("*.py"), *(idea_dir / "configs").glob("*"),
             idea_dir / "run_all.bat", *(idea_dir / "tests").glob("*.py")]
    found = set()
    pattern = re.compile(r"(?<![\w])(\d{2,3}_[a-z][a-z0-9_]*)")
    for path in files:
        if not path.is_file():
            continue
        for hit in pattern.findall(path.read_text(encoding="utf-8", errors="replace")):
            if hit in ids and hit != own:
                found.add(hit)
    return sorted(found, key=lambda s: int(s.split("_")[0]))


def build_tools(idea_dir: Path) -> List[str]:
    return sorted(p.relative_to(REPO).as_posix() for p in idea_dir.rglob("build_tool.bat"))


# ---------------------------------------------------------------- writing the document

def win(path: str) -> str:
    return path.replace("/", "\\")


def fmt_run(run: Optional[Dict[str, Any]]) -> str:
    if not run:
        return "not recorded"
    when = run.get("finished_utc") or "time not recorded"
    return f"{run.get('verdict', '?')} (exit {run.get('exit_code', '?')}), finished {when}"


def idea_section(idea: Dict[str, Any], status: str, ids: List[str], family_title: str) -> List[str]:
    iid = idea["id"]
    base = f"playground\\{iid}"
    idea_dir = PLAYGROUND / iid
    special = SPECIAL.get(iid)
    winner = WINNERS / iid
    lines: List[str] = [f"## {iid}", "", f"**{idea['one_line']}**", ""]
    grad = f"`winning_ideas\\{iid}\\` (frozen copy)" if winner.is_dir() else "no (not graduated)"
    lines += [f"- **Verdict:** {status or 'not recorded'} (lineage.json, from the full run). Family: {family_title}.",
              f"- **Graduated:** {grad}"]
    if idea.get("fail_class"):
        lines.append(f"- **Fail class:** {idea['fail_class']}")
    lines += [f"- **Folder:** `{base}\\`" + (f"; frozen copy `winning_ideas\\{iid}\\` (never run or built there)"
                                            if winner.is_dir() else ""),
              f"- **Last quick run:** {fmt_run(recorded_run(iid, 'quick'))}",
              f"- **Last full run:** {fmt_run(recorded_run(iid, 'full'))}"]
    notes = run_all_notes(idea_dir) if idea_dir.is_dir() else []
    lines.append("- **Time (from run_all.bat's header):** " + ("; ".join(notes) if notes else "not recorded"))
    lines.append("")
    if special is not None:
        lines += [special["note"], ""]
    flow = read_flow(idea_dir) if (idea_dir / "scripts" / "run_flow.py").is_file() else None
    tools = build_tools(idea_dir) if idea_dir.is_dir() else []
    setup = [
        "rem setup, once per machine (from the repo root)",
        "rem the Python environment: tools\\training\\.venv (Python 3.9.13), pinned in tools\\training\\requirements.lock",
        "rem   py -3.9 -m venv tools\\training\\.venv",
        "rem   tools\\training\\.venv\\Scripts\\python.exe -m pip install -r tools\\training\\requirements.lock",
        "rem the Release build of the shared engine (build\\bin, checked by playground\\_shared\\env.bat)",
        "cmake -B build -S . -DCMAKE_BUILD_TYPE=Release",
        "cmake --build build --config Release",
    ]
    for tool in tools:
        setup.append("rem this idea's own C++ tool (builds into build-variants, not into build\\bin)")
        setup.append(win(tool))
    if special is not None and not special["commands"]:
        return lines + ["", "**Commands:** none. Nothing is built or run for this idea.", ""]
    lines += ["**Commands, in order** (Windows, from the repo root):", "", "```bat"]
    if special is None:
        lines += setup
        lines += ["rem 1. the stages and their resume status (first runs the static integrity check)",
                  f"{base}\\run_all.bat --list",
                  "rem 2. quick smoke run: wiring only, never a verdict",
                  f"{base}\\run_all.bat --quick",
                  "rem 3. full run: the verdict (exit 0 PASS, 4 FAIL, 3 INCOMPLETE, 1 ERROR, 2 env missing)",
                  f"{base}\\run_all.bat"]
        if flow and any(s["timed"] for s in flow.get("stages", [])):
            lines += ["rem timed idea: the measured wrapper (hardware preflight, CPU load record)",
                      f"playground\\run_measured.bat {base} --quick",
                      f"playground\\run_measured.bat {base}"]
        if flow and "stages" in flow:
            lines += ["rem the gate as the flow declares it (JSON; no stage runs)",
                      f"tools\\training\\.venv\\Scripts\\python.exe {base}\\scripts\\run_flow.py --describe-gate"]
        tests_dir = idea_dir / "tests"
        lines += ["rem the tests of this idea"]
        has_tests = tests_dir.is_dir() or any(idea_dir.glob("test_*.py"))
        if not has_tests:
            lines += ["rem no tests folder in this idea: pytest collects nothing"]
        lines += [f"tools\\training\\.venv\\Scripts\\python.exe -m pytest {base} -q"]
    else:
        lines += setup[:7] + special["commands"]
    lines += ["```", ""]
    if special is not None:
        lines += [f"- {text_line}" for text_line in special.get("after", [])] + [""]
    if flow is None or "error" in (flow or {}):
        if special is None:
            lines += ["**Stages:** not recorded (" + (flow or {}).get("error", "no run_flow.py") + ").", ""]
    elif flow.get("stages"):
        lines += ["**Stages, in flow order** (read from `scripts/run_flow.py`):", ""]
        for i, s in enumerate(flow["stages"], 1):
            label = s["name"] if s.get("resolved") else f"{s['name']} (name not resolved)"
            extra = " (timed: use run_measured)" if s.get("timed") else ""
            call = f" [{s['factory']}]" if s.get("factory") not in (None, "?", "Stage") else ""
            doc = f": {s['doc']}" if s.get("doc") else ""
            lines.append(f"{i}. `{label}`{call}{doc}{extra}")
        lines.append("")
    if flow and flow.get("gate"):
        partly = " ({?} = a value set in the code: `--describe-gate` prints it)" if UNKNOWN in flow["gate"] else ""
        lines += [f"**Gate, as declared:**{partly} {flow['gate']}", ""]
    if flow and flow.get("uses_quick_rates"):
        lines += [f"**Note:** {PREFIX_NOTES['quick_rates']}", ""]
    configs = sorted(p.name for p in (idea_dir / "configs").glob("*") if p.is_file()) if idea_dir.is_dir() else []
    others = other_ideas_named(idea_dir, ids) if idea_dir.is_dir() else []
    inputs = []
    inputs.append("configs: " + (", ".join(f"`{base}\\configs\\{c}`" for c in configs) if configs else "none"))
    if flow and any(s.get("factory") == "datagen" for s in flow.get("stages", [])):
        inputs.append("dataset: built by the datagen stage into the shared cache `playground\\_cache\\datasets\\`, "
                      "or reuse one with `--dataset PATH`")
    inputs.append("other ideas named in its code (may be a comment): " +
                  (", ".join(f"`{o}`" for o in others) if others else "none"))
    lines += ["**Inputs:**"] + [f"- {x}" for x in inputs] + [""]
    outputs = [f"`playground\\_output\\{iid}\\quick\\` (smoke run) and `playground\\_output\\{iid}\\full\\` (the verdict)"]
    if flow and flow.get("stages"):
        outputs.append("numbered stage folders: " + ", ".join(
            f"`{i:02d}_{s['name']}`" for i, s in enumerate(flow["stages"], 1)) +
            "; each mode also has `verdict.json` and `state.json`")
    if special is None:
        lines += ["**Outputs:** " + "; ".join(outputs) + "", ""]
    return lines


def toc_and_body(catalog: Dict[str, Any], lineage: Dict[str, Any]) -> str:
    status = {n["id"]: n.get("status") for n in lineage["nodes"]}
    families = {f["id"]: f["title"] for f in catalog["families"]}
    ideas = sorted(catalog["ideas"], key=lambda i: int(i["id"].split("_")[0]))
    ids = [i["id"] for i in ideas]

    out: List[str] = [
        "# Runbook: how to run every idea, start to end",
        "",
        "<!-- Generated by tools/docs/build_runbook.py from doc/ideas/catalog.json, doc/ideas/lineage.json, "
        "the flows and the recorded verdicts. Do not edit by hand. -->",
        "",
        "One section per idea in the catalog ({len(ideas)}). Each gives the verdict, the folders, the commands in order, "
        "the stages of its flow and its inputs and outputs. Index of the ideas: [`doc/ideas/README.md`]"
        "(README.md). Binding rules: [`PLAYGROUND_RULES.md`](../../playground/PLAYGROUND_RULES.md).",
        "",
        "## How the playground runs any idea",
        "",
        "1. **Set up once.** Build the shared engine (`cmake -B build -S . -DCMAKE_BUILD_TYPE=Release`, then "
        "`cmake --build build --config Release`) and create the training venv `tools\\training\\.venv` "
        "(Python 3.9.13, `tools\\training\\requirements.lock`). `playground\\_shared\\env.bat` stops with exit 2 "
        "when either is missing. Some ideas also build their own C++ tool with `cpp\\build_tool.bat`; "
        "each idea's section lists it.",
        "2. **Quick run first.** `run_all.bat --quick` proves the wiring. It writes `\"mode\": \"quick\"` and is "
        "never a result (PLAYGROUND_RULES rule 5).",
        "3. **Written estimate.** Where a flow estimates its time, the estimate uses the quick run's measured rates. "
        "Read it before starting the full run.",
        "4. **Full run, measured.** `run_all.bat` (no flag) is the full run. For a timed idea use "
        "`playground\\run_measured.bat playground\\<idea>`, which runs the hardware preflight and records the CPU "
        "load (`hardware_run.md`). Timed runs keep the cooldown rule (step 7).",
        "5. **Verdict.** The exit code is the decision: 0 PASS, 4 FAIL, 3 INCOMPLETE or NOT IMPLEMENTED, "
        "1 ERROR, 2 environment missing. Every run writes `_output\\<idea>\\<mode>\\verdict.json`. "
        "A verdict counts only with integrity OK: `playground\\check_integrity.bat` (rule 10). "
        "`playground\\compare_all.bat` prints every idea's verdict in one table.",
        "6. **Graduation.** A clean full-run PASS graduates to `winning_ideas\\` (rule 11): "
        "`tools\\docs\\graduate_idea.py <idea> --evidence \"...\"`. A graduated copy is frozen (rule 13): "
        "never run or built there.",
        "7. **Queue.** Many runs go through the two-lane scheduler: "
        "`python tools\\runq\\lanes.py <queue file> [--plan]`. Lane A runs the timed (measured) runs one at a time after "
        "a cooldown (the GPU below `--temp-limit`, 47 C by default); lane B runs the CPU-only build, pin, test and "
        "untimed steps beside it. `--plan` prints what would run and runs nothing. Other flags: `--allow-cpu-network "
        "IDEA` (logged owner override), `--auto-graduate`, `--max-full-min`, `--no-run-limits`.",
        "8. **Status.** The status of each idea is its full-run `verdict.json` (the lineage's status below). A quick "
        "run never sets it. Editing a README does not stale a verdict; changing a flow's code or a shared module does.",
        "",
        "Read each section's \"Commands\" as the exact sequence for that idea. The `--list` line first runs the "
        "static integrity check, so it is not a pure read. Ideas without a `run_all.bat` (161, 172, 176) are "
        "described in their own sections.",
        "",
        "## Contents",
        "",
    ]
    for fam in catalog["families"]:
        members = [i for i in ideas if i["family"] == fam["id"]]
        if not members:
            continue
        out.append(f"**{fam['title']}**")
        out.append("")
        for i in members:
            out.append(f"- [{i['id']}](#{i['id']}): {i['one_line']}")
        out.append("")
    out += ["## Ideas", ""]
    for i in ideas:
        out += idea_section(i, status.get(i["id"]), ids, families.get(i["family"], i["family"]))
    return "\n".join(out).rstrip() + "\n"


def generate() -> str:
    catalog = read_json(CATALOG)
    lineage = read_json(LINEAGE)
    return toc_and_body(catalog, lineage)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 when the file differs")
    a = ap.parse_args(argv)
    text_out = generate()
    current = OUT.read_text(encoding="utf-8") if OUT.is_file() else None
    if a.check:
        if current != text_out:
            print(f"{OUT} is out of date: run tools/docs/build_runbook.py", file=sys.stderr)
            return 1
        print("RUNBOOK.md is up to date")
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(text_out.encode("utf-8"))
    print(f"wrote {OUT} ({len(text_out.encode('utf-8'))} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
