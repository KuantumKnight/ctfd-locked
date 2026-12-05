const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const origin = "http://kn1ghts.test";
const entry = origin + "/kn1ghts/";
const plugin = path.resolve(__dirname, "../../../CTFd/plugins/kn1ghts");
const screenshots = process.env.KN1GHTS_SCREENSHOTS;
const waitForLine = (page, line) =>
  page.waitForFunction(
    (expected) =>
      document.querySelector("[data-director-line]")?.textContent === expected,
    line,
  );
const initialState = () => ({
  authenticated: true,
  mode: "immersive",
  intro_state: "not_started",
  checkpoint: 0,
  rules_required: true,
  team_present: false,
});

async function routeFixture(page, markup, viewer) {
  const history = [];
  let revision = 1;
  let stale = true;
  let failProgress = false;
  await page.route(origin + "/**", async (route) => {
    const request = route.request();
    const pathname = new URL(request.url()).pathname;
    if (pathname.startsWith("/kn1ghts/static/")) {
      const asset = pathname.slice("/kn1ghts/static/".length);
      const mime = {
        ".svg": "image/svg+xml",
        ".css": "text/css",
        ".js": "application/javascript",
      };
      return route.fulfill({
        path: path.join(plugin, "static", asset),
        contentType: mime[path.extname(asset)],
      });
    }
    if (pathname === "/challenges")
      return route.fulfill({ body: "Native route destination" });
    if (!pathname.startsWith("/api/v1/kn1ghts/")) {
      return route.fulfill({ body: markup, contentType: "text/html" });
    }
    const operation = pathname.slice("/api/v1/kn1ghts/".length);
    const json = (data) => route.fulfill({ json: { success: true, data } });
    if (operation === "bootstrap") {
      return json({
        event: {
          name: "Synthetic event",
          start_at: "2026-12-27T03:30:00Z",
          server_now: "2026-12-26T03:30:00Z",
          state: "upcoming",
        },
        ...(viewer.authenticated && { viewer }),
      });
    }
    if (operation === "announcements" && request.method() === "GET") {
      return json({ items: [], unread_count: 0, next_cursor: null });
    }
    if (operation === "completion" && request.method() === "GET") {
      return json({
        eligible: false,
        completed_missions: [],
        resume_outro: false,
        scene: null,
      });
    }
    if (operation === "rules" && request.method() === "GET") {
      return json({
        revision_id: revision,
        body: `<p>Synthetic rule revision ${revision}.</p><p>Respect your fellow participants.</p>`,
      });
    }
    assert.equal(request.headers()["csrf-token"], "ui-fixture-nonce");
    const body = request.postDataJSON();
    history.push([operation, body]);
    if (operation === "intro") {
      assert.equal(request.method(), "POST");
      viewer.intro_state = {
        advance: "in_progress",
        complete: "completed",
        skip: "skipped",
      }[body.action];
      viewer.checkpoint = body.checkpoint;
      if (failProgress) {
        failProgress = false;
        return route.abort();
      }
      return json({
        intro_state: viewer.intro_state,
        checkpoint: viewer.checkpoint,
      });
    }
    if (operation === "preferences") {
      assert.equal(request.method(), "PATCH");
      viewer.mode = body.mode;
      return json({ mode: viewer.mode });
    }
    assert.equal(operation, "rules/accept");
    assert.equal(request.method(), "POST");
    if (stale) {
      stale = false;
      revision++;
      return route.fulfill({
        status: 409,
        json: { success: false, error: { code: "stale_revision" } },
      });
    }
    assert.equal(body.revision_id, revision);
    viewer.rules_required = false;
    return json({ accepted: true });
  });
  return {
    history,
    breakNextProgress: () => {
      failProgress = true;
    },
  };
}

