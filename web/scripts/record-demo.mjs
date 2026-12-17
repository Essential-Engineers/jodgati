// Records the buyer and dealer side by side through the real accounts workflow.
// Usage: node scripts/record-demo.mjs <rehearsal-logins.txt> <out.mp4> [base-url]
// Needs a server started on rehearsal data (see ../record-demo.sh) and ffmpeg.
import { execFileSync } from "node:child_process";
import { existsSync, mkdtempSync, readdirSync, readFileSync, renameSync, rmSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join } from "node:path";
import { chromium } from "playwright";

const [loginsFile, out, base = "http://127.0.0.1:8765"] = process.argv.slice(2);
if (!loginsFile || !out) throw Error("usage: record-demo.mjs <rehearsal-logins.txt> <out.mp4> [base-url]");
const passphrase = readFileSync(loginsFile, "utf8").match(/Passphrase for all: (\S+)/)[1];
const W = 960, H = 1080, PAUSE = 1400;
const dir = mkdtempSync(join(tmpdir(), "jodgati-rec-"));
// Use the bundled browser if present; otherwise the newest one already in the Playwright cache.
function cachedChrome() {
  const cache = join(homedir(), ".cache", "ms-playwright");
  if (!existsSync(cache)) return undefined;
  const dirs = readdirSync(cache).filter(d => d.startsWith("chromium_headless_shell-")).sort().reverse();
  for (const d of dirs) {
    const exe = join(cache, d, "chrome-headless-shell-linux64", "chrome-headless-shell");
    if (existsSync(exe)) return exe;
  }
}
const bundled = chromium.executablePath();
const browser = await chromium.launch({ executablePath: process.env.CHROME || (existsSync(bundled) ? bundled : cachedChrome()) });

async function open(role) {
  const ctx = await browser.newContext({ viewport: { width: W, height: H }, recordVideo: { dir: join(dir, role), size: { width: W, height: H } } });
  const page = await ctx.newPage();
  await page.goto(base);
  return { ctx, page };
}
const caption = (page, who, text) => page.evaluate(([who, text]) => {
  let el = document.getElementById("rec-caption");
  if (!el) {
    el = document.createElement("div");
    el.id = "rec-caption";
    el.style.cssText = "position:fixed;left:0;right:0;bottom:0;z-index:99999;padding:18px 28px;" +
      "background:#0b2545ee;color:#fff;font:600 22px/1.35 'IBM Plex Sans',sans-serif";
    document.body.appendChild(el);
  }
  el.innerHTML = `<div style="font-size:15px;opacity:.75;font-weight:500">${who}</div>${text}`;
}, [who, text]).then(() => wait(Math.min(4500, 1000 + text.length * 35)));  // time to read
const wait = (ms = PAUSE) => new Promise(r => setTimeout(r, ms));

async function signIn(page, email, who) {
  await caption(page, who, "Signs in");
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByLabel("Work email").fill(email);
  await page.locator("#password").fill(passphrase);
  await wait(600);
  await page.locator("form.auth-form button.primary").click();
  await page.getByRole("link", { name: "Find a part" }).waitFor();
}

const buyer = await open("buyer");
const dealer = await open("dealer");
const B = "Buyer · Woven sack unit H-07, Hingna MIDC", D = "Supplier · Bearing dealer D-1, Wanadongri";
try {
  await caption(buyer.page, B, "A bearing fails and the line stops.");
  await caption(dealer.page, D, "A bearing dealer a few kilometres away, already on Jodgati.");
  await wait(2500);
  await signIn(buyer.page, "buyer@example.org", B);
  await signIn(dealer.page, "dealer@example.org", D);
  await dealer.page.getByRole("link", { name: "Supplier inbox" }).click();
  await caption(dealer.page, D, "Waiting for nearby requests. Stock stays private.");

  const p = buyer.page;
  await caption(p, B, "Types the marking from the failed bearing, 2 needed, line stopped.");
  await p.getByPlaceholder("e.g. 6205-2RS1 C3").pressSequentially("6205-2RS1 C3", { delay: 90 });
  await p.getByRole("button", { name: "Increase quantity" }).click();
  await p.getByRole("switch").click();
  await wait();
  await p.getByRole("button", { name: "Find nearby stock" }).click();
  await caption(p, B, "Jodgati reads the marking: bearing 6205, rubber seals 2RS1, clearance C3. Confirm before anyone is asked.");
  await wait(2500);
  await p.getByRole("button", { name: "Confirm and send" }).click();
  await caption(p, B, "Only verified exact matches nearby are asked. The buyer's name stays hidden.");

  const d = dealer.page;
  await d.getByRole("button", { name: "Have it" }).waitFor({ timeout: 20000 });
  await caption(d, D, "The request arrives: part, quantity and area only. One tap to answer.");
  await wait(2200);
  await d.getByRole("button", { name: "Have it" }).click();
  await caption(d, D, "Answered. Jodgati checks the dealer's own stock line before showing the offer.");

  const reserve = p.getByRole("button", { name: /^Reserve \d+ units$/ }).first();
  await reserve.waitFor({ timeout: 20000 });
  await caption(p, B, "A confirmed offer with preparation and travel time against the deadline.");
  await wait(2500);
  await reserve.click();
  const code = (await p.locator("output.pickup").textContent({ timeout: 10000 })).trim();
  await caption(p, B, `Reserved for 2 hours. Pickup address and phone are shown only now. Pickup code ${code}.`);
  await wait(2500);

  await d.getByPlaceholder("6-digit code").waitFor({ timeout: 20000 });
  await caption(p, B, "The collector rides over. (Travel time is skipped in this recording.)");
  await caption(d, D, "At the counter the collector shows the code. Stock is deducted only when it matches.");
  await d.getByPlaceholder("6-digit code").pressSequentially(code, { delay: 160 });
  await wait(800);
  await d.getByRole("button", { name: /^Verify pickup/ }).click();
  await caption(d, D, "Pickup verified. Stock updated.");

  await p.getByRole("button", { name: "Received" }).waitFor({ timeout: 20000 });
  await caption(p, B, "Part in hand.");
  await wait();
  await p.getByRole("button", { name: "Received" }).click();
  await p.getByRole("button", { name: "Line restarted" }).click();
  await caption(p, B, "Line restarted. Downtime avoided against an assumed 24-hour wait for the usual supplier.");
  await caption(d, D, "Done. No phone calls, no WhatsApp groups.");
  await wait(4000);
} finally {
  const vids = [];
  for (const side of [buyer, dealer]) {
    await side.ctx.close();
    vids.push(await side.page.video().path());
  }
  await browser.close();
  execFileSync("ffmpeg", ["-y", "-loglevel", "error", "-i", vids[0], "-i", vids[1], "-filter_complex",
    "[0:v][1:v]hstack=inputs=2,format=yuv420p[v]", "-map", "[v]", "-r", "30", "-c:v", "libx264", "-crf", "20",
    join(dir, "out.mp4")]);
  renameSync(join(dir, "out.mp4"), out);
  rmSync(dir, { recursive: true, force: true });
  console.log("Saved", out);
}
