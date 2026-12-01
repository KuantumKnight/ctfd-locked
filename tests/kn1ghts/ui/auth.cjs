// Run against a disposable CTFd fixture after native setup.
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const { randomUUID } = require("node:crypto");
const path = require("node:path");
const { chromium } = require("playwright");

const origin = "http://127.0.0.1:8000";
const bootstrap = origin + "/api/v1/kn1ghts/bootstrap";
const screenshots = process.env.KN1GHTS_SCREENSHOTS;

async function renderForm(page, screen, markup) {
  await page.goto(origin + "/" + screen);
  const nonce = await page.locator("input[name=nonce]").inputValue();
  await page.setContent(markup);
  await page.locator("input[name=nonce]").evaluate((input, value) => {
    input.value = value;
  }, nonce);
}

async function run() {
  const markup = {};
  for (const screen of ["register", "login"]) {
    const rendered = execFileSync(
      process.env.KN1GHTS_PYTHON || "python3",
      [path.join(__dirname, "auth-preview.py"), screen],
      { encoding: "utf8" },
    );
    markup[screen] = rendered.slice(rendered.indexOf("<!doctype html>"));
  }
  const browser = await chromium.launch({
    executablePath: process.env.KN1GHTS_CHROMIUM || undefined,
  });
  try {
    for (const width of [1440, 375]) {
      const page = await browser.newPage({ viewport: { width, height: 900 } });
      await page.route(origin + "/kn1ghts/static/css/auth.css", (route) =>
        route.fulfill({
          path: path.resolve(
            __dirname,
            "../../../CTFd/plugins/kn1ghts/static/css/auth.css",
          ),
          contentType: "text/css",
        }),
      );
      const name = "recruit-" + randomUUID().slice(0, 12);
      const password = randomUUID();
      await renderForm(page, "register", markup.register);
      await page.getByRole("heading", { name: "Recruitment file" }).waitFor();
      assert.equal(
        await page
          .locator(".auth-file")
          .evaluate((file) => getComputedStyle(file).display),
        "grid",
      );
      assert(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
      if (screenshots)
        await page.screenshot({
          path: path.join(screenshots, `register-${width}.png`),
          fullPage: true,
        });
      await page.locator("input[name=name]").fill(name);
      await page.locator("input[name=email]").fill(name + "@example.test");
      await page.locator("input[name=password]").fill(password);
      await page.keyboard.press("Enter");
      await page.waitForURL((url) => url.pathname !== "/register");
      await page.goto(origin + "/logout");
      await renderForm(page, "login", markup.login);
      await page
        .getByRole("heading", { name: "Present agency credentials" })
        .waitFor();
      assert(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
      if (screenshots)
        await page.screenshot({
          path: path.join(screenshots, `login-${width}.png`),
          fullPage: true,
        });
      await page.locator("input[name=name]").fill(name);
      await page.locator("input[name=password]").fill("incorrect-password");
      await page.keyboard.press("Enter");
      await page.getByText(/username or password is incorrect/i).waitFor();
      const rejected = await (await page.request.get(bootstrap)).json();
      assert.equal(rejected.data.viewer, undefined);
      assert.equal(await page.locator("[data-badge-entry]:visible").count(), 0);
      await renderForm(page, "login", markup.login);
      await page.locator("input[name=name]").fill(name);
      await page.locator("input[name=password]").fill(password);
      await page.keyboard.press("Enter");
      await page.waitForURL((url) => url.pathname === "/kn1ghts/");
      const accepted = await (await page.request.get(bootstrap)).json();
      assert.equal(accepted.data.viewer.authenticated, true);
      console.log(
        `${width}px: recruitment, bad credentials, native sign-in and bootstrap session passed`,
      );
      await page.close();
    }
  } finally {
    await browser.close();
  }
}

run().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