async function run() {
  const output = execFileSync(
    process.env.KN1GHTS_PYTHON || "python3",
    [path.join(__dirname, "auth-preview.py"), "onboarding"],
    { encoding: "utf8" },
  );
  const markup = output.slice(output.indexOf("<!doctype html>"));
  assert(markup.includes("data-onboarding"));
  if (screenshots) fs.mkdirSync(screenshots, { recursive: true });
  const browser = await chromium.launch({
    executablePath: process.env.KN1GHTS_CHROMIUM || undefined,
  });
  try {
    for (const width of [1440, 375]) {
      const page = await browser.newPage({
        viewport: { width, height: 900 },
        reducedMotion: width === 375 ? "reduce" : "no-preference",
      });
      page.setDefaultTimeout(7000);
      const errors = [];
      page.on("pageerror", (error) => errors.push(error.message));
      await page.addInitScript(() => {
        window.badgeAnimations = 0;
        const animate = Element.prototype.animate;
        Element.prototype.animate = function (...args) {
          if (this.closest("[data-badge-entry]")) window.badgeAnimations++;
          return animate.apply(this, args);
        };
      });
      const viewer = initialState();
      const fixture = await routeFixture(page, markup, viewer);
      await page.goto(entry);
      if (width === 1440) {
        await page.locator("[data-badge-entry]").waitFor();
        await page.keyboard.press("Enter");
      }
      await waitForLine(page, "You're in. Welcome to KN1GHTS.");
      assert.equal(
        await page.evaluate(() => badgeAnimations > 0),
        width === 1440,
      );
      await page.keyboard.press("Enter");
      await waitForLine(
        page,
        "Every file is a case. Open the dossier on the desk.",
      );
      if (screenshots)
        await page.screenshot({
          path: path.join(screenshots, `director-${width}.png`),
        });
      await page.reload();
      await waitForLine(
        page,
        "Every file is a case. Open the dossier on the desk.",
      );
      assert.equal(await page.evaluate(() => badgeAnimations), 0);

      if (width === 1440) {
        fixture.breakNextProgress();
        await page.keyboard.press("Enter");
        await page
          .getByRole("heading", { name: "Agency briefing interrupted" })
          .waitFor();
        await page.getByRole("button", { name: "Retry", exact: true }).click();
        await waitForLine(
          page,
          "Work through each case in order. New files arrive in waves.",
        );
        for (const target of [
          "Your phone holds team details and agency updates.",
          "Check the board for published Fair Play decisions. Standings are in the top bar.",
          "Read the rules before you begin. Good luck.",
        ]) {
          await page.keyboard.press("Enter");
          await waitForLine(page, target);
        }
        await page.keyboard.press("Enter");
      } else {
        await page.getByRole("button", { name: "Use native CTFd" }).click();
      }

      const rules = page.getByRole("heading", { name: "Agency rules" });
      const accept = page.getByRole("button", { name: "I accept" });
      await rules.waitFor();
      await accept.waitFor();
      await page.keyboard.press("Enter");
      await page.keyboard.press("Escape");
      assert(await rules.isVisible());
      assert.equal(
        fixture.history.filter(([operation]) => operation === "rules/accept")
          .length,
        0,
      );
      if (screenshots)
        await page.screenshot({
          path: path.join(screenshots, `rules-${width}.png`),
        });
      await accept.click();
      await page
        .getByText("Synthetic rule revision 2.", { exact: false })
        .waitFor();
      assert(await rules.isVisible());
      await accept.focus();
      await page.keyboard.press("Enter");
      if (width === 1440) {
        await page.getByRole("heading", { name: "Detective room" }).waitFor();
        assert.equal(viewer.intro_state, "completed");
        await page.reload();
        await page.getByRole("heading", { name: "Detective room" }).waitFor();
        assert.equal(
          await page
            .locator("[data-onboarding]")
            .evaluate((dialog) => dialog.open),
          false,
        );
      } else {
        await page.waitForURL(origin + "/challenges");
        assert.equal(viewer.intro_state, "skipped");
        await page.goto(entry);
        await page.waitForURL(origin + "/challenges");
      }
      assert.equal(viewer.rules_required, false);
      assert.deepEqual(errors, []);
      console.log(
        `${width}px: director, persistent checkpoints, explicit revision acceptance and ${viewer.mode} destination passed`,
      );
      await page.close();
    }

    const anonymous = await browser.newPage();
    await routeFixture(anonymous, markup, { authenticated: false });
    await anonymous.goto(entry);
    await anonymous.getByRole("link", { name: "Sign in again" }).waitFor();
    assert.equal(
      await anonymous.locator("[data-badge-entry]:visible").count(),
      0,
    );
    await anonymous.close();

    const skipping = await browser.newPage();
    const skippedViewer = initialState();
    const skipped = await routeFixture(skipping, markup, skippedViewer);
    await skipping.goto(entry);
    await skipping.getByRole("button", { name: "Skip introduction" }).click();
    await skipping.getByRole("heading", { name: "Agency rules" }).waitFor();
    await skipping.reload();
    await skipping.getByRole("heading", { name: "Agency rules" }).waitFor();
    assert.equal(skippedViewer.intro_state, "skipped");
    assert.equal(skippedViewer.rules_required, true);
    assert.equal(
      skipped.history.filter(([operation]) => operation === "rules/accept")
        .length,
      0,
    );
    console.log(
      "Explicit skip persisted and still required rules after reload; anonymous entry stayed locked",
    );
    await skipping.close();
  } finally {
    await browser.close();
  }
}

run().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
