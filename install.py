#!/usr/bin/env python3
"""Install and reload the applet in the current Cinnamon desktop session."""
import shutil
import subprocess
from pathlib import Path

UUID = 'codex-usage@local'
source = Path(__file__).resolve().parent
destination = Path.home() / '.local/share/cinnamon/applets' / UUID
destination.mkdir(parents=True, exist_ok=True)
for name in ('applet.js', 'usage.py', 'enable.py', 'metadata.json'):
    shutil.copy2(source / name, destination / name)
subprocess.run(['/usr/bin/python3', str(destination / 'enable.py')], check=True)

from gi.repository import Gio, GLib

try:
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    reply = bus.call_sync(
        'org.Cinnamon', '/org/Cinnamon', 'org.Cinnamon', 'Eval',
        GLib.Variant('(s)', (
            f'imports.ui.extension.reloadExtension("{UUID}", imports.ui.extension.Type.APPLET)',
        )), GLib.VariantType.new('(bs)'), Gio.DBusCallFlags.NONE, 10000, None)
    success, result = reply.unpack()
    if not success:
        raise RuntimeError(result)
    print('Installed and reloaded Codex usage applet.')
except (GLib.Error, RuntimeError) as error:
    print(f'Installed; live reload was unavailable: {error}')
    print('Log out and back in to load the updated applet.')
