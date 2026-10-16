"""
Source-adapter contract of the NOSP review viewer (plan_example_review_viewer.md
Stage 1 Item 2).

A source discovers runnable items, says which actions each item has, turns an
action into a command line, and reads an item's latest result back from the
artifacts the example itself wrote. The viewer core never names a source,
executable or file layout. Adding a family = one module in this package that
exposes ``make_source(repo) -> Source``.
"""
from __future__ import annotations

import importlib
import importlib.util
import pkgutil
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Literal, Optional, Protocol, Union

Status = Literal["good", "bad", "incomplete", "error", "not_run"]
CheckStatus = Literal["pass", "fail", "n/a"]


class SourceUnavailable(RuntimeError):
    """Discovery cannot run (e.g. the build has no manifest yet)."""


@dataclass(frozen=True)
class Item:
    key: str            # "<source.id>:<stable id>"
    title: str
    group: str
    summary: str
    order: int
    meta: dict = field(default_factory=dict, compare=False, hash=False)


@dataclass(frozen=True)
class Action:
    id: str
    label: str
    queued: bool = True            # False -> detached (open live)
    needs_confirm: bool = False
    est_seconds: Optional[float] = None


@dataclass(frozen=True)
class JobSpec:
    argv: List[str]
    cwd: Path
    out_dir: Path
    log_name: str
    env: Dict[str, str] = field(default_factory=dict)


@dataclass
class Check:
    name: str
    status: CheckStatus
    detail: str = ""
    where: str = ""


@dataclass
class Visual:
    path: Path
    caption: str
    group: str = ""


@dataclass
class Report:
    path: Path
    title: str


@dataclass
class StageRow:
    name: str
    seconds: Optional[float]
    done: bool


@dataclass
class Result:
    status: Status
    headline: str = ""
    why: str = ""
    checks: List[Check] = field(default_factory=list)
    metrics: Dict[str, Union[float, str]] = field(default_factory=dict)
    gate: Optional[str] = None
    visuals: List[Visual] = field(default_factory=list)
    narration: List[str] = field(default_factory=list)
    reports: List[Report] = field(default_factory=list)
    timeline: List[StageRow] = field(default_factory=list)
    logs: List[Path] = field(default_factory=list)
    ran_utc: Optional[str] = None
    variant: Optional[str] = None
    kind: str = ""                 # "step" / "playground": picks interpret.py's wording


class Source(Protocol):
    id: str
    label: str

    def discover(self) -> List[Item]: ...
    def actions(self, item: Item) -> List[Action]: ...
    def command(self, item: Item, action: str) -> JobSpec: ...
    def collect(self, item: Item) -> Result: ...
    def fingerprint(self, item: Item) -> Optional[str]: ...
    def allowed_roots(self) -> List[Path]: ...


@dataclass
class BrokenSource:
    """A module that failed to import or construct: shown, never fatal."""
    id: str
    error: str
    label: str = ""

    def __post_init__(self):
        self.label = self.label or f"{self.id} (broken)"

    def discover(self) -> List[Item]:
        raise SourceUnavailable(self.error)

    def actions(self, item: Item) -> List[Action]:
        return []

    def command(self, item: Item, action: str) -> JobSpec:
        raise SourceUnavailable(self.error)

    def collect(self, item: Item) -> Result:
        return Result(status="error", why=self.error)

    def fingerprint(self, item: Item) -> Optional[str]:
        return None

    def allowed_roots(self) -> List[Path]:
        return []


def load_all(repo: Path, package: str = __name__, path: Optional[List[str]] = None) -> list:
    """Import every module of this package (or of `path`, for tests) and call its
    make_source(repo). A module that raises becomes a BrokenSource."""
    out = []
    search = path if path is not None else __path__  # type: ignore[name-defined]
    for info in sorted(pkgutil.iter_modules(search), key=lambda m: m.name):
        if info.name.startswith("_"):
            continue
        try:
            if path is not None:
                spec = info.module_finder.find_spec(info.name)  # type: ignore[union-attr]
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
            else:
                mod = importlib.import_module(f"{package}.{info.name}")
            out.append(mod.make_source(repo))
        except Exception:  # noqa: BLE001 -- a broken adapter is shown, never fatal
            out.append(BrokenSource(id=info.name, error=traceback.format_exc(limit=3)))
    return out
