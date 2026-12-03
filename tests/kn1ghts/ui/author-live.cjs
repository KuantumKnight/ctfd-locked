// Run on a fresh loopback CTFd instance with the merged authoring migrations.
const assert = require("node:assert/strict");
const { randomUUID } = require("node:crypto");
const { chromium } = require("playwright");
const {
  api,
  origin,
  snapshot,
  json,
  post,
  setup,
} = require("./progression-live.cjs");

const authorUrl = origin + "/kn1ghts/?workspace=author";
const staffUrl = origin + "/kn1ghts/admin#operator-review";
const drafts = api + "/author/drafts";
const review = api + "/staff/author-drafts";

async function signIn(page, name, password) {
  await page.goto(origin + "/login");
  await page.locator("input[name=name]").fill(name);
  await page.locator("input[name=password]").fill(password);
  await page.keyboard.press("Enter");
  await page.waitForURL((url) => url.pathname !== "/login");
}

async function register(page, suffix) {
  const name = "author-" + suffix + "-" + randomUUID().slice(0, 6);
  await page.goto(origin + "/register");
  await page.locator("input[name=name]").fill(name);
  await page.locator("input[name=email]").fill(name + "@example.test");
  await page.locator("input[name=password]").fill(randomUUID());
  await page.keyboard.press("Enter");
  await page.waitForURL((url) => url.pathname !== "/register");
  return (await json(page, "/api/v1/users/me")).id;
}

async function configureGrant(operator, nonce, userId, count) {
  const ids = [];
  for (let index = 0; index < count; index++) {
    const record = await post(
      operator,
      "/api/v1/challenges",
      {
        name: "Synthetic authoring exercise " + userId + "-" + index,
        category: "Training",
        description: "Synthetic.",
        state: "visible",
        type: "standard",
        value: 100,
      },
      nonce,
    );
    ids.push(record.id);
  }
  await post(
    operator,
    api + "/staff/authors/" + userId + "/grant",
    {
      enabled: true,
      challenge_ids: ids,
      reason: "Synthetic authoring acceptance.",
    },
    nonce,
  );
  return ids;
}

async function projection(page, root, persona, expected) {
  const panel = root.locator("[data-draft-preview]");
  await panel.getByLabel("Persona").selectOption(persona);
  const responses = [];
  const record = (request) => {
    if (request.url().includes("/api/"))
      responses.push([request.method(), new URL(request.url()).pathname]);
  };
  page.on("request", record);
  try {
    await panel.getByRole("button", { name: "Load preview" }).click();
    await panel.getByText(expected, { exact: true }).waitFor();
    assert.equal(await panel.getByRole("link").count(), 0);
    assert.deepEqual(
      responses.map(([method, path]) => [method, path.endsWith("/preview")]),
      [["GET", true]],
    );
    return panel;
  } finally {
    page.off("request", record);
  }
}

async function submit(page, editor) {
  page.once("dialog", (dialog) => dialog.accept());
  await editor.getByRole("button", { name: "Submit for review" }).click();
  await page.getByText("Submitted for operator review.").waitFor();
  assert.equal(
    await editor.getByRole("button", { name: "Save draft" }).isDisabled(),
    true,
  );
}

async function command(panel, action, confirmation, options = {}) {
  await panel.getByLabel("Review action").selectOption(action);
  if (options.wave)
    await panel.getByLabel("Assign wave").selectOption(String(options.wave));
  if (options.date)
    await panel.getByLabel("Publication time (IST)").fill(options.date);
  if (options.revision)
    await panel.getByLabel("Revision").selectOption(String(options.revision));
  await panel
    .getByLabel("Review reason")
    .fill("Synthetic acceptance " + action);
  await panel.getByRole("button", { name: "Review command" }).click();
  await panel.getByRole("button", { name: "Confirm command" }).click();
  await panel.getByText(confirmation, { exact: true }).waitFor();
}

