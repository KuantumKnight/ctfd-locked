import {
  element,
  errorMessage,
  field,
  mountAuthor,
  reportValidation,
} from "./author.js";
import { caseRequest } from "./case-api.js";

function paragraph(text) {
  const node = element("p", text);
  node.className = "author-copy";
  return node;
}

function previewContent({ mission, scene, persona }) {
  if (!mission)
    return [
      paragraph(
        persona === "anonymous"
          ? "No mission is visible to anonymous visitors."
          : "No public teaser is available.",
      ),
    ];
  const content = [
    element("h4", mission.title),
    paragraph(
      mission.state === "sealed" ? "Sealed dossier" : "Released dossier",
    ),
  ];
  if (mission.teaser) content.push(paragraph(mission.teaser));
  for (const section of mission.sections || []) {
    content.push(element("h5", section.heading), paragraph(section.body));
  }
  for (const stage of mission.stages || []) {
    content.push(paragraph("Stage " + stage.ordinal + " · " + stage.state));
  }
  if (scene)
    content.push(
      element("h5", "Closing scene"),
      paragraph(scene.body),
      paragraph(
        "Exits to " +
          (scene.exit === "room" ? "the detective room." : "the dossier."),
      ),
    );
  return content;
}

function mountPreview(root, endpoint, onReport) {
  const panel = root.querySelector("[data-draft-preview]");
  const form = panel.querySelector("[data-preview-form]");
  const status = panel.querySelector("[data-preview-status]");
  const result = panel.querySelector("[data-preview-result]");
  const persona = field(form, "persona");
  const submit = form.querySelector("button");
  let current;
  let pending;
  function clear() {
    pending?.abort();
    pending = null;
    result.replaceChildren();
    status.textContent = "";
    submit.disabled = false;
    result.removeAttribute("aria-busy");
  }
  persona.addEventListener("change", clear);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!current) return;
    clear();
    const controller = new AbortController();
    pending = controller;
    submit.disabled = true;
    result.setAttribute("aria-busy", "true");
    status.textContent = "Loading preview…";
    try {
      const data = await caseRequest(
        endpoint + "/" + current.id + "/preview?persona=" + persona.value,
        {
          signal: controller.signal,
        },
      );
      if (controller.signal.aborted) return;
      result.replaceChildren(...previewContent(data));
      status.textContent = "Preview loaded.";
      if (data.persona === "eligible")
        onReport("Saved manifest passed server validation.");
    } catch (error) {
      if (controller.signal.aborted) return;
      status.textContent = errorMessage(error);
      if (error.details) onReport(status.textContent, error.details);
    } finally {
      if (pending === controller) {
        pending = null;
        submit.disabled = false;
        result.removeAttribute("aria-busy");
      }
    }
  });
  return (draft) => {
    if (current?.id !== draft?.id || current?.version !== draft?.version)
      clear();
    current = draft;
    panel.hidden = !draft;
  };
}

function mountAuthorReview(root) {
  const editor = mountAuthor(root);
  const submit = root.querySelector("[data-author-submit]");
  const preview = mountPreview(root, "author/drafts", (message, details) => {
    const report = root.querySelector("[data-author-validation]");
    if (details || !report.textContent.startsWith("Manifest changed"))
      reportValidation(root, message, details);
  });
  root.addEventListener("author:change", () => {
    const { draft } = editor;
    preview(draft?.manifest ? draft : null);
    submit.disabled = !editor.canSubmit;
  });
  submit.addEventListener("click", () => {
    if (
      editor.canSubmit &&
      window.confirm("Submit this saved version for operator review?")
    ) {
      editor.submit();
    }
  });
}

const actions = {
  reject: "Return to author",
  approve: "Approve revision",
  publish: "Publish wave now",
  schedule: "Schedule wave",
  cancel: "Cancel wave schedule",
  activate: "Activate approved revision",
  withdraw: "Withdraw mission",
  rollback: "Restore a published revision",
};
const waveActions = new Set(["publish", "schedule", "cancel"]);
const revisionActions = new Set(["activate", "rollback"]);
const staffPath = "staff/author-drafts";

