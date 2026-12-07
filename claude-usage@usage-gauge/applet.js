const Applet = imports.ui.applet;
const PopupMenu = imports.ui.popupMenu;
const Gio = imports.gi.Gio;
const GLib = imports.gi.GLib;

class ClaudeUsageApplet extends Applet.TextApplet {
    constructor(metadata, orientation, panelHeight, instanceId) {
        super(orientation, panelHeight, instanceId);
        this._reader = GLib.build_filenamev([metadata.path, 'usage.py']);
        this._choiceFile = GLib.build_filenamev([GLib.get_user_config_dir(), 'usage-gauge', metadata.uuid + '.choice']);
        this._choice = this._loadChoice();
        this._removed = false;
        this._busy = false;
        this._pending = false;
        this._pendingFetch = false;
        this._fetching = false;
        this._debounce = 0;
        this._monitors = new Map();
        this._usage = null;
        this._error = 'Reading local Claude usage…';
        this.menuManager = new PopupMenu.PopupMenuManager(this);
        this.menu = new Applet.AppletPopupMenu(this, orientation);
        this.menuManager.addMenu(this.menu);
        this._buildMenu();
        this.set_applet_label('Claude …');
        this._applet_label.set_style('color: #f0a37a;');
        this.set_applet_tooltip('Reading local Claude usage…');
        this._refresh(true);
        this._sessions = Gio.File.new_for_path(GLib.build_filenamev([GLib.get_home_dir(), '.claude', 'usage-gauge']));
        this._watchDirectory(this._sessions);
        this._timer = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 300, () => {
            this._watchDirectory(this._sessions);
            this._refresh(true);
            return GLib.SOURCE_CONTINUE;
        });
    }

    _watchDirectory(directory) {
        let path = directory.get_path();
        if (this._monitors.has(path) || this._removed) return;
        try {
            let monitor = directory.monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES, null);
            this._monitors.set(path, monitor);
            monitor.connect('changed', (watcher, file, otherFile, event) => {
                if (this._removed) return;
                for (let changed of [file, otherFile]) {
                    if (!changed) continue;
                    if (changed.query_file_type(Gio.FileQueryInfoFlags.NOFOLLOW_SYMLINKS, null) === Gio.FileType.DIRECTORY) {
                        this._watchDirectory(changed);
                        this._queueRefresh();
                    } else if (changed.get_basename().endsWith('.json')) {
                        this._queueRefresh();
                    }
                }
            });
            let entries = directory.enumerate_children('standard::name,standard::type',
                Gio.FileQueryInfoFlags.NOFOLLOW_SYMLINKS, null);
            try {
                let entry;
                while ((entry = entries.next_file(null)) !== null) {
                    if (entry.get_file_type() === Gio.FileType.DIRECTORY)
                        this._watchDirectory(directory.get_child(entry.get_name()));
                }
            } finally {
                entries.close(null);
            }
        } catch (error) {
            // The fallback refresh also handles sessions not existing at startup.
        }
    }

    _queueRefresh() {
        if (this._removed || this._debounce) return;
        this._debounce = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 1000, () => {
            this._debounce = 0;
            this._refresh();
            return GLib.SOURCE_REMOVE;
        });
    }

    // fetch: ask the CLI for live numbers first (about a second); otherwise
    // just re-read the local reports.
    _refresh(fetch = false) {
        if (this._removed) return;
        if (this._busy) {
            this._pending = true;
            this._pendingFetch = this._pendingFetch || fetch;
            return;
        }
        this._busy = true;
        this._fetching = fetch;
        if (fetch) this._buildMenu();
        let argv = ['/usr/bin/python3', this._reader];
        if (fetch) argv.push('--fetch');
        try {
            this._process = Gio.Subprocess.new(
                argv,
                Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE);
            this._process.communicate_utf8_async(null, null, (process, result) => {
                this._busy = false;
                this._fetching = false;
                this._process = null;
                if (this._removed) return;
                if (this._pending) {
                    let fetch = this._pendingFetch;
                    this._pending = false;
                    this._pendingFetch = false;
                    if (fetch) this._refresh(true);
                    else this._queueRefresh();
                }
                try {
                    let [ok, output] = process.communicate_utf8_finish(result);
                    if (!ok || !process.get_successful()) throw new Error('Usage reader failed');
                    let usage = JSON.parse(output);
                    this.set_applet_label(this._label(usage));
                    this.set_applet_tooltip(usage.tooltip);
                    this._applet_label.set_style('color: #f0a37a;');
                    this._usage = usage;
                } catch (error) {
                    this.set_applet_label('Claude —');
                    this.set_applet_tooltip('Unable to read local Claude usage. Click for details.');
                    this._usage = null;
                    this._error = 'Unable to read local Claude usage.';
                }
                this._buildMenu();
            });
        } catch (error) {
            this._busy = false;
            this._fetching = false;
            this.set_applet_label('Claude —');
            this.set_applet_tooltip('Unable to start the usage reader. Click for details.');
            this._usage = null;
            this._error = 'Unable to start the usage reader.';
            this._buildMenu();
        }
    }

    // The panel window: 'auto' (closest to its limit) or a window name.
    _loadChoice() {
        try {
            let [ok, bytes] = GLib.file_get_contents(this._choiceFile);
            let choice = ok ? new TextDecoder().decode(bytes).trim() : '';
            return choice || 'auto';
        } catch (error) {
            return 'auto';
        }
    }

    _setChoice(choice) {
        this._choice = choice;
        try {
            GLib.mkdir_with_parents(GLib.path_get_dirname(this._choiceFile), 0o755);
            GLib.file_set_contents(this._choiceFile, choice + '\n');
        } catch (error) {
            // Not remembered across restarts, but still applied now.
        }
        if (this._usage) this.set_applet_label(this._label(this._usage));
        this._buildMenu();
    }

    _label(usage) {
        let windows = usage.windows || [];
        if (!windows.length) return usage.label;
        let pick = this._choice === 'auto' ? null : windows.find(w => w.name === this._choice);
        if (!pick) {
            let live = windows.filter(w => !w.reset_passed);
            pick = live.length ? live.reduce((a, b) => (b.used > a.used ? b : a)) : windows[0];
        }
        let used = pick.reset_passed ? 0 : Math.round(pick.used);
        return `Claude ${pick.tag || ''}${used}%`;
    }

    _addText(text, style) {
        let item = new PopupMenu.PopupMenuItem(text, { reactive: false });
        if (style) item.label.set_style(style);
        this.menu.addMenuItem(item);
    }

    _buildMenu() {
        this.menu.removeAll();
        let usage = this._usage;
        this._addText('Claude usage', 'font-weight: bold; color: #f0a37a;');
        if (!usage || !usage.windows || !usage.windows.length) {
            this._addText(usage ? usage.tooltip.split('\n')[0] : this._error);
        } else {
            for (let window of usage.windows) {
                this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
                if (window.reset_passed) {
                    this._addText(`${window.name}: reset, awaiting a new report`, 'font-weight: bold;');
                    continue;
                }
                let used = Math.round(Math.max(0, Math.min(100, window.used)));
                let filled = Math.round(used / 5);
                let color = used >= 95 ? '#f87171' : used >= 80 ? '#fbbf24' : '#f0a37a';
                this._addText(`${window.name}: ${used}% used (${Math.round(window.left)}% left)`, 'font-weight: bold;');
                this._addText('█'.repeat(filled) + '░'.repeat(20 - filled), `font-family: monospace; color: ${color};`);
                if (window.resets)
                    this._addText(`Resets ${window.resets}` + (window.resets_in ? `  ·  in ${window.resets_in}` : ''));
            }
            this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
            this._addText(`Last reported ${usage.reported}`, 'font-size: 90%;');
            if (usage.stale)
                this._addText('Usage report is over an hour old.', 'font-size: 90%; color: #fbbf24;');
        }
        if (usage && usage.error)
            this._addText(usage.error, 'font-size: 90%; color: #f87171;');
        if (usage && usage.windows && usage.windows.length) {
            this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
            this._addText('Show in panel', 'font-weight: bold;');
            let choices = [['auto', 'Auto (closest to limit)']];
            for (let window of usage.windows)
                choices.push([window.name, `${window.name} (${window.tag})`]);
            if (this._choice !== 'auto' && !usage.windows.some(w => w.name === this._choice))
                choices.push([this._choice, `${this._choice} (no data; showing Auto)`]);
            for (let [choice, text] of choices) {
                let item = new PopupMenu.PopupMenuItem(text);
                item.setOrnament(PopupMenu.OrnamentType.DOT, choice === this._choice);
                item.connect('activate', () => this._setChoice(choice));
                this.menu.addMenuItem(item);
            }
        }
        this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        let refresh = new PopupMenu.PopupMenuItem(this._fetching ? 'Refreshing…' : 'Refresh now');
        refresh.setSensitive(!this._fetching);
        refresh.connect('activate', () => this._refresh(true));
        this.menu.addMenuItem(refresh);
    }

    on_applet_clicked() {
        // Refresh first so reset countdowns are current; the menu rebuilds in place.
        if (!this.menu.isOpen) this._refresh(true);
        this.menu.toggle();
    }

    on_applet_removed_from_panel() {
        this._removed = true;
        if (this._timer) GLib.source_remove(this._timer);
        if (this._debounce) GLib.source_remove(this._debounce);
        for (let monitor of this._monitors.values()) monitor.cancel();
        this._monitors.clear();
        if (this._process) this._process.force_exit();
        this.menu.destroy();
    }
}

function main(metadata, orientation, panelHeight, instanceId) {
    return new ClaudeUsageApplet(metadata, orientation, panelHeight, instanceId);
}
