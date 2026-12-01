#!/usr/bin/env python3
"""
livesplit_stats.py — analyse tout l'historique d'un fichier de splits LiveSplit (.lss)

LiveSplit garde chaque tentative dans le .lss (AttemptHistory + SegmentHistory).
Ce script lit ce fichier et produit :
  - un résumé dans le terminal (moyenne, médiane, PB, pire run, taux de complétion...)
  - un rapport HTML interactif (graphiques avec infobulles)
  - des CSV (runs.csv, segments.csv) pour Excel / Google Sheets

Aucune dépendance : Python 3.8+ standard suffit.

Usage :
    python livesplit_stats.py "C:/chemin/vers/MonJeu - Any%.lss"
    python livesplit_stats.py splits.lss --method game --top 15 --window 20 --out rapport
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

# ---------------------------------------------------------------- temps

_TIME_RE = re.compile(r"^(-)?(?:(\d+)\.)?(\d+):(\d+):(\d+(?:\.\d+)?)$")


def parse_time(text):
    """'01:23:45.6789' ou '1.02:03:04.5' (jours) -> secondes (float), sinon None."""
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
    sign = ""
    if signed:
        sign = "+" if sec >= 0 else "-"
    elif sec < 0:
        sign = "-"
    sec = abs(sec)
    h, rem = divmod(sec, 3600)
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
    """Lit <RealTime> / <GameTime> sous un élément."""
    if elem is None:
        return None
    child = elem.find(tag)
    return parse_time(child.text) if child is not None else None


# ---------------------------------------------------------------- lecture .lss


def load_lss(path, method):
    tag = "GameTime" if method == "game" else "RealTime"
    root = ET.parse(path).getroot()

    game = (root.findtext("GameName") or "").strip() or "Jeu inconnu"
    category = (root.findtext("CategoryName") or "").strip() or "Catégorie inconnue"

    # --- tentatives
    attempts = {}
    hist = root.find("AttemptHistory")
    if hist is not None:
        # format récent : <Attempt>, ancien format (<1.6) : <Time>
        for a in list(hist):
            try:
                aid = int(a.get("id"))
            except (TypeError, ValueError):
                continue
            attempts[aid] = {
                "id": aid,
                "started": parse_date(a.get("started")),
                "final": time_of(a, tag),
                "pause": time_of(a, "PauseTime"),
            }

    # --- segments
    segments = []
    segs_el = root.find("Segments")
    for i, s in enumerate(list(segs_el) if segs_el is not None else []):
        name = (s.findtext("Name") or f"Segment {i + 1}").strip()
        pb_split = None
        for st in s.findall("SplitTimes/SplitTime"):
            if st.get("name") == "Personal Best":
                pb_split = time_of(st, tag)
        gold = time_of(s.find("BestSegmentTime"), tag)
        history = {}  # attempt id -> durée du segment (None = split sauté)
        for t in s.findall("SegmentHistory/Time"):
            try:
                tid = int(t.get("id"))
            except (TypeError, ValueError):
                continue
            history[tid] = time_of(t, tag)
        segments.append({"name": name, "pb_split": pb_split, "gold": gold, "history": history})

    if not segments:
        sys.exit("Aucun segment trouvé dans ce fichier .lss.")

    # les ids <= 0 viennent d'historiques importés / nettoyés : on les garde pour
    # les stats de segments, mais ils n'ont pas de tentative associée.
    for seg in segments:
        for tid in seg["history"]:
            if tid > 0 and tid not in attempts:
                attempts[tid] = {"id": tid, "started": None, "final": None, "pause": None}

    return game, category, attempts, segments


# ---------------------------------------------------------------- analyse


def analyse(attempts, segments, window):
    n_seg = len(segments)
    runs = []
    for aid in sorted(attempts):
        a = attempts[aid]
        reached = [i for i, s in enumerate(segments) if aid in s["history"]]
        completed = a["final"] is not None and a["final"] > 0
        if completed:
            died_at = None
        else:
            # segment pendant lequel le reset a eu lieu
            died_at = (max(reached) + 1) if reached else 0
            if died_at >= n_seg:  # tous les splits présents mais pas de temps final
                died_at = n_seg - 1
        runs.append(
            {
                "id": aid,
                "date": a["started"].isoformat(sep=" ") if a["started"] else "",
                "completed": completed,
                "final": a["final"] if completed else None,
                "died_at": died_at,
                "segments": [segments[i]["history"].get(aid) for i in range(n_seg)] if completed else None,
            }
        )

    done = [r for r in runs if r["completed"]]
    finals = [r["final"] for r in done]

    # PB progression + moyenne glissante (dans l'ordre chronologique)
    pb = math.inf
    recent = []
    for r in done:
        pb = min(pb, r["final"])
        r["pb_at_time"] = pb
        recent.append(r["final"])
        last = recent[-window:]
        r["rolling"] = sum(last) / len(last)
        r["is_pb"] = r["final"] == pb

    ranked = sorted(done, key=lambda r: r["final"])
    for rank, r in enumerate(ranked, 1):
        r["rank"] = rank

    summary = {
        "attempts": len(runs),
        "completed": len(done),
        "rate": (len(done) / len(runs) * 100) if runs else 0,
        "pb": min(finals) if finals else None,
        "worst": max(finals) if finals else None,
        "mean": statistics.mean(finals) if finals else None,
        "median": statistics.median(finals) if finals else None,
        "stdev": statistics.stdev(finals) if len(finals) > 1 else None,
        "p25": percentile(finals, 25),
        "p75": percentile(finals, 75),
        "sob": sum(s["gold"] for s in segments) if all(s["gold"] is not None for s in segments) else None,
        "last_mean": (statistics.mean(finals[-window:]) if finals else None),
        "window": window,
    }

    # stats par segment
    seg_stats = []
    prev_pb = 0.0
    for i, s in enumerate(segments):
        vals = [v for k, v in s["history"].items() if v is not None and v > 0]
        reached = sum(1 for r in runs if (r["completed"] or (r["died_at"] is not None and r["died_at"] >= i)))
        resets = sum(1 for r in runs if r["died_at"] == i)
        gold = s["gold"] if s["gold"] is not None else (min(vals) if vals else None)
        pb_seg = None
        if s["pb_split"] is not None:
            pb_seg = s["pb_split"] - prev_pb
            prev_pb = s["pb_split"]
        mean = statistics.mean(vals) if vals else None
        seg_stats.append(
            {
                "index": i + 1,
                "name": s["name"],
                "count": len(vals),
                "gold": gold,
                "pb_seg": pb_seg,
                "mean": mean,
                "median": statistics.median(vals) if vals else None,
                "worst": max(vals) if vals else None,
                "stdev": statistics.stdev(vals) if len(vals) > 1 else None,
                "p25": percentile(vals, 25),
                "p75": percentile(vals, 75),
                "loss_vs_gold": (mean - gold) if (mean is not None and gold is not None) else None,
                "pb_vs_gold": (pb_seg - gold) if (pb_seg is not None and gold is not None) else None,
                "reached": reached,
                "resets": resets,
                "reset_rate": (resets / reached * 100) if reached else 0,
            }
        )

    return runs, done, ranked, summary, seg_stats


def percentile(vals, p):
    if not vals:
        return None
    v = sorted(vals)
    k = (len(v) - 1) * p / 100
    f, c = math.floor(k), math.ceil(k)
    return v[f] if f == c else v[f] + (v[c] - v[f]) * (k - f)


def histogram(vals, bins=None):
    if not vals:
        return []
    lo, hi = min(vals), max(vals)
    if bins is None:
        bins = max(5, min(30, int(math.sqrt(len(vals))) + 1))
    if hi == lo:
        return [{"lo": lo, "hi": hi, "n": len(vals)}]
    width = (hi - lo) / bins
    out = [{"lo": lo + i * width, "hi": lo + (i + 1) * width, "n": 0} for i in range(bins)]
    for v in vals:
        out[min(bins - 1, int((v - lo) / width))]["n"] += 1
    return out


# ---------------------------------------------------------------- sorties


def print_summary(game, category, method, summary, ranked, seg_stats, top):
    S = summary
    print()
    print(f"  {game} — {category}   ({'Game Time' if method == 'game' else 'Real Time'})")
    print("  " + "─" * 60)
    print(f"  tentatives       {S['attempts']}")
    print(f"  runs finies      {S['completed']}  ({S['rate']:.1f} %)")
    if S["completed"]:
        print(f"  PB               {fmt(S['pb'])}")
        print(f"  sum of best      {fmt(S['sob'])}")
        print(f"  moyenne          {fmt(S['mean'])}")
        print(f"  médiane          {fmt(S['median'])}")
        print(f"  écart-type       {fmt(S['stdev'])}")
        print(f"  pire run finie   {fmt(S['worst'])}")
        print(f"  {(str(S['window']) + ' dernières'):<17}{fmt(S['last_mean'])}")
        print()
        print(f"  top {min(top, len(ranked))} meilleures runs")
        for r in ranked[:top]:
            print(f"    #{r['rank']:<4} {fmt(r['final']):>12}   tentative {r['id']:<5} {r['date']}")
        print(f"  top {min(top, len(ranked))} pires runs")
        for r in ranked[::-1][:top]:
            print(f"    #{r['rank']:<4} {fmt(r['final']):>12}   tentative {r['id']:<5} {r['date']}")
    print()
    print(f"  {'segment':<24}{'gold':>10}{'moyenne':>11}{'perte moy.':>12}{'resets':>8}")
    for s in seg_stats:
        print(
            f"  {s['name'][:23]:<24}{fmt(s['gold']):>10}{fmt(s['mean']):>11}"
            f"{fmt(s['loss_vs_gold'], signed=True):>12}{s['resets']:>8}"
        )
    print()


def write_csv(out_dir, runs, seg_stats, segments):
    with open(os.path.join(out_dir, "runs.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["tentative", "date", "finie", "temps_final_s", "temps_final", "rang", "reset_au_segment"]
                   + [s["name"] for s in segments])
        for r in runs:
            died = segments[r["died_at"]]["name"] if r["died_at"] is not None else ""
            segs = [("" if v is None else f"{v:.3f}") for v in (r["segments"] or [])]
            w.writerow([r["id"], r["date"], "oui" if r["completed"] else "non",
                        "" if r["final"] is None else f"{r['final']:.3f}", fmt(r["final"]) if r["final"] else "",
                        r.get("rank", ""), died] + segs)
    with open(os.path.join(out_dir, "segments.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        keys = ["index", "name", "count", "gold", "pb_seg", "mean", "median", "worst", "stdev",
                "p25", "p75", "loss_vs_gold", "pb_vs_gold", "reached", "resets", "reset_rate"]
        w.writerow(keys)
        for s in seg_stats:
            w.writerow([("" if s[k] is None else (f"{s[k]:.3f}" if isinstance(s[k], float) else s[k])) for k in keys])


def write_html(out_dir, game, category, method, runs, done, ranked, summary, seg_stats, top):
    data = {
        "game": game,
        "category": category,
        "method": "Game Time" if method == "game" else "Real Time",
        "generated": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "summary": summary,
        "done": [
            {"id": r["id"], "date": r["date"], "final": r["final"], "pb": r["pb_at_time"],
             "rolling": r["rolling"], "rank": r["rank"], "is_pb": r["is_pb"], "segments": r["segments"]}
            for r in done
        ],
        "best": [r["id"] for r in ranked[:top]],
        "worst": [r["id"] for r in ranked[::-1][:top]],
        "hist": histogram([r["final"] for r in done]),
        "segs": seg_stats,
    }
    html = HTML_TEMPLATE.replace("/*__DATA__*/null", json.dumps(data, ensure_ascii=False))
    path = os.path.join(out_dir, "rapport.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    return path


HTML_TEMPLATE = r"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Stats LiveSplit</title>
<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>
<style>
:root{
  color-scheme: light;
  --surface:#f7f7f5; --card:#ffffff; --border:#e4e4e0;
  --text:#191919; --text2:#666666; --grid:#ececea;
  --s1:#257de0; --s2:#f47230; --s3:#00b894; --s8:#ec4647;
}
@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]){
    color-scheme: dark;
    --surface:#121212; --card:#191919; --border:#2c2c2c;
    --text:#efefef; --text2:#9c9c9c; --grid:#262626;
    --s1:#338ced; --s2:#e76624; --s3:#00a888; --s8:#eb6263;
  }
}
:root[data-theme="dark"]{
  color-scheme: dark;
  --surface:#121212; --card:#191919; --border:#2c2c2c;
  --text:#efefef; --text2:#9c9c9c; --grid:#262626;
  --s1:#338ced; --s2:#e76624; --s3:#00a888; --s8:#eb6263;
}
*{box-sizing:border-box}
body{margin:0;background:var(--surface);color:var(--text);
  font:14px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:1100px;margin:0 auto;padding:32px 16px 64px}
h1{font-size:26px;margin:0 0 4px;font-weight:650;letter-spacing:-.01em}
.sub{color:var(--text2);margin:0 0 28px}
h2{font-size:16px;margin:0 0 4px;font-weight:600}
.note{color:var(--text2);font-size:13px;margin:0 0 14px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-bottom:24px}
.tile{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:14px 16px}
.tile .k{color:var(--text2);font-size:12px;text-transform:uppercase;letter-spacing:.04em}
.tile .v{font-size:22px;font-weight:600;font-variant-numeric:tabular-nums;margin-top:2px}
.tile .d{color:var(--text2);font-size:12px}
.card{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:18px 18px 14px;margin-bottom:20px}
.chart{position:relative;height:340px}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:20px}
@media (max-width:820px){.grid2{grid-template-columns:1fr}}
.legend{display:flex;gap:16px;flex-wrap:wrap;font-size:13px;color:var(--text2);margin-bottom:10px}
.legend span{display:inline-flex;align-items:center;gap:6px}
.legend i{display:inline-block;width:14px;height:3px;border-radius:2px}
.legend i.dot{width:9px;height:9px;border-radius:50%}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;font-size:13px}
th,td{padding:7px 8px;text-align:right;border-bottom:1px solid var(--border);white-space:nowrap}
th:first-child,td:first-child,th.l,td.l{text-align:left}
th{color:var(--text2);font-weight:500;font-size:12px}
.scroll{overflow-x:auto}
.good{color:var(--s3)} .bad{color:var(--s8)}
footer{color:var(--text2);font-size:12px;margin-top:32px}
</style>
</head>
<body>
<main>
  <h1 id="title"></h1>
  <p class="sub" id="subtitle"></p>

  <div class="tiles" id="tiles"></div>

  <section class="card">
    <h2>Toutes les runs finies, dans l'ordre</h2>
    <p class="note">Chaque point est une run terminée. Survole pour voir le détail.</p>
    <div class="legend">
      <span><i class="dot" style="background:var(--s1)"></i>run finie</span>
      <span><i style="background:var(--s2)"></i>PB à ce moment</span>
      <span><i style="background:var(--s3)"></i>moyenne glissante sur <span id="win"></span> runs</span>
    </div>
    <div class="chart"><canvas id="cRuns"></canvas></div>
  </section>

  <div class="grid2">
    <section class="card">
      <h2>Répartition des temps</h2>
      <p class="note">Combien de runs finies tombent dans chaque tranche de temps.</p>
      <div class="chart"><canvas id="cHist"></canvas></div>
    </section>
    <section class="card">
      <h2>Où les runs meurent</h2>
      <p class="note">Nombre de resets pendant chaque segment.</p>
      <div class="chart"><canvas id="cResets"></canvas></div>
    </section>
  </div>

  <section class="card">
    <h2>Temps perdu en moyenne par segment</h2>
    <p class="note">Moyenne du segment moins ton gold. Les plus grandes barres sont les endroits où il reste le plus à gagner.</p>
    <div class="chart" id="lossWrap"><canvas id="cLoss"></canvas></div>
  </section>

  <section class="card">
    <h2>Détail par segment</h2>
    <p class="note">Calculé sur tout l'historique de chaque segment, runs resets comprises.</p>
    <div class="scroll"><table id="tSegs"></table></div>
  </section>

  <div class="grid2">
    <section class="card">
      <h2>Meilleures runs</h2>
      <div class="scroll"><table id="tBest"></table></div>
    </section>
    <section class="card">
      <h2>Pires runs finies</h2>
      <div class="scroll"><table id="tWorst"></table></div>
    </section>
  </div>

  <footer id="foot"></footer>
</main>

<script>
const D = /*__DATA__*/null;

function fmt(sec, signed){
  if (sec === null || sec === undefined || isNaN(sec)) return "—";
  let sign = signed ? (sec >= 0 ? "+" : "-") : (sec < 0 ? "-" : "");
  sec = Math.abs(sec);
  const h = Math.floor(sec/3600), m = Math.floor((sec%3600)/60), s = sec%60;
  const ss = s.toFixed(2).padStart(5,"0");
  if (h >= 1) return `${sign}${h}:${String(m).padStart(2,"0")}:${ss}`;
  if (m >= 1) return `${sign}${m}:${ss}`;
  return `${sign}${s.toFixed(2)}`;
}
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const S = D.summary;

document.getElementById("title").textContent = `${D.game} — ${D.category}`;
document.getElementById("subtitle").textContent = `${D.method} · ${S.attempts} tentatives · généré le ${D.generated}`;
document.getElementById("win").textContent = S.window;
document.getElementById("foot").textContent = "Données lues depuis le fichier .lss de LiveSplit.";

const tiles = [
  ["PB", fmt(S.pb), S.sob ? `sum of best ${fmt(S.sob)}` : ""],
  ["Moyenne", fmt(S.mean), `médiane ${fmt(S.median)}`],
  ["Pire run finie", fmt(S.worst), S.pb ? `${fmt(S.worst - S.pb, true)} vs PB` : ""],
  ["Régularité", S.stdev ? `± ${fmt(S.stdev)}` : "—", `50 % des runs entre ${fmt(S.p25)} et ${fmt(S.p75)}`],
  [`${S.window} dernières`, fmt(S.last_mean), S.mean ? `${fmt(S.last_mean - S.mean, true)} vs moyenne globale` : ""],
  ["Runs finies", `${S.completed} / ${S.attempts}`, `${S.rate.toFixed(1)} % de complétion`],
];
document.getElementById("tiles").innerHTML = tiles.map(([k,v,d]) =>
  `<div class="tile"><div class="k">${esc(k)}</div><div class="v">${esc(v)}</div><div class="d">${esc(d)}</div></div>`).join("");

function table(el, head, rows, leftCols=[0]){
  document.getElementById(el).innerHTML =
    "<thead><tr>" + head.map((h,i)=>`<th class="${leftCols.includes(i)?'l':''}">${h}</th>`).join("") + "</tr></thead><tbody>" +
    rows.map(r => "<tr>" + r.map((c,i)=>`<td class="${leftCols.includes(i)?'l':''}">${c}</td>`).join("") + "</tr>").join("") + "</tbody>";
}
const byId = Object.fromEntries(D.done.map(r => [r.id, r]));
const runRow = r => [`#${r.rank}`, `<b>${fmt(r.final)}</b>`, fmt(r.final - S.pb, true), `${r.id}`, esc(r.date || "—")];
table("tBest",  ["rang","temps","vs PB","tentative","date"], D.best.map(id => runRow(byId[id])), [0,4]);
table("tWorst", ["rang","temps","vs PB","tentative","date"], D.worst.map(id => runRow(byId[id])), [0,4]);

table("tSegs",
  ["segment","gold","PB","moyenne","médiane","pire","écart-type","perte moy.","PB vs gold","resets"],
  D.segs.map(s => [
    esc(s.name), fmt(s.gold), fmt(s.pb_seg), fmt(s.mean), fmt(s.median), fmt(s.worst),
    s.stdev ? "± "+fmt(s.stdev) : "—",
    `<span class="bad">${fmt(s.loss_vs_gold, true)}</span>`,
    fmt(s.pb_vs_gold, true),
    `${s.resets} <span style="color:var(--text2)">(${s.reset_rate.toFixed(0)} %)</span>`
  ]));

let charts = [];
function build(){
  charts.forEach(c => c.destroy()); charts = [];
  const text2 = css("--text2"), grid = css("--grid"), card = css("--card"), text = css("--text"), border = css("--border");
  Chart.defaults.color = text2;
  Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
  const tooltip = {backgroundColor: card, titleColor: text, bodyColor: text, borderColor: border, borderWidth: 1,
                   padding: 10, displayColors: true, boxPadding: 4};
  const timeAxis = {grid:{color:grid}, border:{display:false}, ticks:{callback: v => fmt(v).replace(/\.00$/, "")}};
  const plainX = {grid:{display:false}, border:{color:border}};

  // runs dans l'ordre
  const labels = D.done.map((r,i) => i+1);
  charts.push(new Chart(cRuns, {
    data: { labels, datasets: [
      {type:"scatter", label:"run finie", data: D.done.map((r,i)=>({x:i+1,y:r.final})),
       backgroundColor: css("--s1"), pointRadius: D.done.length > 300 ? 2.5 : 4, pointHoverRadius: 7,
       pointBorderColor: card, pointBorderWidth: 1, order: 3},
      {type:"line", label:"PB à ce moment", data: D.done.map((r,i)=>({x:i+1,y:r.pb})),
       borderColor: css("--s2"), borderWidth: 2, stepped: true, pointRadius: 0, order: 1},
      {type:"line", label:"moyenne glissante", data: D.done.map((r,i)=>({x:i+1,y:r.rolling})),
       borderColor: css("--s3"), borderWidth: 2, tension: .3, pointRadius: 0, order: 2},
    ]},
    options: { maintainAspectRatio:false, animation:false,
      interaction:{mode:"index", intersect:false},
      plugins:{legend:{display:false}, tooltip:{...tooltip,
        callbacks:{
          title: it => { const r = D.done[it[0].dataIndex]; return `Run finie n°${it[0].dataIndex+1} · tentative ${r.id}`; },
          label: it => `${it.dataset.label} : ${fmt(it.parsed.y)}`,
          afterBody: it => { const r = D.done[it[0].dataIndex];
            return [`rang ${r.rank}/${D.done.length}`, r.date ? r.date : ""].concat(r.is_pb ? ["★ nouveau PB"] : []); }
        }}},
      scales:{ x:{type:"linear", ...plainX, title:{display:true,text:"n° de run finie"}, ticks:{precision:0}, min:1, max:Math.max(2, D.done.length)},
               y: timeAxis }
    }
  }));

  // histogramme
  charts.push(new Chart(cHist, {
    type:"bar",
    data:{ labels: D.hist.map(b => fmt(b.lo)), datasets:[{ data: D.hist.map(b=>b.n),
      backgroundColor: css("--s1"), borderRadius:{topLeft:4,topRight:4}, borderSkipped:"bottom",
      categoryPercentage: 1, barPercentage: .92 }]},
    options:{ maintainAspectRatio:false, animation:false,
      plugins:{legend:{display:false}, tooltip:{...tooltip, displayColors:false, callbacks:{
        title: it => { const b = D.hist[it[0].dataIndex]; return `${fmt(b.lo)} → ${fmt(b.hi)}`; },
        label: it => `${it.parsed.y} run${it.parsed.y>1?"s":""}`}}},
      scales:{ x:{...plainX, ticks:{maxRotation:0, autoSkip:true, maxTicksLimit:6}},
               y:{grid:{color:grid}, border:{display:false}, ticks:{precision:0}} }
    }
  }));

  // resets par segment
  charts.push(new Chart(cResets, {
    type:"bar",
    data:{ labels: D.segs.map(s=>s.name), datasets:[{ data: D.segs.map(s=>s.resets),
      backgroundColor: css("--s8"), borderRadius:{topRight:4,bottomRight:4}, borderSkipped:"left", barPercentage:.8 }]},
    options:{ indexAxis:"y", maintainAspectRatio:false, animation:false,
      plugins:{legend:{display:false}, tooltip:{...tooltip, displayColors:false, callbacks:{
        label: it => { const s = D.segs[it.dataIndex];
          return [`${s.resets} reset${s.resets>1?"s":""}`, `atteint ${s.reached} fois · ${s.reset_rate.toFixed(1)} % de reset ici`]; }}}},
      scales:{ y:{grid:{display:false}, border:{color:border}},
               x:{grid:{color:grid}, border:{display:false}, ticks:{precision:0}} }
    }
  }));

  // perte moyenne vs gold
  document.getElementById("lossWrap").style.height = Math.max(240, D.segs.length*28 + 60) + "px";
  charts.push(new Chart(cLoss, {
    type:"bar",
    data:{ labels: D.segs.map(s=>s.name), datasets:[{ data: D.segs.map(s=>s.loss_vs_gold),
      backgroundColor: css("--s2"), borderRadius:{topRight:4,bottomRight:4}, borderSkipped:"left", barPercentage:.75 }]},
    options:{ indexAxis:"y", maintainAspectRatio:false, animation:false,
      plugins:{legend:{display:false}, tooltip:{...tooltip, displayColors:false, callbacks:{
        label: it => { const s = D.segs[it.dataIndex];
          return [`perte moyenne ${fmt(s.loss_vs_gold, true)}`, `gold ${fmt(s.gold)} · moyenne ${fmt(s.mean)}`,
                  `PB ${fmt(s.pb_seg)} (${fmt(s.pb_vs_gold, true)} vs gold)`, `${s.count} temps enregistrés`]; }}}},
      scales:{ y:{grid:{display:false}, border:{color:border}},
               x:{grid:{color:grid}, border:{display:false}, ticks:{callback: v => fmt(v, true).replace(/\.00$/, "")}} }
    }
  }));
}
build();
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", build);
</script>
</body>
</html>
"""


