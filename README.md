# AI Usage Applet

A Cinnamon panel applet showing Claude, Codex and Gemini plan usage, e.g. `👾 42% 🌀 61% ✨ 7%`.
The label turns amber at 80% and red at 95%. Click it for every limit window and
its reset countdown. Only the windows your plan reports are shown, so it adapts to
the subscription tier (e.g. no 5-hour line when the plan has no 5-hour limit).

## Layout

- `ai-usage@usage-gauge/` - the panel applet (label + click panel).
- `claude-usage@usage-gauge/` - `usage.py` (reads local snapshots) and `fetch.py` (asks
  Claude Code for live usage via its read-only `get_usage` control request).
- `codex-usage@usage-gauge/` - `usage.py` and `fetch.py` (asks `codex app-server` for
  `account/rateLimits/read`). Window names come from the window length.
- `gemini-usage@usage-gauge/` - `usage.py` and `fetch.py` (runs the Antigravity CLI's
  `agy usage --json`, "Gemini Models" group only). Data scripts only, not an applet.
  Check: `python3 -B test_gemini.py`.
- `claude-statusline/statusline-usage.py` - optional Claude Code status line that
  also saves the rate-limit snapshot.

No script reads credentials or calls a model. Caches live in `~/.cache/usage-gauge/`
and `~/.claude/usage-gauge/`.

## Install

Copy the four `*@usage-gauge` folders to `~/.local/share/cinnamon/applets/`, then add
**AI usage** to the panel (Applets settings). Optional status line, in
`~/.claude/settings.json`:

```json
"statusLine": {"type": "command", "command": "python3 \"$HOME/.claude/statusline-usage.py\""}
```

after copying `claude-statusline/statusline-usage.py` to `~/.claude/`.
