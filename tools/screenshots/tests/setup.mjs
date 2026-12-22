// Gives the newsroom something to show, signed the way the video factory signs it.
import { request } from "@playwright/test";
import { createHmac } from "node:crypto";

export default async function setup(config) {
  const { baseURL } = config.projects[0].use;
  if (!["localhost", "127.0.0.1"].includes(new URL(baseURL).hostname)) throw new Error("Only for a local test server");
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
  const api = await request.newContext({ baseURL, ignoreHTTPSErrors: true });
  const r = await api.post("/projects/video-factory/ingest", {
    headers: { "content-type": "application/json", "x-newsroom-time": time, "x-newsroom-signature": signature },
    data: body,
  });
  if (!r.ok()) throw new Error(`The newsroom answered ${r.status()} to its test data`);
  await api.dispose();
}
