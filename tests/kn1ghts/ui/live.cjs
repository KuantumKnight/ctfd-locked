// Run only against a fresh, disposable locked_serve.py --kn1ghts-fixture process.
const assert = require("node:assert/strict");
const { randomBytes } = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const origin = process.env.KN1GHTS_ORIGIN || "http://127.0.0.1:8000";
const entry = `${origin}/kn1ghts/`;
const api = `${origin}/api/v1/kn1ghts/bootstrap`;
const screenshots = process.env.KN1GHTS_SCREENSHOTS;

async function setup(page) {
  await page.goto(`${origin}/setup`);
  assert.equal(new URL(page.url()).pathname, "/setup", "Use a fresh fixture");
  const password = randomBytes(24).toString("hex");
  const nonce = await page.locator("input[name=nonce]").inputValue();
  const response = await page.request.post(`${origin}/setup`, {
    multipart: {
      ctf_name: "KN1GHTS UI fixture",
      ctf_description: "Local UI test",
      user_mode: "teams",
      name: "preview-admin",
      email: "preview-admin@example.test",
      password,
      nonce,
    },
    maxRedirects: 0,
  });
  assert.equal(response.status(), 302);
  await page.goto(`${origin}/logout`);
  return password;
}

async function visibleText(locator, text) {
  await locator.filter({ hasText: text }).waitFor({ timeout: 7000 });
}

async function main() {
  let password;
  if (screenshots) fs.mkdirSync(screenshots, { recursive: true });
  for (const width of [1440, 375]) {
    const browser = await chromium.launch({
      executablePath: process.env.KN1GHTS_CHROMIUM || undefined,
      // Single-process Chromium can close during live navigation on Windows.
      args:
        process.platform === "win32"
          ? []
          : [
              "--no-sandbox",
              "--disable-dev-shm-usage",
              "--no-zygote",
              "--single-process",
              "--no-proxy-server",
            ],
    });
    try {
      const page = await browser.newPage({
        viewport: { width, height: width === 375 ? 812 : 900 },
        reducedMotion: width === 375 ? "reduce" : "no-preference",
      });
      page.setDefaultTimeout(7000);
      if (!password) password = await setup(page);
      const errors = [];
      page.on("pageerror", (error) => errors.push(error.message));
      page.on("console", (msg) => {
        if (msg.type() === "error" && msg.location().url.startsWith(entry)) {
          errors.push(msg.text());
        }
      });

      // Advance the browser's device clock by a year while keeping performance.now.
      await page.clock.setFixedTime(new Date("2027-12-31T10:00:00Z"));
      const landingBootstrap = page.waitForResponse(api);
      await page.goto(entry);
      const actual = await (await landingBootstrap).json();
      assert.equal(actual.data.event.name, "KN1GHTS Synthetic Preview");
      assert.equal(actual.data.viewer, undefined);
      assert.equal(actual.data.event.start_at, "2026-12-27T03:30:00Z");
      await visibleText(page.getByRole("timer"), /^\d+d \d{2}:\d{2}:\d{2}$/);
      const [days, hour, minute, second] = (
        await page.getByRole("timer").innerText()
      )
        .match(/\d+/g)
        .map(Number);
      const secondsLeft = days * 86400 + hour * 3600 + minute * 60 + second;
      const fromServer =
        (Date.parse(actual.data.event.start_at) -
          Date.parse(actual.data.event.server_now)) /
        1000;
      assert(Math.abs(secondsLeft - fromServer) <= 2);
      assert.equal(
        await page
          .getByRole("link", { name: "Join recruitment" })
          .getAttribute("href"),
        "/register",
      );
      assert.equal(
        await page.getByRole("link", { name: "Sign in" }).getAttribute("href"),
        "/login",
      );
      assert(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
      if (screenshots)
        await page.screenshot({
          path: path.join(screenshots, `landing-${width}.png`),
          fullPage: true,
        });

      await page.getByRole("link", { name: "Preview detective room" }).click();
      await visibleText(page.locator(".room-preview"), /ROOM PREVIEW/);
      if (screenshots)
        await page.screenshot({
          path: path.join(screenshots, `room-${width}.png`),
          fullPage: true,
        });
      for (const destination of ["Dossier desk", "Spy phone", "Wanted board"]) {
        const hotspot = page.getByRole("link", { name: destination });
        await hotspot.focus();
        await page.keyboard.press("Enter");
        await page.getByRole("heading", { name: destination }).waitFor();
        if (width === 375) {
          assert.equal(
            await page
              .locator(".room-panel:visible")
              .evaluate((element) => getComputedStyle(element).animationName),
            "none",
          );
        }
        await page.goBack();
        await page.getByRole("heading", { name: "Detective room" }).waitFor();
        assert(
          await hotspot.evaluate(
            (element) => document.activeElement === element,
          ),
        );
      }
      assert.deepEqual(errors, []);

      // Induce one network error, then let the retry hit the real API.
      await page.route(api, (route) => route.abort(), { times: 1 });
      await page.goto(entry);
      await visibleText(page.getByRole("status"), /could not be loaded/);
      const recovered = page.waitForResponse(api);
      await page.getByRole("button", { name: "Retry" }).click();
      assert((await recovered).ok());
      await page.getByRole("timer").waitFor();

      await page.getByRole("link", { name: "Join recruitment" }).click();
      assert.equal(new URL(page.url()).pathname, "/register");
      await page.goto(entry);
      await page.getByRole("link", { name: "Sign in" }).click();
      assert.equal(new URL(page.url()).pathname, "/login");
      await page.locator("input[name=name]").fill("preview-admin");
      await page.locator("input[name=password]").fill(password);
      await Promise.all([
        page.waitForURL((url) => url.pathname !== "/login"),
        page
          .locator("form")
          .filter({ has: page.locator("input[name=password]") })
          .locator("[type=submit]")
          .click(),
      ]);
      if (new URL(page.url()).pathname !== "/kn1ghts/") await page.goto(entry);
      const signedIn = await (await page.request.get(api)).json();
      assert.equal(signedIn.data.viewer.authenticated, true);
      await page.getByRole("link", { name: "Open CTFd" }).waitFor();
      console.log(
        `Live Chromium ${width}px: native setup and account routes, server clock, room navigation, retry and session passed`,
      );
    } finally {
      await browser.close();
    }
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