# ---------------------------------------------------------------- main


def main():
    p = argparse.ArgumentParser(description="Statistiques sur tout l'historique d'un fichier LiveSplit .lss")
    p.add_argument("lss", help="chemin du fichier .lss")
    p.add_argument("--method", choices=["real", "game"], default="real", help="Real Time (défaut) ou Game Time")
    p.add_argument("--top", type=int, default=10, help="nombre de meilleures / pires runs à lister (défaut 10)")
    p.add_argument("--window", type=int, default=10, help="taille de la moyenne glissante (défaut 10)")
    p.add_argument("--out", default=None, help="dossier de sortie (défaut : <nom du .lss>_stats)")
    p.add_argument("--no-open", action="store_true", help="ne pas ouvrir le rapport dans le navigateur")
    args = p.parse_args()

    if not os.path.isfile(args.lss):
        sys.exit(f"Fichier introuvable : {args.lss}")

    game, category, attempts, segments = load_lss(args.lss, args.method)
    runs, done, ranked, summary, seg_stats = analyse(attempts, segments, max(1, args.window))

    if not done and args.method == "game":
        print("Aucune run finie en Game Time — essaie --method real.")

    out_dir = args.out or os.path.splitext(args.lss)[0] + "_stats"
    os.makedirs(out_dir, exist_ok=True)

    print_summary(game, category, args.method, summary, ranked, seg_stats, args.top)
    write_csv(out_dir, runs, seg_stats, segments)
    path = write_html(out_dir, game, category, args.method, runs, done, ranked, summary, seg_stats, args.top)
    print(f"  rapport  : {os.path.abspath(path)}")
    print(f"  csv      : {os.path.abspath(out_dir)}{os.sep}runs.csv, segments.csv")
    print()
    if not args.no_open:
        try:
            webbrowser.open("file://" + os.path.abspath(path))
        except Exception:
            pass


if __name__ == "__main__":
    main()
