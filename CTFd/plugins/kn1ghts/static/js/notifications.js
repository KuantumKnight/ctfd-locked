import { caseRequest } from "./case-api.js";
import { localLink, pagePath, textElement } from "./phone.js";

const ist = new Intl.DateTimeFormat("en-IN", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "Asia/Kolkata",
});
const severities = { info: "Info", warning: "Warning", critical: "Critical" };

export function formatIST(date) {
  return ist.format(new Date(date)) + " IST";
}

export function renderUnread(badges, count) {
  for (const badge of badges) {
    badge.hidden = !(count > 0);
    badge.textContent = count > 0 ? String(count) : "";
    if (count > 0) badge.setAttribute("aria-label", count + " unread");
    else badge.removeAttribute("aria-label");
  }
}

function denied(error) {
  return error.status === 401 || error.status === 403;
}

function messageRow(item, acknowledge) {
  const row = textElement("li", "", "phone-message");
  row.dataset.key = item.id + ":" + item.revision;
  row.dataset.severity = item.severity;
  row.toggleAttribute("data-unread", !item.read);
  const meta = textElement("p", "", "phone-message-meta");
  const published = textElement("time", formatIST(item.published_at));
  published.dateTime = item.published_at;
  meta.append(
    textElement("strong", severities[item.severity]),
    textElement("span", item.read ? "Read" : "Unread"),
    published,
  );
  row.append(
    meta,
    textElement("h2", item.title),
    textElement("p", item.body, "phone-message-body"),
  );
  const actions = textElement("div", "", "phone-message-actions");
  const link = localLink(item.link, "Open linked page");
  if (link) {
    link.className = "action";
    actions.append(link);
  }
  if (!item.read) {
    const button = textElement("button", "Mark as read", "action");
    button.type = "button";
    button.addEventListener("click", () => acknowledge(item, button));
    actions.append(button);
  }
  if (actions.childElementCount) row.append(actions);
  return row;
}

export function watchAnnouncements(refresh) {
  let timer;
  let delay = 30000;
  let version = 0;
  async function run() {
    clearTimeout(timer);
    const current = ++version;
    if (document.hidden) return;
    const success = await refresh();
    if (current !== version) return;
    delay = success ? 30000 : Math.min(delay * 2, 120000);
    timer = setTimeout(run, delay);
  }
  document.addEventListener("visibilitychange", run);
  window.addEventListener("online", run);
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) run();
  });
  return run;
}

