// Run on a fresh loopback CTFd instance with EPIC-07 migrations.
const assert = require("node:assert/strict");
const { randomUUID } = require("node:crypto");
const { request } = require("playwright");
const { launch } = require("./browser.cjs");
const { watchPublicSurface } = require("./public-surface.cjs");
const {
  api,
  origin,
  snapshot,
  json,
  post,
  setup,
  enroll,
} = require("./progression-live.cjs");

const staffPath = api + "/staff/announcements";
const room = origin + "/kn1ghts/";
const inboxPath = api + "/announcements";
const phone = (page) => page.locator("[data-phone]");
const pane = (page) => phone(page).locator("#phone-inbox");

async function staffSignIn(page, password) {
  await page.goto(origin + "/login");
  await page.locator("input[name=name]").fill("preview-admin");
  await page.locator("input[name=password]").fill(password);
  await page.keyboard.press("Enter");
  await page.waitForURL((url) => url.pathname !== "/login");
  await page.goto(room + "admin#announcement-console");
  return page.locator("[data-wave-console]").getAttribute("data-nonce");
}

async function openPhone(page) {
  await page.goto(room + "#room");
  await page.getByRole("heading", { name: "Detective room" }).waitFor();
  await page.locator("dialog[data-onboarding]").waitFor({ state: "hidden" });
  const trigger = page.getByRole("link", { name: "Spy phone", exact: true });
  await trigger.focus();
  await page.keyboard.press("Enter");
  await phone(page).getByRole("heading", { name: "Spy phone" }).waitFor();
  return trigger;
}

async function roster(page, count) {
  const team = await json(page, api + "/team");
  assert.equal(team.members.length, count);
  const cards = phone(page).locator(".phone-member");
  await cards.last().waitFor();
  await page.waitForFunction(
    (count) => document.querySelectorAll(".phone-member").length === count,
    count,
  );
  for (const [index, member] of team.members.entries()) {
    const card = cards.nth(index);
    assert.equal(
      await card.locator(".eyebrow").textContent(),
      "Slot " + (index + 1),
    );
    assert.match(await card.textContent(), new RegExp(member.name));
    const link = card.getByRole("link");
    assert.equal(await link.count(), member.link ? 1 : 0);
    if (member.link)
      assert.equal(
        new URL(await link.getAttribute("href")).pathname,
        member.link,
      );
  }
  if (count === 2) {
    const first = await cards.nth(0).boundingBox();
    const second = await cards.nth(1).boundingBox();
    if (page.viewportSize().width > 560) assert(second.x > first.x);
    else assert(second.y > first.y);
  }
  return team;
}

async function checkDirectory(page) {
  const tabs = phone(page).getByRole("tab");
  await page.route("**" + api + "/teams", (route) => route.abort(), {
    times: 1,
  });
  await tabs.first().focus();
  await page.keyboard.press("ArrowRight");
  assert.equal(await page.locator(":focus").textContent(), "Directory");
  await page.keyboard.press("Enter");
  const directory = phone(page).locator("#phone-directory");
  await directory
    .getByText("The team directory could not be loaded.")
    .waitFor();
  await directory.getByRole("button", { name: "Retry" }).click();
  const rows = directory.locator(".phone-directory li");
  const first = await json(page, api + "/teams");
  assert(first.next_cursor != null);
  const second = await json(page, api + "/teams?cursor=" + first.next_cursor);
  await rows.nth(first.items.length - 1).waitFor();
  assert.deepEqual(
    await rows.locator("strong").allTextContents(),
    first.items.map((item) => item.name),
  );
  assert.equal(await rows.getByRole("link").count(), 0);
  const more = directory.getByRole("button", { name: "Load more teams" });
  await more.click();
  await rows.nth(first.items.length + second.items.length - 1).waitFor();
  assert.deepEqual(
    await rows.locator("strong").allTextContents(),
    [...first.items, ...second.items].map((item) => item.name),
  );
  await tabs.nth(1).focus();
  await page.keyboard.press("End");
  await page.keyboard.press("Enter");
}

