import { caseRequest } from "./case-api.js";
import { mountResources } from "./resources.js";

const solved = (state) => ["solved", "completed"].includes(state);
const outcomes = {
  correct: "Evidence accepted.",
  incorrect: "Evidence did not match. Try again.",
  partial: "Part of the evidence matched. This stage is still open.",
  already_solved: "Your team has already completed this stage.",
};

export function stageReference(stage) {
  const ref = String(stage.challenge_ref ?? "");
  return /^[a-z0-9][a-z0-9_-]*$/i.test(ref) ? ref : null;
}

function localFile(raw) {
  if (typeof raw !== "string") return null;
  const url = new URL(raw, location.origin);
  return url.origin === location.origin &&
    /^\/(files\/|api\/v1\/kn1ghts\/assets\/)/.test(url.pathname)
    ? url.href
    : null;
}

function renderResources(content, data, nativeUrl) {
  const rows = [];
  for (const hint of Array.isArray(data.hints) ? data.hints : []) {
    const text = typeof hint === "object" ? hint?.content : null;
    if (typeof text === "string" && text)
      rows.push(document.createTextNode(text));
  }
  for (const file of Array.isArray(data.files) ? data.files : []) {
    let href;
    try {
      href = localFile(typeof file === "string" ? file : file?.url);
    } catch {
      continue;
    }
    if (!href) continue;
    const link = document.createElement("a");
    link.href = href;
    link.textContent =
      typeof file?.name === "string" ? file.name : "Open resource";
    rows.push(link);
  }
  if ((data.hints?.length || data.solution_id) && nativeUrl) {
    const link = document.createElement("a");
    link.href = nativeUrl;
    link.textContent = "Open native challenge resources";
    rows.push(link);
  }
  const items = rows.map((row) => {
    const item = document.createElement("li");
    item.append(row);
    return item;
  });
  content.replaceChildren(...items);
  content.parentElement.hidden = !items.length;
}

function failureLabel(error) {
  if (error.code === "event_closed")
    return "The competition has ended. Submissions are closed.";
  if (error.code === "event_upcoming")
    return "Submissions open when the competition begins.";
  if (error.status === 401)
    return "Your session expired. Sign in again to continue.";
  if (error.status === 404) return "This stage is unavailable.";
  if (error.status === 423 || error.outcome === "restricted") {
    const until = Date.parse(error.until);
    return Number.isFinite(until)
      ? "Submissions are restricted until " +
          new Intl.DateTimeFormat("en-IN", {
            timeZone: "Asia/Kolkata",
            dateStyle: "medium",
            timeStyle: "short",
          }).format(until) +
          " IST."
      : "Submissions are restricted.";
  }
  if (error.status === 429 || error.outcome === "ratelimited") {
    const after = Number(error.retryAfter);
    return Number.isSafeInteger(after) && after > 0
      ? "Submission limit reached. Try again in " + after + " seconds."
      : "Submission limit reached.";
  }
  if (error.status === 403)
    return "This action is unavailable for your session.";
  return "The agency service could not confirm the request.";
}

