#!/usr/bin/env python3
"""
livesplit_live.py — tes stats LiveSplit qui se mettent à jour toutes seules.

Le programme se connecte au serveur TCP de LiveSplit, enregistre chaque run
(finie ou resetée) au moment où elle se termine, et sert le tableau de bord
sur http://localhost:8642. La page se rafraîchit d'elle-même après chaque run.

Avant de lancer :
  LiveSplit 1.8+ : clic droit -> Control -> Start TCP Server
  LiveSplit plus ancien : ajoute le composant « LiveSplit Server » à ton layout,
                          puis clic droit -> Control -> Start Server

Usage :
  python livesplit_live.py "C:/chemin/vers/Celeste - Any%.lss"
  (sous Windows tu peux aussi glisser ton .lss sur ce fichier)

Les runs enregistrées en direct sont gardées dans « <ton fichier>.live.json ».
Quand tu sauvegardes tes splits dans LiveSplit, celles qui sont déjà dans le
.lss sont retirées automatiquement pour ne pas être comptées deux fois.

Aucune dépendance : Python 3.8+ standard.
"""
import argparse
import json
import os
import socket
import sys
import threading
import time
import webbrowser
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
FROZEN = getattr(sys, "frozen", False)  # lancé depuis StatsLiveSplit.exe
PAGE = os.path.join(getattr(sys, "_MEIPASS", HERE), "livesplit-stats.html")
CONFIG = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~/.config"), "StatsLiveSplit", "config.json")
RUNNING = ("Running", "Paused")


def parse_time(text):
    """Lit les temps renvoyés par LiveSplit : '1:23:45.67', '23:45,67', '−0.50', '1.02:03:04.5', '-' ..."""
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


