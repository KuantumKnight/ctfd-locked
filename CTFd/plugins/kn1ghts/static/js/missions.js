import { caseRequest } from "./case-api.js";
import { mountChallenge, stageReference } from "./challenge.js";

const releaseStates = new Set(["released", "published"]);
const sealedStates = new Set(["sealed", "scheduled"]);
const shownState = (state) =>
  releaseStates.has(state)
    ? "Released"
    : sealedStates.has(state)
      ? "Sealed"
      : state === "withdrawn"
        ? "Withdrawn"
        : null;

export function missionProjection(items) {
  if (!Array.isArray(items)) throw new Error("Invalid case index");
  const missions = new Map();
  for (const { slug, title, teaser, state } of items) {
    const label = shownState(state);
    if (
      typeof slug !== "string" ||
      !/^[a-z0-9][a-z0-9_-]*$/i.test(slug) ||
      !label
    )
      continue;
    missions.set(slug, {
      label,
      title:
        label !== "Withdrawn" && typeof title === "string" && title.trim()
          ? title
          : "Confidential dossier",
      teaser: label !== "Withdrawn" && typeof teaser === "string" ? teaser : "",
    });
  }
  return missions;
}

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function readRoute() {
  const match =
    /^#missions(?:\/([a-z0-9][a-z0-9_-]*)(?:\/stage\/([a-z0-9][a-z0-9_-]*))?)?$/i.exec(
      location.hash,
    );
  return match ? { slug: match[1], ref: match[2] } : null;
}

function assetUrl(asset) {
  if (typeof asset?.url !== "string" || typeof asset.label !== "string")
    return null;
  let url;
  try {
    url = new URL(asset.url, location.origin);
  } catch {
    return null;
  }
  if (
    url.origin !== location.origin ||
    url.username ||
    url.password ||
    !/^\/api\/v1\/kn1ghts\/assets\/[a-z0-9_-]+$/i.test(url.pathname)
  )
    return null;
  return url.href;
}

function sectionAssets(section, assets) {
  const files = element("ul", "", "case-section-assets");
  for (const id of Array.isArray(section.asset_ids) ? section.asset_ids : []) {
    const asset = assets.get(id);
    const href = assetUrl(asset);
    if (!href) continue;
    const item = element("li");
    if (asset.kind === "attachment") {
      const link = element("a", asset.label);
      link.href = href;
      item.append(link);
    } else if (asset.kind === "illustration") {
      const figure = element("figure", "", "case-illustration");
      const image = element("img");
      image.alt = "";
      image.loading = "lazy";
      image.decoding = "async";
      image.addEventListener(
        "error",
        () => image.replaceWith(element("p", "Illustration unavailable.")),
        { once: true },
      );
      image.src = href;
      figure.append(image, element("figcaption", asset.label));
      item.append(figure);
    }
    if (item.childElementCount) files.append(item);
  }
  return files;
}

