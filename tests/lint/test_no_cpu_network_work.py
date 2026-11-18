"""no-cpu-network-work-lint: an idea must not run a network on the CPU without saying so
(owner, 2026-11-18: "make sure we dont do any more cpu inference when there is no need to";
`playground/PLAYGROUND_RULES.md` section 14).

Scanned: every idea folder `playground/<NN+>_*/` (never `_shared`, `_output`, `_cache`, never
`winning_ideas/`).
  * `scripts/**/*.py` (comment-only lines skipped, `__pycache__` skipped):
      CPUExecutionProvider              the ONNX Runtime CPU provider is named
      InferenceSession                  an ONNX Runtime session is built
      torch.set_num_threads             CPU thread tuning for torch
      torch_backward_no_resolve_device  the file imports torch and calls `.backward()` but never
                                        mentions `resolve_device` (playground/_shared/gpu_train.py)
  * `cpp/**` C and C++ sources (`//` comment lines skipped, `build*` folders skipped):
      Ort::Session, SetIntraOpNumThreads, onnxruntime_include (`#include <onnxruntime...>`)

Exemption: an idea declares, in any `configs/*.json`, a top-level key
    "cpu_network_work": [{"where": "<file or stage>", "why": "<reason>"}, ...]
`where` covers a file when it is that file's path inside the idea (`scripts/run_flow.py`), its
name (`run_flow.py`), its stem, or a folder above it (`cpp/src`); any other text is read as a
stage name and covers a file that holds it as a quoted string ("06_train"). `why` is free text,
never empty. The test prints every declared reason.

Ratchet: the hits that existed when this lint landed are frozen in `cpu_network_baseline.txt`
(one `idea::file::pattern` row per hit). The lint fails on
  * any hit that is neither in the baseline nor exempted (new CPU network work), and
  * any baseline row that no longer matches a hit (fixed, moved or now exempted),
so the baseline can only shrink. Regenerate it with
`python tests/lint/test_no_cpu_network_work.py --write-baseline`.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PLAYGROUND = REPO_ROOT / "playground"
BASELINE = Path(__file__).with_name("cpu_network_baseline.txt")
EXEMPT_KEY = "cpu_network_work"

IDEA_DIR = re.compile(r"^\d\d+_")
TORCH_RULE = "torch_backward_no_resolve_device"
PY_LINE = {
    "CPUExecutionProvider": re.compile(r"\bCPUExecutionProvider\b"),
    "InferenceSession": re.compile(r"\bInferenceSession\b"),
    "torch.set_num_threads": re.compile(r"\btorch\s*\.\s*set_num_threads\b"),
}
CPP_LINE = {
    "Ort::Session": re.compile(r"\bOrt\s*::\s*Session\b"),
    "SetIntraOpNumThreads": re.compile(r"\bSetIntraOpNumThreads\b"),
    "onnxruntime_include": re.compile(r"^\s*#\s*include\s*[<\"][^>\"]*onnxruntime", re.I),
}
PATTERNS = list(PY_LINE) + [TORCH_RULE] + list(CPP_LINE)
IMPORTS_TORCH = re.compile(r"^\s*(?:import\s+torch\b|from\s+torch\b)", re.M)
BACKWARD = re.compile(r"\.backward\s*\(")
CPP_SUFFIXES = {".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp", ".hxx", ".inl"}


def _line_hits(text: str, rules: dict, comment: str) -> set[str]:
    found = set()
    for line in text.splitlines():
        if line.lstrip().startswith(comment):
            continue
        found.update(name for name, rx in rules.items() if rx.search(line))
    return found


def python_hits(text: str) -> set[str]:
    """Pattern names found in one Python source."""
    found = _line_hits(text, PY_LINE, "#")
    if IMPORTS_TORCH.search(text) and BACKWARD.search(text) and "resolve_device" not in text:
        found.add(TORCH_RULE)
    return found


def cpp_hits(text: str) -> set[str]:
    """Pattern names found in one C or C++ source."""
    return _line_hits(text, CPP_LINE, "//")


def idea_dirs(playground: Path) -> list[Path]:
    if not playground.is_dir():
        return []
    return sorted(p for p in playground.iterdir() if p.is_dir() and IDEA_DIR.match(p.name))


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def scan_idea(idea: Path) -> dict[str, set[str]]:
    """`{file path inside the idea: pattern names}` for one idea folder."""
    out: dict[str, set[str]] = {}
    scripts, cpp = idea / "scripts", idea / "cpp"
    if scripts.is_dir():
        for f in sorted(scripts.rglob("*.py")):
            if "__pycache__" not in f.parts:
                hits = python_hits(_read(f))
                if hits:
                    out[f.relative_to(idea).as_posix()] = hits
    if cpp.is_dir():
        for f in sorted(cpp.rglob("*")):
            inside = f.relative_to(cpp).parts[:-1]
            if f.suffix.lower() not in CPP_SUFFIXES or any(p.lower().startswith("build") for p in inside):
                continue
            if f.is_file():
                hits = cpp_hits(_read(f))
                if hits:
                    out[f.relative_to(idea).as_posix()] = hits
    return out


def exemptions(idea: Path) -> tuple[list[dict], list[str]]:
    """(valid entries, problems) of the `cpu_network_work` declarations of one idea."""
    entries, problems = [], []
    for cfg in sorted((idea / "configs").glob("*.json")) if (idea / "configs").is_dir() else []:
        try:
            data = json.loads(cfg.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue  # a broken config is another lint's business
        if not isinstance(data, dict) or EXEMPT_KEY not in data:
            continue
        declared = data[EXEMPT_KEY]
        label = f"{idea.name}/configs/{cfg.name}"
        if not isinstance(declared, list):
            problems.append(f"{label}: {EXEMPT_KEY} must be a list of {{where, why}} objects")
            continue
        for i, e in enumerate(declared):
            where = e.get("where") if isinstance(e, dict) else None
            why = e.get("why") if isinstance(e, dict) else None
            if not (isinstance(where, str) and where.strip() and isinstance(why, str) and why.strip()):
                problems.append(f"{label}: {EXEMPT_KEY}[{i}] needs a non-empty \"where\" and \"why\"")
                continue
            entries.append({"where": where.strip(), "why": why.strip(), "config": cfg.name})
    return entries, problems


def covers(where: str, rel: str, text: str) -> bool:
    """Does an exemption's `where` cover the file `rel` (path inside the idea)?"""
    w = where.replace("\\", "/").strip("/")
    name = rel.rsplit("/", 1)[-1]
    if w in (rel, name, name.rsplit(".", 1)[0]) or rel.startswith(w + "/"):
        return True
    return f'"{w}"' in text or f"'{w}'" in text  # a stage name the file handles