function submissionContent(manifest) {
  if (!manifest)
    return [paragraph("The working manifest is private to its author.")];
  const result = [element("h4", manifest.title)];
  if (manifest.public_teaser) {
    result.push(
      element("h5", manifest.public_teaser.title),
      paragraph(manifest.public_teaser.teaser),
    );
  }
  const order = element("ol", "");
  for (const stage of manifest.stages)
    order.append(element("li", "Challenge " + stage.challenge_id));
  result.push(element("h5", "Stage order"), order);
  for (const section of manifest.sections) {
    result.push(element("h5", section.heading), paragraph(section.body));
    if (section.release)
      result.push(
        paragraph(
          "Release when stage " +
            section.release.stage +
            " is " +
            section.release.state +
            ".",
        ),
      );
    if (section.assets?.length) {
      const assets = element("ul", "");
      for (const asset of section.assets) {
        assets.append(
          element(
            "li",
            [
              asset.label,
              asset.filename,
              asset.source,
              asset.license,
              asset.source_url,
            ]
              .filter(Boolean)
              .join(" · "),
          ),
        );
      }
      result.push(assets);
    }
  }
  if (manifest.scene)
    result.push(
      element("h5", "Closing scene"),
      paragraph(manifest.scene.body),
      paragraph("Exit · " + manifest.scene.exit),
    );
  return result;
}

