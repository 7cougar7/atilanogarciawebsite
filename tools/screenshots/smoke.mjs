// Opens every public page on a desktop and a phone and fails if one is broken: a wrong
// status, a script error, a missing file of our own, or a 3D newsroom that stays blank.
// Runs in .github/workflows/checks.yml. The pictures land in out/.
//
//   BASE_URL=http://localhost:8000 NEWSROOM_KEY=<the server's key> node smoke.mjs
import { chromium } from "playwright";
import { createHmac } from "node:crypto";
import { mkdirSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const BASE = process.env.BASE_URL || "http://localhost:8000";
const { hostname } = new URL(BASE);
if (!["localhost", "127.0.0.1"].includes(hostname)) throw new Error("Only for a local test server");
const OUT = resolve(dirname(fileURLToPath(import.meta.url)), "out");
mkdirSync(OUT, { recursive: true });

const NEWSROOM = "/projects/video-factory/";
const PAGES = [
  "/", "/resume/", "/login/", "/vault/", "/calendar/", "/rolls/20/", "/kky/",
  "/cube_wallpaper/", "/url_shortener/", "/graduation/", "/translator/", "/personal-ai/",
  "/intro/", "/cadence/", NEWSROOM, `${NEWSROOM}analytics/`,
];
const FILES = ["/robots.txt", "/sitemap.xml", "/favicon.ico"];
const SIZES = { desktop: { width: 1280, height: 900 }, phone: { width: 390, height: 844 } };
const problems = [];

// Give the newsroom something to show, signed the way the video factory signs it.
{
  const body = JSON.stringify({
    boot: "ci",
    open: {
      state: {
        active: "writer", doing: "Writing", paused: false, series: "Test series", draft: 1, render: null, renderSecs: null,
        scores: { funny: 7, simple: 8, organic: 7, fresh: 8 }, usdToday: 0, day: null, headline: "Test headline", slug: null, restarts: 0,
      },
      events: [],
      board: {
        paused: false, publishing: null, onAir: null,
        series: { title: "Test series", premise: "A test.", part: 1, of: 2 },
        queue: [{ slug: "waiting-video", dueAt: new Date(Date.now() + 36e5).toISOString() }],
        posted: [{ slug: "posted-video", at: new Date(Date.now() - 864e5).toISOString(), views: 120, reactions: 9, comments: 1, shares: 0 }],
        numbers: { views: 120, reactions: 9, comments: 1, shares: 0, history: [] },
        line: [],
      },
    },
    owner: { usdToday: 0, cap: 5, problems: [] },
    acks: [],
  });
  const time = String(Math.floor(Date.now() / 1000));
  const signature = createHmac("sha256", process.env.NEWSROOM_KEY || "").update(`${time}.${body}`).digest("hex");
  const r = await fetch(`${BASE}${NEWSROOM}ingest`, {
    method: "POST",
    headers: { "content-type": "application/json", "x-newsroom-time": time, "x-newsroom-signature": signature },
    body,
  });
  if (!r.ok) problems.push(`newsroom ingest answered ${r.status}`);
}

for (const path of FILES) {
  const r = await fetch(BASE + path);
  if (r.status !== 200) problems.push(`${path} answered ${r.status}`);
}

// Software 3D: the test machine has no graphics card.
const browser = await chromium.launch({ args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"] });

/** How many clearly different colours a picture has. A blank canvas has one or two. */
const colours = (page, png) =>
  page.evaluate(async (data) => {
    const img = new Image();
    img.src = `data:image/png;base64,${data}`;
    await img.decode();
    const c = document.createElement("canvas");
    c.width = c.height = 100;
    const g = c.getContext("2d");
    g.drawImage(img, 0, 0, 100, 100);
    const d = g.getImageData(0, 0, 100, 100).data, seen = new Set();
    for (let i = 0; i < d.length; i += 4) seen.add(`${d[i] >> 5},${d[i + 1] >> 5},${d[i + 2] >> 5}`);
    return seen.size;
  }, png.toString("base64"));

for (const [size, viewport] of Object.entries(SIZES)) {
  const context = await browser.newContext({ viewport });
  for (const path of [...PAGES, "/this-page-does-not-exist/"]) {
    const page = await context.newPage(), bad = [], outside = [];
    const own = (url) => url.startsWith(BASE);
    // Google Calendar runs its own scripts inside our page: only our own code is judged
    const foreign = (text) => { const urls = String(text).match(/https?:\/\/[^\s)]+/g) ?? []; return urls.length > 0 && !urls.some(own); };
    page.on("pageerror", (e) => (foreign(e.stack) ? outside : bad).push(`script error: ${e.message}`));
    page.on("console", (m) => {
      // Failed loads are judged below, where the address is known
      if (m.type() === "error" && !m.text().startsWith("Failed to load resource")) (foreign(m.location().url) ? outside : bad).push(`console: ${m.text()}`);
    });
    page.on("response", (r) => {
      if (r.status() >= 400 && r.request().resourceType() !== "document") (own(r.url()) ? bad : outside).push(`${r.status()} ${r.url()}`);
    });
    page.on("requestfailed", (r) => {
      const why = r.failure()?.errorText ?? "";
      if (why !== "net::ERR_ABORTED") (own(r.url()) ? bad : outside).push(`${why} ${r.url()}`);
    });
    const want = path.includes("does-not-exist") ? 404 : 200;
    try {
      const r = await page.goto(BASE + path, { waitUntil: "load", timeout: 45000 });
      if (r.status() !== want) bad.push(`answered ${r.status()}, not ${want}`);
      await page.waitForTimeout(path === NEWSROOM ? 8000 : path === "/" ? 6000 : 1200); // let the scripts and the intro play
      const slug = path.replace(/[^a-z0-9]+/gi, "_").replace(/^_|_$/g, "") || "home";
      const png = await page.screenshot({ path: resolve(OUT, `${slug}__${size}.png`), timeout: 60000 });
      if (path === NEWSROOM) {
        const n = await colours(page, await page.locator("#room").screenshot({ timeout: 60000 }));
        console.log(`     3D room: ${n} colours`);
        // The page catches its own errors and says so in this banner
        if (await page.locator("#lost").isVisible()) bad.push(`the newsroom says: ${await page.locator("#lost").textContent()}`);
        if (!/waiting video/i.test(await page.locator("#queue").textContent())) bad.push("the newsroom does not show the waiting video");
        if (n < 12) bad.push(`the 3D room looks blank (${n} colours)`);
      } else if (!png.length) bad.push("no picture");
    } catch (e) {
      bad.push(String(e.message).split("\n")[0]);
    }
    console.log(`${bad.length ? "FAIL" : "ok  "} ${size.padEnd(7)} ${path}`);
    for (const b of new Set(bad)) { console.log(`       ${b}`); problems.push(`${size} ${path}: ${b}`); }
    for (const o of new Set(outside)) console.log(`       note, another site: ${o}`);
    await page.close();
  }
  await context.close();
}
await browser.close();
console.log(problems.length ? `\n${problems.length} problem(s)` : "\nEvery page works");
process.exitCode = problems.length ? 1 : 0;