class LiveSplit:
    """Client minimal du serveur TCP de LiveSplit (une commande, une ligne de réponse)."""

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
                raise ConnectionError("LiveSplit a fermé la connexion")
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
        self.lss_text, self.lss_mtime, self.names = "", None, []
        self.status = {"connected": False, "phase": None}
        self.cur = None
        self.prev_phase = None
        self.skip_until_reset = False
        self.has_rg = None  # getcurrentrealtime / getcurrentgametime disponibles ?
        self.last_method = None
        self.next_uid = 1
        if os.path.isfile(store):
            try:
                with open(store, encoding="utf-8") as f:
                    self.records = json.load(f)
                self.next_uid = max([r.get("uid", 0) for r in self.records] + [0]) + 1
            except (OSError, ValueError):
                print(f"  ! {store} illisible, on repart de zéro")
        self.reload_lss(force=True)

    # ---------- fichier .lss ----------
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
            print(f"  ! lecture du .lss impossible ({e}), nouvel essai bientôt")
            return
        names = [(s.findtext("Name") or f"Segment {i + 1}").strip() for i, s in enumerate(root.findall("Segments/Segment"))]
        starts = []
        for a in root.findall("AttemptHistory/Attempt"):
            try:
                starts.append(datetime.strptime(a.get("started", ""), "%m/%d/%Y %H:%M:%S").replace(tzinfo=timezone.utc))
            except ValueError:
                pass
        with self.lock:
            self.lss_text, self.lss_mtime, self.names = text, mtime, names
            if starts:  # tout ce qui a commencé avant la dernière tentative sauvegardée est déjà dans le .lss
                cut = max(starts) + timedelta(seconds=3)
                before = len(self.records)
                self.records = [r for r in self.records if from_iso(r["started"]) > cut]
                if len(self.records) != before:
                    print(f"  {before - len(self.records)} run(s) déjà sauvegardée(s) dans le .lss, retirée(s) du direct")
                    self.save()
            self.version += 1
        if not force:
            print("  .lss rechargé")

    def save(self):
        tmp = self.store + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.records, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.store)

    # ---------- enregistrement ----------
    def add_record(self, final, died):
        c = self.cur
        n = len(self.names)
        segs = list(c["segs"][:n])
        if died is not None:
            segs = segs[:died]
        rec = {"uid": self.next_uid, "started": c["started"], "method": c["method"] or self.last_method or self.fallback,
               "final": final, "segs": segs, "died": died, "partial": c["known_from"] > 0}
        self.next_uid += 1
        with self.lock:
            self.records.append(rec)
            self.save()
            self.version += 1
        if final is not None:
            print(f"  ✓ run finie : {fmt(final)}  ({rec['method']})")
        else:
            where = self.names[died] if died is not None and died < n else "?"
            print(f"  × reset pendant {where}")
        return rec["uid"]

    def remove_record(self, uid):
        with self.lock:
            self.records = [r for r in self.records if r["uid"] != uid]
            self.save()
            self.version += 1
        print("  ↶ fin de run annulée (unsplit)")

    def optional(self, c):
        if self.has_rg is False:
            return None
        try:
            v = self.ls.cmd(c)
            self.has_rg = True
            return parse_time(v)
        except socket.timeout:
            self.has_rg = False
            self.ls.connect()
            return None

    def detect_method(self, now_t):
        r = self.optional("getcurrentrealtime")
        g = self.optional("getcurrentgametime")
        if r is None or now_t is None or r < 1:
            return None
        if g is None or g <= 0:
            return "real"
        if abs(r - g) < 0.3:
            return None
        return "game" if abs(now_t - g) < abs(now_t - r) else "real"

    def new_run(self, idx, now_t, attached):
        n = len(self.names)
        start = datetime.now(timezone.utc) - timedelta(seconds=max(0.0, now_t or 0.0))
        self.cur = {"started": utc_iso(start), "idx": max(0, idx), "segs": [None] * n, "cums": [None] * n,
                    "known_from": max(0, idx) if attached else 0, "recorded": None, "last_t": now_t, "method": None}
        if attached and idx > 0:
            print(f"  run déjà en cours, suivie à partir de {self.names[min(idx, n - 1)]}")

    def on_index(self, idx):
        c, n = self.cur, len(self.names)
        if idx > c["idx"]:
            last = parse_time(self.ls.cmd("getlastsplittime"))
            for k in range(c["idx"], min(idx, n)):
                cum = last if k == idx - 1 else None
                prev = 0.0 if c["known_from"] == 0 else None
                for j in range(k - 1, c["known_from"] - 1, -1):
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

        # reset + nouveau départ entre deux lectures
        c = self.cur
        if c and running and c["last_t"] is not None and now_t is not None and now_t < c["last_t"] - 1 and idx <= c["idx"]:
            if c["recorded"] is None:
                self.add_record(None, min(max(c["idx"], 0), n - 1))
            self.cur = None
            self.new_run(idx, now_t, attached=False)

        if self.cur is None and not self.skip_until_reset:
            if running:
                self.new_run(idx, now_t, attached=self.prev_phase is None)
            elif phase == "Ended" and self.prev_phase is None:
                self.skip_until_reset = True  # run finie avant notre arrivée : on ne la connaît pas
        if phase == "NotRunning":
            self.skip_until_reset = False

        c = self.cur
        if c:
            if idx != c["idx"] and idx >= 0:
                self.on_index(idx)
            if running and c["method"] is None:
                c["method"] = self.detect_method(now_t)
                if c["method"]:
                    self.last_method = c["method"]
            if phase == "Ended" and c["recorded"] is None:
                final = c["cums"][n - 1] if n and c["cums"][n - 1] is not None else now_t
                c["recorded"] = self.add_record(final, None)
            elif running and c["recorded"] is not None:
                self.remove_record(c["recorded"])
                c["recorded"] = None
            elif phase == "NotRunning":
                if c["recorded"] is None:
                    self.add_record(None, min(max(c["idx"], 0), n - 1))
                self.cur = None
            if self.cur:
                self.cur["last_t"] = now_t

        self.prev_phase = phase
        split = self.names[idx] if 0 <= idx < n else None
        with self.lock:
            self.status = {"connected": True, "phase": phase, "split": split, "time": now_t,
                           "method": (self.cur or {}).get("method") or self.last_method}

    def run(self):
        warned = False
        last_reload = 0
        while True:
            if time.time() - last_reload > 1:
                self.reload_lss()
                last_reload = time.time()
            try:
                self.tick()
                if warned:
                    print("  LiveSplit connecté")
                    warned = False
                time.sleep(0.2)
            except (OSError, ConnectionError):
                self.ls.close()
                self.prev_phase = None
                with self.lock:
                    self.status = {"connected": False, "phase": None}
                if not warned:
                    print(f"  … LiveSplit introuvable sur {self.ls.host}:{self.ls.port}. Lance son serveur TCP "
                          "(clic droit -> Control -> Start TCP Server). Je réessaie toutes les 2 s.")
                    warned = True
                time.sleep(2)


