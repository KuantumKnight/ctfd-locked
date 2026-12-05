// Run against a fresh, disposable CTFd fixture.
const assert = require("node:assert/strict");
const { randomUUID } = require("node:crypto");
const { launch } = require("./browser.cjs");
const { origin, setup, snapshot } = require("./progression-live.cjs");

const bootstrap = origin + "/api/v1/kn1ghts/bootstrap";

async function run() {
  const browser = await launch();
  try {
    await setup(browser);
    for (const width of [1440, 375]) {
      const page = await browser.newPage({ viewport: { width, height: 900 } });
      const name = "recruit-" + randomUUID().slice(0, 12);
      const password = randomUUID();
      await page.goto(origin + "/register");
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
      await snapshot(page, `register-${width}.png`);
      await page.locator("input[name=name]").fill(name);
      await page.locator("input[name=email]").fill(name + "@example.test");
      await page.locator("input[name=password]").fill(password);
      await page.keyboard.press("Enter");
      await page.waitForURL((url) => url.pathname !== "/register");
      await page.goto(origin + "/logout");
      await page.goto(origin + "/login");
      await page
        .getByRole("heading", { name: "Present agency credentials" })
        .waitFor();
      assert(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
      await snapshot(page, `login-${width}.png`);
      await page.locator("input[name=name]").fill(name);
      await page.locator("input[name=password]").fill("incorrect-password");
      await page.keyboard.press("Enter");
      await page.getByText(/username or password is incorrect/i).waitFor();
      const rejected = await (await page.request.get(bootstrap)).json();
      assert.equal(rejected.data.viewer, undefined);
      assert.equal(await page.locator("[data-badge-entry]:visible").count(), 0);
      await page.goto(origin + "/login");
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
