// Start completion-preview.py and set KN1GHTS_ORIGIN to its loopback URL.
const assert = require("node:assert/strict");
const { randomUUID } = require("node:crypto");
const { launch } = require("./browser.cjs");
const { watchPublicSurface } = require("./public-surface.cjs");
const {
  origin,
  api,
  setup,
  enroll,
  createMission,
  post,
  json,
  snapshot,
} = require("./progression-live.cjs");

const completion = api + "/completion";
const shell = origin + "/kn1ghts/";
const finale =
  "Synthetic director sign-off. The training investigation is closed.";
const scene = (page) => page.locator("[data-outro-scene]");
const line = (page) => page.locator("[data-outro-line]");
const report = (page) => page.locator("[data-outro-report]");
const standings = (page, mode) =>
  page.locator(
    mode === "native" ? "[data-native-standings]" : "[data-standings-table]",
  );

async function drive(page, step) {
  assert.equal(
    (await page.request.get(origin + "/__completion_fixture/" + step)).status(),
    200,
  );
}

async function denyOutro(page) {
  await page.goto(shell + "#outro");
  await page.getByText(/available after the required missions/).waitFor();
  assert.equal(await scene(page).isVisible(), false);
  const data = await json(page, completion);
  assert.equal(data.eligible, false);
  assert.equal(data.resume_outro, false);
  assert.equal(data.scene, null);
  assert.equal(
    (await page.locator("body").innerText()).includes(finale),
    false,
  );
  return data;
}

async function scoreTable(panel, items) {
  await panel.locator("table").waitFor();
  assert.deepEqual(
    await panel
      .locator("tbody tr")
      .evaluateAll((rows) =>
        rows.map((row) => [...row.cells].map((cell) => cell.textContent)),
      ),
    items.map(({ rank, name, score }) => [String(rank), name, String(score)]),
  );
}

async function nativeScores(page) {
  return (await json(page, "/api/v1/scoreboard")).map(
    ({ pos, name, score }) => ({
      rank: pos,
      name,
      score,
    }),
  );
}

async function viewport(page, width) {
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  assert.equal(await page.evaluate(() => innerWidth), width);
}