function dossierContent(data, openStage) {
  if (!Array.isArray(data.sections) || !Array.isArray(data.stages)) {
    throw new Error("Invalid dossier");
  }
  const content = document.createDocumentFragment();
  const assets = new Map(
    (Array.isArray(data.assets) ? data.assets : []).map((asset) => [
      asset.id,
      asset,
    ]),
  );
  for (const section of data.sections) {
    if (typeof section.heading !== "string" || typeof section.body !== "string")
      continue;
    const block = element("section", "", "case-section");
    block.append(element("h3", section.heading));
    for (const paragraph of section.body.split(/\r?\n\s*\r?\n/)) {
      if (paragraph.trim()) block.append(element("p", paragraph));
    }
    const files = sectionAssets(section, assets);
    if (files.childElementCount) block.append(files);
    content.append(block);
  }
  const stages = element("section", "", "case-section");
  const list = element("ul", "", "case-stage-list");
  const labels = new Map([
    ["open", "Available"],
    ["available", "Available"],
    ["eligible", "Available"],
    ["released", "Available"],
    ["solved", "Completed"],
    ["completed", "Completed"],
  ]);
  let locked = false;
  let completed = 0;
  for (const stage of data.stages) {
    const text = labels.get(stage.state);
    if (text && Number.isSafeInteger(stage.ordinal) && stage.ordinal > 0) {
      const label = "Stage " + stage.ordinal + " · " + text;
      const item = element("li");
      item.dataset.state = text.toLowerCase();
      if (text === "Completed") completed++;
      const ref = stageReference(stage);
      if (ref) {
        const trigger = element("button", label, "case-stage-button");
        trigger.type = "button";
        trigger.dataset.stageRef = ref;
        trigger.addEventListener("click", () => void openStage(stage));
        item.append(trigger);
      } else item.textContent = label;
      list.append(item);
    } else {
      locked = true;
    }
  }
  if (locked) {
    const entry = element("li", "Additional stage locked");
    entry.dataset.state = "locked";
    list.append(entry);
  }
  if (list.childElementCount) {
    stages.append(
      element("h3", "Case stages"),
      element(
        "p",
        completed === 1
          ? "1 stage completed."
          : completed + " stages completed.",
        "case-progress",
      ),
      list,
    );
    content.append(stages);
  }
  if (!content.childElementCount)
    content.append(element("p", "No case sections are available."));
  return content;
}

function dossierState(data) {
  return data.stages.length &&
    data.stages.every(({ state }) => ["solved", "completed"].includes(state))
    ? "Completed"
    : "Released";
}

