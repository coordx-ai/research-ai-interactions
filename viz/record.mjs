// Usage: node viz/record.mjs <run-dir-relative-to-repo-root> <out-name>  ->  viz/movies/<out-name>.mp4
import { spawn, execFileSync } from "node:child_process";
import { createServer } from "node:net";
import { existsSync, mkdirSync, rmSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";
import { chromium } from "playwright";
import { validRunParam } from "./timeline.js";

const [run, name] = process.argv.slice(2);
const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
if (!name || !validRunParam(run)) {
  console.error("usage: node viz/record.mjs <run-dir-relative-to-repo-root> <out-name>");
  process.exit(2);
}
if (!/^[A-Za-z0-9._-]+$/.test(name) || !existsSync(path.join(repo, run, "log.jsonl"))) {
  console.error("bad out-name or no log.jsonl in that run dir");
  process.exit(2);
}
const dir = path.join(repo, "viz", "movies");
mkdirSync(dir, { recursive: true });
const webmDir = path.join(dir, `.${name}-webm`);
rmSync(webmDir, { recursive: true, force: true });

const port = await new Promise((res) => {
  const s = createServer().listen(0, "127.0.0.1", () => { const p = s.address().port; s.close(() => res(p)); });
});
const server = spawn("python3", ["-m", "http.server", String(port), "--bind", "127.0.0.1"], { cwd: repo, stdio: "ignore" });
for (const sig of ["SIGINT", "SIGTERM"]) process.on(sig, () => { server.kill(); process.exit(1); });
let browser;
try {
  const base = `http://127.0.0.1:${port}/`;
  for (let i = 0; ; i++) {
    try { await fetch(base); break; } catch { if (i > 50) throw new Error("http server did not start"); await new Promise((r) => setTimeout(r, 100)); }
  }
  browser = await chromium.launch({ headless: false, args: ["--use-gl=angle", "--ignore-gpu-blocklist"] });
  const size = { width: 1920, height: 1080 };
  const context = await browser.newContext({ viewport: size, deviceScaleFactor: 1, recordVideo: { dir: webmDir, size } });
  const page = await context.newPage();
  page.on("pageerror", (e) => console.error("page error:", e.message));
  await page.goto(`${base}viz/?run=${encodeURIComponent(run).replaceAll("%2F", "/")}&play=1`);
  await page.waitForFunction(() => document.getElementById("status").style.display === "none", null, { timeout: 120000 });
  await page.waitForFunction(() => document.body.dataset.done === "1", null, { timeout: 6 * 3600 * 1000, polling: 1000 });
  await page.waitForTimeout(2000);
  const video = page.video();
  await context.close();
  const webm = await video.path();
  execFileSync("ffmpeg", ["-y", "-i", webm, "-c:v", "libx264", "-preset", "slow", "-pix_fmt", "yuv420p", "-crf", "28", "-movflags", "+faststart", path.join(dir, `${name}.mp4`)], { stdio: "inherit" });
  rmSync(webmDir, { recursive: true, force: true });
  console.log("wrote", path.join(dir, `${name}.mp4`));
} finally {
  await browser?.close().catch(() => {});
  server.kill();
}
