const Applet = imports.ui.applet;
const Gio = imports.gi.Gio;
const GLib = imports.gi.GLib;

class CodexUsageApplet extends Applet.TextApplet {
    constructor(metadata, orientation, panelHeight, instanceId) {
        super(orientation, panelHeight, instanceId);
        this._reader = GLib.build_filenamev([metadata.path, 'usage.py']);
        this._removed = false;
        this._busy = false;
        this._pending = false;
        this._debounce = 0;
        this._monitors = new Map();
        this.set_applet_label('Codex …');
        this._applet_label.set_style('color: #d8b4fe;');
        this.set_applet_tooltip('Reading local Codex usage…');
        this._refresh();
        this._sessions = Gio.File.new_for_path(GLib.build_filenamev([GLib.get_home_dir(), '.codex', 'sessions']));
        this._watchDirectory(this._sessions);
        this._timer = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 300, () => {
            this._watchDirectory(this._sessions);
            this._refresh();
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
                    } else if (changed.get_basename().endsWith('.jsonl')) {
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

    _refresh() {
        if (this._removed) return;
        if (this._busy) {
            this._pending = true;
            return;
        }
        this._busy = true;
        try {
            this._process = Gio.Subprocess.new(
                ['/usr/bin/python3', this._reader],
                Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE);
            this._process.communicate_utf8_async(null, null, (process, result) => {
                this._busy = false;
                this._process = null;
                if (this._removed) return;
                if (this._pending) {
                    this._pending = false;
                    this._queueRefresh();
                }
                try {
                    let [ok, output] = process.communicate_utf8_finish(result);
                    if (!ok || !process.get_successful()) throw new Error('Usage reader failed');
                    let usage = JSON.parse(output);
                    this.set_applet_label(usage.label);
                    this.set_applet_tooltip(usage.tooltip);
                    this._applet_label.set_style('color: #d8b4fe;');
                } catch (error) {
                    this.set_applet_label('Codex —');
                    this.set_applet_tooltip('Unable to read local Codex usage. Click to retry.');
                }
            });
        } catch (error) {
            this._busy = false;
            this.set_applet_label('Codex —');
            this.set_applet_tooltip('Unable to start the usage reader. Click to retry.');
        }
    }

    on_applet_clicked() {
        this._refresh();
    }

    on_applet_removed_from_panel() {
        this._removed = true;
        if (this._timer) GLib.source_remove(this._timer);
        if (this._debounce) GLib.source_remove(this._debounce);
        for (let monitor of this._monitors.values()) monitor.cancel();
        this._monitors.clear();
        if (this._process) this._process.force_exit();
    }
}

function main(metadata, orientation, panelHeight, instanceId) {
    return new CodexUsageApplet(metadata, orientation, panelHeight, instanceId);
}
