import { realAdapter } from "./api.js";
import { playBadgeEntry } from "./auth.js";

const dialogue = [
  ["You're in. Welcome to KN1GHTS.", "room"],
  ["Every file is a case. Open the dossier on the desk.", "desk"],
  ["Work through each case in order. New files arrive in waves.", "desk"],
  ["Your phone holds team details and agency updates.", "phone"],
  [
    "Check the board for published Fair Play decisions. Standings are in the top bar.",
    "board",
  ],
  ["Read the rules before you begin. Good luck.", "rules"],
];

const introStates = ["not_started", "in_progress", "completed", "skipped"];
const modes = ["native", "immersive"];
const terminal = (state) => state === "completed" || state === "skipped";

function onboardingAdapter(nonce) {
  async function request(path, { method = "GET", body } = {}) {
    const response = await fetch(`/api/v1/kn1ghts/${path}`, {
      method,
      credentials: "same-origin",
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(8000),
      headers: {
        Accept: "application/json",
        ...(body && {
          "Content-Type": "application/json",
          "CSRF-Token": nonce,
        }),
      },
      body: body && JSON.stringify(body),
    });
    const payload = await response.json().catch(() => undefined);
    if (!response.ok || payload?.success !== true || !payload.data) {
      throw Object.assign(new Error("Agency request failed"), {
        status: response.status,
      });
    }
    return payload.data;
  }
  return {
    bootstrap: () =>
      realAdapter.bootstrap({ signal: AbortSignal.timeout(8000) }),
    intro: (action, checkpoint) =>
      request("intro", { method: "POST", body: { action, checkpoint } }),
    rules: () => request("rules"),
    accept: (revision_id) =>
      request("rules/accept", { method: "POST", body: { revision_id } }),
    mode: (mode) => request("preferences", { method: "PATCH", body: { mode } }),
  };
}

function verifiedViewer({ viewer }) {
  if (!viewer?.authenticated) {
    throw Object.assign(new Error("A native CTFd session is required"), {
      status: 401,
    });
  }
  if (
    !introStates.includes(viewer.intro_state) ||
    !modes.includes(viewer.mode) ||
    typeof viewer.rules_required !== "boolean"
  ) {
    throw new Error("Invalid onboarding state");
  }
  return viewer;
}

function lines(ruleBody) {
  // Preserve readable blocks while never attaching API-supplied markup to the page.
  if (!/<[a-z][\s\S]*?>/i.test(ruleBody)) return ruleBody;
  const parsed = new DOMParser().parseFromString(ruleBody, "text/html");
  for (const node of parsed.querySelectorAll("script, style, template"))
    node.remove();
  for (const node of parsed.querySelectorAll(
    "p,li,h1,h2,h3,h4,br,blockquote,tr",
  )) {
    node.after(parsed.createTextNode("\n"));
  }
  return parsed.body.textContent.trim();
}

