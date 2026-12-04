// Browser test of livesplit-stats.html with tests/fixtures/sample.lss (see test_stats.py
// for the expected values). Run: node tests/page_test.js  (needs the playwright package)
const { chromium } = require("playwright");
const path = require("path");
const fs = require("fs");
const os = require("os");
const { execFileSync } = require("child_process");

const ROOT = path.join(__dirname, "..");
const PAGE = "file://" + path.join(ROOT, "livesplit-stats.html");
const SAMPLE = path.join(__dirname, "fixtures", "sample.lss");
let failed = 0;
function check(name, got, want) {
  const ok = JSON.stringify(got) === JSON.stringify(want);
  if (!ok) failed++;
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${ok ? "" : `\n     got  ${JSON.stringify(got)}\n     want ${JSON.stringify(want)}`}`);
}

// a small .lss: names of the segments, and each attempt's segment times (finished when all are there)
function makeLss({ game, category, names, runs }){
  const t = v => { const h = Math.floor(v / 3600), m = Math.floor(v % 3600 / 60), x = v % 60; return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${x.toFixed(7).padStart(10, "0")}`; };
  const att = runs.map((r, i) => { const d = `01/${String(10 + i).padStart(2, "0")}/2026 18:00:00`, done = r.length === names.length;
    return `<Attempt id="${i + 1}" started="${d}" isStartedSynced="True" ended="${d}" isEndedSynced="True">${done ? `<RealTime>${t(r.reduce((a, b) => a + b, 0))}</RealTime>` : ""}</Attempt>`; }).join("");
  const segs = names.map((n, k) => `<Segment><Name>${n}</Name><SplitTimes /><BestSegmentTime><RealTime>${t(Math.min(...runs.filter(r => r.length > k).map(r => r[k])))}</RealTime></BestSegmentTime><SegmentHistory>` +
    runs.map((r, i) => r.length > k ? `<Time id="${i + 1}"><RealTime>${t(r[k])}</RealTime></Time>` : "").join("") + "</SegmentHistory></Segment>").join("");
  return `<?xml version="1.0" encoding="UTF-8"?><Run version="1.7.0"><GameName>${game}</GameName><CategoryName>${category}</CategoryName><AttemptHistory>${att}</AttemptHistory><Segments>${segs}</Segments></Run>`;
}

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 }, locale: "en-US" });
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  await page.route(/fonts\.(googleapis|gstatic)\.com|speedrun\.com/, r => r.abort());
  await page.goto(PAGE);
  await page.setInputFiles("#file", SAMPLE);
  await page.waitForTimeout(400);
  const text = sel => page.$eval(sel, e => e.textContent.trim());
  const rows = () => page.$$eval("#tRows > div", ds => Object.fromEntries(ds.map(d => [d.children[0].textContent, d.children[1].textContent])));

  check("attempts", await text("#tAtt"), "6 attempts");
  check("PB", await text("#tPb"), "58.00");
  const r = await rows();
  check("sum of best", r["Sum of best"], "55.00");
  check("average", r["Average"], "1:00.00");
  check("median", r["Median"], "1:00.00");
  check("worst", r["Worst finished run"], "1:02.00");
  check("finished", r["Finished runs"], "3 · 50.0 %");
  check("resets", await page.$$eval("#resets .v", vs => vs.map(v => v.firstChild.textContent.trim())), ["1", "1", "1"]);
  check("sessions", await page.$$eval("#sessions tbody tr", t => t.length), 2);
  check("session lengths include the last run", await page.$$eval("#sessions tbody tr td:nth-child(2)", t => t.map(x => x.textContent)), ["9 min", "11 min"]);
  // rows work with the keyboard
  await page.focus("#rank tbody tr:nth-child(2)");
  await page.keyboard.press("Enter");
  check("keyboard picks a run", [await text("#runH"), await page.evaluate(() => document.activeElement.dataset.id)], ["1:00.00 run, +2.00 vs PB", "1"]);
  await page.focus("#splits tbody tr:nth-child(1)");
  await page.keyboard.press(" ");
  check("keyboard picks a segment", (await text("#segH")).startsWith("Level 1"), true);
  check("last session", await text("#sesH"), "Last session: 3 attempts, best run 1:02.00");

  await page.click("#method button[data-v=game]");
  check("game time PB", await text("#tPb"), "56.50");
  await page.click("#method button[data-v=real]");

  // a run finished but timed only in Real Time is no Game Time reset
  const realOnly = fs.readFileSync(SAMPLE, "utf8").replace("<RealTime>00:01:02.0000000</RealTime><GameTime>00:01:00.5000000</GameTime>", "<RealTime>00:01:02.0000000</RealTime>");
  await page.setInputFiles("#file", { name: "realonly.lss", mimeType: "application/xml", buffer: Buffer.from(realOnly) });
  await page.click("#method button[data-v=game]");
  check("game time resets", await page.$$eval("#resets .v", vs => vs.map(v => v.firstChild.textContent.trim())), ["1", "1", "1"]);
  check("game time finished", (await rows())["Finished runs"], "3 · 50.0 %");
  await page.click("#method button[data-v=real]");
  await page.selectOption("#fileSel", "0");

  await page.click("#lang button[data-v=fr]");
  check("french", await text("#tAtt"), "6 tentatives");
  await page.click("#lang button[data-v=en]");

  await page.click("#resetBtn");
  await page.click("#mYes");
  check("second step locked", await page.$eval("#mYes", b => b.disabled), true);
  await page.fill("#mIn", "reset");
  await page.click("#mYes");
  check("after clearing", await text("#tAtt"), "0 attempts");
  await page.reload();
  await page.waitForTimeout(300);
  check("clearing is remembered", await text("#tAtt"), "0 attempts");
  await page.click("#restoreBtn");
  check("restored", await text("#tAtt"), "6 attempts");

  // hide one run: the 58 s PB, which also holds the Level 1 and Level 3 golds
  check("selected run", await text("#runH"), "58.00 run, your best");
  await page.click("#hideRun");
  check("hidden: attempts and PB", [await text("#tAtt"), await text("#tPb")], ["5 attempts", "1:00.00"]);
  check("hidden: golds recomputed", (await rows())["Sum of best"], "58.00");  // 10 + 18 + 30
  check("hidden note", (await text("#hiddenNote")).startsWith("1 hidden run"), true);
  await page.reload();
  await page.waitForTimeout(300);
  check("hiding is remembered", await text("#tAtt"), "5 attempts");
  await page.click("#unhideBtn");
  check("shown again", [await text("#tAtt"), await text("#tPb")], ["6 attempts", "58.00"]);

  // levels: one chart per segment, its golds as a staircase
  // Level 1 tries 10 11 9 12 10, Level 2 20 21 19 18, Level 3 30 28 31
  await page.click("#view button[data-v=lv]");
  await page.waitForTimeout(200);
  check("levels view", [await page.evaluate(() => location.hash), await text("#lvHead")], ["#levels", "3 levels, 7 new golds in all"]);
  check("levels latest gold", (await text("#lvSub")).endsWith("Your latest gold: Level 2, on 11 Jan 2026."), true);
  check("levels index", await page.$$eval("#lvIndex tbody tr", t => t.map(r => [...r.children].map(c => c.textContent))), [
    ["Level 1", "9.00", "2", "10 Jan 2026", "10.40", "10.40"], ["Level 2", "18.00", "3", "11 Jan 2026", "19.50", "19.50"], ["Level 3", "28.00", "2", "10 Jan 2026", "29.67", "29.67"]]);
  check("levels cards", await page.$$eval(".lv .lvsay", p => p.map(x => x.textContent)), ["5 tries, gold 9.00", "4 tries, gold 18.00", "3 tries, gold 28.00"]);
  check("level since", await page.$eval("#lv-1 .sub", e => e.textContent), "Gold beaten 3 times, last on try #4 (11 Jan 2026). That's your latest try.");
  check("level chart: golds and tries", await page.$eval("#lv-0 svg", s => [s.querySelectorAll(".pbd").length, s.querySelectorAll(".dot").length, !!s.querySelector(".pb"), !!s.querySelector(".avg")]), [2, 3, true, true]);
  await page.focus("#lvIndex tbody tr:nth-child(3)");
  await page.keyboard.press("Enter");
  check("index row jumps to its chart", await page.evaluate(() => document.activeElement.id), "lv-2");
  // a dot from a finished run opens that run: Level 3, try 2 is the 58 s PB
  const box = await page.$eval("#lv-2 svg", s => { const b = s.getBoundingClientRect(); return { x: 58 + (b.width - 72) / 2, y: b.height / 2 }; });
  await page.click("#lv-2 svg", { position: box });
  check("dot opens the run", [await page.evaluate(() => location.hash), await page.isVisible("#statsView"), await text("#runH")], ["", true, "58.00 run, your best"]);
  await page.click("#view button[data-v=lv]");
  await page.click("#lang button[data-v=fr]");
  check("levels in french", [await text("#lvHead"), await page.$eval("#lv-1 .sub", e => e.textContent)],
    ["3 niveaux, 7 nouveaux golds en tout", "Gold battu 3 fois, la dernière fois au passage n°4 (11 janv. 2026). C'est ton dernier passage."]);
  await page.click("#lang button[data-v=en]");
  // a gold faster than every try in the file (cleaned history) gets its own dashed line
  const oldGold = fs.readFileSync(SAMPLE, "utf8").replace("<BestSegmentTime><RealTime>00:00:18.0000000", "<BestSegmentTime><RealTime>00:00:15.0000000");
  await page.setInputFiles("#file", { name: "oldgold.lss", mimeType: "application/xml", buffer: Buffer.from(oldGold) });
  await page.waitForTimeout(200);
  check("older gold line", await page.$eval("#lv-1 svg", s => [...s.querySelectorAll("text.lab")].map(t => t.textContent)), ["gold 15.00", "best 18.00"]);
  await page.selectOption("#fileSel", "0");
  await page.click("#view button[data-v=stats]");

  // compare with a friend: same file, 3 s faster on two finished runs and a better Level 2 gold
  const friendLss = fs.readFileSync(SAMPLE, "utf8").replace("00:01:00.0000000", "00:00:57.0000000")
    .replace("00:00:58.0000000", "00:00:55.0000000").replace("<BestSegmentTime><RealTime>00:00:18.0000000", "<BestSegmentTime><RealTime>00:00:15.0000000");
  await page.click("#view button[data-v=cmp]");
  check("compare alone", await text("#cHead"), "Add a friend's stats to compare");
  await page.setInputFiles("#peerFile", { name: "Alex.lss", mimeType: "application/xml", buffer: Buffer.from(friendLss) });
  await page.waitForTimeout(300);
  check("compare headline", await text("#cHead"), "Alex has the best PB, 3.00 s ahead of you");
  check("compare players", await page.$$eval("#cPlayers tbody tr td:nth-child(2)", t => t.map(x => x.textContent)), ["58.00", "55.00"]);
  check("compare golds", await text("#cSegH"), "Alex holds the most best golds: 1 of 3");
  // export: a compressed text for chat, a JSON file to download, no "You" as a default name
  await page.click("#cExport");
  await page.waitForTimeout(300);
  check("export asks for a name", await page.evaluate(() => [!document.querySelector("#kNameRow").hidden, document.activeElement.id]), [true, "kName"]);
  const packed = await page.$eval("#kText", t => t.value);
  check("card is compressed", packed.startsWith("SLS1."), true);
  const [dl] = await Promise.all([page.waitForEvent("download"), page.click("#kDl")]);
  const card = JSON.parse(fs.readFileSync(await dl.path(), "utf8"));
  check("card", [card.app, card.name, card.game, card.category, card.times.real.pb, card.times.game.pb, card.times.real.prog.length],
    ["stats-livesplit", "", "Test Game", "Any%", 58, 56.5, 2]);  // PB progression only: 60 then 58
  await page.click("#kClose");
  // a card without a name gets a neutral one
  await page.click("#cPaste");
  await page.fill("#kText", packed);
  await page.click("#kGo");
  await page.waitForTimeout(200);
  check("unnamed card", (await page.$$eval("#cPlayers input", i => i.map(x => x.value)))[2], "Friend");
  await page.click("#cPlayers tr:last-child [data-rm]");
  // a plain JSON card is accepted too
  await page.click("#cPaste");
  await page.fill("#kText", JSON.stringify({...card, name: "Sam", times: {...card.times, real: {...card.times.real, pb: 54}}}));
  await page.click("#kGo");
  await page.waitForTimeout(200);
  check("pasted card", await text("#cHead"), "Sam has the best PB, 1.00 s ahead of Alex");
  // a crafted card can't run code or break the page
  const evil = {...card, name: '<img src=x onerror="window.PWNED=1">', times: {real: {...card.times.real, pb: "<b>1</b>",
    segs: card.times.real.segs.map(x => ({...x, n: '<img src=x onerror="window.PWNED=1">', r: '<img src=x onerror="window.PWNED=1">'}))}}};
  await page.click("#cPaste");
  await page.fill("#kText", JSON.stringify(evil));
  await page.click("#kGo");
  for(const mode of ["gold", "mean", "resets"]){ await page.click(`#cSegMode button[data-v=${mode}]`); await page.waitForTimeout(100); }
  check("crafted card runs no code", await page.evaluate(() => window.PWNED === undefined && !document.querySelector("#cmpView img")), true);
  await page.click("#cSegMode button[data-v=gold]");
  await page.click("#cPlayers tr:last-child [data-rm]");
  await page.fill("#cPlayers input[data-id=me]", "Wakura");
  await page.press("#cPlayers input[data-id=me]", "Tab");
  check("renamed", await page.$$eval("#cPlayers input", i => i.map(x => x.value)), ["Wakura", "Alex", "Sam"]);
  await page.click("#cPlayers [data-rm]");
  check("removed", await page.$$eval("#cPlayers tbody tr", t => t.length), 2);

  await page.click("#view button[data-v=wiki]");
  await page.waitForTimeout(500);
  check("wiki offline message", (await text("#wMsg")).startsWith("This game's records load live"), true);

  // wiki for another game, against a fake speedrun.com API
  const runOf = t => ({ data: { runs: [{ run: { times: { primary_t: t }, date: "2026-01-01", videos: null, weblink: "https://example.com/run" } }],
    players: { data: [{ rel: "guest", name: "Runner" }] } } });
  const games = [{ id: "g1", names: { international: "Test Game" }, weblink: "https://www.speedrun.com/testgame", released: 2020 },
                 { id: "g2", names: { international: "Test Game Deluxe" }, weblink: "https://www.speedrun.com/testgamedx", released: 2022 }];
  const fake = {
    "/games": { data: games },
    "/games/g1/categories": { data: [{ id: "c1", name: "Any%", type: "per-game" }] },
    "/games/g1/levels": { data: [] },
    "/games/g1/variables": { data: [{ id: "v1", name: "Glitches", "is-subcategory": true, category: "c1", scope: { type: "full-game" },
      values: { default: "a", values: { a: { label: "No Glitches" }, b: { label: "Glitched" } } } }] },
    "/leaderboards/g1/category/c1?var-v1=a": runOf(55),
    "/leaderboards/g1/category/c1?var-v1=b": runOf(50),
    "/games/g2/categories": { data: [{ id: "c2", name: "Any%", type: "per-game" }] },
    "/games/g2/levels": { data: [] },
    "/games/g2/variables": { data: [] },
    "/leaderboards/g2/category/c2": runOf(70),
  };
  const wiki = await browser.newPage({ locale: "en-US" });
  wiki.on("pageerror", e => errors.push(e.message));
  await wiki.route(/fonts\.(googleapis|gstatic)\.com/, r => r.abort());
  await wiki.route(/speedrun\.com\/api\/v1/, r => {
    const u = new URL(r.request().url()), q = [...u.searchParams].filter(([k]) => k.startsWith("var-")).map(([k, v]) => `${k}=${v}`).join("&");
    const key = u.pathname.replace("/api/v1", "") + (u.pathname.startsWith("/api/v1/leaderboards") && q ? "?" + q : "");
    return fake[key] ? r.fulfill({ json: fake[key] }) : r.fulfill({ status: 404, json: {} });
  });
  await wiki.goto(PAGE + "#wiki");
  const lss = fs.readFileSync(SAMPLE, "utf8");
  const w = sel => wiki.$eval(sel, e => e.textContent.trim());
  await wiki.setInputFiles("#file", { name: "default.lss", mimeType: "application/xml", buffer: Buffer.from(lss) });
  await wiki.waitForTimeout(600);
  check("wiki game", await w("#wGame"), "Test Game");
  check("wiki default subcategory", [await w("#wAnyLabel"), await w("#wAny")], ["Any% (No Glitches) · world record", "55.000"]);
  const withVars = lss.replace("<Offset>", '<Metadata><Variables><Variable name="Glitches">Glitched</Variable></Variables></Metadata><Offset>');
  await wiki.evaluate(() => localStorage.clear());
  await wiki.reload();
  await wiki.setInputFiles("#file", { name: "vars.lss", mimeType: "application/xml", buffer: Buffer.from(withVars) });
  await wiki.waitForTimeout(600);
  check("wiki subcategory from .lss", [await w("#wAnyLabel"), await w("#wAny"), await w("#wVars")],
    ["Any% (Glitched) · world record", "50.000", "Subcategory read from your .lss: Glitched."]);
  check("wiki picker", await wiki.$$eval("#wPick option", o => o.map(x => x.textContent)), ["Test Game (2020)", "Test Game Deluxe (2022)"]);
  await wiki.selectOption("#wPick", "g2");
  await wiki.waitForTimeout(600);
  check("wiki picked game", [await w("#wGame"), await w("#wAny")], ["Test Game Deluxe", "1:10.000"]);
  await wiki.reload();
  await wiki.waitForTimeout(800);
  check("wiki pick remembered", await w("#wGame"), "Test Game Deluxe");

  // Celeste with subsplits, running All Red Berries: chapters are whole sections, the record follows the category
  const cel = await browser.newPage({ locale: "en-US" });
  cel.on("pageerror", e => errors.push(e.message));
  await cel.route(/fonts\.(googleapis|gstatic)\.com|speedrun\.com/, r => r.abort());
  await cel.goto(PAGE + "#wiki");
  await cel.setInputFiles("#file", { name: "celeste.lss", mimeType: "application/xml", buffer: Buffer.from(makeLss({
    game: "Celeste", category: "All Red Berries", names: ["-Start", "-Crossing", "{Forsaken City}Chasm", "-Awake", "{Old Site}Mirror"],
    runs: [[10, 20, 30, 40, 50], [9, 22, 28, 41, 48], [8, 25]] })) });
  await cel.waitForTimeout(300);
  check("celeste record follows the category", await cel.$eval("#wAnyLabel", e => e.textContent), "All Red Berries · world record");
  check("celeste PB compared", (await cel.$eval("#wAnyRows", e => e.textContent)).startsWith("Your PB2:28.00"), true);
  const gold = name => cel.$$eval("#wLevels tbody tr", (rs, n) => rs.find(r => r.cells[0].textContent === n)?.cells[5].textContent, name);
  check("subsplits: best whole chapter", [await gold("Forsaken City"), await gold("Old Site")], ["59.00", "1:29.00"]);  // not 8+20+28
  await cel.click("#view button[data-v=lv]");
  check("subsplits: levels grouped by chapter", [await cel.$$eval("#lvList > h2", h => h.map(x => x.textContent)), await cel.$$eval(".lv h2", h => h.map(x => x.textContent))],
    [["Forsaken City", "Old Site"], ["Start", "Crossing", "Chasm", "Awake", "Mirror"]]);
  await cel.close();

  // files are kept in IndexedDB: a file over 5 MB survives a reload, and older localStorage saves move over
  const big = await browser.newPage({ locale: "en-US" });
  big.on("pageerror", e => errors.push(e.message));
  await big.route(/fonts\.(googleapis|gstatic)\.com|speedrun\.com/, r => r.abort());
  await big.goto(PAGE);
  const many = Array.from({ length: 16000 }, (_, i) => i % 4 ? [10 + i % 7, 20, 30] : [11]);
  const bigLss = makeLss({ game: "Big Game", category: "Any%", names: ["A", "B", "C"], runs: many });
  await big.setInputFiles("#file", { name: "big.lss", mimeType: "application/xml", buffer: Buffer.from(bigLss) });
  await big.waitForFunction(() => new Promise(ok => { const r = indexedDB.open("lsstats", 1);
    r.onupgradeneeded = () => r.transaction.abort();  // don't create the database before the page does
    r.onsuccess = () => { const q = r.result.transaction("kv").objectStore("kv").get("files"); q.onsuccess = () => ok(!!(q.result && q.result.length)); q.onerror = () => ok(false); };
    r.onerror = () => ok(false); }), null, { timeout: 15000 });
  await big.reload();
  await big.waitForTimeout(1500);
  check(`big file (${(bigLss.length / 1e6).toFixed(1)} MB) kept`, await big.$eval("#tAtt", e => e.textContent), "16,000 attempts".replace(",", ""));
  await big.evaluate(s => { localStorage.setItem("lsstats", JSON.stringify([{ name: "old.lss", text: s }])); return new Promise(ok => { const r = indexedDB.deleteDatabase("lsstats"); r.onsuccess = r.onerror = r.onblocked = ok; }); }, fs.readFileSync(SAMPLE, "utf8"));
  await big.reload();
  await big.waitForTimeout(800);
  check("old save moved over", [await big.$eval("#tAtt", e => e.textContent), await big.evaluate(() => localStorage.getItem("lsstats"))], ["6 attempts", null]);
  await big.close();

  // themes: chosen in the header, remembered, applied before the page paints
  const th = await browser.newPage({ locale: "en-US", colorScheme: "dark" });
  th.on("pageerror", e => errors.push(e.message));
  await th.route(/fonts\.(googleapis|gstatic)\.com|speedrun\.com/, r => r.abort());
  await th.goto(PAGE);
  const bg = () => th.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue("--bg").trim());
  check("auto follows the system", [await th.$eval("#look", e => e.value), await th.evaluate(() => getComputedStyle(document.body).backgroundColor)], ["auto", "rgb(10, 12, 15)"]);
  await th.selectOption("#look", "celeste");
  check("celeste theme", [await th.evaluate(() => document.documentElement.dataset.look), await bg()], ["celeste", "#160f2e"]);
  await th.setInputFiles("#file", { name: "celeste.lss", mimeType: "application/xml", buffer: Buffer.from(makeLss({
    game: "Celeste", category: "Any%", names: ["A", "B"], runs: [[10, 20], [9, 21], [8, 19]] })) });
  await th.waitForTimeout(300);
  check("celeste art: strawberries on PBs, Madeline, heart", await th.evaluate(() => [
    document.querySelectorAll("#cRuns image").length, document.querySelectorAll("#cRuns image[width='22']").length,
    getComputedStyle(document.querySelector("#statsView .timer"), "::after").backgroundImage.startsWith('url("data:image/png'),
    getComputedStyle(document.querySelector(".sobmark"), "::before").backgroundImage.startsWith('url("data:image/png')]), [2, 1, true, true]);  // PBs: 30 then 27 (the second 30 ties)
  await th.click("#view button[data-v=lv]");
  await th.waitForTimeout(200);
  check("celeste strawberries on level golds", await th.evaluate(() => [document.querySelectorAll("#lvList image").length, document.querySelectorAll("#lvList image[width='22']").length]), [5, 2]);
  await th.click("#view button[data-v=wiki]");
  await th.waitForTimeout(300);
  check("celeste banner in the wiki", await th.evaluate(() => getComputedStyle(document.querySelector(".celbanner")).display), "block");
  await th.click("#view button[data-v=stats]");
  await th.reload();
  check("theme remembered", [await th.evaluate(() => document.documentElement.dataset.look), await th.$eval("#look", e => e.value)], ["celeste", "celeste"]);
  await th.selectOption("#look", "light");
  check("light forced on a dark system", await th.evaluate(() => getComputedStyle(document.body).backgroundColor), "rgb(255, 255, 255)");
  check("no game art outside the Celeste theme", await th.evaluate(() => [document.querySelectorAll("#cRuns image").length, getComputedStyle(document.querySelector(".celbanner")).display]), [0, "none"]);
  await th.selectOption("#look", "auto");
  check("back to auto", await th.evaluate(() => document.documentElement.hasAttribute("data-look")), false);
  await th.close();

  // speedrun.com dates stay the same calendar day in every time zone
  const html = fs.readFileSync(path.join(ROOT, "livesplit-stats.html"), "utf8");
  const anyDay = /"name":"Any%","wr":\{[^}]*"d":"(\d{4})-(\d{2})-(\d{2})"/.exec(html);
  const wantDay = new Date(Date.UTC(+anyDay[1], +anyDay[2] - 1, +anyDay[3])).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
  for(const timezoneId of ["America/Los_Angeles", "Pacific/Auckland"]){
    const ctx = await browser.newContext({ locale: "en-US", timezoneId });
    const tz = await ctx.newPage();
    await tz.route(/fonts\.(googleapis|gstatic)\.com|speedrun\.com/, r => r.abort());
    await tz.goto(PAGE + "#wiki");
    await tz.waitForTimeout(300);
    check(`WR date in ${timezoneId}`, await tz.$eval("#wAnyDate", e => e.textContent), wantDay);
    await ctx.close();
  }

  // report.html written by livesplit_stats.py
  const out = fs.mkdtempSync(path.join(os.tmpdir(), "lss-"));
  execFileSync(process.env.PYTHON || "python3", [path.join(ROOT, "livesplit_stats.py"), SAMPLE, "--no-open", "--lang", "en", "--out", out]);
  const rep = await browser.newPage({ locale: "en-US" });
  rep.on("pageerror", e => errors.push(e.message));
  await rep.route(/fonts\.(googleapis|gstatic)\.com|speedrun\.com/, r => r.abort());
  await rep.goto("file://" + path.join(out, "report.html"));
  await rep.waitForTimeout(300);
  check("report attempts", await rep.$eval("#tAtt", e => e.textContent), "6 attempts");
  check("report PB", await rep.$eval("#tPb", e => e.textContent), "58.00");

  check("no page errors", errors, []);
  await browser.close();
  console.log(failed ? `\n${failed} check(s) failed` : "\nall checks passed");
  process.exit(failed ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