async function publishFromForm(staff, title, teamId, simulateLoss) {
  const console = staff.locator("[data-announcement-console]");
  await console.getByLabel("Title").fill(title);
  await console
    .getByLabel("Message")
    .fill("Meet at the dossier desk.\nCheck the agency update.");
  await console.getByLabel("Severity").selectOption("warning");
  await console.getByLabel("Audience").selectOption("team");
  if (simulateLoss) {
    await console.getByLabel("Team ID").fill("2147483647");
    await console.getByRole("button", { name: "Preview announcement" }).click();
    await console.getByRole("button", { name: "Confirm publication" }).click();
    await console.getByText("Select an active team.").waitFor();
    await console.getByRole("button", { name: "Edit draft" }).click();
  }
  await console.getByLabel("Team ID").fill(String(teamId));
  await console.getByLabel("Authorized link (optional)").fill("/challenges");
  await console.getByRole("button", { name: "Preview announcement" }).click();
  await console.getByRole("heading", { name: "Review announcement" }).waitFor();
  assert.equal(
    await staff.locator(":focus").textContent(),
    "Review announcement",
  );
  await snapshot(staff, "phone-staff-" + staff.viewportSize().width + ".png");
  let committed;
  let sent;
  if (simulateLoss) {
    await staff.route(
      "**" + staffPath,
      async (route) => {
        sent = route.request().postDataJSON();
        const response = await route.fetch();
        assert.equal(response.status(), 201);
        committed = (await response.json()).data;
        await route.abort("connectionreset");
      },
      { times: 1 },
    );
  }
  const pathMatches = (response) =>
    new URL(response.url()).pathname === staffPath;
  if (simulateLoss) {
    await console.getByRole("button", { name: "Confirm publication" }).click();
    await console
      .getByText("Publication could not be confirmed.", { exact: false })
      .waitFor();
    assert.equal(
      await console
        .getByRole("heading", { name: "Publication result" })
        .isVisible(),
      false,
    );
  }
  const confirmed = staff.waitForResponse(pathMatches);
  await console
    .getByRole("button", {
      name: simulateLoss ? "Retry publication" : "Confirm publication",
    })
    .click();
  const response = await confirmed;
  assert.equal(response.status(), 201);
  const result = (await response.json()).data;
  if (simulateLoss) {
    assert.deepEqual(response.request().postDataJSON(), sent);
    assert.equal(result.id, committed.id);
  }
  await console.getByRole("heading", { name: "Publication result" }).waitFor();
  assert.match(
    await console.locator("[data-announcement-result-text]").textContent(),
    /^Published/,
  );
  return result;
}

async function nativeParity(page, expected) {
  await page.goto(room + "#mode");
  await page.getByRole("button", { name: "Use native CTFd" }).click();
  await page.waitForURL((url) => url.pathname === "/challenges");
  assert.equal((await json(page, inboxPath)).unread_count, expected);
  if (process.env.KN1GHTS_TEST_NATIVE_HOOK === "inject") {
    // Pre-merge only. The default verifies the production registration.
    await page.addScriptTag({ url: room + "static/js/native-phone.js" });
  }
  const entry = page.locator("[data-native-phone] a");
  await entry.waitFor({ state: "attached" });
  await page.waitForFunction(
    () => document.querySelector("[data-native-phone]")?.hidden === false,
  );
  const badge = entry.locator(".badge");
  assert.equal(await badge.isVisible(), expected > 0);
  if (expected) {
    assert.equal(await badge.textContent(), String(expected));
    await snapshot(page, "phone-native-" + page.viewportSize().width + ".png");
  }
  await entry.click();
  await pane(page).waitFor();
  await page.getByRole("link", { name: "Back to challenges" }).waitFor();
}

