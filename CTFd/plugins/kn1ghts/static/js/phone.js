import { caseRequest } from "./case-api.js";

export function textElement(tag, text, className) {
  const element = document.createElement(tag);
  element.textContent = text;
  if (className) element.className = className;
  return element;
}

export function localLink(path, name) {
  if (typeof path !== "string" || !path.startsWith("/")) return null;
  try {
    const url = new URL(path, location.origin);
    if (url.origin !== location.origin) return null;
    const link = textElement("a", name);
    link.href = url.href;
    return link;
  } catch {
    return null;
  }
}

export function pagePath(endpoint, cursor) {
  const params = new URLSearchParams();
  if (cursor != null) params.set("cursor", cursor);
  return params.size ? endpoint + "?" + params : endpoint;
}

function renderTeam({ name, members }) {
  const heading = textElement("h2", name);
  const list = textElement("ol", "", "phone-roster");
  list.setAttribute("role", "list");
  for (const member of members) {
    const card = textElement("li", "", "phone-member");
    card.append(
      textElement("span", "Slot " + member.slot, "eyebrow"),
      localLink(member.link, member.name) || textElement("strong", member.name),
    );
    list.append(card);
  }
  return [
    heading,
    members.length ? list : textElement("p", "No occupied member slots."),
  ];
}

function directoryRow(team) {
  const row = document.createElement("li");
  row.append(
    textElement("strong", team.name),
    textElement(
      "span",
      (team.rank == null ? "Unranked" : "Rank " + team.rank) +
        " · " +
        team.score +
        " points",
    ),
  );
  return row;
}

function mountTeamPane(pane, directory) {
  const status = pane.querySelector("[data-phone-status]");
  const results = pane.querySelector("[data-phone-results]");
  const more = pane.querySelector("[data-phone-more]");
  const retry = pane.querySelector("[data-phone-retry]");
  const list = textElement("ul", "", "phone-directory");
  list.setAttribute("role", "list");
  let nextCursor = null;
  let failedCursor = null;
  let pending;

  async function load(cursor = null, trigger) {
    pending?.abort();
    const request = new AbortController();
    pending = request;
    status.textContent = directory ? "Loading teams…" : "Loading your team…";
    if (trigger) pane.focus();
    retry.hidden = true;
    if (more) more.hidden = true;
    results.setAttribute("aria-busy", "true");
    if (cursor == null) results.replaceChildren();
    try {
      const data = await caseRequest(
        pagePath(directory ? "teams" : "team", cursor),
        { signal: request.signal },
      );
      if (request.signal.aborted) return;
      if (directory) {
        if (cursor == null) list.replaceChildren();
        const rows = data.items.map(directoryRow);
        list.append(...rows);
        results.replaceChildren(list);
        nextCursor = data.next_cursor;
        more.hidden = nextCursor == null;
        status.textContent = list.childElementCount
          ? ""
          : "No other teams are listed.";
        if (trigger && rows.length && document.activeElement === pane) {
          rows[0].tabIndex = -1;
          rows[0].focus();
        }
      } else {
        results.replaceChildren(...renderTeam(data));
        status.textContent = "";
      }
    } catch (error) {
      if (request.signal.aborted) return;
      if (error.status === 401 || error.status === 403)
        results.replaceChildren();
      if (error.status === 401)
        status.textContent = "Sign in to use the spy phone.";
      else if (error.status === 403)
        status.textContent = error.detail || "This view is unavailable.";
      else
        status.textContent = directory
          ? "The team directory could not be loaded."
          : "Your team could not be loaded.";
      failedCursor =
        error.status === 403 || error.status === 401 ? null : cursor;
      retry.hidden = false;
    } finally {
      if (pending === request) {
        results.setAttribute("aria-busy", "false");
        pending = null;
      }
    }
  }

  more?.addEventListener("click", () => load(nextCursor, more));
  retry.addEventListener("click", () => load(failedCursor, retry));
  return load;
}

const phone = document.querySelector("[data-phone]");
if (phone) {
  const tabs = Array.from(phone.querySelectorAll('[role="tab"]'));
  const panes = tabs.map((tab) =>
    document.getElementById(tab.getAttribute("aria-controls")),
  );
  const loads = [mountTeamPane(panes[0], false), mountTeamPane(panes[1], true)];
  let active = 0;

  function refresh() {
    if (document.hidden || phone.hidden) return;
    if (loads[active]) loads[active]();
    else phone.dispatchEvent(new Event("phone:inbox"));
  }

  function focusTab(index) {
    tabs.forEach((tab, i) => (tab.tabIndex = i === index ? 0 : -1));
    tabs[index].focus();
  }

  function select(index) {
    active = index;
    tabs.forEach((item, i) => {
      item.setAttribute("aria-selected", String(i === active));
      item.tabIndex = i === active ? 0 : -1;
      panes[i].hidden = i !== active;
    });
    refresh();
  }

  tabs.forEach((tab, index) => {
    tab.addEventListener("click", () => {
      if (active !== index) select(index);
      focusTab(index);
    });
    tab.addEventListener("keydown", (event) => {
      const targets = {
        ArrowRight: (index + 1) % tabs.length,
        ArrowLeft: (index + tabs.length - 1) % tabs.length,
        Home: 0,
        End: tabs.length - 1,
      };
      if (Object.hasOwn(targets, event.key)) {
        event.preventDefault();
        focusTab(targets[event.key]);
      }
    });
  });
  new MutationObserver(refresh).observe(phone, {
    attributes: true,
    attributeFilter: ["hidden"],
  });
  document.addEventListener("visibilitychange", refresh);
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) refresh();
  });
  function openDeepLink() {
    if (location.hash === "#phone/inbox") select(2);
  }
  window.addEventListener("hashchange", openDeepLink);
  if (location.hash === "#phone/inbox") openDeepLink();
  else refresh();
}
