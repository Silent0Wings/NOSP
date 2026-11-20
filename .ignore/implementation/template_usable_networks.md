# Template: the usable-networks list

Tool: `tools/runq/usable_networks.py`. File: `usable_networks.json` in the run folder (schema 1). Old ideas are not
touched. Rule: a network is usable when its held-out hidden share is strictly between 1 % and 99 % and its file exists
with the recorded sha256. Limits are parameters (`make_rule`).

## When a new idea PUBLISHES networks

Write the list once the networks are final, after the sha256 is known (the file must exist):

```python
import sys; sys.path.insert(0, "tools/runq"); import usable_networks as UN
e = UN.make_entry(REPO, "T100k_1", 1337, "node_net_seed1337", rel_path, hidden_share_pct, views=n_views)
UN.write(run_dir / UN.FILE_NAME, "<idea folder name>", UN.make_rule(), [e, ...])
```

Call `make_entry` for every (mesh, seed, network). Keep one `make_rule()` for the whole file.

## When a new idea REUSES networks

Check the list before the first timed stage:

```python
import sys; sys.path.insert(0, "tools/runq"); import usable_networks as UN
entry = UN.require(parent_run / UN.FILE_NAME, "T100k_1", 1337, "node_net_seed1337")  # None or raises
```

- `require` raises `NotUsable` with the reason (one plain line): stop the flow before any timed stage.
- A missing list (`None`) for a parent that predates the rule is reported as "no list (parent predates the rule)",
  not as an error. The flow decides what to do; it does not crash.

Command line: `python tools/runq/usable_networks.py check|list <file>` and
`python tools/runq/usable_networks.py require <file> --mesh T100k_1 --seed 1337` (exit 0 usable, 4 not usable,
1 no list, 2 invalid).

## Notes

- `require` also checks the file's sha256 now; a changed network is refused.
- A network that hides 0 % or 100 % of the views is unusable and says so.
- The default rule is looser than idea 134's guard (`playground/134_occlusion_node_pruning_usable/scripts/usable_core.py`,
  `degenerate_reason`), which also refuses a mask the same on every view or shared by over 90 % of views. Use that
  guard in the publishing flow when those cases matter.
