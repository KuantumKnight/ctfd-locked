const assert = require("node:assert/strict");
const { chromium } = require("playwright");
const {
  origin,
  entry,
  render,
  success,
  failure,
  mockPage,
  screenshot,
} = require("./case-harness.cjs");

const stageId = 71;
const slug = "training-case";
const artifactPath = "/api/v1/locked/artifacts/15/download";
const privateTicket = "fixture-transient-ticket";
const gateway = "https://training-gateway.test";
const starts = "challenges/" + stageId + "/instance";

async function fixture(page, markup, protocol) {
  let evidence = "not_requested";
  let instance = "not_requested";
  let startRequests = 0;
  let ticketRequests = 0;
  let gatewayPosts = 0;
  let revoke = false;
  let busyResponse = protocol === "web";
  const reads = [];
  await mockPage(page, markup, (route, endpoint) => {
    switch (endpoint) {
      case "missions":
        return success(route, {
          items: [{ slug, title: "Evidence dossier", state: "released" }],
        });
      case "missions/" + slug:
        return success(route, {
          state: "released",
          sections: [],
          stages: [{ ordinal: 1, state: "available", challenge_ref: stageId }],
        });
      case "stages/" + stageId:
        return success(route, {
          challenge_id: stageId,
          name: "Archive relay",
          description: "Inspect the assigned evidence.",
          points: 100,
          hints: [],
          files: [],
          locked: { artifact: true, instance: true, protocol },
        });
      default:
        return failure(route, 404, "not_found", "Unavailable");
    }
  });
  await page.context().route(gateway + "/_locked/open", (route) => {
    gatewayPosts++;
    assert.equal(route.request().method(), "POST");
    assert.equal(
      new URLSearchParams(route.request().postData()).get("ticket"),
      privateTicket,
    );
    return route.fulfill({
      contentType: "text/html",
      body: "<h1>Synthetic gateway landing</h1>",
    });
  });
  await page.route(origin + "/api/v1/locked/**", async (route) => {
    const req = route.request();
    const endpoint = new URL(req.url()).pathname.slice(
      "/api/v1/locked/".length,
    );
    reads.push(endpoint);
    if (revoke) return failure(route, 404, "not_found", "Unavailable");
    if (req.method() === "POST")
      assert.equal(req.headers()["csrf-token"], "ui-fixture-nonce");
    switch (endpoint) {
      case "challenges/" + stageId + "/artifact":
        if (busyResponse) {
          busyResponse = false;
          return route.fulfill({
            status: 503,
            headers: { "Retry-After": "2" },
            json: { success: false },
          });
        }
        if (req.method() === "POST") evidence = "queued";
        return success(route, {
          status: evidence,
          download: evidence === "ready" ? artifactPath : null,
        });
      case starts:
        if (req.method() === "POST") {
          startRequests++;
          instance = "queued";
          // The server committed the start but the connection dropped.
          return route.abort();
        }
        return route.fulfill({
          headers: { Date: new Date().toUTCString() },
          json: {
            success: true,
            data:
              instance === "not_requested"
                ? { status: instance }
                : {
                    status: instance,
                    id: 32,
                    generation: instance === "expired" ? 2 : 1,
                    expires_at: new Date(Date.now() + 180000).toISOString(),
                  },
          },
        });
      case "artifacts/15/download":
        return route.fulfill({
          contentType: "text/plain",
          headers: {
            "Content-Disposition": "attachment; filename=team-evidence.txt",
          },
          body: "Synthetic team evidence",
        });
      case "instances/32/ticket":
        ticketRequests++;
        return success(route, {
          protocol,
          gateway,
          instance_id: 32,
          ticket: privateTicket,
          expires_in: 120,
        });
      case "instances/32/stop":
        instance = "stopping";
        return success(route, { status: instance, id: 32 });
      default:
        throw new Error("Unexpected or future Locked resource request");
    }
  });
  return {
    reads,
    evidence: (value) => {
      evidence = value;
    },
    instance: (value) => {
      instance = value;
    },
    revoke: () => {
      revoke = true;
    },
    startRequests: () => startRequests,
    ticketRequests: () => ticketRequests,
    gatewayPosts: () => gatewayPosts,
  };
}

