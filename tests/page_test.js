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
  check("last session", await text("#sesH"), "Last session: 3 attempts, best run 1:02.00");

  await page.click("#method button[data-v=game]");
  check("game time PB", await text("#tPb"), "56.50");
  await page.click("#method button[data-v=real]");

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
  await page.click("#cExport");
  const card = JSON.parse(await page.$eval("#kText", t => t.value));
  check("card", [card.app, card.game, card.category, card.times.real.pb, card.times.game.pb], ["stats-livesplit", "Test Game", "Any%", 58, 56.5]);
  await page.click("#kClose");
  await page.click("#cPaste");
  await page.fill("#kText", JSON.stringify({...card, name: "Sam", times: {...card.times, real: {...card.times.real, pb: 54}}}));
  await page.click("#kGo");
  await page.waitForTimeout(200);
  check("pasted card", await text("#cHead"), "Sam has the best PB, 1.00 s ahead of Alex");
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