def scan(playground: Path) -> tuple[list[str], list[tuple[str, str, str, str]], list[str]]:
    """(unexempted `idea::file::pattern` rows, used exemptions, exemption problems)."""
    rows, used, problems = [], [], []
    for idea in idea_dirs(playground):
        entries, bad = exemptions(idea)
        problems += bad
        hits = scan_idea(idea)
        for rel, names in sorted(hits.items()):
            text = _read(idea / rel) if entries else ""
            cover = next((e for e in entries if covers(e["where"], rel, text)), None)
            for name in sorted(names):
                if cover:
                    used.append((idea.name, rel, name, cover["why"]))
                else:
                    rows.append(f"{idea.name}::{rel}::{name}")
        for e in entries:  # declared reasons are always shown
            print(f"cpu_network_work exemption: {idea.name} [{e['where']}] {e['why']}")
    return sorted(rows), used, problems


def read_baseline(path: Path = BASELINE) -> set[str]:
    if not path.is_file():
        return set()
    return {l.strip() for l in path.read_text(encoding="utf-8").splitlines()
            if l.strip() and not l.startswith("#")}


def write_baseline(playground: Path = PLAYGROUND, path: Path = BASELINE) -> int:
    rows, _, _ = scan(playground)
    # write_bytes keeps LF endings; write_text(newline=) needs Python 3.10 and CTest runs 3.9.
    path.write_bytes(("# no-cpu-network-work-lint baseline (idea::file::pattern): may only shrink\n"
                      + "\n".join(rows) + "\n").encode("utf-8"))
    return len(rows)