function mountInbox(phone) {
  const pane = phone.querySelector("#phone-inbox");
  const results = pane.querySelector("[data-phone-results]");
  const status = pane.querySelector("[data-phone-status]");
  const more = pane.querySelector("[data-phone-more]");
  const retry = pane.querySelector("[data-phone-retry]");
  const badges = document.querySelectorAll("[data-phone-badge]");
  const shell = phone.closest("[data-room-shell]");
  const list = textElement("ol", "", "phone-inbox");
  list.setAttribute("role", "list");
  results.append(list);
  let items = [];
  let nextCursor = null;
  let depth = 1;
  let busy = false;
  let queued = false;
  let shown = false;
  let retryAppend = false;
  let retryRead;
  let signature;
  const open = () => !phone.hidden && !pane.hidden;

  function update(data) {
    renderUnread(badges, data.unread_count);
  }

  function render() {
    const next = JSON.stringify(items);
    if (signature !== next) {
      const focus = document.activeElement;
      const focusedRow =
        list.contains(focus) && focus.closest(".phone-message");
      const rows = items.map((item) => messageRow(item, acknowledge));
      list.replaceChildren(...rows);
      if (focusedRow) {
        const row = rows.find(
          (item) => item.dataset.key === focusedRow.dataset.key,
        );
        const control = row?.querySelector(focus.tagName);
        if (row) row.tabIndex = -1;
        (control || row || pane).focus();
      }
      signature = next;
    }
    more.hidden = nextCursor == null;
    shown = true;
  }

  function clear() {
    items = [];
    nextCursor = null;
    depth = 1;
    retryRead = null;
    render();
    shown = false;
    renderUnread(badges, 0);
  }

  function finish() {
    busy = false;
    results.setAttribute("aria-busy", "false");
    more.disabled = retry.disabled = false;
    if (queued) {
      queued = false;
      queueMicrotask(watch);
    }
  }

  async function refresh({ append = false, manual = false } = {}) {
    if (shell.hidden) return true;
    if (busy) {
      queued = true;
      return true;
    }
    const full = open();
    busy = true;
    if (full) {
      more.disabled = retry.disabled = true;
      results.setAttribute("aria-busy", "true");
      if (!shown) status.textContent = "Loading messages…";
    }
    try {
      let cursor = append ? nextCursor : null;
      const refreshed = append ? [...items] : [];
      let data;
      if (full) {
        const pages = append ? 1 : depth;
        for (let page = 0; page < pages; page++) {
          data = await caseRequest(pagePath("announcements", cursor));
          refreshed.push(...data.items);
          cursor = data.next_cursor;
          if (cursor == null) break;
        }
        items = Array.from(
          new Map(refreshed.map((item) => [item.id, item])).values(),
        );
        if (append) depth++;
        nextCursor = cursor;
        render();
        if (!retryRead) {
          status.textContent = items.length ? "" : "No agency messages.";
          retry.hidden = true;
        }
        if (
          manual &&
          document.activeElement === pane &&
          items.length &&
          append
        ) {
          const row =
            list.children[Math.max(0, items.length - data.items.length)];
          row.tabIndex = -1;
          row.focus();
        }
      } else {
        data = await caseRequest("announcements?limit=1");
      }
      update(data);
      return true;
    } catch (error) {
      if (denied(error)) clear();
      if (full) {
        if (error.status === 401)
          status.textContent = "Sign in to view agency messages.";
        else
          status.textContent =
            error.detail || "Agency messages could not be refreshed.";
        retryAppend = append && !denied(error);
        retry.hidden = false;
      }
      return false;
    } finally {
      finish();
    }
  }

  async function acknowledge(item, button) {
    if (busy) {
      retryRead = item;
      status.textContent =
        "The inbox is refreshing. Retry marking this message as read.";
      retry.hidden = false;
      return;
    }
    busy = true;
    if (button) {
      const row = button.closest(".phone-message");
      if (document.activeElement === button) {
        row.tabIndex = -1;
        row.focus();
      }
      button.disabled = true;
    }
    more.disabled = retry.disabled = true;
    retryRead = null;
    retry.hidden = true;
    status.textContent = "";
    try {
      const data = await caseRequest("announcements/" + item.id + "/read", {
        nonce: phone.dataset.nonce,
        body: { revision: item.revision },
      });
      if (data.read !== true) throw new Error("Read confirmation was missing");
      items = items.map((message) =>
        message === item ||
        (message.id === item.id && message.revision === item.revision)
          ? { ...message, read: true }
          : message,
      );
      render();
      update(data);
      status.textContent = "Message marked as read.";
    } catch (error) {
      if (denied(error)) clear();
      if (error.status === 404) {
        items = items.filter(
          (message) =>
            message.id !== item.id || message.revision !== item.revision,
        );
        render();
        status.textContent =
          "This message has changed or is no longer available.";
        queued = true;
      } else {
        status.textContent =
          error.detail || "The read acknowledgement could not be confirmed.";
        retryRead = denied(error) ? null : item;
        retryAppend = false;
        retry.hidden = false;
      }
    } finally {
      if (button) button.disabled = false;
      finish();
    }
  }

  const watch = watchAnnouncements(refresh);
  retry.addEventListener("click", () => {
    pane.focus();
    if (retryRead) acknowledge(retryRead);
    else refresh({ append: retryAppend, manual: true });
  });
  more.addEventListener("click", () => {
    pane.focus();
    refresh({ append: true, manual: true });
  });
  phone.addEventListener("phone:inbox", watch);
  new MutationObserver(() => {
    if (!shell.hidden) watch();
  }).observe(shell, { attributes: true, attributeFilter: ["hidden"] });
  watch();
}

const phone = document.querySelector("[data-phone]");
if (phone) mountInbox(phone);
