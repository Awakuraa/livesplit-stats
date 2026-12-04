#!/usr/bin/env python3
"""
livesplit_stats.py: one-off report on the whole history of a LiveSplit splits file (.lss).

LiveSplit keeps every attempt in the .lss (AttemptHistory + SegmentHistory).
This script reads that file and produces:
  - a summary in the terminal (average, median, PB, worst run, completion rate...)
  - report.html: the dashboard with your file already loaded
  - runs.csv and segments.csv for Excel / Google Sheets

No dependencies: standard Python 3.8+.

Usage:
    python livesplit_stats.py "C:/path/to/MyGame - Any%.lss"
    python livesplit_stats.py splits.lss --method game --top 15 --window 20 --lang en
"""
import argparse
import csv
import json
import math
import os
import re
import statistics
import sys
import webbrowser
import xml.etree.ElementTree as ET
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE = os.path.join(HERE, "livesplit-stats.html")

# ---------------------------------------------------------------- language

LANG = "en"
MSG = {
    "en": {
        "desc": "Stats on the whole history of a LiveSplit .lss file",
        "h_lss": "path to the .lss file", "h_method": "Real Time (default) or Game Time",
        "h_top": "how many best / worst runs to list (default 10)", "h_window": "rolling average size (default 10)",
        "h_out": "output folder (default: <.lss name>_stats)", "h_noopen": "don't open the report in the browser",
        "h_lang": "language (en or fr), default: the system's",
        "not_found": "File not found: {p}", "no_segments": "No segments in this .lss file.",
        "unknown_game": "Unknown game", "unknown_cat": "Unknown category",
        "no_game_runs": "No finished run in Game Time, try --method real.",
        "attempts": "attempts", "finished": "finished runs", "mean": "average", "median": "median",
        "stdev": "std deviation", "worst": "worst finished", "last": "last {n}",
        "top_best": "top {n} best runs", "top_worst": "top {n} worst runs", "attempt": "attempt",
        "segment": "segment", "loss": "avg loss",
        "report": "report", "no_page": "livesplit-stats.html not found next to this script: no HTML report.",
        "csv_runs": ["attempt", "date", "finished", "final_time_s", "final_time", "rank", "reset_in_segment"],
        "yes": "yes", "no": "no",
        "csv_segs": ["index", "name", "count", "gold", "pb_segment", "average", "median", "worst", "stdev",
                     "p25", "p75", "avg_loss_vs_gold", "pb_vs_gold", "reached", "resets", "reset_rate"],
    },
    "fr": {
        "desc": "Statistiques sur tout l'historique d'un fichier LiveSplit .lss",
        "h_lss": "chemin du fichier .lss", "h_method": "Real Time (défaut) ou Game Time",
        "h_top": "nombre de meilleures / pires runs à lister (défaut 10)", "h_window": "taille de la moyenne glissante (défaut 10)",
        "h_out": "dossier de sortie (défaut : <nom du .lss>_stats)", "h_noopen": "ne pas ouvrir le rapport dans le navigateur",
        "h_lang": "langue (en ou fr), par défaut celle du système",
        "not_found": "Fichier introuvable : {p}", "no_segments": "Aucun segment trouvé dans ce fichier .lss.",
        "unknown_game": "Jeu inconnu", "unknown_cat": "Catégorie inconnue",
        "no_game_runs": "Aucune run finie en Game Time, essaie --method real.",
        "attempts": "tentatives", "finished": "runs finies", "mean": "moyenne", "median": "médiane",
        "stdev": "écart-type", "worst": "pire run finie", "last": "{n} dernières",
        "top_best": "top {n} meilleures runs", "top_worst": "top {n} pires runs", "attempt": "tentative",
        "segment": "segment", "loss": "perte moy.",
        "report": "rapport", "no_page": "livesplit-stats.html introuvable à côté de ce script : pas de rapport HTML.",
        "csv_runs": ["tentative", "date", "finie", "temps_final_s", "temps_final", "rang", "reset_au_segment"],
        "yes": "oui", "no": "non",
        "csv_segs": ["index", "nom", "passages", "gold", "segment_pb", "moyenne", "mediane", "pire", "ecart_type",
                     "p25", "p75", "perte_moy_vs_gold", "pb_vs_gold", "atteint", "resets", "taux_reset"],
    },
}