REGEN = "python tests/lint/test_no_cpu_network_work.py --write-baseline"


# ---- the repo ----

def test_no_new_cpu_network_work():
    rows, _, _ = scan(PLAYGROUND)
    new = sorted(set(rows) - read_baseline())
    assert not new, (
        "network work on the CPU that is neither in the baseline nor declared (move it to the GPU, or declare "
        f"\"{EXEMPT_KEY}\": [{{\"where\", \"why\"}}] in the idea's config; do not baseline new ones): "
        + ", ".join(new))


def test_baseline_only_shrinks():
    rows, _, _ = scan(PLAYGROUND)
    stale = sorted(read_baseline() - set(rows))
    assert not stale, (f"baseline rows that no longer match a hit -- regenerate with `{REGEN}`: "
                       + ", ".join(stale))


def test_exemptions_are_well_formed():
    _, _, problems = scan(PLAYGROUND)
    assert not problems, "; ".join(problems)


# ---- the scanner, on tiny trees ----

def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_python_patterns():
    assert python_hits("import onnxruntime as ort\ns = ort.InferenceSession(p, providers=['CPUExecutionProvider'])\n") \
        == {"InferenceSession", "CPUExecutionProvider"}
    assert python_hits("s = onnxruntime.InferenceSession(p)\n") == {"InferenceSession"}
    assert python_hits("import torch\ntorch.set_num_threads(4)\n") == {"torch.set_num_threads"}
    assert python_hits("# CPUExecutionProvider is not used here\nx = 1\n") == set()
    assert python_hits("import numpy\nloss.backward()\n") == set()


def test_torch_training_needs_resolve_device():
    loop = "import torch\nfor b in data:\n    loss.backward()\n"
    assert python_hits(loop) == {TORCH_RULE}
    assert python_hits("from torch import nn\nloss.backward()\n") == {TORCH_RULE}
    assert python_hits("import gpu_train\ndev = gpu_train.resolve_device()\n" + loop) == set()
    assert python_hits("import torch\ny = model(x)\n") == set()


def test_cpp_patterns():
    assert cpp_hits("#include <onnxruntime_cxx_api.h>\nOrt::Session s(env, p, o);\no.SetIntraOpNumThreads(1);\n") \
        == {"onnxruntime_include", "Ort::Session", "SetIntraOpNumThreads"}
    assert cpp_hits('#  include "onnxruntime/core/session.h"\n') == {"onnxruntime_include"}
    assert cpp_hits("// Ort::Session was removed\nint onnxruntime_free = 1;\n") == set()


def test_scan_walks_only_idea_folders(tmp_path):
    pg = tmp_path / "playground"
    bad = "import onnxruntime as ort\ns = ort.InferenceSession(p)\n"
    _write(pg / "200_new" / "scripts" / "run_flow.py", bad)
    _write(pg / "200_new" / "scripts" / "sub" / "deep.py", "import torch\ntorch.set_num_threads(1)\n")
    _write(pg / "200_new" / "scripts" / "__pycache__" / "x.py", bad)
    _write(pg / "200_new" / "tests" / "test_x.py", bad)
    _write(pg / "200_new" / "cpp" / "src" / "net.cpp", "Ort::Session s;\n")
    _write(pg / "200_new" / "cpp" / "build" / "gen.cpp", "Ort::Session s;\n")
    _write(pg / "200_new" / "cpp" / "CMakeLists.txt", "find_package(onnxruntime)\n")
    _write(pg / "201_clean" / "scripts" / "run_flow.py", "print(1)\n")
    for skipped in ("_shared", "_output", "_cache", "notes"):
        _write(pg / skipped / "scripts" / "run_flow.py", bad)
    _write(tmp_path / "winning_ideas" / "200_new" / "scripts" / "run_flow.py", bad)
    rows, used, problems = scan(pg)
    assert rows == ["200_new::cpp/src/net.cpp::Ort::Session",
                    "200_new::scripts/run_flow.py::InferenceSession",
                    "200_new::scripts/sub/deep.py::torch.set_num_threads"]
    assert used == [] and problems == []