async function timingAndPagination(staff, agent, nonce) {
  for (let i = 0; i < 26; i++) {
    await post(
      staff,
      staffPath,
      {
        command_key: randomUUID(),
        title: "Directory briefing " + i,
        body: "Synthetic publication.",
        audience: "all",
        severity: "info",
      },
      nonce,
    );
  }
  await agent.goto(room + "#phone/inbox");
  const more = pane(agent).getByRole("button", { name: "Load more messages" });
  await more.waitFor();
  const first = await json(agent, inboxPath);
  assert.equal(first.items.length, 25);
  const second = await json(agent, inboxPath + "?cursor=" + first.next_cursor);
  await more.click();
  const rows = pane(agent).locator(".phone-message");
  await rows.nth(first.items.length + second.items.length - 1).waitFor();
  assert.deepEqual(
    await rows.locator("h2").allTextContents(),
    [...first.items, ...second.items].map((item) => item.title),
  );
  const title = "Scheduled briefing";
  const now = Date.now();
  const publishedAt = new Date(now + 6500);
  const expiresAt = new Date(now + 12500);
  const istInput = (date) =>
    new Date(date.getTime() + 330 * 60000).toISOString().slice(0, 19);
  const console = staff.locator("[data-announcement-console]");
  await console.getByRole("button", { name: "New announcement" }).click();
  await console.getByLabel("Title").fill(title);
  await console.getByLabel("Message").fill("This scheduled message expires.");
  await console
    .getByLabel("Publication", { exact: true })
    .selectOption("scheduled");
  await console
    .getByLabel("Publication time (IST)")
    .fill(istInput(publishedAt));
  await console
    .getByLabel("Expiration time (IST, optional)")
    .fill(istInput(expiresAt));
  await console.getByRole("button", { name: "Preview announcement" }).click();
  await console.getByRole("button", { name: "Confirm schedule" }).click();
  await console.getByText(/^Scheduled · Announcement/).waitFor();
  assert.equal(
    (await json(agent, inboxPath)).items.some((item) => item.title === title),
    false,
  );
  const tabs = phone(agent).getByRole("tab");
  await new Promise((resolve) =>
    setTimeout(resolve, Math.max(0, publishedAt.getTime() - Date.now() + 250)),
  );
  await tabs.first().click();
  await tabs.last().click();
  await pane(agent).getByRole("heading", { name: title }).waitFor();
  await new Promise((resolve) =>
    setTimeout(resolve, Math.max(0, expiresAt.getTime() - Date.now() + 250)),
  );
  await tabs.first().click();
  await tabs.last().click();
  await pane(agent)
    .getByRole("heading", { name: title })
    .waitFor({ state: "hidden" });
  assert.equal(
    (await json(agent, inboxPath)).items.some((item) => item.title === title),
    false,
  );
}