async function verifyDesktopTransitions(
  author,
  operator,
  editor,
  panel,
  draftId,
  waveId,
) {
  const schedule = new Date(Date.now() + (60 + 330) * 60000)
    .toISOString()
    .slice(0, 16);
  await command(panel, "schedule", "Schedule wave confirmed.", {
    date: schedule,
  });
  assert.equal(
    (await json(operator, api + "/staff/waves/" + waveId)).status,
    "scheduled",
  );
  await command(panel, "cancel", "Cancel wave schedule confirmed.");
  await command(panel, "publish", "Publish wave now confirmed.");
  const first = await json(operator, review + "/" + draftId);
  await editor
    .getByLabel("Mission title", { exact: true })
    .fill("Revised synthetic mission");
  await editor.getByRole("button", { name: "Save draft" }).click();
  await editor.getByText("Draft saved. Manifest is valid.").waitFor();
  await submit(author, editor);
  await panel.getByRole("button", { name: "Refresh submissions" }).click();
  await panel.getByText(/Version \d+ · submitted/).waitFor();
  await command(panel, "approve", "Approve revision confirmed.");
  const second = await json(operator, review + "/" + draftId);
  assert.equal(second.active_revision_id, first.revision_id);
  await command(panel, "activate", "Activate approved revision confirmed.", {
    revision: second.revision_id,
  });
  assert.equal(
    (await json(operator, review + "/" + draftId)).active_revision_id,
    second.revision_id,
  );
  await command(panel, "withdraw", "Withdraw mission confirmed.");
  assert.equal(
    (await json(operator, review + "/" + draftId)).active_revision_id,
    null,
  );
  await command(panel, "rollback", "Restore a published revision confirmed.", {
    revision: first.revision_id,
  });
  assert.equal(
    (await json(operator, review + "/" + draftId)).active_revision_id,
    first.revision_id,
  );
  await author.reload();
  await author.getByRole("button", { name: "Open draft" }).click();
  await editor.getByText(/Version \d+ · approved/).waitFor();
  await editor
    .getByLabel("Mission title", { exact: true })
    .fill("Private working edition");
  await editor.getByRole("button", { name: "Save draft" }).click();
  await editor.getByText("Draft saved. Manifest is valid.").waitFor();
  await panel.getByRole("button", { name: "Refresh submissions" }).click();
  await panel.getByText(/Version \d+ · draft/).waitFor();
  assert.equal((await json(operator, review + "/" + draftId)).manifest, null);
  await panel.getByLabel("Review action").selectOption("withdraw");
  assert.equal(await panel.getByText("Private working edition").count(), 0);
}

