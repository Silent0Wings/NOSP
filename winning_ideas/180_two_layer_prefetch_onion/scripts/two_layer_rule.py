"""Idea 180: the two-layer onion cache rule (host side, pure Python, no GPU).

Layer 1 is the winners' cache, copied from idea 165's scripts/onion_rule.py (K anchors, ring or least-recently-used
store, linear search, the V2 zone test). With layer 2 off, or when a prefetch is missing, late or wrong, every decision
is the winners' decision.

Layer 2 adds ONE spare anchor slot. While the camera is served by a stored anchor, the predictor (predict_rule.py)
marches the camera's arc ahead; when the zone edge is at most `lead` frames away, one network run is issued for an
anchor placed ahead of the edge and its list goes into the spare slot. The frame that leaves the old zone finds the
spare by the normal zone test: a hit, no work. The spare is then promoted into the winners' store (the slot the
winners' store rule would have filled on a miss), and the slot it replaces becomes the new spare. The anchor it
replaced stays usable there (a "retired" anchor) until the next prefetch overwrites it.

Rules of layer 2 (all mirrored by the tool):
    cap          at most one prefetch run per frame, and none in a frame where layer 1 ran the network
    split        a prefetch may be spread over `split` frames (part ranges); it is usable `split` frames after it starts;
                 a frame where layer 1 runs the network pauses it
    cover test   no prefetch when the predicted exit point is already inside a stored anchor or the spare
    switch-off   when more than half of the last `window` finished prefetches were never used (at least `min_outcomes`
                 of them), layer 2 sleeps for `sleep_frames` frames
    modes        "off" (the winners), "arc" (this idea, first rule: the arm two160_v1), "pf158" (idea 158's rule: the
                 point 3 steps ahead), "arc2" (this idea, the improved rule of 2026-11-25: the arm two160)

Mode "arc2" (fast turns; every part has its own switch, all mirrored by the tool):
    centred      a prefetch anchor is placed so that the frames it will serve sit in the middle of its zone (from the
                 first frame outside the old zone, half the whole number of steps a zone holds); no edge search
    miss_ahead   a miss with a confident motion computes that ahead-centred anchor instead of the camera's own, so the
                 miss already buys the next frames; without a confident motion, or while layer 2 sleeps, the miss is
                 the winners' miss, unchanged
    wide_steps   when one step is wider than the zone holds, the zone of the NEW anchor grows just enough to hold
                 `wide_steps` steps, never above zone_max_deg (the quality cost is reported: reuse angle, wide share)
    chain        up to `chain` spare lists; in a frame that already runs the network, layer 2 may also run the zones
                 after the next one, as far as lead + chain_frames frames ahead (k zones ahead, one compute phase)
    same_frame   layer 2 may run in a frame where layer 1 ran (cap: 1 + chain runs per frame, strict)
    retire_miss  a miss writes into a spare list that holds no pending prefetch, so the list it replaces stays usable

Zone arithmetic: "float64" (plain Python floats, fast) or "float32" (the tool's InsideBall, as idea 165's rule).
"""
from __future__ import annotations

import math
from collections import deque
from dataclasses import asdict, dataclass
from typing import Deque, List, Optional, Sequence, Tuple

import numpy as np

import predict_rule as P

K_MIN, K_MAX = 1, 255
STORES = ("ring", "lru")
MODES = ("off", "arc", "pf158", "arc2")
WIDE_SLACK = 1.001   # a widened zone holds its steps with this much room (rounding)


