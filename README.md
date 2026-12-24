# AI Usage Applet

A Cinnamon panel applet that shows how much of your Claude, Codex and Gemini plan
limits you have used. Example label: `👾 42% 🌀 61% ✨ 7%`
(👾 Claude, 🌀 Codex, ✨ Gemini).

- Each number is percent **used** of the 5-hour window. If the weekly window is at
  95% or more, the weekly number is shown instead. With no 5-hour window, it is the
  window closest to full. Model-only Claude limits count only if there is no other window.
- Hover to see every window. Click to see reset countdowns and when the data was reported.
- Only the windows your plan reports are shown.

## 1. Requirements

1. Linux with the Cinnamon desktop (tested on Cinnamon 6.6.9).
2. Python 3.7 or newer at `/usr/bin/python3` (tested on 3.12). No extra packages.
3. The CLI for each provider you want. Each one is optional:
   - Claude: Claude Code (`claude`)
   - Codex: the Codex CLI (`codex`)
   - Gemini: the Antigravity CLI (`agy`)

The scripts look for each CLI on your `PATH`, then in `~/.local/bin`.

A provider with no data shows `—` (for example `✨ —`). Without its CLI, Claude or
Codex can still show numbers from local files (see Privacy).

## 2. Sign in

Sign in to each CLI you use:

1. `claude auth login`
2. `codex login`
3. `agy login`

## 3. Install

1. `git clone <repo-url> ai-usage-applet`
2. `cd ai-usage-applet`
3. `mkdir -p ~/.local/share/cinnamon/applets`
4. `cp -r *@usage-gauge ~/.local/share/cinnamon/applets/`
5. Right-click the panel, open **Applets**, and add **AI usage** to the panel.

Copy all four folders. Only **AI usage** is an applet. The other three hold the
scripts it runs.

## 4. Optional: Claude status line

This saves Claude's limits while you use Claude Code. It replaces any status line
you already have.

1. `cp claude-statusline/statusline-usage.py ~/.claude/`
2. Add this inside the top-level `{ }` of `~/.claude/settings.json`:

```json
"statusLine": {"type": "command", "command": "python3 \"$HOME/.claude/statusline-usage.py\""}
```

## 5. Using it

- It refreshes when it loads and every 5 minutes. Click it, then **Refresh now**, to
  refresh sooner.
- `…` means the first refresh is still running.
- Each model's number turns amber at 80% or more, and red at 95% or more.
- `(stale)` means the data is over an hour old.
- **Last updated** is when the applet last ran the scripts. **Reported** is when the
  data was fetched.
- A window whose reset time has passed shows as reset (0%).

Cache files:

- `~/.cache/usage-gauge/` (`claude.json`, `codex.json`, `gemini.json`)
- `~/.claude/usage-gauge/rate_limits.json` (status line only)

## 6. Update

1. `git pull`
2. `rm -r ~/.local/share/cinnamon/applets/{ai,claude,codex,gemini}-usage@usage-gauge`
3. `cp -r *@usage-gauge ~/.local/share/cinnamon/applets/`
4. Reload the applet (or log out and in):

```sh
dbus-send --session --dest=org.Cinnamon.LookingGlass /org/Cinnamon/LookingGlass \
  org.Cinnamon.LookingGlass.ReloadExtension string:'ai-usage@usage-gauge' string:'APPLET'
```

## 7. Uninstall

1. Right-click the applet and remove it from the panel.
2. `rm -r ~/.local/share/cinnamon/applets/{ai,claude,codex,gemini}-usage@usage-gauge`
3. `rm -rf ~/.cache/usage-gauge ~/.claude/usage-gauge`
4. If you did step 4 above: delete `~/.claude/statusline-usage.py` and the
   `statusLine` entry in `~/.claude/settings.json`.

## 8. Troubleshooting

Run a provider's script by hand to see what it returns (`claude`, `codex` or `gemini`):

```sh
/usr/bin/python3 ~/.local/share/cinnamon/applets/claude-usage@usage-gauge/usage.py --fetch
```

The `error` field says why a refresh failed.

- **CLI not found** (`No such file or directory`): install it, or link it into
  `~/.local/bin`. The applet may see a different `PATH` than your terminal.
- **CLI hangs or does not answer:** the script gives up after 20 seconds.
- **`refresh failed` in the click panel:** old numbers stay, if there are any. Check
  that you are signed in.
- **`no data`:** nothing has been fetched yet and the refresh is not working. Run
  the command above.

## Privacy

The scripts do not read credentials and do not send a prompt to a model. Each CLI
uses its own sign-in and may contact its provider.

What the scripts read:

- Claude: the reply to Claude Code's `get_usage` request, and the status line snapshot.
- Codex: the reply to `codex app-server`'s `account/rateLimits/read`. It also opens the
  20 most recently changed session logs under `~/.codex/sessions` (these hold your
  chats) and keeps only the rate-limit records.
- Gemini: the output of `agy usage --json`, "Gemini Models" group only.

What they store: usage percentages, reset times, window lengths and model names, in
the cache files listed above. The status line saves the `rate_limits` block Claude
Code gives it, as is.

## Tests

From the repo folder. The CLIs are not needed.

1. `python3 -B test_gemini.py`
2. `python3 -B test_fetch_hang.py`
