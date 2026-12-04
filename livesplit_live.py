#!/usr/bin/env python3
"""
livesplit_live.py: your LiveSplit stats, updated by themselves.

Connects to LiveSplit's TCP server, records every run (finished or reset) as
soon as it ends, and serves the dashboard on http://localhost:8642. The page
refreshes itself after every run. This is also the source of StatsLiveSplit.exe.

Before starting:
  LiveSplit 1.8+: right-click -> Control -> Start TCP Server
  Older LiveSplit: add the "LiveSplit Server" component to your layout,
                   then right-click -> Control -> Start Server

Usage:
  python livesplit_live.py "C:/path/to/MyGame - Any%.lss"
  python livesplit_live.py              (reuses the last file, or opens a picker)
  python livesplit_live.py --lang fr    (en or fr, remembered)

Runs recorded live are kept in "<your file>.live.json". When you save your
splits in LiveSplit, the ones already in the .lss are removed from it so they
are not counted twice.

No dependencies: standard Python 3.8+.
"""
import argparse
import json
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
FROZEN = getattr(sys, "frozen", False)  # running as StatsLiveSplit.exe
PAGE = os.path.join(getattr(sys, "_MEIPASS", HERE), "livesplit-stats.html")
VERSION_FILE = os.path.join(getattr(sys, "_MEIPASS", HERE), "VERSION")
RELEASES_API = "https://api.github.com/repos/Awakuraa/livesplit-stats/releases/latest"
MATCH_WINDOW = 15 * 60  # a live record and a saved attempt can be this far apart (clock drift)
TOLERANCE = 0.02  # LiveSplit's server rounds times; saved splits are exact
LANG = "en"
MSG = {
    "fr": {
        "store_bad": "  ! {store} illisible, on repart de zéro",
        "lss_bad": "  ! lecture du .lss impossible ({e}), nouvel essai bientôt",
        "pruned": "  {n} run(s) déjà sauvegardée(s) dans le .lss, retirée(s) du direct",
        "update": "  ★ Nouvelle version {v} disponible : {url}",
        "reloaded": "  .lss rechargé",
        "done": "  ✓ run finie : {t}  ({m})",
        "reset": "  × reset pendant {s}",
        "unsplit": "  ↶ fin de run annulée (unsplit)",
        "attached": "  run déjà en cours, suivie à partir de {s}",
        "connected": "  LiveSplit connecté",
        "busy": "  … LiveSplit ne répond pas (une fenêtre est peut-être ouverte dans LiveSplit). J'attends.",
        "store_err": "  ! impossible d'enregistrer {p} ({e}). Les runs restent en mémoire, mais seront perdues à la fermeture.",
        "store_ok": "  runs à nouveau enregistrées dans {p}",
        "foreign": "  ! LiveSplit court d'autres splits (« {s} » au lieu de « {e} ») : cette run n'est pas comptée. Ouvre le bon fichier avec --choisir.",
        "foreign_n": "  ! LiveSplit court d'autres splits (pas le même nombre de segments que ton fichier) : cette run n'est pas comptée. Ouvre le bon fichier avec --choisir.",
        "no_ls": "  … LiveSplit introuvable sur {addr}. Lance son serveur TCP (clic droit -> Control -> Start TCP Server). Je réessaie toutes les 2 s.",
        "dlg_title": "Choisis ton fichier de splits LiveSplit",
        "dlg_lss": "Splits LiveSplit", "dlg_all": "Tous les fichiers",
        "ask_path": "  Chemin de ton fichier .lss : ",
        "press_enter": "\n  Appuie sur Entrée pour fermer.",
        "choose": "\n  Choisis ton fichier de splits LiveSplit (.lss)…",
        "none_chosen": "Aucun fichier choisi.",
        "not_found": "Fichier introuvable : {p}",
        "no_page": "Il manque livesplit-stats.html à côté de ce programme ({p})",
        "running": "\n  Stats LiveSplit tourne déjà : {url}",
        "live": "\n  Stats LiveSplit en direct : {url}",
        "splits": "  splits : {p}",
        "count": "  {n} run(s) en direct déjà enregistrée(s).",
        "other": "  Autre fichier ? Glisse-le sur le programme, ou lance-le avec --choisir.",
        "keep": "  Laisse cette fenêtre ouverte pendant que tu joues. Ferme-la pour arrêter.\n",
        "bye": "\n  à bientôt.",
        "h_desc": "Stats LiveSplit mises à jour à chaque run",
        "h_lss": "ton fichier de splits .lss (sinon : le dernier utilisé, ou une fenêtre pour le choisir)",
        "h_choose": "choisir un autre fichier .lss que le dernier utilisé",
        "h_port": "port du tableau de bord (défaut 8642)",
        "h_ls": "adresse du serveur LiveSplit (défaut localhost:16834)",
        "h_method": "méthode de temps si elle ne peut pas être détectée (défaut real)",
        "h_noopen": "ne pas ouvrir le navigateur",
        "h_lang": "langue du programme et de la page (fr ou en), retenue pour la suite",
        "h_noupdate": "ne pas vérifier s'il existe une nouvelle version",
    },
    "en": {
        "store_bad": "  ! {store} is unreadable, starting fresh",
        "lss_bad": "  ! can't read the .lss ({e}), retrying soon",
        "pruned": "  {n} run(s) already saved in the .lss, removed from the live list",
        "update": "  ★ New version {v} available: {url}",
        "reloaded": "  .lss reloaded",
        "done": "  ✓ run finished: {t}  ({m})",
        "reset": "  × reset in {s}",
        "unsplit": "  ↶ run end undone (unsplit)",
        "attached": "  run already in progress, followed from {s}",
        "connected": "  LiveSplit connected",
        "busy": "  … LiveSplit isn't responding (a window may be open in LiveSplit). Waiting.",
        "store_err": "  ! can't save {p} ({e}). Runs stay in memory, but will be lost when you close this window.",
        "store_ok": "  runs saved again in {p}",
        "foreign": "  ! LiveSplit is running other splits (\"{s}\" instead of \"{e}\"): this run isn't counted. Open the right file with --choose.",
        "foreign_n": "  ! LiveSplit is running other splits (not the same number of segments as your file): this run isn't counted. Open the right file with --choose.",
        "no_ls": "  … LiveSplit not found at {addr}. Start its TCP server (right-click -> Control -> Start TCP Server). Retrying every 2 s.",
        "dlg_title": "Choose your LiveSplit splits file",
        "dlg_lss": "LiveSplit splits", "dlg_all": "All files",
        "ask_path": "  Path to your .lss file: ",
        "press_enter": "\n  Press Enter to close.",
        "choose": "\n  Choose your LiveSplit splits file (.lss)…",
        "none_chosen": "No file chosen.",
        "not_found": "File not found: {p}",
        "no_page": "livesplit-stats.html is missing next to this program ({p})",
        "running": "\n  Stats LiveSplit is already running: {url}",
        "live": "\n  Stats LiveSplit live: {url}",
        "splits": "  splits: {p}",
        "count": "  {n} live run(s) already recorded.",
        "other": "  Another file? Drop it on the program, or start it with --choose.",
        "keep": "  Keep this window open while you play. Close it to stop.\n",
        "bye": "\n  bye.",
        "h_desc": "LiveSplit stats updated after every run",
        "h_lss": "your .lss splits file (otherwise: the last one used, or a window to pick it)",
        "h_choose": "pick another .lss file than the last one used",
        "h_port": "dashboard port (default 8642)",
        "h_ls": "LiveSplit server address (default localhost:16834)",
        "h_method": "timing method if it can't be detected (default real)",
        "h_noopen": "don't open the browser",
        "h_lang": "language of the program and the page (en or fr), remembered",
        "h_noupdate": "don't check for a new version",
    },
}