@dataclass(frozen=True)
class TwoLayerConfig:
    """One arm. The defaults of layer 1 are winner 160's setting (idea 149's V2): one anchor, zone 2, ring store."""

    K: int = 1
    zone_deg: float = 2.0
    shells_per_octave: float = 2.0
    store: str = "ring"
    mode: str = "off"            # layer 2
    lead: int = 2                # L: prefetch when the edge is at most this many frames away
    split: int = 1               # C: frames one prefetch run is spread over
    share: float = 0.25          # confidence: the last two angular velocities agree within this share
    margin: float = 0.10         # the exit point sits this share of half a zone inside the new zone
    use_accel: bool = True       # the march uses the angular acceleration
    keep_retired: bool = True    # an anchor replaced by a promoted prefetch stays usable in the spare slot
    ahead_158: int = 3           # mode pf158: steps ahead
    window: int = 64             # switch-off: finished prefetches looked at
    min_outcomes: int = 8        # switch-off: needs at least this many finished prefetches
    sleep_frames: int = 64       # switch-off: frames layer 2 stays quiet
    # mode arc2 only (the improved rule)
    miss_ahead: bool = False     # a confident miss computes the ahead-centred anchor
    wide_steps: int = 0          # 0: never widen; n: a new anchor's zone holds at least n steps of the camera
    zone_max_deg: float = 4.0    # a widened zone never exceeds this (winner 165's zone)
    chain: int = 1               # spare lists = most prefetch runs per frame
    chain_frames: int = 8        # zones after the next one are prefetched at most lead + this many frames ahead
    same_frame: bool = False     # layer 2 may run in a frame where layer 1 ran the network
    retire_miss: bool = False    # a miss keeps the list it replaces (in a spare list with no pending prefetch)

    def __post_init__(self) -> None:
        if not (K_MIN <= self.K <= K_MAX) or int(self.K) != self.K:
            raise ValueError(f"K must be an integer in {K_MIN}..{K_MAX}, got {self.K}")
        if not (self.zone_deg > 0.0) or self.zone_deg > 8.0:
            raise ValueError("zone_deg must be > 0 and at most 8")
        if not (self.shells_per_octave > 0.0):
            raise ValueError("shells_per_octave must be > 0")
        if self.store not in STORES:
            raise ValueError(f"store must be one of {STORES}")
        if self.mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")
        if not (1 <= self.lead <= 64) or not (1 <= self.split <= 16):
            raise ValueError("lead must be in 1..64 and split in 1..16")
        if self.split > self.lead and self.mode == "arc":
            raise ValueError("a prefetch spread over more frames than the lead can never be ready in time")
        if not (0.0 <= self.share <= 1.0) or not (0.0 <= self.margin < 1.0):
            raise ValueError("share must be in [0, 1] and margin in [0, 1)")
        if self.window < 1 or self.min_outcomes < 1 or self.min_outcomes > self.window or self.sleep_frames < 0:
            raise ValueError("bad switch-off numbers")
        if self.ahead_158 < 1:
            raise ValueError("ahead_158 must be at least 1")
        if not (1 <= self.chain <= 4) or not (0 <= self.chain_frames <= 64) or not (0 <= self.wide_steps <= 8):
            raise ValueError("chain must be in 1..4, chain_frames in 0..64 and wide_steps in 0..8")
        if self.zone_max_deg > 8.0 or (self.wide_steps > 0 and self.zone_max_deg < self.zone_deg):
            raise ValueError("zone_max_deg must be at least zone_deg and at most 8")
        if self.mode == "arc2" and self.split != 1:
            raise ValueError("mode arc2 runs a prefetch in one frame (split 1)")
        if self.mode != "arc2" and (self.miss_ahead or self.wide_steps or self.chain != 1 or self.same_frame or self.retire_miss):
            raise ValueError("miss_ahead, wide_steps, chain, same_frame and retire_miss belong to mode arc2")

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(d: dict) -> "TwoLayerConfig":
        extra = set(d) - set(TwoLayerConfig.__dataclass_fields__)
        if extra:
            raise ValueError(f"unknown two-layer keys: {sorted(extra)}")
        return TwoLayerConfig(**d)


def _dot32(a, b):
    """The tool's Dot (x149_math.hpp): a.x * b.x + a.y * b.y + a.z * b.z in float32, left to right. NOT np.dot: BLAS
    sums in another order, which moves the cosine by one float32 step; at 1 degree that is 0.0004 degrees, enough to
    flip a frame that sits on the zone edge (winner 160's own path puts a frame there every 8 frames)."""
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def inside_ball32(eye, stored, rig, zone_deg: float, shells_per_octave: float) -> bool:
    """The tool's InsideBall (idea 149's code, float), operation for operation and in the tool's order. Idea 165's
    onion_rule.inside_ball (float32 branch) is the same test with np.dot; see _dot32 for why that is not used here."""
    f = np.float32
    e, s, r = np.asarray(eye, f), np.asarray(stored, f), np.asarray(rig, f)
    a = (e[0] - r[0], e[1] - r[1], e[2] - r[2])
    b = (s[0] - r[0], s[1] - r[1], s[2] - r[2])
    la = max(np.sqrt(_dot32(a, a)), f(1e-12))
    lb = max(np.sqrt(_dot32(b, b)), f(1e-12))
    cosang = min(max(_dot32(a, b) / (la * lb), f(-1.0)), f(1.0))
    ang = f(np.arccos(cosang)) * f(180.0) / f(3.14159265358979)
    return bool(ang <= f(0.5) * f(zone_deg) and abs(np.log2(la / lb)) <= f(0.5) / f(shells_per_octave))