export function mountDossier(root) {
  const select = (name) => root.querySelector("[data-" + name + "]");
  const status = select("case-status");
  const folders = select("case-folders");
  const paper = select("case-paper");
  const title = select("case-title");
  const caseState = select("case-state");
  const content = select("case-content");
  const layout = select("case-layout");
  const refresh = select("refresh-cases");
  const signIn = select("case-sign-in");
  const team = select("case-team");
  let active;
  let activeSlug = null;
  let activeRef;

  function markCase(label) {
    caseState.textContent = label;
    paper.dataset.caseState = label.toLowerCase();
  }

  function openStage(stage) {
    const ref = stageReference(stage);
    if (!activeSlug || !ref) return;
    const hash = "#missions/" + activeSlug + "/stage/" + ref;
    if (location.hash === hash) void challenge.show(stage);
    else location.hash = hash;
  }
  const challenge = mountChallenge(select("challenge-panel"), {
    async refreshProgress() {
      if (!activeSlug || !active) throw new Error("No active case");
      const request = active;
      const projected = await caseRequest(
        "missions/" + encodeURIComponent(activeSlug),
        {
          signal: request.signal,
        },
      );
      if (request.signal.aborted || active !== request)
        throw new Error("Case changed");
      if (!releaseStates.has(projected.state)) {
        void load();
        throw new Error("Case unavailable");
      }
      content.replaceChildren(dossierContent(projected, openStage));
      markCase(dossierState(projected));
      document.dispatchEvent(new Event("kn1ghts:progress"));
      return projected;
    },
    restoreStage(ref) {
      if (activeSlug && activeRef === ref)
        location.hash = "missions/" + activeSlug;
      else focusStage(ref);
    },
    invalidateCase: () => void load(),
  });

  function focusStage(ref) {
    const trigger = [...content.querySelectorAll("[data-stage-ref]")].find(
      (button) => button.dataset.stageRef === ref,
    );
    (trigger || title).focus();
  }

  function retire() {
    challenge.clear();
    active?.abort();
    active = undefined;
    title.textContent = "";
    caseState.textContent = "";
    content.replaceChildren();
    folders.replaceChildren();
    paper.hidden = true;
    layout.setAttribute("aria-busy", "false");
  }

  async function load({
    moveFocus = false,
    restoreSlug = null,
    restoreRef,
  } = {}) {
    const route = readRoute();
    retire();
    if (!route) return;
    const { slug, ref } = route;
    const request = new AbortController();
    active = request;
    const options = { signal: request.signal };
    layout.setAttribute("aria-busy", "true");
    status.textContent = "Loading case files…";
    refresh.disabled = true;
    signIn.hidden = team.hidden = true;
    try {
      const { items } = await caseRequest("missions", options);
      if (active !== request) return;
      const missions = missionProjection(items);
      let restore;
      for (const [key, mission] of missions) {
        const item = element("li");
        const link = element("a", "", "case-folder");
        link.href = "#missions/" + key;
        if (slug === key) link.setAttribute("aria-current", "page");
        link.append(
          element("span", mission.label, "case-stamp"),
          element("strong", mission.title),
        );
        if (mission.teaser) link.append(element("span", mission.teaser));
        item.append(link);
        folders.append(item);
        if (key === restoreSlug) restore = link;
      }
      status.textContent = missions.size ? "" : "No case files are available.";
      if (!slug) {
        restore?.focus();
        return;
      }
      const mission = missions.get(slug);
      if (!mission) {
        status.textContent = "This case file is unavailable.";
        return;
      }
      let detail;
      let label = mission.label;
      let requestedStage;
      if (mission.label === "Released") {
        const projected = await caseRequest(
          "missions/" + encodeURIComponent(slug),
          options,
        );
        if (active !== request) return;
        if (projected.state && !releaseStates.has(projected.state)) {
          status.textContent = "This case file is unavailable.";
          return;
        }
        detail = dossierContent(projected, openStage);
        label = dossierState(projected);
        if (ref)
          requestedStage = projected.stages.find(
            (stage) =>
              [
                "available",
                "solved",
                "completed",
                "open",
                "eligible",
                "released",
              ].includes(stage.state) && stageReference(stage) === ref,
          );
      } else {
        detail = element(
          "p",
          mission.label === "Withdrawn"
            ? "This file has been withdrawn."
            : mission.teaser || "This case file is sealed.",
        );
      }
      title.textContent = mission.title;
      markCase(label);
      content.replaceChildren(detail);
      paper.hidden = false;
      if (ref && !requestedStage)
        status.textContent = "This stage is unavailable.";
      if (requestedStage) void challenge.show(requestedStage);
      else if (restoreRef) focusStage(restoreRef);
      else if (moveFocus) title.focus();
    } catch (error) {
      if (request.signal.aborted || active !== request) return;
      if (error.status === 401 || error.status === 403)
        folders.replaceChildren();
      signIn.hidden = error.status !== 401;
      team.hidden = error.code !== "team_required";
      status.textContent =
        error.status === 401
          ? "Sign in to open your case files."
          : error.code === "rules_required"
            ? "Accept the active event rules to open your case files."
            : error.code === "team_required"
              ? "Join or create an eligible team to open your case files."
              : error.status === 403 || error.status === 404
                ? "This case file is unavailable."
                : error.status === 429
                  ? "Too many requests. Wait a moment and refresh."
                  : "Case files could not be loaded. Refresh to try again.";
    } finally {
      if (active === request) {
        layout.setAttribute("aria-busy", "false");
        refresh.disabled = false;
      }
    }
  }

  function route() {
    const previousSlug = activeSlug;
    const previousRef = activeRef;
    const next = readRoute();
    activeSlug = next?.slug ?? null;
    activeRef = next?.ref;
    if (next) {
      void load({
        moveFocus: Boolean(next.slug),
        restoreSlug: previousSlug,
        restoreRef:
          previousSlug === next.slug && !next.ref ? previousRef : undefined,
      });
    } else retire();
  }

  refresh.addEventListener("click", () => void load());
  window.addEventListener("hashchange", route);
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) route();
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) retire();
    else if (location.hash.startsWith("#missions")) void load();
  });
  route();
}

for (const desk of document.querySelectorAll("[data-case-desk]"))
  mountDossier(desk);
