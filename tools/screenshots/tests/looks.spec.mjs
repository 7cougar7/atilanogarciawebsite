// Compares the pages that hold still with the pictures in __screenshots__. Pages that
// move or show live data (newsroom, calendar, dice) are only in pages.spec.mjs.
//
// Changed a page on purpose? README, "Browser tests", says how to accept the new look.
import { expect, test } from "@playwright/test";

const LOOKS = {
  home: "/", resume: "/resume/", login: "/login/", vault: "/vault/", url_shortener: "/url_shortener/",
  translator: "/translator/", graduation: "/graduation/", cadence: "/cadence/", not_found: "/this-page-does-not-exist/",
};
const DARK = ["home", "resume", "login"];

test.use({ contextOptions: { reducedMotion: "reduce" } }); // the site then shows its finished state at once

const look = async (page, path, name) => {
  await page.goto(path, { waitUntil: "networkidle" }); // React has drawn and its pictures are in
  await page.addStyleTag({ content: 'img[src$=".gif"] { visibility: hidden !important; }' }); // never holds still
  await page.evaluate(async () => { // pictures and fonts that wait for scrolling
    for (const i of document.images) i.loading = "eager";
    await Promise.all([...document.images].map((i) => i.decode().catch(() => {})));
    await document.fonts.ready;
    // The footer shows this year: without this, every picture is wrong on January 1
    for (const f of document.querySelectorAll(".v2-foot-name")) f.textContent = f.textContent.replace(/\d{4}/, "2026");
  });
  await expect(page).toHaveScreenshot(`${name}.png`, { fullPage: true, timeout: 20_000 });
};

for (const [name, path] of Object.entries(LOOKS)) test(`looks the same: ${name}`, ({ page }) => look(page, path, name));
for (const name of DARK) test(`looks the same in the dark: ${name}`, async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("dark_mode", "true"));
  await look(page, LOOKS[name], `${name}-dark`);
});
