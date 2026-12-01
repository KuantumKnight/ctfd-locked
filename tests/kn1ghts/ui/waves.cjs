const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const {
  entry,
  origin,
  render,
  success,
  failure,
  mockPage,
  screenshot,
} = require("./case-harness.cjs");

const staff = origin + "/kn1ghts/staff/waves";
const base = {
  id: 7,
  title: "Archive training wave",
  active_revision_id: 3,
  status: "draft",
  version: 1,
  due_at: null,
};
const caseFile = {
  slug: "training-case",
  title: "Training case",
  teaser: "A sealed file has arrived.",
};

function createFixture() {
  const wave = { ...base };
  const history = [];
  const commandKeys = new Set();
  const visibleCases = (persona) =>
    wave.status === "withdrawn" || wave.status === "draft"
      ? []
      : [
          {
            ...caseFile,
            state:
              wave.status === "published" && persona === "team-a"
                ? "published"
                : "scheduled",
          },
        ];

  async function mount(page, markup, persona) {
    return mockPage(page, markup, (route, endpoint, query) => {
      const request = route.request();
      if (endpoint.startsWith("staff/")) {
        if (persona !== "staff")
          return failure(route, 403, "forbidden", "Forbidden");
        if (endpoint === "staff/waves")
          return success(route, { items: [wave] });
        if (endpoint === "staff/preview") {
          assert.equal(query.get("revision_id"), "3");
          return success(route, { items: visibleCases(query.get("persona")) });
        }
        assert.equal(endpoint, "staff/waves/7/command");
        assert.equal(request.method(), "POST");
        assert.equal(request.headers()["csrf-token"], "ui-fixture-nonce");
        const body = request.postDataJSON();
        assert(body.command_key);
        assert(!commandKeys.has(body.command_key));
        commandKeys.add(body.command_key);
        history.push(body);
        if (body.expected_version !== wave.version)
          return failure(route, 409, "stale_version", "Version changed.");
        if (body.reason.length < 5)
          return failure(
            route,
            422,
            "validation_failed",
            "Provide a longer publication reason.",
          );
        const status = {
          schedule: "scheduled",
          cancel: "draft",
          publish: "published",
          withdraw: "withdrawn",
        }[body.action];
        if (body.action === "schedule")
          assert.equal(body.due_at, "2026-12-27T03:30:00.000Z");
        wave.status = status;
        wave.due_at = body.action === "schedule" ? body.due_at : null;
        wave.version++;
        return success(route, { wave });
      }
      if (endpoint === "missions")
        return success(route, { items: visibleCases(persona) });
      if (
        endpoint !== "missions/training-case" ||
        persona !== "team-a" ||
        wave.status !== "published"
      ) {
        return failure(route, 404, "not_found", "Not found");
      }
      return success(route, {
        revision: 3,
        sections: [
          {
            id: 1,
            heading: "Released training brief",
            body: "An authorized synthetic section.",
            asset_ids: [],
          },
        ],
        stages: [{ ordinal: 1, state: "available" }, { state: "locked" }],
      });
    });
  }
  return { wave, mount, history };
}

async function setCommand(page, action, reason) {
  await page.getByLabel("Action", { exact: true }).selectOption(action);
  await page.getByLabel("Reason", { exact: true }).fill(reason);
  if (action === "schedule")
    await page.locator("#wave-due").fill("2026-12-27T09:00");
  await page.getByRole("button", { name: "Submit command" }).click();
}

const confirmed = (page) =>
  page.getByText("Command confirmed. Wave status refreshed.").waitFor();
const readStatus = (page, route) =>
  page.evaluate(
    async (endpoint) => (await fetch("/api/v1/kn1ghts/" + endpoint)).status,
    route,
  );

