import { realAdapter } from "./api.js";
import { caseRequest } from "./case-api.js";

const completion = (options) => caseRequest("completion", options);
const resumes = (data) => data.eligible === true && data.resume_outro === true;
const reportSteps = ["Closing briefing", "Review the final report"];

function missionList(list, data) {
  list.replaceChildren(
    ...data.completed_missions.map(({ title, revision }) => {
      const item = document.createElement("li");
      item.textContent = title + " · Revision " + revision;
      return item;
    }),
  );
}

export function mountOutro(root) {
  const get = (name) => root.querySelector(`[data-outro-${name}]`);
  const status = get("status");
  const report = get("report");
  const scene = get("scene");
  const art = get("art");
  const line = get("line");
  const next = get("next");
  const skip = get("skip");
  const retry = get("retry");
  const heading = root.querySelector("h1");
  const links = document.querySelectorAll("[data-open-outro]");
  const controls = [next, skip, retry];
  let serial = 0;
  let data;
  let busy = false;
  let viewer;

  function clear() {
    data = undefined;
    scene.hidden = report.hidden = retry.hidden = true;
    line.textContent = "";
    get("missions").replaceChildren();
  }

  function render(result) {
    data = result;
    const resume = resumes(result);
    const hasDialogue = Boolean(result.scene?.body);
    scene.hidden = !resume;
    scene.toggleAttribute("data-summary-only", !hasDialogue);
    report.hidden = !result.eligible || (resume && hasDialogue);
    if (result.eligible) missionList(get("missions"), result);
    if (resume) {
      const last = result.checkpoint === result.checkpoint_limit;
      next.textContent = last ? "Finish briefing" : "Next";
      const paragraphs = hasDialogue ? result.scene.body.split(/\n\s*\n/) : [];
      // Reserve the director's final paragraph for the final checkpoint.
      const remaining = result.checkpoint_limit - result.checkpoint;
      const index = paragraphs.length - remaining - 1;
      line.textContent = hasDialogue
        ? index < 0
          ? reportSteps[result.checkpoint] || "Closing briefing"
          : index === 0 || result.checkpoint > 0
            ? paragraphs[index]
            : paragraphs.slice(0, index + 1).join("\n\n")
        : "All assigned missions are complete.";
      line.getAnimations().forEach((animation) => animation.cancel());
      if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches)
        line.animate([{ opacity: 0.65 }, { opacity: 1 }], 180);
    }
    status.textContent = result.eligible
      ? ""
      : "The final report is available after the required missions and release gate are complete.";
  }

  async function refresh({ offer = false } = {}) {
    if (busy) return;
    const request = ++serial;
    const active = location.hash === "#outro";
    if (active) {
      clear();
      status.textContent = "Checking report availability…";
    }
    try {
      ({ viewer } = await realAdapter.bootstrap({
        signal: AbortSignal.timeout(8000),
      }));
      if (request !== serial) return;
      const result = await completion();
      if (request !== serial) return;
      for (const link of links) link.hidden = result.eligible !== true;
      get("exit").href =
        viewer?.mode === "native" ? root.dataset.nativeStandings : "#standings";
      if (location.hash === "#outro") render(result);
      else if (
        offer &&
        resumes(result) &&
        viewer?.mode === "immersive" &&
        ["#room", ""].includes(location.hash) &&
        !document.querySelector("dialog[data-onboarding][open]")
      ) {
        location.hash = "outro";
      }
    } catch (error) {
      if (request !== serial) return;
      for (const link of links) link.hidden = true;
      if (location.hash !== "#outro") return;
      status.textContent = [401, 403].includes(error.status)
        ? "The final report is unavailable for this session."
        : "Report status could not be verified. Refresh to try again.";
      retry.hidden = false;
    }
  }

  async function save(action) {
    if (busy || !data || !resumes(data)) return;
    busy = true;
    ++serial;
    for (const button of controls) button.disabled = true;
    root.setAttribute("aria-busy", "true");
    try {
      const result = await completion({
        nonce: root.dataset.nonce,
        body: {
          action,
          expected_version: data.policy_version,
          ...(action === "checkpoint" && { checkpoint: data.checkpoint + 1 }),
        },
      });
      if (location.hash === "#outro") {
        render(result);
        if (!resumes(result)) heading.focus();
      }
    } catch {
      if (location.hash === "#outro") {
        clear();
        status.textContent =
          "Progress could not be confirmed. Refresh the report to recover your checkpoint.";
        retry.hidden = false;
        heading.focus();
      }
    } finally {
      busy = false;
      root.setAttribute("aria-busy", "false");
      for (const button of controls) button.disabled = false;
    }
  }

  function advance() {
    if (!data) return;
    void save(
      data.checkpoint < data.checkpoint_limit ? "checkpoint" : "complete",
    );
  }

  next.addEventListener("click", advance);
  skip.addEventListener("click", () => void save("skip"));
  retry.addEventListener("click", () => {
    heading.focus();
    void refresh();
  });
  root.addEventListener("keydown", (event) => {
    if (
      event.key === "Enter" &&
      !event.repeat &&
      !scene.hidden &&
      !event.target.closest(
        "button, a, input, select, textarea, [contenteditable]",
      )
    ) {
      event.preventDefault();
      advance();
    }
  });
  art.addEventListener("error", () => (art.hidden = true));
  if (art.complete && !art.naturalWidth) art.hidden = true;
  window.addEventListener("hashchange", () => {
    if (location.hash === "#outro") void refresh();
    else {
      ++serial;
      clear();
      if (location.hash === "#room") void refresh({ offer: true });
    }
  });
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) void refresh();
  });
  document.addEventListener(
    "kn1ghts:agency-ready",
    () => void refresh({ offer: true }),
  );
  document.addEventListener("kn1ghts:progress", () => void refresh());
  void refresh({ offer: true });
}

export function mountNativeCompletion(main, urlRoot) {
  const panel = document.createElement("section");
  panel.className = "container my-3";
  panel.dataset.nativeCompletion = "";
  panel.hidden = true;
  const heading = document.createElement("h2");
  heading.className = "h5";
  heading.textContent = "Final report";
  const list = document.createElement("ul");
  const link = document.createElement("a");
  link.className = "btn btn-outline-secondary";
  link.href = urlRoot + "/kn1ghts/#outro";
  panel.append(heading, list, link);
  const title = main.querySelector(":scope > .jumbotron");
  if (title) title.after(panel);
  else main.prepend(panel);

  let serial = 0;
  async function update() {
    const request = ++serial;
    try {
      const result = await completion({ urlRoot });
      if (request !== serial) return;
      panel.hidden = result.eligible !== true;
      if (!panel.hidden) {
        missionList(list, result);
        link.textContent = resumes(result)
          ? "Open closing briefing"
          : "View final report";
      }
    } catch {
      if (request === serial) {
        panel.hidden = true;
        list.replaceChildren();
      }
    }
  }
  window.addEventListener("focus", update);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) void update();
  });
  // The native challenge dialog closes after a solve or when the player returns to the list.
  main.addEventListener("hidden.bs.modal", update);
  void update();
}

for (const root of document.querySelectorAll("[data-outro]")) mountOutro(root);