async function verifyWidth(browser, password, width) {
  const options = {
    viewport: { width, height: width === 1440 ? 900 : 800 },
    reducedMotion: "reduce",
  };
  const [staff, agent, other, second, third] = await Promise.all(
    Array.from({ length: 5 }, () => browser.newPage(options)),
  );
  const pages = [staff, agent, other, second, third];
  const errors = [];
  for (const page of pages)
    page.on("pageerror", (error) => errors.push(error.message));
  try {
    const nonce = await staffSignIn(staff, password);
    if (width === 1440) {
      for (let i = 1; i <= 26; i++) {
        await post(
          staff,
          "/api/v1/teams",
          {
            name: "Public training team " + i,
            password: randomUUID(),
          },
          nonce,
        );
      }
    }
    const teamA = "Field office " + width;
    const teamB = "Dispatch office " + width;
    const teamPass = randomUUID();
    await enroll(agent, teamA, teamPass);
    await enroll(other, teamB, teamPass);
    const trigger = await openPhone(agent);
    await roster(agent, 1);
    await agent.keyboard.press("Escape");
    await trigger.waitFor();
    assert.equal(
      await trigger.evaluate((node) => node === document.activeElement),
      true,
    );
    await trigger.click();
    await roster(agent, 1);
    await enroll(second, teamA, teamPass, true);
    await agent.evaluate(() =>
      window.dispatchEvent(
        new PageTransitionEvent("pageshow", { persisted: true }),
      ),
    );
    await roster(agent, 2);
    await snapshot(agent, "phone-team-" + width + ".png");
    await enroll(third, teamA, teamPass, true);
    await agent.reload();
    const three = await roster(agent, 3);
    const teamId = (await json(agent, "/api/v1/teams/me")).id;
    const thirdId = Number(three.members[2].link.split("/").pop());
    const removed = await staff.request.delete(
      origin + "/api/v1/teams/" + teamId + "/members",
      {
        headers: { "CSRF-Token": nonce },
        data: { user_id: thirdId },
      },
    );
    assert.equal(removed.status(), 200);
    await agent.reload();
    await roster(agent, 2);
    await checkDirectory(agent);
    const participantNonce = await phone(agent).getAttribute("data-nonce");
    const forbidden = await agent.request.post(origin + staffPath, {
      headers: { "CSRF-Token": participantNonce },
      data: {},
    });
    assert.equal(forbidden.status(), 403);
    const anonymous = await request.newContext({ baseURL: origin });
    assert.equal((await anonymous.get(inboxPath)).status(), 401);
    await anonymous.dispose();
    const title = "Field office update " + width;
    const created = await publishFromForm(staff, title, teamId, width === 1440);
    await post(
      staff,
      staffPath,
      {
        announcement_id: created.id,
        expected_revision: created.revision,
        command_key: randomUUID(),
        title,
        body: "Second revision.\nMeet at the dossier desk.",
        severity: "critical",
        audience: "team",
        team_id: teamId,
        link: "/challenges",
      },
      nonce,
    );
    assert.equal(
      (await json(other, inboxPath)).items.some((item) => item.title === title),
      false,
    );
    const assertOtherSurface = watchPublicSurface(other, origin);
    await other.goto(room + "#phone/inbox");
    await pane(other).getByText("No agency messages.").waitFor();
    assert(
      await assertOtherSurface({
        "announcement title": title,
        "announcement body": "Meet at the dossier desk.",
      }),
    );
    const before = await json(agent, inboxPath);
    assert.equal(
      before.items.find((item) => item.id === created.id).revision,
      2,
    );
    await nativeParity(agent, before.unread_count);
    const message = pane(agent)
      .locator(".phone-message")
      .filter({ hasText: title });
    await message.getByText("Critical", { exact: true }).waitFor();
    assert.match(await message.locator("time").textContent(), / IST$/);
    assert.equal(
      new URL(await message.getByRole("link").getAttribute("href")).pathname,
      "/challenges",
    );
    await snapshot(agent, "phone-inbox-" + width + ".png");
    const acknowledged = agent.waitForResponse((response) =>
      response.url().endsWith("/" + created.id + "/read"),
    );
    await message.getByRole("button", { name: "Mark as read" }).click();
    const read = await acknowledged;
    assert.deepEqual(read.request().postDataJSON(), { revision: 2 });
    assert.equal(
      (await read.json()).data.unread_count,
      before.unread_count - 1,
    );
    await agent.reload();
    await message.getByText("Read", { exact: true }).waitFor();
    await nativeParity(agent, before.unread_count - 1);
    await message.getByText("Read", { exact: true }).waitFor();
    const overflow = await phone(agent).evaluate(
      (element) => element.scrollWidth > element.clientWidth,
    );
    assert.equal(overflow, false);
    assert.equal(
      await agent.evaluate(
        () => matchMedia("(prefers-reduced-motion: reduce)").matches,
      ),
      true,
    );
    if (width === 375) await timingAndPagination(staff, agent, nonce);
    assert.deepEqual(errors, []);
    console.log(
      width +
        " px: roster 1/2/3/2, keyboard tabs, real pagination, scoped revision, persisted read, native parity and permission denial",
    );
  } finally {
    await Promise.all(pages.map((page) => page.close()));
  }
}

async function main() {
  const browser = await launch();
  try {
    const password = await setup(browser);
    for (const width of [1440, 768, 375])
      await verifyWidth(browser, password, width);
  } finally {
    await browser.close();
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
