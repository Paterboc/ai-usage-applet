#!/usr/bin/env python3
"""Enable the applet without replacing any existing panel items."""
import json
from datetime import datetime
from pathlib import Path
from gi.repository import Gio

UUID = 'claude-usage@usage-gauge'
settings = Gio.Settings.new('org.cinnamon')
enabled = list(settings.get_strv('enabled-applets'))
if any(UUID in item.split(':') for item in enabled):
    print('Claude usage applet is already enabled.')
else:
    backup = Path.home() / '.local/share/cinnamon/applets' / UUID / 'panel-settings-before.json'
    if not backup.exists():
        backup.write_text(json.dumps({'enabled-applets': enabled,
                                     'next-applet-id': settings.get_int('next-applet-id'),
                                     'saved_at': datetime.now().isoformat()}, indent=2) + '\n')
    panel = enabled[0].split(':')[0] if enabled else 'panel1'
    right = [item.split(':') for item in enabled
             if item.startswith(panel + ':right:')]
    position = max((int(item[2]) for item in right), default=-1) + 1
    instance = max(settings.get_int('next-applet-id'),
                   max((int(item.split(':')[4]) for item in enabled), default=-1) + 1)
    settings.set_int('next-applet-id', instance + 1)
    enabled.append(f'{panel}:right:{position}:{UUID}:{instance}')
    if not settings.set_strv('enabled-applets', enabled):
        raise RuntimeError('Could not enable the applet')
    Gio.Settings.sync()
    print(f'Enabled {UUID} on {panel} (instance {instance}).')

# Put the indicator immediately before the clock, preserving other items' order.
enabled = list(settings.get_strv('enabled-applets'))
clock = next((item.split(':') for item in enabled
              if item.split(':')[3] == 'calendar@cinnamon.org'), None)
if clock:
    applet = next(item.split(':') for item in enabled if item.split(':')[3] == UUID)
    zone = [item.split(':') for item in enabled
            if item.split(':')[:2] == clock[:2] and item.split(':')[3] != UUID]
    zone.sort(key=lambda item: int(item[2]))
    index = next(i for i, item in enumerate(zone) if item[4] == clock[4])
    applet[:2] = clock[:2]
    zone.insert(index, applet)
    others = [item for item in enabled
              if item.split(':')[:2] != clock[:2] and item.split(':')[3] != UUID]
    for position, item in enumerate(zone):
        item[2] = str(position)
    if not settings.set_strv('enabled-applets', others + [':'.join(item) for item in zone]):
        raise RuntimeError('Could not move the applet')
    Gio.Settings.sync()
    print('Placed Claude usage immediately before the clock.')