def test_exemption_covers_file_folder_and_stage(tmp_path, capsys):
    pg = tmp_path / "playground"
    idea = pg / "300_exempt"
    _write(idea / "scripts" / "run_flow.py", "s = ort.InferenceSession(p)\n")
    _write(idea / "scripts" / "labels.py", "STAGE = '04_labels'\ns = ort.InferenceSession(p)\n")
    _write(idea / "scripts" / "other.py", "s = ort.InferenceSession(p)\n")
    _write(idea / "cpp" / "src" / "net.cpp", "Ort::Session s;\n")
    _write(idea / "configs" / "config.json", json.dumps({EXEMPT_KEY: [
        {"where": "scripts/run_flow.py", "why": "export check, 8 rows"},
        {"where": "04_labels", "why": "cheap, not live"},
        {"where": "cpp/src", "why": "CPU reference arm"}]}))
    rows, used, problems = scan(pg)
    assert rows == ["300_exempt::scripts/other.py::InferenceSession"]
    assert sorted(u[1] for u in used) == ["cpp/src/net.cpp", "scripts/labels.py", "scripts/run_flow.py"]
    assert problems == []
    assert "300_exempt [04_labels] cheap, not live" in capsys.readouterr().out


def test_exemption_needs_a_reason(tmp_path):
    pg = tmp_path / "playground"
    idea = pg / "301_bad"
    _write(idea / "scripts" / "run_flow.py", "s = ort.InferenceSession(p)\n")
    _write(idea / "configs" / "a.json", json.dumps({EXEMPT_KEY: [{"where": "run_flow.py", "why": "  "}, "x"]}))
    _write(idea / "configs" / "b.json", json.dumps({EXEMPT_KEY: "all of it"}))
    _write(idea / "configs" / "c.json", "{ not json")
    rows, used, problems = scan(pg)
    assert rows == ["301_bad::scripts/run_flow.py::InferenceSession"]  # an empty reason exempts nothing
    assert used == [] and len(problems) == 3


def test_baseline_round_trip(tmp_path):
    pg = tmp_path / "playground"
    _write(pg / "400_old" / "scripts" / "run_flow.py", "s = ort.InferenceSession(p)\n")
    base = tmp_path / "baseline.txt"
    assert write_baseline(pg, base) == 1
    assert b"\r" not in base.read_bytes()
    assert read_baseline(base) == {"400_old::scripts/run_flow.py::InferenceSession"}
    _write(pg / "401_new" / "cpp" / "src" / "a.hpp", "#include <onnxruntime_cxx_api.h>\n")
    rows, _, _ = scan(pg)
    assert sorted(set(rows) - read_baseline(base)) == ["401_new::cpp/src/a.hpp::onnxruntime_include"]
    (pg / "400_old" / "scripts" / "run_flow.py").write_text("print(1)\n", encoding="utf-8")
    rows, _, _ = scan(pg)
    assert sorted(read_baseline(base) - set(rows)) == ["400_old::scripts/run_flow.py::InferenceSession"]


def main(argv: list[str]) -> int:
    if "--write-baseline" in argv:
        print(f"wrote {write_baseline()} baseline rows to {BASELINE}")
        return 0
    import pytest
    return pytest.main([__file__, "-q"])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