async function run() {
  const markup = render("dossier");
  const browser = await chromium.launch({
    executablePath: process.env.KN1GHTS_CHROMIUM || undefined,
  });
  try {
    for (const [width, protocol] of [
      [1440, "web"],
      [1440, "tcp"],
      [375, "web"],
      [375, "tcp"],
    ]) {
      const page = await browser.newPage({
        viewport: { width, height: 900 },
        reducedMotion: width === 375 ? "reduce" : "no-preference",
      });
      page.setDefaultTimeout(8000);
      const errors = [];
      page.on("pageerror", (error) => errors.push(error.message));
      const server = await fixture(page, markup, protocol);
      await page.goto(entry + "#missions/" + slug);
      const stage = page.getByRole("button", { name: "Stage 1 · Available" });
      await stage.focus();
      assert.deepEqual(server.reads, []);
      await page.keyboard.press("Enter");
      const resources = page.getByRole("region", { name: "Secure resources" });
      const byButton = (name) =>
        resources.getByRole("button", { name, exact: true });
      const refresh = byButton("Refresh resources");
      if (protocol === "web") {
        await resources
          .getByText("Evidence status could not be checked.")
          .waitFor();
        const beforeRefresh = server.reads.length;
        await refresh.click();
        await resources
          .getByText(/Resource service is temporarily busy/)
          .waitFor();
        assert.equal(server.reads.length, beforeRefresh);
        await page.waitForTimeout(2100);
        await refresh.click();
      }
      await byButton("Request evidence").focus();
      await page.keyboard.press("Enter");
      await resources.getByText("Evidence generation queued…").waitFor();
      server.evidence("failed");
      await refresh.click();
      await byButton("Retry evidence request").click();
      await resources.getByText("Evidence generation queued…").waitFor();
      server.evidence("ready");
      await refresh.click();
      const saving = page.waitForEvent("download");
      await byButton("Download evidence").click();
      const file = await saving;
      assert.equal(file.suggestedFilename(), "team-evidence.txt");
      let text = "";
      for await (const part of await file.createReadStream()) text += part;
      assert.equal(text, "Synthetic team evidence");
      await byButton("Start instance").evaluate((node) => {
        node.click();
        node.click();
      });
      await resources.getByText("Instance provisioning queued…").waitFor();
      assert.equal(server.startRequests(), 1);
      assert(!(await byButton("Start instance").isVisible()));

      server.instance("running");
      await refresh.click();
      await resources.getByText("Private instance running.").waitFor();
      await resources.getByText(/Lease remaining:/).waitFor();
      await page.evaluate(() => scrollTo(0, 0));
      await screenshot(page, "resources-" + protocol + "-" + width + ".png");
      if (protocol === "web") {
        const opened = page.context().waitForEvent("page");
        await byButton("Connect to web instance").click();
        const popup = await opened;
        await popup
          .getByRole("heading", { name: "Synthetic gateway landing" })
          .waitFor();
        assert.equal(server.gatewayPosts(), 1);
        assert(!popup.url().includes(privateTicket));
        await popup.close();
      } else {
        await byButton("Show TCP instructions").click();
        await resources.getByText(/runner\.cli .*--instance 32/).waitFor();
        await page.evaluate(() => scrollTo(0, 0));
        await screenshot(page, "tcp-instructions-" + width + ".png");
      }
      assert.equal(server.ticketRequests(), 1);
      assert(!(await page.content()).includes(privateTicket));
      const allStorage = await page.evaluate(() =>
        JSON.stringify([localStorage, sessionStorage]),
      );
      assert(!allStorage.includes(privateTicket));
      assert(!allStorage.includes(artifactPath));

      await byButton("Stop instance").click();
      await resources.getByText("Stopping the private instance…").waitFor();
      assert.equal(await resources.getByText(/runner\.cli/).count(), 0);
      server.instance("expired");
      await refresh.click();
      await resources.getByText(/Instance lease expired/).waitFor();

      server.revoke();
      await refresh.click();
      await resources
        .getByText("This evidence is no longer available.")
        .waitFor();
      await resources
        .getByText("This instance is no longer available.")
        .waitFor();
      assert.equal(await byButton("Download evidence").count(), 0);
      assert.equal(await byButton("Start instance").count(), 0);
      assert.deepEqual(errors, []);
      assert(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
      console.log(
        width +
          " px " +
          protocol +
          ": evidence generation/retry/download, interrupted start reconciled once, authorized connection, stop/expiry, revocation and no prefetch passed",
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
