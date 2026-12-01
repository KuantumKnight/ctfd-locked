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

async function run() {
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
      page.setDefaultTimeout(6500);
      let state = "scheduled";
      let detailReads = 0;
      let indexFailure = true;
      const errors = [];
      page.on("pageerror", (error) => errors.push(error.message));
      await mockPage(page, markup, (route, endpoint) => {
        if (endpoint === "missions") {
          if (indexFailure) {
            indexFailure = false;
            return failure(route, 503, "unavailable", "Unavailable");
          }
          return success(route, {
            items:
              state === "withdrawn"
                ? []
                : [
                    {
                      slug: "training-case",
                      title: "Training case",
                      teaser: "A sealed file has arrived.",
                      state,
                    },
                  ],
          });
        }
        detailReads++;
        if (state !== "published" || endpoint !== "missions/training-case")
          return failure(route, 404, "not_found", "Not found");
        return success(route, {
          revision: 1,
          sections: [
            {
              id: 1,
              heading: "Training brief",
              body: "Follow the synthetic archive lead.",
              asset_ids: [],
            },
          ],
          stages: [
            { ordinal: 1, state: "available", challenge_ref: "fixture-ref" },
            { state: "locked" },
            { state: "locked" },
          ],
        });
      });
      await page.goto(entry + "#room");
      await page.keyboard.press("Tab");
      assert.equal(await page.locator(":focus").innerText(), "Dossier desk");
      await page.keyboard.press("Enter");
      await page
        .getByText("Case files could not be loaded. Refresh to try again.")
        .waitFor();
      await page.getByRole("button", { name: "Refresh files" }).click();
      const folder = page.getByRole("link", { name: /Training case/ });
      await folder.waitFor();
      await folder.focus();
      await page.keyboard.press("Enter");
      await page.getByRole("heading", { name: "Training case" }).waitFor();
      assert.equal(detailReads, 0);
      assert.equal(await page.getByText("Training brief").count(), 0);
      await screenshot(page, "sealed-" + width + ".png");
      await page.goBack();
      await folder.waitFor();
      assert(await folder.evaluate((link) => link === document.activeElement));
      state = "published";
      await page.getByRole("button", { name: "Refresh files" }).click();
      await folder.click();
      await page.getByRole("heading", { name: "Training brief" }).waitFor();
      assert.equal(
        await page
          .getByText("Additional stage locked", { exact: true })
          .count(),
        1,
      );
      assert.equal(
        await page
          .locator("body")
          .innerText()
          .then((body) => body.includes("fixture-ref")),
        false,
      );
      assert(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
      if (width === 375)
        assert.equal(
          await page
            .locator("[data-case-paper]")
            .evaluate((node) => getComputedStyle(node).animationName),
          "none",
        );
      await screenshot(page, "released-" + width + ".png");
      state = "withdrawn";
      await page.getByRole("button", { name: "Refresh files" }).click();
      await page.getByText("This case file is unavailable.").waitFor();
      assert.equal(await page.getByText("Training brief").count(), 0);
      assert.equal(await folder.count(), 0);
      await page.goto(entry + "#missions/undiscoverable");
      await page.getByText("This case file is unavailable.").waitFor();
      assert.equal(detailReads, 1);
      assert.deepEqual(errors, []);
      console.log(
        width +
          " px: dossier error recovery, teaser-only, authorized sections, opaque direct route, withdrawal and keyboard passed",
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
