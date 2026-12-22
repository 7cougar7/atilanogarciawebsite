// Opens every public page and fails if one is broken: a wrong status, a script error, a
// missing file of our own, something our security headers block, or a blank 3D newsroom.
import { expect, test } from "@playwright/test";

const NEWSROOM = "/projects/video-factory/";
const PAGES = [
  "/", "/resume/", "/login/", "/vault/", "/calendar/", "/rolls/20/", "/kky/",
  "/cube_wallpaper/", "/url_shortener/", "/graduation/", "/translator/", "/personal-ai/",
  "/intro/", "/cadence/", NEWSROOM, `${NEWSROOM}analytics/`, "/this-page-does-not-exist/",
];

/** Collects what goes wrong on a page. Trouble inside other sites' frames and files is noted, not judged. */
const watch = (page, base) => {
  const bad = new Set(), outside = new Set(), own = (url) => url.startsWith(base);
  const foreign = (text) => { const urls = String(text).match(/https?:\/\/[^\s)]+/g) ?? []; return urls.length > 0 && !urls.some(own); };
  page.on("pageerror", (e) => (foreign(e.stack) ? outside : bad).add(`script error: ${e.message}`));
  page.on("console", (m) => { // failed loads are judged below, where the address is known
    if (m.type() === "error" && !m.text().startsWith("Failed to load resource")) (foreign(m.location().url) ? outside : bad).add(`console: ${m.text()}`);
  });
  page.on("response", (r) => { if (r.status() >= 400 && r.request().resourceType() !== "document") (own(r.url()) ? bad : outside).add(`${r.status()} ${r.url()}`); });
  page.on("requestfailed", (r) => { const why = r.failure()?.errorText ?? ""; if (!/ERR_ABORTED|cancell?ed/i.test(why)) (own(r.url()) ? bad : outside).add(`${why} ${r.url()}`); });
  return { bad, outside };
};

/** How many clearly different colours a picture has. A blank canvas has one or two. */
const colours = (page, png) => page.evaluate(async (data) => {
  const img = new Image(); img.src = `data:image/png;base64,${data}`; await img.decode();
  const c = document.createElement("canvas"); c.width = c.height = 100; const g = c.getContext("2d"); g.drawImage(img, 0, 0, 100, 100);
  const d = g.getImageData(0, 0, 100, 100).data, seen = new Set();
  for (let i = 0; i < d.length; i += 4) seen.add(`${d[i] >> 5},${d[i + 1] >> 5},${d[i + 2] >> 5}`);
  return seen.size;
}, png.toString("base64"));

for (const path of PAGES) test(`works: ${path}`, async ({ page, baseURL }) => {
  const { bad, outside } = watch(page, baseURL);
  // Without a graphics card, every pixel of the 3D room costs time
  if (path === NEWSROOM && page.viewportSize().width > 900) await page.setViewportSize({ width: 900, height: 560 });
  const r = await page.goto(path, { waitUntil: "load" });
  expect(r.status()).toBe(path.includes("does-not-exist") ? 404 : 200);
  if (path === NEWSROOM) {
    await expect(page.locator("#queue")).toContainText(/waiting video/i, { timeout: 30_000 });
    await expect(page.locator("#lost")).toBeHidden(); // the page catches its own errors and says so here
    await expect.poll(async () => colours(page, await page.locator("#room").screenshot()), { timeout: 30_000 }).toBeGreaterThan(30);
  } else await page.waitForTimeout(700); // late errors
  if (outside.size) test.info().annotations.push({ type: "other sites", description: [...outside].join("\n") });
  expect([...bad]).toEqual([]);
});

test("the files for search engines are there", async ({ request }) => {
  for (const path of ["/robots.txt", "/sitemap.xml", "/favicon.ico"]) expect((await request.get(path)).status(), path).toBe(200);
});
