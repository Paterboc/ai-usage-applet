# Codex Usage Applet

A small Cinnamon taskbar indicator showing the percentage of Codex allowance
remaining, such as **Codex 75%**, in light purple (`#d8b4fe`). It sits immediately
to the left of the clock.

## Install

Requires the Cinnamon desktop, Python 3, and PyGObject (provided by the current
desktop installation).

```sh
python3 install.py
```

Run this from your Cinnamon desktop session. The installer copies the applet into
`~/.local/share/cinnamon/applets/codex-usage@local`, enables it, places it before
the clock, and reloads it. Run the installer again after changing the source.
The first installation saves the previous panel settings locally in
`panel-settings-before.json`; that personal settings file is excluded from Git.

## Updates

- Watches directories under `~/.codex/sessions` for new or changed session logs.
- Combines bursts of changes into an update after about one second.
- Checks every five minutes as a fallback; clicking also refreshes.
- Shows the reset time and last reported usage on hover.
- When multiple allowance windows exist, displays the smallest remaining percentage.
- Displays a dash after a reported reset passes until a fresh report arrives.

The percentage comes from Codex's local usage reports, so it changes when Codex
records new usage. This applet does not query the account API, read credentials,
or initiate model requests. It examines the 20 most recently modified session
logs and selects the newest usable report by timestamp.

## Files

- `applet.js`: Cinnamon text applet, file watchers, refresh, and styling.
- `usage.py`: local report reader and percentage/tooltip formatting.
- `enable.py`: enablement and placement before the clock.
- `metadata.json`: Cinnamon applet metadata.
- `install.py`: installation and live reload.

To remove the indicator, right-click it and choose Cinnamon's remove option.
