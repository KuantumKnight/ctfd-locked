const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const {
  entry,
  render,
  success,
  failure,
  mockPage,
  screenshot,
} = require("./case-harness.cjs");

const reference = "71";
const slug = "training-case";
const submitted = "synthetic-evidence";
const challenge = {
  challenge_id: 71,
  name: "Archive evidence",
  description: "Review the authorized training record.",
  points: 100,
  hints: [{ content: "Start with the index." }],
  files: [{ name: "Training notes", url: "/files/training.txt" }],
};

async function withFixture(page, markup) {
  let solved = false;
  let next = "incorrect";
  const actions = [];
  const detailReads = [];
  await mockPage(page, markup, async (route, endpoint) => {
    if (endpoint === "missions")
      return success(route, {
        items: [{ slug, title: "Training dossier", state: "released" }],
      });
    if (endpoint === "missions/" + slug) {
      return success(route, {
        state: "released",
        sections: [],
        stages: [
          {
            ordinal: 1,
            state: solved ? "solved" : "available",
            challenge_ref: 71,
          },
          ...(solved
            ? [{ ordinal: 2, state: "available", challenge_ref: 72 }]
            : []),
        ],
      });
    }
    if (endpoint === "stages/" + reference) {
      detailReads.push(endpoint);
      return success(route, challenge);
    }
    if (endpoint !== "stages/" + reference + "/attempt") {
      detailReads.push(endpoint);
      return failure(route, 404, "not_found", "Not found");
    }
    const request = route.request();
    assert.equal(request.method(), "POST");
    assert.equal(request.headers()["csrf-token"], "ui-fixture-nonce");
    const { submission, command_key } = request.postDataJSON();
    assert.equal(submission, submitted);
    actions.push(command_key);
    if (next === "ratelimited")
      return route.fulfill({
        status: 429,
        headers: { "Retry-After": "10" },
        json: { success: false, data: { status: "ratelimited" } },
      });
    if (next === "restricted")
      return route.fulfill({
        status: 423,
        json: {
          success: false,
          data: { status: "restricted", until: "2026-12-27T03:30:00Z" },
        },
      });
    if (next === "expired")
      return failure(route, 401, "auth_required", "Sign in");
    if (next === "interrupted") return route.abort();
    if (next === "correct" || next === "already_solved") solved = true;
    await new Promise((resolve) => setTimeout(resolve, 120));
    return success(route, {
      status: next,
      message: submission,
      progress_revision: solved ? "2" : "1",
    });
  });
  return {
    actions,
    detailReads,
    respond: (value) => {
      next = value;
    },
  };
}

async function openStage(page) {
  await page.goto(entry + "#missions/" + slug);
  const button = page.getByRole("button", { name: "Stage 1 · Available" });
  await button.focus();
  await page.keyboard.press("Enter");
  await page.getByRole("heading", { name: "Archive evidence" }).waitFor();
}

async function attempt(page, result) {
  await page.getByLabel("Flag", { exact: true }).fill(submitted);
  await page.keyboard.press("Enter");
  await page.getByRole("status").filter({ hasText: result }).waitFor();
}

async function main() {
  const markup = render("dossier");
  const browser = await chromium.launch({
    executablePath: process.env.KN1GHTS_CHROMIUM || undefined,
  });
  try {
    for (const width of [1440, 375]) {
      const page = await browser.newPage({
        viewport: { width, height: 900 },
        reducedMotion: width === 375 ? "reduce" : "no-preference",
      });
      page.setDefaultTimeout(7500);
      const errors = [];
      page.on("pageerror", (e) => errors.push(e.message));
      const fixture = await withFixture(page, markup);
      await openStage(page);
      await page.getByText("100 points").waitFor();
      await page.getByText("Start with the index.").waitFor();
      await page.getByRole("link", { name: "Training notes" }).waitFor();
      assert.deepEqual(fixture.detailReads, ["stages/71"]);
      await screenshot(page, "challenge-" + width + ".png");
      await attempt(page, "Evidence did not match");
      fixture.respond("partial");
      await attempt(
        page,
        "Part of the evidence matched. This stage is still open.",
      );
      fixture.respond("ratelimited");
      await attempt(page, "Submission limit reached. Try again in 10 seconds.");
      fixture.respond("restricted");
      await attempt(page, /Submissions are restricted until.*IST/);
      fixture.respond("interrupted");
      await attempt(
        page,
        "The outcome is unknown. Re-enter the same flag to retry this attempt.",
      );
      const original = fixture.actions.at(-1);
      fixture.respond(width === 1440 ? "correct" : "already_solved");
      await page.getByLabel("Flag", { exact: true }).fill(submitted);
      await page
        .getByRole("button", { name: "Submit flag" })
        .evaluate((button) => {
          button.click();
          button.click();
        });
      await page.getByRole("button", { name: "Stage 2 · Available" }).waitFor();
      await page.getByRole("button", { name: "Stage 1 · Completed" }).waitFor();
      assert.equal(fixture.actions.at(-1), original);
      assert.equal(fixture.actions.length, 6);
      assert.deepEqual(fixture.detailReads, ["stages/71"]);
      assert.equal(
        await page.getByLabel("Flag", { exact: true }).isVisible(),
        false,
      );
      assert(!(await page.locator("body").innerText()).includes(submitted));
      assert(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
      if (width === 375)
        assert.equal(
          await page
            .locator("[data-challenge-panel]")
            .evaluate((node) => getComputedStyle(node).animationName),
          "none",
        );
      await screenshot(page, "progress-" + width + ".png");
      await page.getByRole("button", { name: "Close stage file" }).click();
      await page
        .getByRole("button", { name: "Stage 1 · Completed" })
        .and(page.locator(":focus"))
        .waitFor();
      assert.deepEqual(errors, []);
      await page.close();

      const expired = await browser.newPage({
        viewport: { width, height: 900 },
      });
      const expiredFixture = await withFixture(expired, markup);
      expiredFixture.respond("expired");
      await openStage(expired);
      await attempt(expired, "Your session expired.");
      await expired.getByRole("link", { name: "Sign in again" }).waitFor();
      assert.equal(
        await expired
          .getByText("Review the authorized training record.")
          .count(),
        0,
      );
      await expired.close();
      console.log(
        width +
          "px: authorized stage, keyboard, resource links, rate and restriction, idempotent reconnect, next stage and expired session passed",
      );
    }
  } finally {
    await browser.close();
  }
}
main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
