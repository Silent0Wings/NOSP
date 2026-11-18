"""Fill the empty (or refresh the 64-hex) sha256 pins of one idea's config, in place.

Rules (resume file section 3): a key that is an existing repo file path gets that file's sha256; a key `<x>_state_sha256`
(or `state_sha256`) hashes `<root>/state.json`, where the root is the sibling `<x>_root` (or `root`); `tool_sha256` hashes
the file named by the top-level `tool`. Usage: python pin_config.py <config.json> [--check]. --check only reports.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]  # .ignore/context/tools/pin_config.py -> the repo root
HEX = re.compile(r"^[0-9a-f]{64}$")


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def walk(node, cfg, out, path=""):
    if not isinstance(node, dict):
        return
    for key, val in list(node.items()):
        here = f"{path}.{key}"
        if isinstance(val, dict):
            walk(val, cfg, out, here)
            continue
        if not isinstance(val, str) or not (val == "" or HEX.match(val)):
            continue
        target = None
        if key == "tool_sha256" and isinstance(node.get("tool"), str):
            target = REPO / node["tool"]  # the SIBLING tool first (a nested section's own tool; bug fixed 2026-11-17)
        elif key == "tool_sha256" and isinstance(cfg.get("tool"), str):
            target = REPO / cfg["tool"]
        elif key.endswith("state_sha256"):
            prefix = key[: -len("state_sha256")]  # "" or "idea95_"
            root = node.get(prefix + "root")
            if isinstance(root, str):
                target = REPO / root / "state.json"
            elif isinstance(node.get(key[: -len("_sha256")]), str):  # "<x>_state": a state.json path
                target = REPO / node[key[: -len("_sha256")]]
        elif key.endswith("_sha256") and isinstance(node.get(key[: -len("_sha256")]), str) and (REPO / node[key[: -len("_sha256")]]).is_file():
            target = REPO / node[key[: -len("_sha256")]]  # "<x>_sha256" next to "<x>": <repo file>, e.g. tool100
        elif key == "sha256" and [v for k2, v in node.items() if k2 != key and isinstance(v, str) and (REPO / v).is_file()]:
            # a {"path"|"obj"|"file"|...: <repo file>, "sha256": ...} entry: the one sibling that names an existing file
            files = [v for k2, v in node.items() if k2 != key and isinstance(v, str) and (REPO / v).is_file()]
            if len(files) != 1:
                out.append((here, val, None, f"ambiguous: {len(files)} sibling files"))
                continue
            target = REPO / files[0]
        elif (REPO / key).is_file():
            target = REPO / key
        if target is None:
            out.append((here, val, None, "no rule"))
            continue
        if not target.is_file():
            out.append((here, val, None, f"missing {target}"))
            continue
        new = sha(target)
        out.append((here, val, new, "ok"))
        node[key] = new


def main() -> int:
    p = Path(sys.argv[1])
    check = "--check" in sys.argv
    cfg = json.loads(p.read_text(encoding="utf-8"))
    out = []
    walk(cfg, cfg, out)
    bad = [o for o in out if o[3] != "ok"]
    changed = [o for o in out if o[3] == "ok" and o[1] != o[2]]
    for o in bad:
        print("PROBLEM", o[0], o[3])
    print(f"{p.name}: {len(out)} pin keys, {len(changed)} changed, {len(bad)} problems")
    if not check and not bad:
        p.write_text(json.dumps(cfg, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print("written")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