async function run() {
  const markup = render("waves");
  const participant = render("dossier");
  const browser = await chromium.launch({
    executablePath: process.env.KN1GHTS_CHROMIUM || undefined,
  });
  try {
    for (const width of [1440, 375]) {
      const fixture = createFixture();
      const options = { viewport: { width, height: 900 } };
      const [operator, teamA, teamB] = await Promise.all(
        Array.from({ length: 3 }, () => browser.newPage(options)),
      );
      const errors = [];
      for (const page of [operator, teamA, teamB]) {
        page.setDefaultTimeout(7000);
        page.on("pageerror", (error) => errors.push(error.message));
      }
      await fixture.mount(operator, markup, "staff");
      await fixture.mount(teamA, participant, "team-a");
      await fixture.mount(teamB, participant, "team-b");

      await operator.goto(staff);
      await operator.getByLabel("Wave", { exact: true }).waitFor();
      await setCommand(operator, "schedule", "Synthetic release");
      await confirmed(operator);
      assert.match(
        await operator.locator("[data-wave-due]").innerText(),
        /9:00.*IST/i,
      );
      await operator.getByLabel("Synthetic persona").selectOption("team-b");
      await operator
        .getByRole("button", { name: "Load participant view" })
        .click();
      await operator
        .locator("[data-wave-preview-results]")
        .getByText("Training case")
        .waitFor();
      await screenshot(operator, "waves-scheduled-" + width + ".png");

      for (const page of [teamA, teamB]) {
        await page.goto(entry + "#missions");
        await page.getByRole("link", { name: /Training case/ }).click();
        await page.getByRole("heading", { name: "Training case" }).waitFor();
        assert.equal(
          await page.getByText("Released training brief").count(),
          0,
        );
        assert.equal(await readStatus(page, "missions/undiscoverable"), 404);
        assert.equal(await readStatus(page, "missions/training-case"), 404);
        assert.equal(await readStatus(page, "staff/waves"), 403);
        assert(
          !(await page.locator("body").innerText()).includes("undiscoverable"),
        );
      }

      await setCommand(operator, "cancel", "Cancel rehearsal");
      await confirmed(operator);
      assert.equal(fixture.wave.status, "draft");
      await setCommand(operator, "publish", "no");
      await operator
        .getByText("Provide a longer publication reason.")
        .waitFor();
      assert.equal(fixture.wave.status, "draft");
      fixture.wave.version++;
      await setCommand(operator, "publish", "Publish rehearsal");
      await operator
        .getByText(/This wave changed. Latest status loaded./)
        .waitFor();
      assert.equal(fixture.wave.status, "draft");
      assert.equal(
        await operator.locator("[data-wave-version]").innerText(),
        String(fixture.wave.version),
      );
      await setCommand(operator, "publish", "Publish reviewed rehearsal");
      await confirmed(operator);
      assert.equal(fixture.wave.status, "published");
      await teamA.getByRole("button", { name: "Refresh files" }).click();
      await teamA
        .getByRole("heading", { name: "Released training brief" })
        .waitFor();
      await screenshot(teamA, "team-a-released-" + width + ".png");
      await teamB.getByRole("button", { name: "Refresh files" }).click();
      await teamB.getByRole("heading", { name: "Training case" }).waitFor();
      assert.equal(await teamB.getByText("Released training brief").count(), 0);
      assert.equal(await readStatus(teamB, "missions/training-case"), 404);

      await setCommand(operator, "withdraw", "Withdraw rehearsal");
      await confirmed(operator);
      for (const page of [teamA, teamB]) {
        await page.getByRole("button", { name: "Refresh files" }).click();
        await page.getByText("This case file is unavailable.").waitFor();
        assert.equal(
          await page.getByText("Released training brief").count(),
          0,
        );
        assert.equal(await readStatus(page, "missions/training-case"), 404);
      }
      await screenshot(operator, "waves-withdrawn-" + width + ".png");
      assert(
        await operator.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
      assert.deepEqual(errors, []);
      assert.deepEqual(
        fixture.history.map((command) => command.action),
        ["schedule", "cancel", "publish", "publish", "publish", "withdraw"],
      );
      console.log(
        width +
          " px: IST/UTC scheduling, two teams, safe preview, cancel, validation, stale publish, release and withdrawal passed",
      );
      await Promise.all([operator.close(), teamA.close(), teamB.close()]);
    }
  } finally {
    await browser.close();
  }
}
run().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