export function mountChallenge(
  panel,
  { refreshProgress, restoreStage, invalidateCase },
) {
  const find = (name) => panel.querySelector("[data-stage-" + name + "]");
  const heading = find("title");
  const status = find("status");
  const points = find("points");
  const description = find("description");
  const resources = find("resources");
  const form = find("form");
  const input = find("submission");
  const submit = find("submit");
  const retry = find("retry");
  const login = find("login");
  const locked = mountResources(find("locked"));
  let active;
  let stage;
  let pendingKey;
  let busy = false;
  let retryOperation;
  const ended = () =>
    document.querySelector("[data-room-event]")?.dataset.eventState === "ended";

  document.addEventListener("kn1ghts:event-state", () => {
    if (ended() && active && !form.hidden) {
      form.hidden = true;
      status.textContent = "The competition has ended. Submissions are closed.";
    }
  });

  function clear() {
    active?.abort();
    active = undefined;
    stage = undefined;
    pendingKey = undefined;
    retryOperation = undefined;
    busy = false;
    panel.hidden = true;
    heading.textContent =
      points.textContent =
      description.textContent =
      status.textContent =
        "";
    renderResources(resources, {}, null);
    locked.clear();
    input.value = "";
    form.hidden = login.hidden = retry.hidden = true;
    panel.removeAttribute("data-accepted");
  }

  function setBusy(value) {
    busy = value;
    panel.setAttribute("aria-busy", String(value));
    input.disabled = submit.disabled = retry.disabled = value;
  }

  function describeFailure(error) {
    status.textContent = failureLabel(error);
    login.hidden = error.status !== 401;
    if (["event_closed", "event_upcoming"].includes(error.code)) {
      if (error.code === "event_closed") form.hidden = true;
      document.dispatchEvent(new Event("kn1ghts:event-refresh"));
      return;
    }
    if (
      [401, 403, 404].includes(error.status) &&
      error.outcome !== "ratelimited"
    ) {
      form.hidden = true;
      heading.textContent = "Stage file unavailable";
      points.textContent = description.textContent = "";
      renderResources(resources, {}, null);
      locked.clear();
    }
  }

  async function show(selected) {
    const ref = stageReference(selected);
    if (!ref || busy) return;
    clear();
    stage = selected;
    const request = new AbortController();
    active = request;
    panel.hidden = false;
    heading.textContent = "Stage " + stage.ordinal;
    heading.focus();
    status.textContent = "Loading stage file…";
    setBusy(true);
    try {
      const data = await caseRequest("stages/" + encodeURIComponent(ref), {
        signal: request.signal,
      });
      if (active !== request) return;
      if (
        typeof data.name !== "string" ||
        !Number.isFinite(data.points) ||
        (data.challenge_id != null &&
          String(data.challenge_id) !== ref &&
          !Number.isSafeInteger(data.challenge_id))
      ) {
        throw new Error("Invalid stage file");
      }
      heading.textContent = data.name;
      points.textContent = data.points + " points";
      description.textContent =
        typeof data.description === "string" ? data.description : "";
      const nativeUrl = Number.isSafeInteger(data.challenge_id)
        ? panel.dataset.nativeUrl + "#stage-" + data.challenge_id
        : null;
      renderResources(resources, data, nativeUrl);
      locked.show(data, panel.dataset.nonce);
      form.hidden = solved(stage.state) || ended();
      status.textContent = solved(stage.state)
        ? outcomes.already_solved
        : ended()
          ? "The competition has ended. Submissions are closed."
          : "";
    } catch (error) {
      if (active !== request) return;
      describeFailure(error);
      if (!error.status || error.status >= 500 || error.status === 429) {
        retryOperation = () => show(selected);
        retry.hidden = false;
      }
    } finally {
      if (active === request) setBusy(false);
    }
  }

  async function reconcile(request, outcome) {
    const projected = await refreshProgress();
    if (active !== request) return;
    const ref = stageReference(stage);
    const current = projected.stages.find((row) => stageReference(row) === ref);
    if (!current) {
      clear();
      return;
    }
    stage = current;
    if (solved(current.state)) {
      pendingKey = undefined;
      form.hidden = true;
      status.textContent =
        outcome === "correct" ? outcomes.correct : outcomes.already_solved;
      const next = projected.stages.find(
        (row) => row.ordinal > stage.ordinal && row.state === "available",
      );
      if (next)
        status.textContent += " Stage " + next.ordinal + " is now available.";
      if (outcome === "correct") panel.setAttribute("data-accepted", "");
    } else if (!outcome) {
      status.textContent =
        "The outcome is unknown. Re-enter the same flag to retry this attempt.";
    } else {
      status.textContent =
        "The result was received. Refresh progress to confirm your team’s stage.";
      retryOperation = () => refreshOnly(request, outcome);
      retry.hidden = false;
    }
  }

  async function refreshOnly(request, outcome) {
    if (busy || active !== request) return;
    retry.hidden = true;
    setBusy(true);
    try {
      await reconcile(request, outcome);
    } catch (error) {
      if (active !== request) return;
      describeFailure(error);
      if ([401, 403, 404].includes(error.status)) invalidateCase();
      else {
        status.textContent =
          "Team progress could not be refreshed. Retry the refresh.";
        retryOperation = () => refreshOnly(request, outcome);
        retry.hidden = false;
      }
    } finally {
      if (active === request) setBusy(false);
    }
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const ref = stage && stageReference(stage);
    if (busy || ended() || !ref || !input.value.trim() || !active) return;
    const submission = input.value;
    input.value = "";
    const request = active;
    pendingKey ??= crypto.randomUUID();
    retry.hidden = true;
    status.textContent = "Checking evidence…";
    setBusy(true);
    let outcome;
    try {
      const data = await caseRequest(
        "stages/" + encodeURIComponent(ref) + "/attempt",
        {
          signal: request.signal,
          nonce: panel.dataset.nonce,
          body: { submission, command_key: pendingKey },
        },
      );
      if (active !== request) return;
      if (!Object.hasOwn(outcomes, data.status))
        throw new Error("Unknown attempt result");
      outcome = data.status;
      pendingKey = undefined;
      status.textContent = outcomes[outcome];
    } catch (error) {
      if (active !== request) return;
      if (error.status && error.status < 500) {
        pendingKey = undefined;
        describeFailure(error);
        setBusy(false);
        return;
      }
      status.textContent =
        "The connection was interrupted. Checking team progress…";
    }
    setBusy(false);
    if (outcome !== "incorrect" && outcome !== "partial")
      await refreshOnly(request, outcome);
    if (active === request && !form.hidden) input.focus();
  });

  retry.addEventListener("click", () => void retryOperation?.());
  find("close").addEventListener("click", () => {
    const ref = stage && stageReference(stage);
    clear();
    restoreStage(ref);
  });
  return { show, clear };
}