async function main() {
  const browser = await launch();
  try {
    const password = await setup(browser);
    const staff = await browser.newPage();
    const agent = await browser.newPage({
      viewport: { width: 1440, height: 900 },
    });
    const teammate = await browser.newPage({
      viewport: { width: 768, height: 900 },
    });
    const incomplete = await browser.newPage({
      viewport: { width: 375, height: 900 },
      reducedMotion: "reduce",
    });
    const errors = [];
    for (const page of [agent, teammate, incomplete]) {
      page.on("pageerror", (error) => errors.push(error.message));
      page.setDefaultTimeout(12000);
    }
    await agent.goto(shell);
    await agent.getByRole("timer").waitFor();
    await snapshot(agent, "upcoming-1440.png");
    await agent.getByRole("button", { name: "Refresh event status" }).waitFor();
    assert.equal(
      (await json(agent, api + "/bootstrap")).event.state,
      "upcoming",
    );
    await drive(agent, "open");
    await agent.getByRole("button", { name: "Refresh event status" }).click();
    await agent
      .getByText("EVENT OPEN", { exact: true })
      .filter({ visible: true })
      .waitFor();

    const first = await createMission(staff, password, "closed-file");
    // Draft without a public teaser so the participant sees no future title.
    const future = await createMission(staff, password, "future-file", {
      publish: false,
    });
    const requirements = [first, future].map(({ mission }) => ({
      mission_id: mission.id,
      revision: 1,
    }));
    async function gate(version, finalRelease) {
      return post(
        staff,
        api + "/staff/completion",
        {
          expected_version: version,
          missions: requirements,
          final_release: finalRelease,
          scene: {
            body: [
              "All assigned files are closed.",
              "Your final report is ready.",
              finale,
            ].join("\n\n"),
            exit: "standings",
          },
          reason: "Synthetic release gate acceptance.",
        },
        future.nonce,
      );
    }

    const assertAgentSurface = watchPublicSurface(agent, origin);
    await gate(0, true);
    await enroll(agent, "Training Bureau", "training-team-only", false, {
      introduction: true,
    });
    await enroll(teammate, "Training Bureau", "training-team-only", true);
    await enroll(incomplete, "Incomplete Bureau", "training-incomplete", false);
    assert.equal((await denyOutro(agent)).completed_count, 0);
    const nonce = await agent
      .locator("[data-onboarding]")
      .getAttribute("data-nonce");
    const earlySkip = await agent.request.post(origin + completion, {
      headers: { "CSRF-Token": nonce },
      data: { action: "skip", expected_version: 1 },
    });
    assert.equal(earlySkip.status(), 403);

    async function solveNative({ id, flag }) {
      const result = await post(
        agent,
        "/api/v1/challenges/attempt",
        {
          challenge_id: id,
          submission: flag,
        },
        nonce,
      );
      assert.equal(result.status, "correct");
    }
    for (const stage of first.stages) await solveNative(stage);
    const pending = await denyOutro(agent);
    assert.deepEqual(
      pending.completed_missions.map(({ slug }) => slug),
      [first.slug],
    );
    assert(!JSON.stringify(pending).includes(future.slug));
    await agent.goto(shell + "#missions/" + first.slug);
    await agent
      .locator('[data-case-paper][data-case-state="completed"]')
      .waitFor();
    assert.equal(
      await agent.getByText("Progression dossier future-file").count(),
      0,
    );
    assert(
      await assertAgentSurface({
        "future dossier title": "Progression dossier future-file",
        "future stage title": future.stages[0].name,
        "unreleased flag": future.stages[0].flag,
        "director sign-off": finale,
      }),
    );
    await snapshot(agent, "completed-dossier-1440.png");

    await gate(1, false);
    await post(
      staff,
      api + "/staff/waves/" + future.mission.wave_id + "/command",
      {
        action: "publish",
        command_key: randomUUID(),
        expected_version: future.mission.version,
        reason: "Publish the synthetic final mission.",
      },
      future.nonce,
    );
    for (const stage of future.stages) await solveNative(stage);
    assert.equal((await denyOutro(agent)).completed_count, 2);
    await gate(2, true);
    await denyOutro(incomplete);

    await agent.goto(shell + "#room");
    await line(agent)
      .filter({ hasText: "All assigned files are closed." })
      .waitFor();
    const confirmFirst = agent.waitForResponse(
      (response) =>
        response.url().endsWith(completion) &&
        response.request().method() === "POST",
    );
    await agent.locator("[data-outro] h1").focus();
    await agent.keyboard.press("Enter");
    assert.equal((await (await confirmFirst).json()).data.checkpoint, 1);
    await agent.reload();
    await line(agent)
      .filter({ hasText: "Your final report is ready." })
      .waitFor();
    await snapshot(agent, "outro-checkpoint-1440.png");
    await viewport(agent, 1440);

    await agent.goto(shell + "#mode");
    await agent.getByRole("button", { name: "Use native CTFd" }).click();
    await agent.waitForURL((url) => url.pathname === "/challenges");
    assert.equal((await json(agent, completion)).checkpoint, 1);
    const live = await json(agent, api + "/standings");
    assert.equal(live.items[0].score, 3000);
    await agent.getByRole("link", { name: "Open closing briefing" }).click();
    await line(agent)
      .filter({ hasText: "Your final report is ready." })
      .waitFor();

    await agent.route(
      "**" + completion,
      async (route) => {
        assert.equal(route.request().method(), "POST");
        assert.equal((await route.fetch()).status(), 200);
        await route.abort("connectionreset");
      },
      { times: 1 },
    );
    await agent.getByRole("button", { name: "Next", exact: true }).click();
    await agent.getByText(/Progress could not be confirmed/).waitFor();
    await agent.getByRole("button", { name: "Refresh report" }).click();
    await line(agent).filter({ hasText: finale }).waitFor();
    assert.equal((await json(agent, completion)).checkpoint, 2);
    await agent.getByRole("button", { name: "Finish briefing" }).click();
    await report(agent)
      .getByText("Progression dossier future-file · Revision 1")
      .waitFor();
    assert.equal((await json(agent, completion)).outro_state, "completed");
    await agent.getByRole("link", { name: "Back to standings" }).click();
    await agent.waitForURL((url) => url.pathname === "/scoreboard");
    await scoreTable(standings(agent, "native"), live.items);
    await agent.goto(shell + "#mode");
    await agent.getByRole("button", { name: "Use detective room" }).click();
    await agent.getByRole("heading", { name: "Detective room" }).waitFor();
    assert.equal(await scene(agent).isVisible(), false);
    assert.equal((await json(agent, completion)).resume_outro, false);

    await teammate.route("**/assets/director.svg", (route) => route.abort());
    await teammate.goto(shell + "#outro");
    await line(teammate)
      .filter({ hasText: "All assigned files are closed." })
      .waitFor();
    await teammate.locator("[data-outro-art]").waitFor({ state: "hidden" });
    await snapshot(teammate, "outro-art-fallback-768.png");
    await viewport(teammate, 768);
    await teammate.getByRole("button", { name: "Skip closing scene" }).click();
    await report(teammate).getByRole("heading").waitFor();
    await teammate.reload();
    await report(teammate).getByRole("heading").waitFor();
    assert.equal(await scene(teammate).isVisible(), false);
    assert.equal((await json(teammate, completion)).outro_state, "skipped");
    await teammate.goto(shell + "#room");
    await teammate.getByRole("link", { name: "View final report" }).waitFor();
    assert.equal(new URL(teammate.url()).hash, "#room");

    await Promise.all([
      agent.goto(shell + "#standings"),
      teammate.goto(origin + "/scoreboard"),
    ]);
    await drive(staff, "cutoff");
    const outsiderNonce = await incomplete
      .locator("[data-onboarding]")
      .getAttribute("data-nonce");
    for (const [path, data] of [
      [
        "/api/v1/challenges/attempt",
        { challenge_id: first.stages[0].id, submission: first.stages[0].flag },
      ],
      [
        api + "/stages/" + first.stages[0].id + "/attempt",
        { submission: first.stages[0].flag, command_key: randomUUID() },
      ],
    ]) {
      const response = await incomplete.request.post(origin + path, {
        headers: { "CSRF-Token": outsiderNonce },
        data,
      });
      assert.equal(response.status(), 403);
      assert.equal((await response.json()).error.code, "event_closed");
    }

    await Promise.all([agent.reload(), teammate.reload()]);
    let standingsData = await json(agent, api + "/standings");
    assert.equal(standingsData.state, "closing");
    assert.deepEqual(await nativeScores(teammate), standingsData.items);
    for (const [page, mode] of [
      [agent, "immersive"],
      [teammate, "native"],
    ]) {
      const panel = standings(page, mode);
      await panel.getByText("Provisional standings", { exact: true }).waitFor();
      await scoreTable(panel, standingsData.items);
      await snapshot(page, mode + "-provisional.png");
    }

    await incomplete.goto(shell + "#missions/" + first.slug);
    await incomplete
      .getByText(/Submissions and private challenge resources are closed/)
      .waitFor();
    await viewport(incomplete, 375);
    await snapshot(incomplete, "closed-dossier-375.png");

    await agent.route("**" + api + "/bootstrap", (route) => route.abort(), {
      times: 1,
    });
    await agent.evaluate(() => window.dispatchEvent(new Event("online")));
    await agent
      .getByText(/Update unavailable/)
      .filter({ visible: true })
      .waitFor();
    await drive(staff, "finalize");
    await agent.getByRole("button", { name: "Refresh event status" }).click();
    standingsData = await json(agent, api + "/standings");
    assert.equal(standingsData.state, "final");
    assert.deepEqual(standingsData.items, live.items);
    assert.deepEqual(await nativeScores(teammate), standingsData.items);
    for (const [page, mode] of [
      [agent, "immersive"],
      [teammate, "native"],
    ]) {
      const panel = standings(page, mode);
      await panel.getByText("Final standings", { exact: true }).waitFor();
      await scoreTable(panel, standingsData.items);
      await snapshot(page, mode + "-final.png");
    }
    assert.deepEqual(errors, []);
    console.log(
      "Live synthetic acceptance passed at 1440, 768 and 375 px. Release and eligibility, checkpoints and recovery, skip, mode and scoring parity, server cutoff, provisional and official standings.",
    );
  } finally {
    await browser.close();
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