export function mountOnboarding(
  dialog,
  adapter = onboardingAdapter(dialog.dataset.nonce),
) {
  const find = (name) => dialog.querySelector(`[data-${name}]`);
  const heading = find("briefing-heading");
  const status = find("briefing-status");
  const director = find("director");
  const rulesPanel = find("rules-panel");
  const accept = find("rules-accept");
  const close = find("rules-close");
  const retry = find("briefing-retry");
  const signIn = find("briefing-login");
  const next = find("intro-next");
  const skip = find("intro-skip");
  const native = find("intro-native");
  const buttons = [next, skip, native, accept, close, retry];
  let viewer;
  let checkpoint = 0;
  let revision;
  let busy = false;
  let resume = start;
  let rulesTrigger;

  for (const [line] of dialogue) {
    const item = document.createElement("li");
    item.textContent = line;
    find("director-transcript").append(item);
  }

  function screen(title) {
    heading.textContent = title;
    director.hidden = rulesPanel.hidden = retry.hidden = signIn.hidden = true;
    status.textContent = "";
    if (!dialog.open) dialog.showModal();
    heading.focus();
  }

  function enter(destination) {
    if (viewer.mode === "native") {
      location.assign(dialog.dataset.nativeUrl);
      return;
    }
    dialog.close();
    if (destination && location.hash !== "#room") location.hash = "room";
    else if (destination)
      document.querySelector('[data-room-view="room"] h1')?.focus();
    document.dispatchEvent(new Event("kn1ghts:agency-ready"));
  }

  function showIntro() {
    const [line, focus] = dialogue[checkpoint];
    screen("Meet the director");
    find("briefing-scene").dataset.focus = focus;
    director.dataset.focus = focus;
    find("director-line").textContent = line;
    director.hidden = false;
    next.textContent =
      checkpoint === dialogue.length - 1 ? "Continue to rules" : "Next";
  }

  async function showRules(readOnly = false) {
    screen("Agency rules");
    status.textContent = "Loading the active rules…";
    const rules = await adapter.rules();
    if (
      !["number", "string"].includes(typeof rules.revision_id) ||
      typeof rules.body !== "string" ||
      !rules.body.trim()
    ) {
      throw new Error("Missing active rules");
    }
    revision = rules.revision_id;
    find("rules-body").textContent = lines(rules.body);
    accept.hidden = readOnly;
    close.hidden = !readOnly;
    rulesPanel.hidden = false;
    status.textContent = "";
  }

  function applyCheckpoint(state, fallback) {
    if (!introStates.includes(state.intro_state))
      throw new Error("Invalid introduction state");
    viewer = { ...viewer, intro_state: state.intro_state };
    checkpoint = state.checkpoint ?? fallback;
    if (
      !Number.isInteger(checkpoint) ||
      checkpoint < 0 ||
      checkpoint >= dialogue.length
    ) {
      checkpoint = 0;
    }
  }

  async function start({ enterWhenCleared = false } = {}) {
    screen("Agency briefing");
    status.textContent = "Checking your agency access…";
    viewer = verifiedViewer(await adapter.bootstrap());
    status.textContent = "";
    if (!terminal(viewer.intro_state)) {
      if (viewer.intro_state === "not_started") {
        await playBadgeEntry(find("badge-entry"), viewer);
        applyCheckpoint(await adapter.intro("advance", 0), 0);
      } else {
        applyCheckpoint(viewer, 0);
      }
      if (!terminal(viewer.intro_state)) {
        showIntro();
        return;
      }
    }
    if (viewer.rules_required) await showRules();
    else if (location.hash === "#outro" && !enterWhenCleared) dialog.close();
    else if (
      !enterWhenCleared &&
      viewer.mode === "native" &&
      ["#phone", "#phone/inbox"].includes(location.hash)
    ) {
      const phone = document.querySelector("[data-phone]");
      if (phone) {
        phone.dataset.native = "";
        const link = phone.querySelector("[data-phone-return]");
        link.href = phone.dataset.nativeUrl;
        link.textContent = "Back to challenges";
      }
      dialog.close();
    } else if (
      enterWhenCleared ||
      (viewer.mode === "native" && location.hash !== "#mode")
    )
      enter(enterWhenCleared);
    else {
      dialog.close();
      document.dispatchEvent(new Event("kn1ghts:agency-ready"));
    }
  }

  async function transition(action, target) {
    applyCheckpoint(await adapter.intro(action, target), target);
    if (!terminal(viewer.intro_state)) {
      showIntro();
      return;
    }
    viewer = verifiedViewer(await adapter.bootstrap());
    if (viewer.rules_required) await showRules();
    else enter(true);
  }

  async function acceptRules() {
    let result;
    try {
      result = await adapter.accept(revision);
    } catch (error) {
      if (error.status !== 409) throw error;
      await showRules();
      status.textContent =
        "The rules have changed. Review the current revision.";
      return;
    }
    if (result.accepted !== true)
      throw new Error("Rules acceptance was not confirmed");
    viewer = verifiedViewer(await adapter.bootstrap());
    if (viewer.rules_required) {
      await showRules();
      status.textContent =
        "The rules have changed. Review the current revision.";
      return;
    }
    enter(true);
  }

  async function run(operation, retryWith = start) {
    if (busy) return;
    busy = true;
    for (const button of buttons) button.disabled = true;
    dialog.setAttribute("aria-busy", "true");
    try {
      await operation();
    } catch (error) {
      screen("Agency briefing interrupted");
      if ([401, 403].includes(error.status)) {
        status.textContent =
          "Your session or agency access could not be verified.";
        signIn.hidden = false;
      } else {
        status.textContent =
          error.status === 429
            ? "Too many requests. Wait a moment, then retry to refresh your progress."
            : "Agency status could not be confirmed. Retry to refresh your progress.";
        resume = retryWith;
        retry.hidden = false;
      }
    } finally {
      busy = false;
      for (const button of buttons) button.disabled = false;
      dialog.setAttribute("aria-busy", "false");
    }
  }

  next.addEventListener("click", () =>
    run(() =>
      checkpoint === dialogue.length - 1
        ? transition("complete", checkpoint)
        : transition("advance", checkpoint + 1),
    ),
  );
  skip.addEventListener("click", () =>
    run(() => transition("skip", checkpoint)),
  );
  native.addEventListener("click", () =>
    run(async () => {
      await adapter.mode("native");
      await transition("skip", checkpoint);
    }),
  );
  accept.addEventListener("click", () =>
    run(acceptRules, () => start({ enterWhenCleared: true })),
  );
  close.addEventListener("click", () => dialog.close());
  retry.addEventListener("click", () => run(resume, resume));
  dialog.addEventListener("cancel", (event) => {
    if (busy || close.hidden || rulesPanel.hidden) event.preventDefault();
  });
  dialog.addEventListener("close", () => {
    if (rulesTrigger?.getClientRects().length) rulesTrigger.focus();
    rulesTrigger = undefined;
  });
  dialog.addEventListener("keydown", (event) => {
    if (
      event.defaultPrevented ||
      event.key !== "Enter" ||
      event.repeat ||
      director.hidden ||
      event.target.closest(
        "button, a, input, select, textarea, summary, [contenteditable]",
      )
    )
      return;
    event.preventDefault();
    next.click();
  });

  for (const button of document.querySelectorAll("[data-rules-open]")) {
    async function readCurrentRules() {
      viewer = verifiedViewer(await adapter.bootstrap());
      if (!terminal(viewer.intro_state)) await start();
      else await showRules(!viewer.rules_required);
    }
    button.addEventListener("click", () => {
      if (busy) return;
      rulesTrigger = button;
      void run(readCurrentRules, readCurrentRules);
    });
  }
  for (const button of document.querySelectorAll("[data-switch-native]")) {
    button.addEventListener("click", () =>
      run(async () => {
        await adapter.mode("native");
        await start({ enterWhenCleared: true });
      }),
    );
  }
  for (const button of document.querySelectorAll("[data-switch-immersive]")) {
    button.addEventListener("click", () =>
      run(async () => {
        await adapter.mode("immersive");
        await start({ enterWhenCleared: true });
      }),
    );
  }
  return run(start);
}

for (const dialog of document.querySelectorAll("[data-onboarding]")) {
  mountOnboarding(dialog);
}
