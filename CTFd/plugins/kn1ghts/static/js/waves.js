import { caseRequest } from "./case-api.js";
import { missionProjection } from "./missions.js";

const actions = new Map([
  ["schedule", "Schedule publication"],
  ["cancel", "Cancel scheduled release"],
  ["publish", "Publish now"],
  ["withdraw", "Withdraw wave"],
]);

const timeFormat = new Intl.DateTimeFormat("en-IN", {
  timeZone: "Asia/Kolkata",
  dateStyle: "medium",
  timeStyle: "short",
});

function istTime(timestamp) {
  return timestamp && Number.isFinite(Date.parse(timestamp))
    ? timeFormat.format(new Date(timestamp)) + " IST"
    : "—";
}

function utcTime(time) {
  const timestamp = new Date(time + ":00+05:30");
  return Number.isFinite(timestamp.valueOf()) ? timestamp.toISOString() : null;
}

function message(error) {
  if (error.status === 401 || error.status === 403)
    return "Your staff access could not be verified.";
  if (error.status === 422)
    return (
      error.detail || "The server rejected the command. Review the wave inputs."
    );
  if (error.status === 429) return "Too many requests. Wait and try again.";
  return "The agency service could not confirm the request.";
}

export function mountWaves(root) {
  const select = (name) => root.querySelector("[data-wave-" + name + "]");
  const status = select("status");
  const refresh = select("refresh");
  const layout = select("layout");
  const picker = select("select");
  const state = select("state");
  const version = select("version");
  const due = select("due");
  const form = select("form");
  const action = select("action");
  const timeField = select("time-field");
  const time = form.elements.due;
  const reason = form.elements.reason;
  const command = select("command");
  const previewForm = select("preview-form");
  const preview = select("preview-button");
  const previewStatus = select("preview-status");
  const previewResults = select("preview-results");
  let waves = new Map();
  let busy = false;
  let pending;

  function clearPreview() {
    previewResults.replaceChildren();
    previewStatus.textContent = "";
  }

  function updateAction() {
    timeField.hidden = action.value !== "schedule";
    time.required = !timeField.hidden;
  }

  function showWave() {
    const wave = waves.get(picker.value);
    clearPreview();
    layout.hidden = !wave;
    if (!wave) return;
    state.textContent = wave.status;
    version.textContent = String(wave.version);
    due.textContent = istTime(wave.due_at);
    const selected = action.value;
    const available = Array.isArray(wave.allowed_actions)
      ? wave.allowed_actions
      : [...actions.keys()];
    action.replaceChildren(
      ...available
        .filter((key) => actions.has(key))
        .map((key) => new Option(actions.get(key), key)),
    );
    if (available.includes(selected)) action.value = selected;
    updateAction();
  }

  async function loadWaves() {
    const selected = picker.value;
    const { items } = await caseRequest("staff/waves");
    if (!Array.isArray(items)) throw new Error("Invalid wave list");
    waves = new Map(
      items
        .filter(
          (wave) =>
            ["number", "string"].includes(typeof wave.id) &&
            Number.isSafeInteger(wave.version) &&
            typeof wave.status === "string",
        )
        .map((wave) => [String(wave.id), wave]),
    );
    picker.replaceChildren(
      ...Array.from(
        waves,
        ([id, wave]) => new Option(wave.title || "Wave " + id, id),
      ),
    );
    if (waves.has(selected)) picker.value = selected;
    showWave();
    return waves.size > 0;
  }

  async function run(operation, target = status) {
    if (busy) return;
    busy = true;
    layout.setAttribute("aria-busy", "true");
    for (const control of [
      refresh,
      picker,
      action,
      time,
      reason,
      command,
      preview,
      previewForm.elements.persona,
    ])
      control.disabled = true;
    try {
      await operation();
    } catch (error) {
      target.textContent = message(error);
      if (error.status === 401 || error.status === 403) {
        waves.clear();
        clearPreview();
        layout.hidden = true;
        status.textContent = message(error);
      }
    } finally {
      layout.setAttribute("aria-busy", "false");
      busy = false;
      for (const control of [
        refresh,
        picker,
        action,
        time,
        reason,
        previewForm.elements.persona,
      ])
        control.disabled = false;
      command.disabled = !action.value;
      preview.disabled = waves.get(picker.value)?.active_revision_id == null;
    }
  }

  async function refreshWaves() {
    status.textContent = "Loading waves…";
    layout.hidden = true;
    status.textContent = (await loadWaves()) ? "" : "No waves are available.";
  }

  async function submitCommand() {
    const wave = waves.get(picker.value);
    if (!wave || !actions.has(action.value)) return;
    const dueAt = action.value === "schedule" ? utcTime(time.value) : undefined;
    if (action.value === "schedule" && !dueAt) {
      status.textContent = "Enter the release date and time in IST.";
      return;
    }
    if (!reason.value.trim()) {
      status.textContent = "Enter a reason for this command.";
      return;
    }
    const input = {
      action: action.value,
      expected_version: wave.version,
      reason: reason.value.trim(),
      ...(dueAt && { due_at: dueAt }),
    };
    const fingerprint = JSON.stringify([wave.id, input]);
    if (pending?.fingerprint !== fingerprint)
      pending = { fingerprint, key: crypto.randomUUID() };
    clearPreview();
    status.textContent = "Sending command…";
    try {
      await caseRequest(
        "staff/waves/" + encodeURIComponent(wave.id) + "/command",
        {
          nonce: root.dataset.nonce,
          body: { ...input, command_key: pending.key },
        },
      );
    } catch (error) {
      if (error.status === 409) {
        pending = undefined;
        await loadWaves();
        status.textContent =
          "This wave changed. Latest status loaded. Review it before submitting again.";
        return;
      }
      if (error.status === 422) pending = undefined;
      if (!error.status || error.status >= 500) {
        try {
          await loadWaves();
          status.textContent =
            "The command outcome is uncertain. Review the refreshed wave before retrying.";
        } catch {
          layout.hidden = true;
          status.textContent =
            "The command outcome is uncertain. Refresh waves before retrying.";
        }
        return;
      }
      throw error;
    }
    pending = undefined;
    reason.value = "";
    try {
      await loadWaves();
      status.textContent = "Command confirmed. Wave status refreshed.";
    } catch {
      layout.hidden = true;
      status.textContent =
        "Command confirmed. Refresh waves to view the latest status.";
    }
  }

  async function loadPreview() {
    const wave = waves.get(picker.value);
    clearPreview();
    previewStatus.textContent = "Loading participant view…";
    const query = new URLSearchParams({
      revision_id: String(wave.active_revision_id),
      persona: previewForm.elements.persona.value,
    });
    const data = await caseRequest("staff/preview?" + query);
    const missions = missionProjection(data.items);
    previewStatus.textContent = missions.size
      ? ""
      : "No case files are visible to this persona.";
    for (const mission of missions.values()) {
      const card = document.createElement("article");
      card.className = "wave-preview-card";
      const title = document.createElement("h3");
      title.textContent = mission.title;
      const details = document.createElement("p");
      details.textContent = mission.teaser
        ? mission.label + " · " + mission.teaser
        : mission.label;
      card.append(title, details);
      previewResults.append(card);
    }
  }

  refresh.addEventListener("click", () => void run(refreshWaves));
  picker.addEventListener("change", () => {
    time.value = "";
    reason.value = "";
    showWave();
    command.disabled = !action.value;
    preview.disabled = waves.get(picker.value)?.active_revision_id == null;
  });
  action.addEventListener("change", updateAction);
  previewForm.elements.persona.addEventListener("change", clearPreview);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    void run(submitCommand);
  });
  previewForm.addEventListener("submit", (event) => {
    event.preventDefault();
    void run(loadPreview, previewStatus);
  });
  void run(refreshWaves);
}

for (const console of document.querySelectorAll("[data-wave-console]"))
  mountWaves(console);