def _(key, **kw):
    return MSG[LANG][key].format(**kw)


def detect_lang():
    """French if the Windows (or system) language is French, English otherwise."""
    try:
        import ctypes
        if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x0C:
            return "fr"
        return "en"
    except Exception:
        pass
    import locale
    names = [locale.getlocale()[0] or ""] + [os.environ.get(k, "") for k in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE")]
    return "fr" if any(n.lower().startswith(("fr", "french")) for n in names) else "en"


CONFIG = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~/.config"), "StatsLiveSplit", "config.json")
RUNNING = ("Running", "Paused")


def parse_time(text):
    """Parses times sent by LiveSplit: '1:23:45.67', '23:45,67', '−0.50', '1.02:03:04.5', '-' ..."""
    if text is None:
        return None
    s = text.strip().replace("\u2212", "-").replace(",", ".")
    if not s or s in ("-", "--"):
        return None
    neg = s.startswith("-")
    s = s.lstrip("-+")
    days = 0
    if s.count(".") >= 2 or (s.count(".") == 1 and ":" in s and s.index(".") < s.index(":")):
        d, s = s.split(".", 1)
        days = int(d)
    parts = s.split(":")
    try:
        sec = float(parts[-1])
        mins = int(parts[-2]) if len(parts) >= 2 else 0
        hours = int(parts[-3]) if len(parts) >= 3 else 0
    except ValueError:
        return None
    v = days * 86400 + hours * 3600 + mins * 60 + sec
    return -v if neg else v


def utc_iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def from_iso(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)


def saved_attempts(root):
    """Attempts saved in a .lss: start (UTC), final times and segment times per method."""
    out = {}
    for a in root.findall("AttemptHistory/Attempt"):
        try:
            aid = int(a.get("id"))
            started = datetime.strptime(a.get("started", ""), "%m/%d/%Y %H:%M:%S").replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            continue
        out[aid] = {"id": aid, "started": started, "real": parse_time(a.findtext("RealTime")),
                    "game": parse_time(a.findtext("GameTime")), "segs": {}}
    for i, seg in enumerate(root.findall("Segments/Segment")):
        for t in seg.findall("SegmentHistory/Time"):
            try:
                aid = int(t.get("id"))
            except (TypeError, ValueError):
                continue
            if aid in out:
                out[aid]["segs"][i] = {"real": parse_time(t.findtext("RealTime")), "game": parse_time(t.findtext("GameTime"))}
    return list(out.values())


def match_saved(rec, saved, used):
    """The saved attempt that is the same run as a live record, or None."""
    m, t0 = rec.get("method") or "real", from_iso(rec["started"])
    best, best_dt = None, None
    for a in saved:
        if a["id"] in used:
            continue
        dt = abs((a["started"] - t0).total_seconds())
        if dt > MATCH_WINDOW:
            continue
        if rec["final"] is not None:
            if a[m] is None or abs(a[m] - rec["final"]) > TOLERANCE:
                continue
        else:
            if a["real"] is not None and a["real"] > 0:
                continue
            if sorted(a["segs"]) != list(range(len(rec["segs"]))):
                continue
        same = all(v is None or a["segs"].get(i, {}).get(m) is None or abs(a["segs"][i][m] - v) <= TOLERANCE
                   for i, v in enumerate(rec["segs"]))
        if same and (best is None or dt < best_dt):
            best, best_dt = a, dt
    return best


def local_version():
    try:
        with open(VERSION_FILE, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return None


def vtuple(v):
    try:
        return tuple(int(x) for x in v.lstrip("vV").split("."))
    except (AttributeError, ValueError):
        return ()


def check_update(tr):
    """Looks for a newer release on GitHub; shows it in the console and on the page."""
    mine = local_version()
    if not mine:
        return
    try:
        req = urllib.request.Request(RELEASES_API, headers={"User-Agent": "StatsLiveSplit", "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=8) as r:
            rel = json.load(r)
    except Exception:
        return
    tag, url = rel.get("tag_name"), rel.get("html_url")
    if tag and url and vtuple(tag) > vtuple(mine):
        with tr.lock:
            tr.update = {"version": tag, "url": url}
            tr.status = {**tr.status, "update": tr.update}
            tr.version += 1
        print(_("update", v=tag, url=url))


class LiveSplit:
    """Minimal client for LiveSplit's TCP server (one command, one response line)."""

    def __init__(self, host, port):
        self.host, self.port, self.sock, self.buf = host, port, None, b""

    def close(self):
        if self.sock:
            try:
                self.sock.close()
            except OSError:
                pass
        self.sock, self.buf = None, b""

    def connect(self):
        self.close()
        self.sock = socket.create_connection((self.host, self.port), timeout=2)
        self.sock.settimeout(1.5)

    def cmd(self, c):
        if not self.sock:
            self.connect()
        self.sock.sendall((c + "\r\n").encode())
        while b"\n" not in self.buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("LiveSplit closed the connection")
            self.buf += chunk
        line, self.buf = self.buf.split(b"\n", 1)
        return line.decode("utf-8", "replace").strip()


class Tracker(threading.Thread):
    def __init__(self, lss, store, ls, fallback):
        super().__init__(daemon=True)
        self.lss, self.store, self.ls, self.fallback = lss, store, ls, fallback
        self.lock = threading.Lock()
        self.version = 0
        self.records = []
        self.lss_text, self.lss_mtime, self.names, self.saved = "", None, [], []
        self.update = None
        self.status = {"connected": False, "phase": None}
        self.cur = None
        self.prev_phase = None
        self.skip_until_reset = False
        self.has_rg = None  # are getcurrentrealtime / getcurrentgametime available?
        self.has_names = None  # is getcurrentsplitname available?
        self.store_error = None
        self.foreign = None  # split name LiveSplit reported when it runs other splits than the .lss
        self.stopped = False
        self.last_method = None
        self.next_uid = 1
        if os.path.isfile(store):
            try:
                with open(store, encoding="utf-8") as f:
                    self.records = json.load(f)
                self.next_uid = max([r.get("uid", 0) for r in self.records] + [0]) + 1
            except (OSError, ValueError):
                print(_("store_bad", store=store))
        self.reload_lss(force=True)

    # ---------- .lss file ----------
    def reload_lss(self, force=False):
        try:
            mtime = os.path.getmtime(self.lss)
        except OSError:
            return
        if not force and mtime == self.lss_mtime:
            return
        try:
            with open(self.lss, encoding="utf-8-sig") as f:
                text = f.read()
            root = ET.fromstring(text)
        except (OSError, ET.ParseError) as e:
            print(_("lss_bad", e=e))
            return
        names = [(s.findtext("Name") or f"Segment {i + 1}").strip() for i, s in enumerate(root.findall("Segments/Segment"))]
        with self.lock:
            self.lss_text, self.lss_mtime, self.names = text, mtime, names
            self.saved = saved_attempts(root)
            pruned = self.prune()
            if pruned:
                print(_("pruned", n=pruned))
                self.save()
            self.version += 1
        if not force:
            print(_("reloaded"))

    def prune(self):
        """Drops live records that LiveSplit has since saved in the .lss (call with the lock held).

        A record matches a saved attempt that started within MATCH_WINDOW and has the
        same final time (finished runs) or the same segment times (resets), so a
        clock difference between the PC and LiveSplit's synced time doesn't matter.
        """
        used, keep = set(), []
        for r in self.records:
            a = match_saved(r, self.saved, used)
            if a is None:
                keep.append(r)
            else:
                used.add(a["id"])
        n = len(self.records) - len(keep)
        self.records = keep
        return n

    def save(self):
        """Writes the live records; on failure keeps them in memory and says so once."""
        tmp = self.store + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.records, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.store)
        except OSError as e:
            if not self.store_error:
                print(_("store_err", p=self.store, e=e.strerror or e))
            self.store_error = self.store
            return False
        if self.store_error:
            print(_("store_ok", p=self.store))
            self.store_error = None
        return True

    # ---------- recording ----------
    def add_record(self, final, died):
        c = self.cur
        n = len(self.names)
        segs = list(c["segs"][:n])
        if died is not None:
            segs = segs[:died]
        rec = {"uid": self.next_uid, "started": c["started"], "ended": utc_iso(datetime.now(timezone.utc)),
               "method": c["method"] or self.last_method or self.fallback,
               "final": final, "segs": segs, "died": died, "partial": c["known_from"] > 0}
        self.next_uid += 1
        with self.lock:
            self.records.append(rec)
            self.save()
            self.version += 1
        if final is not None:
            print(_("done", t=fmt(final), m=rec["method"]))
        else:
            where = self.names[died] if died is not None and died < n else "?"
            print(_("reset", s=where))
        return rec["uid"]

    def remove_record(self, uid):
        with self.lock:
            self.records = [r for r in self.records if r["uid"] != uid]
            self.save()
            self.version += 1
        print(_("unsplit"))

    def optional(self, c, flag="has_rg"):
        """Sends a command older LiveSplit versions may not know; remembers when it isn't supported."""
        if getattr(self, flag) is False:
            return None
        try:
            v = self.ls.cmd(c)
        except socket.timeout:
            setattr(self, flag, False)
            self.ls.connect()
            return None
        except (OSError, ConnectionError):
            setattr(self, flag, False)  # some servers drop the connection on unknown commands
            raise
        setattr(self, flag, True)
        return v

    def check_splits(self, idx):
        """True unless LiveSplit's current split has another name than the .lss segment at idx."""
        name = self.optional("getcurrentsplitname", "has_names")
        if name is None or not name.strip() or name.strip() == self.names[idx].strip():
            return True
        self.foreign = {"kind": "name", "got": name.strip(), "want": self.names[idx].strip()}
        return False

    def detect_method(self, now_t):
        r = parse_time(self.optional("getcurrentrealtime"))
        g = parse_time(self.optional("getcurrentgametime"))
        if r is None or now_t is None or r < 1:
            return None
        if g is None or g <= 0:
            return "real"
        if abs(r - g) < 0.3:
            return None
        return "game" if abs(now_t - g) < abs(now_t - r) else "real"

    def new_run(self, idx, now_t, attached):
        """Starts following a run. Picked up after its first split (we connected late, or
        missed a fast reset + start), the earlier segments are unknown but the current one
        is measured from LiveSplit's last split time."""
        n = len(self.names)
        start = datetime.now(timezone.utc) - timedelta(seconds=max(0.0, now_t or 0.0))
        self.cur = {"started": utc_iso(start), "idx": max(0, idx), "segs": [None] * n, "cums": [None] * n,
                    "known_from": max(0, idx), "recorded": None, "last_t": now_t, "method": None,
                    "checked": None, "foreign": False}
        if 0 < idx <= n:
            self.cur["cums"][idx - 1] = parse_time(self.ls.cmd("getlastsplittime"))
        if attached and idx > 0:
            print(_("attached", s=self.names[min(idx, n - 1)]))

    def on_index(self, idx):
        c, n = self.cur, len(self.names)
        if idx > c["idx"]:
            last = parse_time(self.ls.cmd("getlastsplittime"))
            for k in range(c["idx"], min(idx, n)):
                cum = last if k == idx - 1 else None
                # start of segment k: the run's start, or the last known split since we started following
                prev = 0.0 if c["known_from"] == 0 else None
                for j in range(k - 1, max(c["known_from"] - 1, 0) - 1, -1):
                    if c["cums"][j] is not None:
                        prev = c["cums"][j]
                        break
                c["cums"][k] = cum
                c["segs"][k] = round(cum - prev, 4) if cum is not None and prev is not None else None
        elif idx < c["idx"]:
            for k in range(max(idx, 0), min(c["idx"], n)):
                c["cums"][k] = c["segs"][k] = None
        c["idx"] = idx

    def tick(self):
        ls, n = self.ls, len(self.names)
        phase = ls.cmd("getcurrenttimerphase")
        try:
            idx = int(ls.cmd("getsplitindex"))
        except ValueError:
            idx = -1
        now_t = parse_time(ls.cmd("getcurrenttime"))
        running = phase in RUNNING

        # reset + new start between two polls
        c = self.cur
        if c and running and c["last_t"] is not None and now_t is not None and now_t < c["last_t"] - 1 and idx <= c["idx"]:
            if c["recorded"] is None and not c["foreign"]:
                self.add_record(None, min(max(c["idx"], 0), n - 1))
            self.cur = None
            self.new_run(idx, now_t, attached=False)

        if self.cur is None and not self.skip_until_reset:
            if running:
                self.new_run(idx, now_t, attached=self.prev_phase is None)
            elif phase == "Ended" and self.prev_phase is None:
                self.skip_until_reset = True  # run finished before we connected: unknown to us
        if phase == "NotRunning":
            self.skip_until_reset = False

        c = self.cur
        if c:
            if idx != c["idx"] and idx >= 0:
                self.on_index(idx)
            # is LiveSplit running the splits of this .lss?
            if not c["foreign"] and n:
                if (running and idx >= n) or (phase == "Ended" and idx != n):
                    self.foreign = {"kind": "count", "got": None, "want": n}
                    c["foreign"] = True
                elif running and 0 <= idx < n and c["checked"] != idx:
                    c["checked"] = idx
                    c["foreign"] = not self.check_splits(idx)
                    if not c["foreign"]:
                        self.foreign = None
                if c["foreign"]:
                    f = self.foreign
                    print(_("foreign", s=f["got"], e=f["want"]) if f["kind"] == "name" else _("foreign_n"))
            if running and c["method"] is None:
                c["method"] = self.detect_method(now_t)
                if c["method"]:
                    self.last_method = c["method"]
            if phase == "Ended" and c["recorded"] is None:
                final = c["cums"][n - 1] if n and c["cums"][n - 1] is not None else now_t
                c["recorded"] = -1 if c["foreign"] else self.add_record(final, None)
            elif running and c["recorded"] is not None:
                if c["recorded"] != -1:
                    self.remove_record(c["recorded"])
                c["recorded"] = None
            elif phase == "NotRunning":
                if c["recorded"] is None and not c["foreign"]:
                    self.add_record(None, min(max(c["idx"], 0), n - 1))
                self.cur = None
            if self.cur:
                self.cur["last_t"] = now_t

        self.prev_phase = phase
        split = self.names[idx] if 0 <= idx < n else None
        with self.lock:
            c = self.cur
            last_split = None
            if c and 0 < idx <= n:
                last_split = c["cums"][idx - 1]
            elif c and idx == 0 and c["known_from"] == 0:
                last_split = 0.0
            self.status = {"connected": True, "phase": phase, "split": split, "idx": idx, "time": now_t,
                           "last_split": last_split, "method": (c or {}).get("method") or self.last_method,
                           "update": self.update, "store_error": self.store_error, "foreign": self.foreign}

    def run(self):
        warned = None  # the last connection problem shown: "busy" or "no_ls"
        last_reload = 0
        while not self.stopped:
            if time.time() - last_reload > 1:
                self.reload_lss()
                last_reload = time.time()
            try:
                self.tick()
                if warned:
                    print(_("connected"))
                    warned = None
                time.sleep(0.2)
            except (OSError, ConnectionError) as e:
                # a timeout means LiveSplit is there but stuck (often a dialog); anything else, it isn't there
                problem = "busy" if isinstance(e, socket.timeout) and self.status.get("connected") else "no_ls"
                self.ls.close()
                self.prev_phase = None
                with self.lock:
                    self.status = {"connected": False, "busy": problem == "busy", "phase": None, "update": self.update,
                                   "store_error": self.store_error, "foreign": self.foreign}
                if warned != problem:
                    print(_(problem, addr=f"{self.ls.host}:{self.ls.port}"))
                    warned = problem
                time.sleep(2)


def fmt(s):
    if s is None:
        return "—"
    h, r = divmod(round(abs(s), 2), 3600)
    m, x = divmod(r, 60)
    return (f"{int(h)}:{int(m):02d}:{x:05.2f}" if h else f"{int(m)}:{x:05.2f}" if m else f"{x:.2f}")


def make_handler(tr, name, port):
    with open(PAGE, encoding="utf-8") as f:
        body = f.read()
    flag = f"<script>window.LS_LIVE = true; window.LS_LANG = {json.dumps(LANG)};</script>"
    if body.lstrip().lower().startswith("<!doctype"):
        html = body.replace("<head>", "<head>" + flag, 1)
    else:
        html = ('<!doctype html><html lang="fr"><head><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width, initial-scale=1">' + flag
                + "</head><body>" + body + "</body></html>")
    html = html.encode("utf-8")

    class H(BaseHTTPRequestHandler):
        def send(self, code, data, ctype):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            host = (self.headers.get("Host") or "").lower()
            if host not in (f"localhost:{port}", f"127.0.0.1:{port}", f"[::1]:{port}"):
                return self.send(403, b"forbidden", "text/plain")
            path = self.path.split("?")[0]
            if path in ("/", "/index.html"):
                return self.send(200, html, "text/html; charset=utf-8")
            if path == "/api/version":
                with tr.lock:
                    out = {"v": tr.version, "status": tr.status}
                return self.send(200, json.dumps(out).encode(), "application/json")
            if path == "/api/data":
                with tr.lock:
                    out = {"v": tr.version, "name": name, "lss": tr.lss_text, "live": tr.records}
                return self.send(200, json.dumps(out, ensure_ascii=False).encode("utf-8"), "application/json")
            self.send(404, b"not found", "text/plain")

        def log_message(self, *a):
            pass

    return H


def load_config():
    try:
        with open(CONFIG, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_config(cfg):
    try:
        os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
        with open(CONFIG, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=1)
    except OSError:
        pass


def ask_lss():
    """File picker for the .lss; falls back to asking in the console."""
    try:
        import tkinter
        from tkinter import filedialog
        root = tkinter.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        path = filedialog.askopenfilename(title=_("dlg_title"),
                                          filetypes=[(_("dlg_lss"), "*.lss"), (_("dlg_all"), "*.*")])
        root.destroy()
        return path or None
    except Exception:
        try:
            return input(_("ask_path")).strip().strip('"') or None
        except EOFError:
            return None


def fail(msg):
    print(f"\n  {msg}")
    if FROZEN:  # otherwise the window closes before it can be read
        input(_("press_enter"))
    sys.exit(1)


class Server(ThreadingHTTPServer):
    # on Windows, SO_REUSEADDR would let two programs listen on the same port
    allow_reuse_address = os.name != "nt"
    daemon_threads = True


def main():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    global LANG
    cfg = load_config()
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("--lang", choices=["fr", "en"])
    lang_arg = pre.parse_known_args()[0].lang
    LANG = lang_arg or (cfg.get("lang") if cfg.get("lang") in MSG else None) or detect_lang()

    p = argparse.ArgumentParser(description=_("h_desc"))
    p.add_argument("lss", nargs="?", help=_("h_lss"))
    p.add_argument("--choose", "--choisir", dest="choose", action="store_true", help=_("h_choose"))
    p.add_argument("--lang", choices=["fr", "en"], help=_("h_lang"))
    p.add_argument("--port", type=int, default=8642, help=_("h_port"))
    p.add_argument("--livesplit", default="localhost:16834", help=_("h_ls"))
    p.add_argument("--method", choices=["real", "game"], default="real", help=_("h_method"))
    p.add_argument("--no-open", action="store_true", help=_("h_noopen"))
    p.add_argument("--no-update-check", action="store_true", help=_("h_noupdate"))
    a = p.parse_args()
    if lang_arg:
        cfg["lang"] = lang_arg
    lss = a.lss
    if not lss and not a.choose and cfg.get("lss") and os.path.isfile(cfg["lss"]):
        lss = cfg["lss"]
    if not lss:
        print(_("choose"))
        lss = ask_lss()
        if not lss:
            fail(_("none_chosen"))
    lss = os.path.abspath(lss)
    if not os.path.isfile(lss):
        fail(_("not_found", p=lss))
    if not os.path.isfile(PAGE):
        fail(_("no_page", p=PAGE))
    cfg["lss"] = lss
    save_config(cfg)

    url = f"http://localhost:{a.port}/"
    try:
        host, _sep, port = a.livesplit.rpartition(":")
        tr = Tracker(lss, os.path.splitext(lss)[0] + ".live.json", LiveSplit(host or "localhost", int(port)), a.method)
        srv = Server(("127.0.0.1", a.port), make_handler(tr, os.path.basename(lss), a.port))
    except OSError:
        # already running (port in use): just reopen the page
        print(_("running", url=url))
        if not a.no_open:
            webbrowser.open(url)
        time.sleep(2)
        return
    tr.start()
    if not a.no_update_check:
        threading.Thread(target=check_update, args=(tr,), daemon=True).start()
    print(_("live", url=url))
    print(_("splits", p=lss))
    print(_("count", n=len(tr.records)))
    print(_("other"))
    print(_("keep"))
    if not a.no_open:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print(_("bye"))


if __name__ == "__main__":
    main()