function mountOperator(root) {
  const get = (name) => root.querySelector("[data-op-" + name + "]");
  const picker = get("drafts");
  const status = get("status");
  const form = get("form");
  const action = field(form, "action");
  const wavePicker = field(form, "wave");
  const revisionPicker = field(form, "revision");
  const date = field(form, "date");
  const reason = field(form, "reason");
  const confirmation = get("confirm");
  const result = get("impact-result");
  const preview = mountPreview(root, staffPath, (message, details) =>
    reportValidation(root, message, details),
  );
  let draft;
  let waves = new Map();
  let staged;
  let busy = false;
  const call = (path, body) =>
    caseRequest(path, { body, nonce: root.dataset.nonce });
  const currentWave = () => waves.get(String(draft?.wave_id));
  const ownSubmission = () => draft?.author_id === Number(root.dataset.userId);

  function sync() {
    root.setAttribute("aria-busy", String(busy));
    picker.disabled = busy || !picker.options.length;
    get("refresh").disabled = busy;
    get("open").disabled = busy || !picker.value;
    get("fields").disabled = busy || !action.value || Boolean(staged);
    confirmation.hidden = !staged;
    get("send").disabled = get("cancel").disabled = busy;
  }

  function revisions() {
    if (action.value === "activate")
      return draft.revisions.filter(
        (item) => item.id === draft.revision_id && !item.published_at,
      );
    return draft.revisions.filter(
      (item) => item.published_at && item.id !== draft.active_revision_id,
    );
  }

  function syncAction() {
    const assigning = action.value === "approve";
    const scheduled = action.value === "schedule";
    const choosing = revisionActions.has(action.value);
    get("wave").hidden = wavePicker.disabled = !assigning;
    get("date").hidden = date.disabled = !scheduled;
    date.required = scheduled;
    get("revision").hidden = revisionPicker.disabled = !choosing;
    get("impact").hidden = !choosing;
    revisionPicker.replaceChildren(
      ...(choosing
        ? revisions().map(
            (item) => new Option("Revision " + item.number, item.id),
          )
        : []),
    );
    result.textContent = "";
    sync();
  }

  function available() {
    const wave = currentWave();
    const commands = [];
    if (draft.state === "submitted" && !ownSubmission()) {
      if (!draft.wave_id || ["draft", "published"].includes(wave?.status)) {
        commands.push("approve");
      }
      commands.push("reject");
    }
    if (!draft.revision_id || !wave) return commands;
    if (wave.status !== "published")
      return commands.concat(
        wave.allowed_actions.filter((key) => waveActions.has(key)),
      );
    return [
      ...commands,
      ...(draft.revisions.some(
        (item) => item.id === draft.revision_id && !item.published_at,
      )
        ? ["activate"]
        : []),
      ...(draft.active_revision_id ? ["withdraw"] : []),
      ...(draft.revisions.some(
        (item) => item.published_at && item.id !== draft.active_revision_id,
      )
        ? ["rollback"]
        : []),
    ];
  }

  function show() {
    get("detail").hidden = !draft;
    preview(draft?.manifest ? draft : null);
    if (!draft) return;
    get("heading").textContent = draft.slug;
    get("version").textContent =
      "Author " +
      draft.author_id +
      " · Version " +
      draft.version +
      " · " +
      draft.state +
      (draft.wave_id
        ? " · Wave " +
          draft.wave_id +
          " (" +
          (currentWave()?.status || "unavailable") +
          ")"
        : "");
    get("manifest").replaceChildren(...submissionContent(draft.manifest));
    reportValidation(
      root,
      "Load an eligible preview to validate the submitted manifest.",
    );
    get("history").replaceChildren(
      ...draft.revisions.map((item) =>
        element(
          "li",
          "Revision " +
            item.number +
            " · " +
            (item.published_at
              ? "Published " + item.published_at
              : "Approved") +
            (item.id === draft.active_revision_id ? " · Active" : ""),
        ),
      ),
      ...draft.history.map((item) =>
        element(
          "li",
          [
            item.action,
            "Operator or author " + item.actor_id,
            item.created_at,
            item.details?.reason,
          ]
            .filter(Boolean)
            .join(" · "),
        ),
      ),
    );
    const allowed = available();
    get("availability").textContent =
      ownSubmission() && draft.state === "submitted"
        ? "Another operator must review this submission."
        : allowed.length
          ? ""
          : "No review or publication actions are available.";
    const prior = action.value;
    action.replaceChildren(
      ...allowed.map((key) => new Option(actions[key], key)),
    );
    if (allowed.includes(prior)) action.value = prior;
    wavePicker.replaceChildren(
      ...(draft.wave_id
        ? [new Option("Keep wave " + draft.wave_id, draft.wave_id)]
        : [
            new Option("Create a wave", ""),
            ...[...waves.values()]
              .filter((wave) => wave.status === "draft")
              .map((wave) => new Option(wave.title, wave.id)),
          ]),
    );
    syncAction();
  }

  async function load(id) {
    const [next, list] = await Promise.all([
      call(staffPath + "/" + id),
      call("staff/waves"),
    ]);
    draft = next;
    waves = new Map(list.items.map((wave) => [String(wave.id), wave]));
    show();
  }

  async function list() {
    const selected = picker.value;
    const response = await call(staffPath);
    picker.replaceChildren(
      ...response.items.map(
        (item) => new Option(item.slug + " · " + item.state, item.id),
      ),
    );
    if ([...picker.options].some((item) => item.value === selected))
      picker.value = selected;
    if (draft) {
      if (response.items.some((item) => item.id === draft.id))
        await load(draft.id);
      else {
        draft = null;
        show();
      }
    }
    get("refresh").textContent = "Refresh submissions";
    status.textContent = picker.options.length
      ? ""
      : "No submissions to review.";
  }

  async function run(operation) {
    if (busy) return;
    busy = true;
    sync();
    status.textContent = "Working…";
    try {
      status.textContent = "";
      await operation();
    } catch (error) {
      if ([401, 403, 404].includes(error.status)) {
        draft = staged = null;
        show();
        get("manifest").replaceChildren();
        if (error.status !== 404) picker.replaceChildren();
      }
      status.textContent = errorMessage(error);
      if (error.details)
        reportValidation(root, status.textContent, error.details);
    } finally {
      busy = false;
      sync();
    }
  }

  async function impact(revisionId) {
    const details = await call(
      staffPath + "/" + draft.id + "/impact?revision_id=" + revisionId,
    );
    result.textContent =
      "Accepted solves · " +
      details.accepted_solves +
      " · " +
      (details.stage_order_preserved
        ? "Stage order preserved."
        : "Stage order would change.");
    return details;
  }

  function resetConfirmation() {
    staged = null;
    sync();
  }
  picker.addEventListener("change", sync);
  get("refresh").addEventListener("click", () =>
    run(async () => {
      resetConfirmation();
      await list();
    }),
  );
  get("open").addEventListener("click", () =>
    run(async () => {
      resetConfirmation();
      reason.value = date.value = "";
      await load(picker.value);
      get("heading").focus();
    }),
  );
  action.addEventListener("change", syncAction);
  revisionPicker.addEventListener("change", () => (result.textContent = ""));
  get("impact").addEventListener("click", () =>
    run(() => impact(revisionPicker.value)),
  );
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    run(async () => {
      const kind = action.value;
      if (!kind || !reason.value.trim()) {
        status.textContent = "Enter a reason for this command.";
        return;
      }
      const revision = revisionActions.has(kind)
        ? Number(revisionPicker.value)
        : null;
      if (revision && !(await impact(revision)).stage_order_preserved) {
        status.textContent =
          "This revision changes the stage order. Publication is blocked.";
        return;
      }
      const isWave = waveActions.has(kind);
      const path = isWave
        ? "staff/waves/" + draft.wave_id + "/command"
        : staffPath + "/" + draft.id + "/command";
      const body = {
        action: kind,
        expected_version: isWave ? draft.wave_version : draft.version,
        reason: reason.value.trim(),
      };
      let target = draft.slug;
      if (isWave) {
        body.command_key = crypto.randomUUID();
        target = "wave " + draft.wave_id + " and its assigned missions";
        if (kind === "schedule") {
          const time = Date.parse(date.value + "+05:30");
          if (!Number.isFinite(time) || time <= Date.now()) {
            status.textContent = "Choose a future publication time in IST.";
            return;
          }
          body.due_at = new Date(time).toISOString();
        }
      } else if (kind === "approve") {
        body.wave_id = wavePicker.value ? Number(wavePicker.value) : null;
        if (body.wave_id)
          body.expected_wave_version = waves.get(wavePicker.value).version;
        target += body.wave_id ? " on wave " + body.wave_id : " on a new wave";
      } else if (kind !== "reject")
        body.expected_wave_version = draft.wave_version;
      if (revision) {
        body.revision_id = revision;
        target +=
          " · revision " +
          revisionPicker.selectedOptions[0].textContent.replace(
            "Revision ",
            "",
          );
      }
      if (body.due_at) target += " · " + date.value.replace("T", " ") + " IST";
      staged = { path, body, id: draft.id, kind };
      get("confirm-text").textContent =
        actions[kind] + " · " + target + " · " + body.reason;
      sync();
      get("confirm-text").focus();
    });
  });
  get("cancel").addEventListener("click", () => {
    resetConfirmation();
    action.focus();
  });
  get("send").addEventListener("click", () =>
    run(async () => {
      if (!staged) return;
      const { path, body, id, kind } = staged;
      try {
        await call(path, body);
      } catch (error) {
        resetConfirmation();
        if (error.status === 409) {
          await load(id);
          status.textContent =
            "The submission or wave changed. Review the latest version before trying again.";
          return;
        }
        if (!error.status || error.status >= 500) {
          draft = null;
          show();
          status.textContent =
            "The outcome could not be confirmed. Open the submission again to check the latest state.";
          return;
        }
        throw error;
      }
      resetConfirmation();
      try {
        await load(id);
        const option = [...picker.options].find(
          (entry) => entry.value === String(id),
        );
        if (option) option.textContent = draft.slug + " · " + draft.state;
        reason.value = date.value = "";
        status.textContent = actions[kind] + " confirmed.";
        root
          .closest("[data-wave-console]")
          ?.querySelector("[data-wave-refresh]")
          ?.click();
      } catch {
        draft = null;
        show();
        status.textContent =
          actions[kind] +
          " confirmed. Open the submission again to refresh its details.";
      }
    }),
  );
  sync();
}

for (const root of document.querySelectorAll("[data-author]"))
  mountAuthorReview(root);
for (const root of document.querySelectorAll("[data-operator]"))
  mountOperator(root);
