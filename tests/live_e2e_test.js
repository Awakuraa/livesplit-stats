// End-to-end test of live mode: a fake LiveSplit server, the real livesplit_live.py,
// and the dashboard in Chromium. Run: node tests/live_e2e_test.js  (needs python and playwright)
const { chromium } = require("playwright");
const { spawn } = require("child_process");
const net = require("net");
const fs = require("fs");
const os = require("os");
const path = require("path");

const ROOT = path.join(__dirname, "..");
let failed = 0;
function check(name, got, want) {
  const ok = JSON.stringify(got) === JSON.stringify(want);
  if (!ok) failed++;
  console.log(`${ok ? "ok  " : "FAIL"} ${name}${ok ? "" : `\n     got  ${JSON.stringify(got)}\n     want ${JSON.stringify(want)}`}`);
}
const sleep = ms => new Promise(r => setTimeout(r, ms));
const fmt = v => v == null ? "-" : (v >= 60 ? `${Math.floor(v / 60)}:${(v % 60).toFixed(2).padStart(5, "0")}` : v.toFixed(2));

// ---- fake LiveSplit: the test sets the timer state, the server answers like LiveSplit's TCP server
const ls = { phase: "NotRunning", idx: -1, time: 0, last: null, names: ["Level 1", "Level 2", "Level 3"] };
const fake = net.createServer(sock => {
  let buf = "";
  sock.on("data", d => {
    buf += d;
    let i;
    while ((i = buf.indexOf("\r\n")) >= 0) {
      const cmd = buf.slice(0, i); buf = buf.slice(i + 2);
      const out = { getcurrenttimerphase: ls.phase, getsplitindex: String(ls.idx), getcurrenttime: fmt(ls.time),
        getlastsplittime: fmt(ls.last), getcurrentrealtime: fmt(ls.time), getcurrentgametime: "-",
        getcurrentsplitname: ls.names[ls.idx] ?? "-" }[cmd];
      if (out !== undefined) sock.write(out + "\r\n");
    }
  });
  sock.on("error", () => {});
});
const play = async steps => { for (const [phase, idx = -1, time = 0, last = null] of steps) { Object.assign(ls, { phase, idx, time, last }); await sleep(450); } };
const freePort = () => new Promise(ok => { const s = net.createServer().listen(0, "127.0.0.1", () => { const p = s.address().port; s.close(() => ok(p)); }); });

(async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "lss-live-"));
  const lss = path.join(dir, "sample.lss");
  fs.copyFileSync(path.join(__dirname, "fixtures", "sample.lss"), lss);
  await new Promise(ok => fake.listen(0, "127.0.0.1", ok));
  const port = await freePort();
  const prog = spawn(process.env.PYTHON || "python3", [path.join(ROOT, "livesplit_live.py"), lss, "--no-open", "--no-update-check",
    "--port", String(port), "--livesplit", `127.0.0.1:${fake.address().port}`, "--lang", "en"],
    { env: { ...process.env, APPDATA: dir, HOME: dir, PYTHONIOENCODING: "utf-8" } });
  let log = ""; prog.stdout.on("data", d => log += d); prog.stderr.on("data", d => log += d);
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ locale: "en-US" });
    const errors = [];
    page.on("pageerror", e => errors.push(e.message));
    await page.route(/fonts\.(googleapis|gstatic)\.com|speedrun\.com/, r => r.abort());
    for (let i = 0; i < 50; i++) { try { await page.goto(`http://localhost:${port}/`); break; } catch (e) { await sleep(200); } }
    const text = sel => page.$eval(sel, e => e.hidden ? "" : e.textContent.trim());
    await page.waitForFunction(() => document.querySelector("#pillT").textContent === "Live · ready", null, { timeout: 10000 });
    check("connected", await text("#pillT"), "Live · ready");
    check("attempts from the file", await text("#tAtt"), "6 attempts");

    // a full run, watched live
    await play([["Running", 0, 1], ["Running", 1, 12, 10]]);
    await page.waitForFunction(() => document.querySelector("#liveRun").textContent.includes("Level 2"), null, { timeout: 8000 });
    // 10 s at the last split vs 9 in the PB; best possible = 10 + gold Level 2 (18) + gold Level 3 (28)
    check("live strip", await text("#liveRun"), "Run in progress12.0Level 2+1.00 vs PB at the last splitbest possible time 56.00PB still possible");
    await play([["Running", 2, 31, 30], ["Ended", 3, 59, 57]]);
    await page.waitForFunction(() => document.querySelector("#tAtt").textContent === "7 attempts", null, { timeout: 8000 });
    check("finished run toast", await text("#toast"), "Run finished in 57.00 · new PB · −2.25 vs your average");
    check("new PB on the page", await text("#tPb"), "57.00");

    // a reset in Level 2
    await play([["NotRunning"], ["Running", 0, 1], ["Running", 1, 11.5, 11], ["NotRunning"]]);
    await page.waitForFunction(() => document.querySelector("#tAtt").textContent === "8 attempts", null, { timeout: 8000 });
    check("reset toast", await text("#toast"), "Reset in Level 2");

    // LiveSplit switched to other splits: runs are not counted, the page says why
    ls.names = ["Asylum", "Burg", "Kiln"];
    await play([["Running", 0, 1], ["Running", 1, 10, 10], ["Running", 2, 20, 20], ["Ended", 3, 30, 30], ["NotRunning"]]);
    check("other splits warning", (await text("#liveWarn")).startsWith('LiveSplit is running other splits ("Asylum" instead of "Level 1")'), true);
    check("other splits not counted", await text("#tAtt"), "8 attempts");

    // records on disk
    const saved = JSON.parse(fs.readFileSync(path.join(dir, "sample.live.json"), "utf8"));
    check("saved live runs", saved.map(r => [r.final, r.died, r.segs]), [[57, null, [10, 20, 27]], [null, 1, [11]]]);
    check("no page errors", errors, []);
  } catch (e) {
    failed++; console.error(e);
  } finally {
    await browser.close();
    prog.kill();
    fake.close();
    if (failed) console.log("\n--- program output ---\n" + log);
  }
  console.log(failed ? `\n${failed} check(s) failed` : "\nall checks passed");
  process.exit(failed ? 1 : 0);
})();