def fmt(s):
    if s is None:
        return "—"
    h, r = divmod(abs(s), 3600)
    m, x = divmod(r, 60)
    return (f"{int(h)}:{int(m):02d}:{x:05.2f}" if h else f"{int(m)}:{x:05.2f}" if m else f"{x:.2f}")


def make_handler(tr, name):
    with open(PAGE, encoding="utf-8") as f:
        body = f.read()
    flag = "<script>window.LS_LIVE = true;</script>"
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
    """Fenêtre « Ouvrir » pour choisir le .lss ; repli sur une question dans la console."""
    try:
        import tkinter
        from tkinter import filedialog
        root = tkinter.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        path = filedialog.askopenfilename(title="Choisis ton fichier de splits LiveSplit",
                                          filetypes=[("Splits LiveSplit", "*.lss"), ("Tous les fichiers", "*.*")])
        root.destroy()
        return path or None
    except Exception:
        try:
            return input("  Chemin de ton fichier .lss : ").strip().strip('"') or None
        except EOFError:
            return None


def fail(msg):
    print(f"\n  {msg}")
    if FROZEN:  # sinon la fenêtre se ferme avant qu'on puisse lire
        input("\n  Appuie sur Entrée pour fermer.")
    sys.exit(1)


class Server(ThreadingHTTPServer):
    # sous Windows, SO_REUSEADDR laisserait deux programmes écouter le même port
    allow_reuse_address = os.name != "nt"
    daemon_threads = True


def main():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    p = argparse.ArgumentParser(description="Stats LiveSplit mises à jour à chaque run")
    p.add_argument("lss", nargs="?", help="ton fichier de splits .lss (sinon : le dernier utilisé, ou une fenêtre pour le choisir)")
    p.add_argument("--choisir", action="store_true", help="choisir un autre fichier .lss que le dernier utilisé")
    p.add_argument("--port", type=int, default=8642, help="port du tableau de bord (défaut 8642)")
    p.add_argument("--livesplit", default="localhost:16834", help="adresse du serveur LiveSplit (défaut localhost:16834)")
    p.add_argument("--method", choices=["real", "game"], default="real",
                   help="méthode de temps si elle ne peut pas être détectée (défaut real)")
    p.add_argument("--no-open", action="store_true", help="ne pas ouvrir le navigateur")
    a = p.parse_args()

    cfg = load_config()
    lss = a.lss
    if not lss and not a.choisir and cfg.get("lss") and os.path.isfile(cfg["lss"]):
        lss = cfg["lss"]
    if not lss:
        print("\n  Choisis ton fichier de splits LiveSplit (.lss)…")
        lss = ask_lss()
        if not lss:
            fail("Aucun fichier choisi.")
    lss = os.path.abspath(lss)
    if not os.path.isfile(lss):
        fail(f"Fichier introuvable : {lss}")
    if not os.path.isfile(PAGE):
        fail(f"Il manque livesplit-stats.html à côté de ce programme ({PAGE})")
    cfg["lss"] = lss
    save_config(cfg)

    url = f"http://localhost:{a.port}/"
    try:
        host, _, port = a.livesplit.rpartition(":")
        tr = Tracker(lss, os.path.splitext(lss)[0] + ".live.json", LiveSplit(host or "localhost", int(port)), a.method)
        srv = Server(("127.0.0.1", a.port), make_handler(tr, os.path.basename(lss)))
    except OSError:
        # déjà lancé (port occupé) : on rouvre juste la page
        print(f"\n  Stats LiveSplit tourne déjà : {url}")
        if not a.no_open:
            webbrowser.open(url)
        time.sleep(2)
        return
    tr.start()
    print(f"\n  Stats LiveSplit en direct : {url}")
    print(f"  splits : {lss}")
    print(f"  {len(tr.records)} run(s) en direct déjà enregistrée(s).")
    print("  Autre fichier ? Glisse-le sur le programme, ou lance-le avec --choisir.")
    print("  Laisse cette fenêtre ouverte pendant que tu joues. Ferme-la pour arrêter.\n")
    if not a.no_open:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n  à bientôt.")


if __name__ == "__main__":
    main()
