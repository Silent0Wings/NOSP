# Harness finding: backslashes halved before bash sees the command (2026-10-14)

**Backlog:** `harness-heredoc-backslash-halving` (`todo.md`, 2026-10-14 session findings). **Scope:** this agent harness's Bash tool (Git Bash on Windows 11), not NOSP code.

## Minimal repro (run 2026-10-14)

Typed into the Bash tool, two independent paths:

1. Quoted heredoc to Python: `python - <<'EOF'` with the source line `s = "\\n"` then `print(len(s), repr(s))`.
   - **Expected:** Python sees `"\\n"` → `len 2`, `'\\n'`.
   - **Observed:** `len 1`, `'\n'`, i.e. Python received `"\n"` (a newline escape).
2. `printf '%s\n' 's = "\\n"' ... > bs.py` (single quotes: bash itself never alters backslashes there).
   - **Observed file content:** `s = "\n"`. The doubled backslash was already halved.

Because path 2 halves inside single quotes, the halving happens **in the tool's command transport, before bash parses the command**. It is not heredoc processing. Every literal `\\` typed into a command arrives as `\`.

## Impact seen

The first `CMakeLists.txt` edit of the `cmake-glob-hygiene` pass (written through `python - <<'EOF'`) came out with `"\n"` string escapes turned into real newlines and `\\.cpp` regexes turned into `\.cpp`. It was caught by reading the file back and repaired with the Edit tool before any configure ran.

## Rule

Write escaped text (C/C++/CMake string escapes, regexes, Windows paths) through the Edit / Write tools or a script file written with them. Never inline it in a Bash command. Read the result back when a shell edit was unavoidable.

## Not established

Whether this depends on the harness version, and whether the PowerShell tool behaves the same. Neither was tested; record the version string on the next check.
