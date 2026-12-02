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

  await page.click("#view button[data-v=wiki]");
  await page.waitForTimeout(500);
  check("wiki offline message", (await text("#wMsg")).startsWith("This game's records load live"), true);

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