def inside_ball64(eye, stored, rig, zone_deg: float, shells_per_octave: float) -> bool:
    """The same test in double precision on plain floats (idea 165's float64 branch, without numpy)."""
    ax, ay, az = eye[0] - rig[0], eye[1] - rig[1], eye[2] - rig[2]
    bx, by, bz = stored[0] - rig[0], stored[1] - rig[1], stored[2] - rig[2]
    la = max(math.sqrt(ax * ax + ay * ay + az * az), 1e-12)
    lb = max(math.sqrt(bx * bx + by * by + bz * bz), 1e-12)
    c = min(1.0, max(-1.0, (ax * bx + ay * by + az * bz) / (la * lb)))
    return math.degrees(math.acos(c)) <= 0.5 * zone_deg and abs(math.log2(la / lb)) <= 0.5 / shells_per_octave


class TwoLayerCache:
    """K stored anchors (layer 1, the winners' store) and one spare slot (layer 2). Only decisions are made here; the
    lists live on the GPU in the tool."""

    def __init__(self, cfg: TwoLayerConfig, rig, unit: float, arithmetic: str = "float64") -> None:
        if arithmetic not in ("float64", "float32"):
            raise ValueError("arithmetic is float64 or float32")
        self.cfg = cfg
        self.rig = tuple(float(v) for v in rig)
        self.unit = float(unit)
        self._ball = inside_ball32 if arithmetic == "float32" else inside_ball64
        self.reset()

    def _inside(self, eye, stored) -> bool:
        return self._ball(eye, stored, self.rig, self.cfg.zone_deg, self.cfg.shells_per_octave)

    def reset(self) -> None:
        K = self.cfg.K
        # layer 1: the winners' store
        self.eye: List[Optional[Tuple[float, float, float]]] = [None] * K
        self.frame = [-1] * K
        self.used = [-1] * K
        self.ring_next = 0
        self.clock = 0
        self.zone = [float(self.cfg.zone_deg)] * K   # each anchor's own zone (mode arc2 may widen a new one)
        self.sp: List[Optional[dict]] = [None] * self.cfg.chain   # mode arc2: the spare lists (eye, zone, ready, retired)
        self.work_frames = 0          # frames with at least one network run (layer 1 or layer 2)
        # layer 2
        self.spare: Optional[Tuple[float, float, float]] = None
        self.spare_ready = 0          # the first frame the spare may serve
        self.spare_left = 0           # frames of work still to do (split)
        self.spare_retired = False    # the spare holds a retired anchor (a list layer 1 gave up), not a prefetch
        self.history: Deque[Tuple[float, float, float]] = deque(maxlen=3)
        self.outcomes: Deque[bool] = deque(maxlen=self.cfg.window)
        self.sleep_until = 0
        # totals since the reset
        self.issued = self.used_pf = self.wasted = self.sleeps = 0

    # ---- layer 1: the winners' store and lookup (idea 165's rule) ------------------------------------------------
    def _slot_for_store(self) -> int:
        for s in range(self.cfg.K):
            if self.eye[s] is None:
                return s
        if self.cfg.store == "ring":
            s = self.ring_next
            self.ring_next = (self.ring_next + 1) % self.cfg.K
            return s
        return int(np.argmin(np.asarray(self.used)))

    def _put(self, slot: int, eye, frame: int) -> None:
        self.eye[slot] = (float(eye[0]), float(eye[1]), float(eye[2]))
        self.frame[slot] = frame
        self.clock += 1
        self.used[slot] = self.clock

    def lookup(self, eye) -> Tuple[Optional[int], int]:
        """(slot, comparisons): the first stored anchor, in slot order, whose zone holds the eye."""
        comparisons = 0
        for s in range(self.cfg.K):
            if self.eye[s] is None:
                continue
            comparisons += 1
            if self._ball(eye, self.eye[s], self.rig, self.zone[s], self.cfg.shells_per_octave):
                return s, comparisons
        return None, comparisons

    # ---- layer 2 ------------------------------------------------------------------------------------------------
    def _outcome(self, used: bool, frame: int) -> None:
        """A prefetch finished: used (promoted) or wasted (overwritten before any hit). Drives the switch-off."""
        if used:
            self.used_pf += 1
        else:
            self.wasted += 1
        self.outcomes.append(used)
        n = len(self.outcomes)
        if n >= self.cfg.min_outcomes and 2 * sum(1 for o in self.outcomes if not o) > n:
            self.sleep_until = frame + 1 + self.cfg.sleep_frames
            self.outcomes.clear()
            self.sleeps += 1

    def _covered(self, eye) -> Tuple[bool, int]:
        """Is this point already inside a stored anchor or the spare? (covered, comparisons)."""
        comparisons = 0
        for s in range(self.cfg.K):
            if self.eye[s] is None:
                continue
            comparisons += 1
            if inside_ball64(eye, self.eye[s], self.rig, self.cfg.zone_deg, self.cfg.shells_per_octave):
                return True, comparisons
        if self.spare is not None:
            comparisons += 1
            if inside_ball64(eye, self.spare, self.rig, self.cfg.zone_deg, self.cfg.shells_per_octave):
                return True, comparisons
        return False, comparisons

    def _candidate(self, serving) -> Tuple[Optional[Tuple[float, float, float]], Optional[Tuple[float, float, float]], int]:
        """(anchor to prefetch, the point it must cover, frames to the edge) or (None, None, 0)."""
        cfg = self.cfg
        h = self.history
        if cfg.mode == "arc":
            if len(h) < 3:
                return None, None, 0
            m = P.motion_of(h[0], h[1], h[2], self.rig, cfg.share)
            if not m.confident:
                return None, None, 0
            ad, al = P.dir_logdist(serving, self.rig)
            ex = P.frames_to_edge(m, ad, al, cfg.zone_deg, cfg.shells_per_octave, cfg.lead, cfg.use_accel)
            if ex is None:
                return None, None, 0
            anchor = P.anchor_ahead(ex, m, self.rig, cfg.zone_deg, cfg.shells_per_octave, cfg.margin)
            if anchor is None:
                return None, None, 0
            # the cover test asks about the first frame outside the serving zone: is it already stored?
            r = 2.0 ** ex.pl
            first_out = (self.rig[0] + ex.pd[0] * r, self.rig[1] + ex.pd[1] * r, self.rig[2] + ex.pd[2] * r)
            return anchor, first_out, ex.frames
        if cfg.mode == "pf158":
            if len(h) < 2:
                return None, None, 0
            pp = P.prefetch_point_158(h[-2], h[-1], cfg.ahead_158)
            return pp, pp, cfg.ahead_158
        return None, None, 0

    def step(self, eye, frame: int) -> dict:
        """One camera frame. Returns what the frame cost: runs (layer 1 network runs, 0 or 1), prefetch_started (0 or
        1), prefetch_work (the share of a network run layer 2 did in this frame), hit, spare_hit, comparisons."""
        cfg = self.cfg
        e = (float(eye[0]), float(eye[1]), float(eye[2]))
        if cfg.mode == "arc2":
            return self._step2(e, frame)
        self.history.append(e)
        slot, comparisons = self.lookup(e)
        runs = 0
        spare_hit = retired_hit = False
        if slot is None and self.spare is not None and self.spare_left == 0 and frame >= self.spare_ready:
            comparisons += 1
            if self._inside(e, self.spare):
                # promotion: the spare takes the slot the winners' store would have filled; that slot's list is free
                slot = self._slot_for_store()
                old, was_retired = self.eye[slot], self.spare_retired
                self._put(slot, self.spare, frame)
                # the replaced anchor's list is still on the GPU: it stays usable in the spare slot until the next
                # prefetch overwrites it (keep_retired; costs nothing)
                self.spare = old if cfg.keep_retired else None
                self.spare_retired = self.spare is not None
                spare_hit = True
                retired_hit = was_retired
                if not was_retired:
                    self._outcome(True, frame)
        if slot is None:
            slot = self._slot_for_store()
            self._put(slot, e, frame)
            runs = 1
        elif not spare_hit:
            self.clock += 1
            self.used[slot] = self.clock
        hit = runs == 0

        started = 0
        work = 0.0
        if cfg.mode != "off" and runs == 0:
            if self.spare_left > 0:
                # a split prefetch goes on: one more part range this frame
                self.spare_left -= 1
                work = 1.0 / cfg.split
                if self.spare_left == 0:
                    self.spare_ready = frame + 1
            elif frame >= self.sleep_until:
                anchor, must_cover, _ = self._candidate(self.eye[slot])
                if anchor is not None:
                    covered, c2 = self._covered(must_cover)
                    comparisons += c2
                    if not covered:
                        if self.spare is not None and not self.spare_retired:
                            self._outcome(False, frame)  # the old prefetch was never used
                        if frame >= self.sleep_until:    # the outcome above may have put layer 2 to sleep
                            self.spare = anchor
                            self.spare_retired = False
                            self.spare_left = cfg.split - 1
                            self.spare_ready = frame + 1 if self.spare_left == 0 else 1 << 60
                            self.issued += 1
                            started = 1
                            work = 1.0 / cfg.split
                        else:
                            self.spare = None
                            self.spare_retired = False
        self.work_frames += 1 if (runs or work > 0.0) else 0
        return dict(hit=hit, runs=runs, slot=slot, spare_hit=spare_hit, retired_hit=retired_hit, prefetch_started=started, prefetch_work=work,
                    comparisons=comparisons, anchors=[self.spare] if started else [], zone=self.zone[slot],
                    serving=self.eye[slot])

    # ---- mode arc2: the improved rule (2026-11-25) ---------------------------------------------------------------
    def _zone_for(self, wn: float) -> float:
        """The zone of a NEW anchor for a camera turning wn radians per frame: the base zone, or just wide enough to
        hold `wide_steps` steps (with the margin), never above zone_max_deg."""
        cfg = self.cfg
        if cfg.wide_steps <= 0:
            return cfg.zone_deg
        need = cfg.wide_steps * math.degrees(wn) / (1.0 - cfg.margin) * WIDE_SLACK
        return min(cfg.zone_max_deg, max(cfg.zone_deg, need))

    def _victim(self, fresh) -> Optional[int]:
        """The spare list a new prefetch may write: an empty one, else a retired one, else the first pending
        prefetch (it is then wasted). Never a list filled in this frame."""
        for i, sp in enumerate(self.sp):
            if sp is None:
                return i
        for i, sp in enumerate(self.sp):
            if sp["retired"] and i not in fresh:
                return i
        for i, sp in enumerate(self.sp):
            if i not in fresh:
                return i
        return None

    def _step2(self, e, frame: int) -> dict:
        cfg = self.cfg
        shells = cfg.shells_per_octave
        self.history.append(e)
        comparisons = 0
        slot = None
        for s in range(cfg.K):
            if self.eye[s] is None:
                continue
            comparisons += 1
            if self._ball(e, self.eye[s], self.rig, self.zone[s], shells):
                slot = s
                break
        runs = 0
        spare_hit = retired_hit = False
        if slot is None:
            for i, sp in enumerate(self.sp):
                if sp is None or frame < sp["ready"]:
                    continue
                comparisons += 1
                if self._ball(e, sp["eye"], self.rig, sp["zone"], shells):
                    slot = self._slot_for_store()
                    old = None if self.eye[slot] is None else dict(eye=self.eye[slot], zone=self.zone[slot], ready=0, retired=True)
                    self._put(slot, sp["eye"], frame)
                    self.zone[slot] = sp["zone"]
                    self.sp[i] = old if cfg.keep_retired else None
                    spare_hit = True
                    retired_hit = sp["retired"]
                    if not sp["retired"]:
                        self._outcome(True, frame)
                    break
        # the motion of the last three eyes; None while layer 2 sleeps, or without a confident motion
        m = None
        h = self.history
        if len(h) == 3 and frame >= self.sleep_until:
            m = P.motion_of(h[0], h[1], h[2], self.rig, cfg.share)
            if not m.confident:
                m = None
        if slot is None:
            anchor, zone = e, cfg.zone_deg
            if m is not None and cfg.miss_ahead:
                w = P.add(m.w, m.a) if cfg.use_accel else m.w
                z = self._zone_for(P.norm(w))
                a2 = P.anchor_centred(m.d, m.l, w, m.vl, self.rig, z, shells, cfg.margin)
                if a2 is not None:
                    anchor, zone = a2, z
            slot = self._slot_for_store()
            if cfg.retire_miss and self.eye[slot] is not None:
                # the miss writes a spare list that holds no pending prefetch; the list it replaces stays usable there
                i = next((k for k, sp in enumerate(self.sp) if sp is None), None)
                if i is None:
                    i = next((k for k, sp in enumerate(self.sp) if sp["retired"]), None)
                if i is not None:
                    self.sp[i] = dict(eye=self.eye[slot], zone=self.zone[slot], ready=0, retired=True)
            self._put(slot, anchor, frame)
            self.zone[slot] = zone
            runs = 1
        elif not spare_hit:
            self.clock += 1
            self.used[slot] = self.clock
        hit = runs == 0

        started = 0
        anchors: List[Tuple[float, float, float]] = []
        if m is not None and (runs == 0 or cfg.same_frame):
            cur_eye, cur_zone = self.eye[slot], self.zone[slot]
            d, l, w = m.d, m.l, m.w
            j = 0
            fresh = set()
            for depth in range(cfg.chain):
                limit = cfg.lead if depth == 0 else cfg.lead + cfg.chain_frames
                ad, al = P.dir_logdist(cur_eye, self.rig)
                found = False
                nd, nl = d, l
                while j < limit:
                    j += 1
                    if cfg.use_accel and depth == 0:
                        w = P.add(w, m.a)
                    nd = P.rotate(d, w)
                    nl = l + m.vl
                    if not P.inside_zone(nd, nl, ad, al, cur_zone, shells):
                        found = True
                        break
                    d, l = nd, nl
                if not found:
                    break
                r = 2.0 ** nl
                first_out = (self.rig[0] + nd[0] * r, self.rig[1] + nd[1] * r, self.rig[2] + nd[2] * r)
                cov = None
                for s in range(cfg.K):
                    if self.eye[s] is None:
                        continue
                    comparisons += 1
                    if inside_ball64(first_out, self.eye[s], self.rig, self.zone[s], shells):
                        cov = (self.eye[s], self.zone[s])
                        break
                if cov is None:
                    for sp in self.sp:
                        if sp is None:
                            continue
                        comparisons += 1
                        if inside_ball64(first_out, sp["eye"], self.rig, sp["zone"], shells):
                            cov = (sp["eye"], sp["zone"])
                            break
                if cov is None:
                    z = self._zone_for(P.norm(w))
                    anchor = P.anchor_centred(nd, nl, w, m.vl, self.rig, z, shells, cfg.margin)
                    if anchor is None:
                        break
                    i = self._victim(fresh)
                    if i is None:
                        break
                    if self.sp[i] is not None and not self.sp[i]["retired"]:
                        self._outcome(False, frame)   # the old prefetch was never used
                        if frame < self.sleep_until:  # that put layer 2 to sleep
                            self.sp[i] = None
                            break
                    self.sp[i] = dict(eye=anchor, zone=z, ready=frame + 1, retired=False)
                    fresh.add(i)
                    self.issued += 1
                    started += 1
                    anchors.append(anchor)
                    cov = (anchor, z)
                if started == 0 and runs == 0:
                    break   # zones after the next one are only added to a frame that already runs the network
                cur_eye, cur_zone = cov
                d, l = nd, nl
        self.work_frames += 1 if (runs or started) else 0
        return dict(hit=hit, runs=runs, slot=slot, spare_hit=spare_hit, retired_hit=retired_hit, prefetch_started=started,
                    prefetch_work=float(started), comparisons=comparisons, anchors=anchors, zone=self.zone[slot],
                    serving=self.eye[slot])

    def pending(self) -> int:
        """Prefetches started and neither used nor overwritten yet."""
        if self.cfg.mode == "arc2":
            return sum(1 for sp in self.sp if sp is not None and not sp["retired"])
        return 1 if self.spare is not None and not self.spare_retired else 0


def run_passes(cfg: TwoLayerConfig, rig, unit: float, eyes: Sequence[Sequence[float]], passes: int = 2,
               arithmetic: str = "float64") -> dict:
    """One view as the tool walks it: the cache reset, then `passes` passes over the same path (cold, then warm).
    Returns the counts per pass and the totals."""
    cache = TwoLayerCache(cfg, rig, unit, arithmetic)
    counter = 0
    out = {"runs": [], "prefetch": [], "spare_hits": [], "comparisons": [], "work": []}
    for _ in range(passes):
        runs = pf = sh = cmp_ = 0
        work = 0.0
        for e in eyes:
            r = cache.step(e, counter)
            counter += 1
            runs += r["runs"]
            pf += r["prefetch_started"]
            sh += int(r["spare_hit"])
            cmp_ += r["comparisons"]
            work += r["prefetch_work"]
        out["runs"].append(runs)
        out["prefetch"].append(pf)
        out["spare_hits"].append(sh)
        out["comparisons"].append(cmp_)
        out["work"].append(work)
    out.update(frames=passes * len(eyes), issued=cache.issued, used=cache.used_pf, wasted=cache.wasted,
               unresolved=cache.pending(), sleeps=cache.sleeps)
    return out