def _(key, **kw):
    v = MSG[LANG][key]
    return v.format(**kw) if isinstance(v, str) else v


def detect_lang():
    """French if the Windows (or system) language is French, English otherwise."""
    try:
        import ctypes
        return "fr" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x0C else "en"
    except Exception:
        pass
    import locale
    names = [locale.getlocale()[0] or ""] + [os.environ.get(k, "") for k in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE")]
    return "fr" if any(n.lower().startswith(("fr", "french")) for n in names) else "en"


# ---------------------------------------------------------------- times

_TIME_RE = re.compile(r"^(-)?(?:(\d+)\.)?(\d+):(\d+):(\d+(?:\.\d+)?)$")


def parse_time(text):
    """'01:23:45.6789' or '1.02:03:04.5' (days) -> seconds (float), else None."""
    if not text:
        return None
    m = _TIME_RE.match(text.strip())
    if not m:
        return None
    neg, days, h, mi, s = m.groups()
    total = int(days or 0) * 86400 + int(h) * 3600 + int(mi) * 60 + float(s)
    return -total if neg else total


def fmt(sec, signed=False):
    if sec is None or (isinstance(sec, float) and math.isnan(sec)):
        return "—"
    sign = ("+" if sec >= 0 else "-") if signed else ("-" if sec < 0 else "")
    h, rem = divmod(round(abs(sec), 2), 3600)
    m, s = divmod(rem, 60)
    if h >= 1:
        return f"{sign}{int(h)}:{int(m):02d}:{s:05.2f}"
    if m >= 1:
        return f"{sign}{int(m)}:{s:05.2f}"
    return f"{sign}{s:.2f}"


def parse_date(text):
    if not text:
        return None
    for f in ("%m/%d/%Y %H:%M:%S", "%d/%m/%Y %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(text.strip(), f)
        except ValueError:
            pass
    return None


def time_of(elem, tag):
    """Reads <RealTime> / <GameTime> under an element."""
    if elem is None:
        return None
    child = elem.find(tag)
    return parse_time(child.text) if child is not None else None


# ---------------------------------------------------------------- reading the .lss


def load_lss(path, method):
    tag = "GameTime" if method == "game" else "RealTime"
    other = "RealTime" if method == "game" else "GameTime"
    root = ET.parse(path).getroot()
    game = (root.findtext("GameName") or "").strip() or _("unknown_game")
    category = (root.findtext("CategoryName") or "").strip() or _("unknown_cat")

    attempts = {}
    hist = root.find("AttemptHistory")
    if hist is not None:
        # current format: <Attempt>, old format (< 1.6): <Time>
        for a in list(hist):
            try:
                aid = int(a.get("id"))
            except (TypeError, ValueError):
                continue
            attempts[aid] = {"id": aid, "started": parse_date(a.get("started")), "final": time_of(a, tag),
                             "other": time_of(a, other)}

    segments = []
    segs_el = root.find("Segments")
    for i, s in enumerate(list(segs_el) if segs_el is not None else []):
        name = (s.findtext("Name") or f"Segment {i + 1}").strip()
        pb_split = None
        for st in s.findall("SplitTimes/SplitTime"):
            if st.get("name") == "Personal Best":
                pb_split = time_of(st, tag)
        history = {}  # attempt id -> segment time (None = skipped split)
        for t in s.findall("SegmentHistory/Time"):
            try:
                history[int(t.get("id"))] = time_of(t, tag)
            except (TypeError, ValueError):
                continue
        segments.append({"name": name, "pb_split": pb_split, "gold": time_of(s.find("BestSegmentTime"), tag), "history": history})

    if not segments:
        sys.exit(_("no_segments"))

    # ids <= 0 come from imported / cleaned histories: kept for segment stats,
    # but they have no matching attempt.
    for seg in segments:
        for tid in seg["history"]:
            if tid > 0 and tid not in attempts:
                attempts[tid] = {"id": tid, "started": None, "final": None, "other": None}
    return game, category, attempts, segments


# ---------------------------------------------------------------- analysis


def percentile(vals, p):
    if not vals:
        return None
    v = sorted(vals)
    k = (len(v) - 1) * p / 100
    f, c = math.floor(k), math.ceil(k)
    return v[f] if f == c else v[f] + (v[c] - v[f]) * (k - f)


def analyse(attempts, segments, window):
    n_seg = len(segments)
    runs = []
    for aid in sorted(attempts):
        a = attempts[aid]
        reached = [i for i, s in enumerate(segments) if aid in s["history"]]
        completed = a["final"] is not None and a["final"] > 0
        # finished, but only timed in the other method (e.g. before load removal was set up): not a reset
        elsewhere = not completed and a.get("other") is not None and a["other"] > 0
        died_at = None if completed or elsewhere else min(n_seg - 1, (max(reached) + 1) if reached else 0)  # segment of the reset
        runs.append({
            "id": aid,
            "date": a["started"].isoformat(sep=" ") if a["started"] else "",
            "completed": completed,
            "finished": completed or elsewhere,
            "final": a["final"] if completed else None,
            "died_at": died_at,
            "segments": [segments[i]["history"].get(aid) for i in range(n_seg)] if completed else None,
        })

    done = [r for r in runs if r["completed"]]
    finals = [r["final"] for r in done]
    ranked = sorted(done, key=lambda r: r["final"])
    for rank, r in enumerate(ranked, 1):
        r["rank"] = rank

    finished = sum(1 for r in runs if r["finished"])
    summary = {
        "attempts": len(runs),
        "completed": len(done),
        "finished": finished,
        "rate": (finished / len(runs) * 100) if runs else 0,
        "pb": min(finals) if finals else None,
        "worst": max(finals) if finals else None,
        "mean": statistics.mean(finals) if finals else None,
        "median": statistics.median(finals) if finals else None,
        "stdev": statistics.stdev(finals) if len(finals) > 1 else None,
        "last_mean": statistics.mean(finals[-window:]) if finals else None,
        "window": window,
    }

    seg_stats = []
    prev_pb = 0.0
    for i, s in enumerate(segments):
        vals = [v for v in s["history"].values() if v is not None and v > 0]
        reached = sum(1 for r in runs if r["finished"] or (r["died_at"] is not None and r["died_at"] >= i))
        resets = sum(1 for r in runs if r["died_at"] == i)
        gold = s["gold"] if s["gold"] is not None else (min(vals) if vals else None)
        pb_seg = None
        if s["pb_split"] is not None:
            pb_seg, prev_pb = s["pb_split"] - prev_pb, s["pb_split"]
        mean = statistics.mean(vals) if vals else None
        seg_stats.append({
            "index": i + 1, "name": s["name"], "count": len(vals), "gold": gold, "pb_seg": pb_seg, "mean": mean,
            "median": statistics.median(vals) if vals else None, "worst": max(vals) if vals else None,
            "stdev": statistics.stdev(vals) if len(vals) > 1 else None,
            "p25": percentile(vals, 25), "p75": percentile(vals, 75),
            "loss_vs_gold": (mean - gold) if (mean is not None and gold is not None) else None,
            "pb_vs_gold": (pb_seg - gold) if (pb_seg is not None and gold is not None) else None,
            "reached": reached, "resets": resets, "reset_rate": (resets / reached * 100) if reached else 0,
        })
    # sum of best from the same golds as the segment table (best recorded time when the file has no gold)
    golds = [s["gold"] for s in seg_stats]
    summary["sob"] = sum(golds) if golds and all(g is not None for g in golds) else None
    return runs, ranked, summary, seg_stats


# ---------------------------------------------------------------- output


def print_summary(game, category, method, S, ranked, seg_stats, top):
    row = lambda k, v: print(f"  {k:<17}{v}")
    print()
    print(f"  {game} — {category}   ({'Game Time' if method == 'game' else 'Real Time'})")
    print("  " + "─" * 60)
    row(_("attempts"), S["attempts"])
    row(_("finished"), f"{S['finished']}  ({S['rate']:.1f} %)")
    if S["completed"]:
        row("PB", fmt(S["pb"]))
        row("sum of best", fmt(S["sob"]))
        row(_("mean"), fmt(S["mean"]))
        row(_("median"), fmt(S["median"]))
        row(_("stdev"), fmt(S["stdev"]))
        row(_("worst"), fmt(S["worst"]))
        row(_("last", n=S["window"]), fmt(S["last_mean"]))
        n = min(top, len(ranked))
        for title, lst in ((_("top_best", n=n), ranked[:top]), (_("top_worst", n=n), ranked[::-1][:top])):
            print(f"\n  {title}")
            for r in lst:
                print(f"    #{r['rank']:<4} {fmt(r['final']):>12}   {_('attempt')} {r['id']:<5} {r['date']}")
    print()
    print(f"  {_('segment'):<24}{'gold':>10}{_('mean'):>11}{_('loss'):>12}{'resets':>8}")
    for s in seg_stats:
        print(f"  {s['name'][:23]:<24}{fmt(s['gold']):>10}{fmt(s['mean']):>11}"
              f"{fmt(s['loss_vs_gold'], signed=True):>12}{s['resets']:>8}")
    print()


def write_csv(out_dir, runs, seg_stats, segments):
    with open(os.path.join(out_dir, "runs.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(_("csv_runs") + [s["name"] for s in segments])
        for r in runs:
            died = segments[r["died_at"]]["name"] if r["died_at"] is not None else ""
            segs = [("" if v is None else f"{v:.3f}") for v in (r["segments"] or [])]
            w.writerow([r["id"], r["date"], _("yes") if r["finished"] else _("no"),
                        "" if r["final"] is None else f"{r['final']:.3f}", fmt(r["final"]) if r["final"] else "",
                        r.get("rank", ""), died] + segs)
    keys = ["index", "name", "count", "gold", "pb_seg", "mean", "median", "worst", "stdev",
            "p25", "p75", "loss_vs_gold", "pb_vs_gold", "reached", "resets", "reset_rate"]
    with open(os.path.join(out_dir, "segments.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(_("csv_segs"))
        for s in seg_stats:
            w.writerow([("" if s[k] is None else (f"{s[k]:.3f}" if isinstance(s[k], float) else s[k])) for k in keys])


def write_html(out_dir, lss_path, method, window):
    """report.html = the dashboard with this .lss already loaded inside."""
    if not os.path.isfile(PAGE):
        return None
    with open(PAGE, encoding="utf-8") as f:
        page = f.read()
    with open(lss_path, encoding="utf-8-sig") as f:
        lss = f.read()
    embed = {"name": os.path.basename(lss_path), "lss": lss, "method": method, "window": window}
    payload = json.dumps(embed, ensure_ascii=False).replace("</", "<\\/")
    flag = f"<script>window.LS_EMBED = {payload}; window.LS_LANG = {json.dumps(LANG)};</script>"
    page = page.replace("<head>", "<head>" + flag, 1) if "<head>" in page else flag + page
    path = os.path.join(out_dir, "report.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(page)
    return path


# ---------------------------------------------------------------- main


def main():
    global LANG
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("--lang", choices=["en", "fr"])
    LANG = pre.parse_known_args()[0].lang or detect_lang()

    p = argparse.ArgumentParser(description=_("desc"))
    p.add_argument("lss", help=_("h_lss"))
    p.add_argument("--method", choices=["real", "game"], default="real", help=_("h_method"))
    p.add_argument("--top", type=int, default=10, help=_("h_top"))
    p.add_argument("--window", type=int, default=10, help=_("h_window"))
    p.add_argument("--out", default=None, help=_("h_out"))
    p.add_argument("--lang", choices=["en", "fr"], help=_("h_lang"))
    p.add_argument("--no-open", action="store_true", help=_("h_noopen"))
    args = p.parse_args()

    if not os.path.isfile(args.lss):
        sys.exit(_("not_found", p=args.lss))
    window = max(1, args.window)
    game, category, attempts, segments = load_lss(args.lss, args.method)
    runs, ranked, summary, seg_stats = analyse(attempts, segments, window)
    if not ranked and args.method == "game":
        print(_("no_game_runs"))

    out_dir = args.out or os.path.splitext(args.lss)[0] + "_stats"
    os.makedirs(out_dir, exist_ok=True)
    print_summary(game, category, args.method, summary, ranked, seg_stats, args.top)
    write_csv(out_dir, runs, seg_stats, segments)
    path = write_html(out_dir, args.lss, args.method, window)
    if path:
        print(f"  {_('report'):<9}: {os.path.abspath(path)}")
    else:
        print(f"  {_('no_page')}")
    print(f"  {'csv':<9}: {os.path.abspath(out_dir)}{os.sep}runs.csv, segments.csv\n")
    if path and not args.no_open:
        try:
            webbrowser.open("file://" + os.path.abspath(path))
        except Exception:
            pass


if __name__ == "__main__":
    main()
