const Applet = imports.ui.applet;
const PopupMenu = imports.ui.popupMenu;
const Gio = imports.gi.Gio;
const GLib = imports.gi.GLib;

// One entry per model. Reset lines follow whatever windows the plan reports (tier-agnostic).
const MODELS = [
    { icon: '👾', name: 'Claude', dir: 'claude-usage@usage-gauge' },
    { icon: '🌀', name: 'Codex', dir: 'codex-usage@usage-gauge' },
    { icon: '✨', name: 'Gemini', dir: 'gemini-usage@usage-gauge' },
];
const APPLETS = GLib.build_filenamev([GLib.get_home_dir(), '.local', 'share', 'cinnamon', 'applets']);

function readChoice(dir) {
    try {
        let [ok, bytes] = GLib.file_get_contents(GLib.build_filenamev(
            [GLib.get_user_config_dir(), 'usage-gauge', dir + '.choice']));
        return (ok && new TextDecoder().decode(bytes).trim()) || 'auto';
    } catch (e) {
        return 'auto';
    }
}

// Same pick rule as the old applets: saved window, else the one closest to its limit.
function pickWindow(usage, choice) {
    // Model-only windows never drive the label unless they are all there is.
    let all = usage.windows || [];
    let ws = all.some(w => !w.scoped) ? all.filter(w => !w.scoped) : all;
    if (!ws.length) return null;
    let pick = choice === 'auto' ? null : ws.find(w => w.name === choice);
    if (!pick) {
        let live = ws.filter(w => !w.reset_passed);
        pick = live.length ? live.reduce((a, b) => (b.used > a.used ? b : a)) : ws[0];
    }
    return pick;
}

const pct = w => (w.reset_passed ? 0 : Math.round(w.used));

function resetPassed(window, now) {
    return window.reset_passed || (Number.isFinite(window.resets_at) && window.resets_at * 1000 <= now);
}

function resetText(windows, period, now) {
    const window = windows.find(w => w.name === period);
    if (!window || !Number.isFinite(window.resets_at)) return `${period} reset time unavailable`;
    if (resetPassed(window, now)) return `${period} reset time passed · awaiting update`;

    const remaining = window.resets_at * 1000 - now;
    const minutes = Math.ceil(remaining / 60000);
    const hours = Math.floor(minutes / 60);
    const days = Math.floor(hours / 24);
    let countdown = remaining < 60000 ? '<1m' : `${minutes % 60}m`;
    if (hours) countdown = `${hours % 24}h ${countdown}`;
    if (days) countdown = `${days}d ${countdown}`;
    return `${period} reset ${window.resets} · in ${countdown}`;
}

class AiUsageApplet extends Applet.TextApplet {
    constructor(metadata, orientation, panelHeight, instanceId) {
        super(orientation, panelHeight, instanceId);
        this._removed = false;
        this._data = MODELS.map(() => null);
        this._updated = '';
        this.menuManager = new PopupMenu.PopupMenuManager(this);
        this.menu = new Applet.AppletPopupMenu(this, orientation);
        this.menuManager.addMenu(this.menu);
        this._buildMenu();
        this.set_applet_label('…');
        this._refresh();
        this._timer = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 300, () => {
            this._refresh();
            return GLib.SOURCE_CONTINUE;
        });
        this._countdownTimer = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 15, () => {
            if (this.menu.isOpen) this._renderMenu();
            return GLib.SOURCE_CONTINUE;
        });
    }

    _run(model) {
        return new Promise(resolve => {
            try {
                let p = Gio.Subprocess.new(['/usr/bin/python3',
                    GLib.build_filenamev([APPLETS, model.dir, 'usage.py']), '--fetch'],
                    Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE);
                p.communicate_utf8_async(null, null, (proc, res) => {
                    try {
                        let [ok, out] = proc.communicate_utf8_finish(res);
                        if (!ok || !proc.get_successful()) throw new Error();
                        resolve(JSON.parse(out));
                    } catch (e) {
                        resolve(null);
                    }
                });
            } catch (e) {
                resolve(null);
            }
        });
    }

    async _refresh() {
        if (this._removed || this._busy) return;
        this._busy = true;
        let results = await Promise.all(MODELS.map(m => this._run(m)));
        this._busy = false;
        if (this._removed) return;
        this._data = results;
        let d = new Date();
        this._updated = `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
        this._render();
        if (this.menu.isOpen) this._renderMenu();
    }

    _render() {
        let parts = [];
        let worst = 0;
        let tips = [];
        MODELS.forEach((m, i) => {
            let u = this._data[i];
            let w = u && pickWindow(u, readChoice(m.dir));
            if (!w) {
                parts.push(`${m.icon} —`);
                tips.push(`${m.name}: no data`);
                return;
            }
            let v = pct(w);
            worst = Math.max(worst, v);
            parts.push(`${m.icon} ${v}%`);
            tips.push(`${m.name}  ` + u.windows.map(x => `${x.tag} ${x.reset_passed ? 'reset' : pct(x) + '%'}`).join(' · '));
        });
        this.set_applet_label(parts.join(' '));
        this._applet_label.set_style(worst >= 95 ? 'color: #f87171;' : worst >= 80 ? 'color: #fbbf24;' : '');
        this.set_applet_tooltip(tips.join('\n'));
    }

    _buildMenu() {
        this._menuRows = MODELS.map(() => {
            const usage = new PopupMenu.PopupMenuItem('', { reactive: false });
            usage.label.set_style('font-weight: bold;');
            this.menu.addMenuItem(usage);
            const reset = new PopupMenu.PopupMenuItem('', { reactive: false });
            this.menu.addMenuItem(reset);
            return { usage: usage.label, reset: reset.label };
        });
        this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        this._updatedItem = new PopupMenu.PopupMenuItem('', { reactive: false });
        this.menu.addMenuItem(this._updatedItem);
        let refresh = new PopupMenu.PopupMenuItem('Refresh now');
        refresh.connect('activate', () => this._refresh());
        this.menu.addMenuItem(refresh);
    }

    _renderMenu() {
        const now = Date.now();
        MODELS.forEach((model, i) => {
            const usage = this._data[i];
            const windows = usage?.windows || [];
            const summary = windows.length
                ? windows.map(w => `${w.name} ${resetPassed(w, now) ? 'reset' : pct(w) + '%'}`).join(' · ')
                : 'no data';
            this._menuRows[i].usage.set_text(`${model.name}  ${summary}`);
            this._menuRows[i].reset.set_text(windows.length ? windows.map(w => resetText(windows, w.name, now)).join('\n') : 'reset time unavailable');
        });
        this._updatedItem.label.set_text(`Last updated ${this._updated || '—'}`);
    }

    on_applet_clicked() {
        if (!this.menu.isOpen) this._renderMenu();
        this.menu.toggle();
    }

    on_applet_removed_from_panel() {
        this._removed = true;
        if (this._timer) GLib.source_remove(this._timer);
        if (this._countdownTimer) GLib.source_remove(this._countdownTimer);
        this.menu.destroy();
    }
}

function main(metadata, orientation, panelHeight, instanceId) {
    return new AiUsageApplet(metadata, orientation, panelHeight, instanceId);
}