async function verifyWidth(browser, password, width) {
  const options = { viewport: { width, height: 920 }, reducedMotion: "reduce" };
  const [operator, author, player] = await Promise.all(
    Array.from({ length: 3 }, () => browser.newPage(options)),
  );
  const pages = [operator, author, player];
  const errors = [];
  for (const page of pages)
    page.on("pageerror", (error) => errors.push(error.message));
  try {
    await signIn(operator, "preview-admin", password);
    await operator.goto(staffUrl);
    const panel = operator.locator("[data-operator]");
    const staffNonce = await panel.getAttribute("data-nonce");
    const authorId = await register(author, width);
    const ids = await configureGrant(operator, staffNonce, authorId, 5);
    const playerId = await register(player, "player");
    await player.goto(authorUrl);
    await player.getByText("This account does not have permission.").waitFor();
    assert.equal(
      await player.getByRole("button", { name: "Create draft" }).isVisible(),
      false,
    );
    assert.equal((await player.request.get(origin + review)).status(), 403);
    await author.goto(authorUrl);
    await author.getByLabel("New mission slug").fill("training-" + width);
    await author.getByRole("button", { name: "Create draft" }).click();
    const editor = author.locator("[data-author-editor]");
    await editor.getByRole("heading", { name: "training-" + width }).waitFor();
    assert.equal(await editor.getByLabel("Assign wave").count(), 0);
    assert.equal((await author.request.get(origin + review)).status(), 403);
    const title = "Synthetic dossier " + width;
    await editor.getByLabel("Mission title", { exact: true }).fill(title);
    await editor
      .getByLabel("Public teaser title")
      .fill("Sealed dossier " + width);
    await editor
      .getByLabel("Public teaser", { exact: true })
      .fill("A synthetic briefing is pending.");
    await editor.getByLabel("Section heading").fill("Training briefing");
    await editor
      .getByLabel("Section text")
      .fill("Review the synthetic material.");
    for (const [index, id] of ids.entries()) {
      await editor
        .getByLabel("Stage " + (index + 1) + " challenge ID")
        .fill(String(id));
    }
    await editor.getByRole("button", { name: "Move up stage 2" }).focus();
    await author.keyboard.press("Enter");
    assert.equal(
      await editor.getByLabel("Stage 1 challenge ID").inputValue(),
      String(ids[1]),
    );
    await editor.getByLabel("Stage 5 challenge ID").fill(String(ids[1]));
    await editor.getByRole("button", { name: "Validate manifest" }).click();
    await editor
      .getByText("Use a distinct stage from your assigned challenges.", {
        exact: false,
      })
      .waitFor();
    assert.equal(
      await editor
        .getByLabel("Stage 5 challenge ID")
        .getAttribute("aria-invalid"),
      "true",
    );
    await editor.getByLabel("Stage 5 challenge ID").fill(String(ids[4]));
    await editor.getByRole("button", { name: "Add asset" }).click();
    await editor.getByLabel("Asset file").setInputFiles({
      name: "training.txt",
      mimeType: "text/plain",
      buffer: Buffer.from("Synthetic attachment."),
    });
    await editor.getByLabel("Accessible label").fill("Synthetic memo");
    await editor.getByLabel("Source", { exact: true }).fill("Training fixture");
    await editor.getByLabel("License").fill("CC0");
    await editor.getByText("Attached file · training.txt").waitFor();
    await editor.getByLabel("Scene text").fill("End of training.");
    await editor.getByLabel("Scene exit").selectOption("dossier");
    await editor.getByRole("button", { name: "Save draft" }).click();
    await editor.getByText("Draft saved. Manifest is valid.").waitFor();
    const draft = (await json(author, drafts)).items.find(
      (entry) => entry.slug === "training-" + width,
    );
    const detailPath = drafts + "/" + draft.id;
    const saved = await json(author, detailPath);
    assert.deepEqual(
      saved.manifest.stages.map((stage) => stage.challenge_id),
      [ids[1], ids[0], ...ids.slice(2)],
    );
    assert.equal(saved.manifest.sections[0].assets[0].filename, "training.txt");
    await snapshot(author, "author-editor-" + width + ".png");
    assert.equal(
      (await operator.request.get(origin + review + "/" + draft.id)).status(),
      404,
    );
    assert.equal(
      (
        await player.request.get(
          origin + detailPath + "/preview?persona=eligible",
        )
      ).status(),
      403,
    );
    if (width === 1440) {
      await post(
        operator,
        api + "/staff/authors/" + playerId + "/grant",
        {
          enabled: true,
          challenge_ids: ids,
          reason: "Second synthetic author.",
        },
        staffNonce,
      );
      assert.equal(
        (await player.request.get(origin + detailPath)).status(),
        404,
      );
      await player.reload();
      await player.getByLabel("New mission slug").fill("independent-draft");
      await player.getByRole("button", { name: "Create draft" }).click();
      await player
        .getByRole("heading", { name: "independent-draft" })
        .waitFor();
      assert.equal((await json(player, drafts)).items.length, 1);
    }
    const nonce = await author
      .locator("[data-author]")
      .getAttribute("data-nonce");
    const stale = await author.request.patch(origin + detailPath, {
      headers: { "CSRF-Token": nonce },
      data: {
        expected_version: saved.version,
        manifest: { ...saved.manifest, title: "Server-side concurrent edit" },
      },
    });
    assert.equal(stale.status(), 200);
    await editor
      .getByLabel("Mission title", { exact: true })
      .fill(title + " edited");
    await editor.getByRole("button", { name: "Save draft" }).click();
    await editor.getByText(/Server version 3 is draft/).waitFor();
    await editor.getByRole("button", { name: "Keep my edits" }).click();
    assert.equal(
      await editor.getByLabel("Mission title", { exact: true }).inputValue(),
      title + " edited",
    );
    await editor.getByRole("button", { name: "Save draft" }).click();
    await editor.getByText("Draft saved. Manifest is valid.").waitFor();
    await projection(
      author,
      editor,
      "anonymous",
      "No mission is visible to anonymous visitors.",
    );
    const sealed = await projection(
      author,
      editor,
      "sealed",
      "Sealed dossier " + width,
    );
    assert.equal(await sealed.getByText("Training briefing").count(), 0);
    await projection(author, editor, "eligible", "Training briefing");
    assert.equal((await json(author, detailPath)).version, 4);
    await submit(author, editor);
    await panel.getByRole("button", { name: "Load submissions" }).click();
    await panel.getByLabel("Submission").selectOption(String(draft.id));
    await panel.getByRole("button", { name: "Open submission" }).click();
    await panel.getByRole("heading", { name: draft.slug }).waitFor();
    await projection(operator, panel, "eligible", "End of training.");
    await snapshot(operator, "operator-review-" + width + ".png");
    if (width === 1440) {
      await panel.getByLabel("Review action").selectOption("approve");
      await panel
        .getByLabel("Review reason")
        .fill("Synthetic concurrent review.");
      await panel.getByRole("button", { name: "Review command" }).click();
      const current = await json(operator, review + "/" + draft.id);
      await post(
        operator,
        review + "/" + draft.id + "/command",
        {
          action: "reject",
          expected_version: current.version,
          reason: "Return from a second review window.",
        },
        staffNonce,
      );
      await panel.getByRole("button", { name: "Confirm command" }).click();
      await panel.getByText(/The submission or wave changed/).waitFor();
      await author.reload();
      await author.getByRole("button", { name: "Open draft" }).click();
      await editor.getByText(/Version \d+ · rejected/).waitFor();
      await editor.getByRole("button", { name: "Save draft" }).click();
      await editor.getByText("Draft saved. Manifest is valid.").waitFor();
      await submit(author, editor);
      await panel.getByRole("button", { name: "Refresh submissions" }).click();
      await panel.getByText(/Version \d+ · submitted/).waitFor();
    }
    await command(panel, "approve", "Approve revision confirmed.");
    const approved = await json(operator, review + "/" + draft.id);
    assert.equal(approved.state, "approved");
    if (width === 1440) {
      await author.reload();
      await author.getByRole("button", { name: "Open draft" }).click();
      await editor
        .getByText("Version " + approved.version + " · approved")
        .waitFor();
      await verifyDesktopTransitions(
        author,
        operator,
        editor,
        panel,
        draft.id,
        approved.wave_id,
      );
    } else {
      await command(panel, "publish", "Publish wave now confirmed.");
    }
    assert.equal(
      (await json(operator, api + "/staff/waves/" + approved.wave_id)).status,
      "published",
    );
    for (const page of [author, operator])
      assert.equal(
        await page.evaluate(
          () => document.documentElement.scrollWidth > innerWidth,
        ),
        false,
      );
    assert.deepEqual(errors, []);
    console.log(
      width +
        " px: live author validation, asset, ordering, stale recovery, isolated previews, scoped approval and publication passed",
    );
  } finally {
    await Promise.all(pages.map((page) => page.close()));
  }
}

async function main() {
  const browser = await chromium.launch({
    executablePath: process.env.KN1GHTS_CHROMIUM || undefined,
  });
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
