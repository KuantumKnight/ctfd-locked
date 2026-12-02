import { caseRequest } from "./case-api.js";
import { formatIST } from "./notifications.js";

const allowedLink =
  /^(?:\/challenges|\/teams|\/kn1ghts\/#missions\/[a-z0-9]+(?:-[a-z0-9]+)*)$/;

function timestamp(input) {
  return input.value ? new Date(input.value + "+05:30").toISOString() : null;
}

function mountAnnouncements(consolePanel) {
  const find = (name) =>
    consolePanel.querySelector("[data-announcement-" + name + "]");
  const form = find("form");
  const status = find("status");
  const preview = find("preview");
  const confirm = find("confirm");
  const edit = find("edit");
  const result = find("result");
  const fields = form.elements;
  const nonce = consolePanel.closest("[data-wave-console]").dataset.nonce;
  let command;

  function syncFields() {
    const targeted = fields.audience.value === "team";
    find("team").hidden = fields.team_id.disabled = !targeted;
    fields.team_id.required = targeted;
    const scheduled = fields.timing.value === "scheduled";
    find("schedule").hidden = fields.published_at.disabled = !scheduled;
    fields.published_at.required = scheduled;
  }

  function showDraft() {
    preview.hidden = result.hidden = true;
    form.hidden = false;
    fields.title.focus();
  }

  function review(rows) {
    const metadata = find("preview-meta");
    metadata.replaceChildren();
    for (const [label, value] of rows) {
      const group = document.createElement("div");
      const term = document.createElement("dt");
      const detail = document.createElement("dd");
      term.textContent = label;
      detail.textContent = value;
      group.append(term, detail);
      metadata.append(group);
    }
  }

  fields.audience.addEventListener("change", syncFields);
  fields.timing.addEventListener("change", syncFields);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const title = fields.title.value.trim();
    const body = fields.body.value.trim();
    const link = fields.link.value.trim();
    const scheduled = fields.timing.value === "scheduled";
    const published = scheduled ? timestamp(fields.published_at) : null;
    const expires = timestamp(fields.expires_at);
    function invalid(input, message) {
      status.textContent = message;
      input.focus();
    }
    if (!title) return invalid(fields.title, "Enter an announcement title.");
    if (!body) return invalid(fields.body, "Enter an announcement message.");
    if (link && !allowedLink.test(link))
      return invalid(fields.link, "Enter an approved local link.");
    if (published && Date.parse(published) <= Date.now()) {
      return invalid(fields.published_at, "Choose a future publication time.");
    }
    if (
      expires &&
      Date.parse(expires) <= (published ? Date.parse(published) : Date.now())
    ) {
      return invalid(fields.expires_at, "Expiration must follow publication.");
    }
    const audience = fields.audience.value;
    command = {
      command_key: crypto.randomUUID(),
      title,
      body,
      severity: fields.severity.value,
      audience,
      ...(audience === "team" && { team_id: fields.team_id.valueAsNumber }),
      ...(published && { published_at: published }),
      ...(expires && { expires_at: expires }),
      ...(link && { link }),
    };
    review([
      [
        "Audience",
        audience === "team"
          ? "Team " + command.team_id
          : "All eligible participants",
      ],
      ["Severity", fields.severity.selectedOptions[0].textContent],
      ["Publication", published ? formatIST(published) : "Immediately"],
      ["Expiration", expires ? formatIST(expires) : "None"],
      ...(link ? [["Link", link]] : []),
    ]);
    find("preview-title").textContent = title;
    find("preview-body").textContent = body;
    status.textContent = "";
    confirm.textContent = published
      ? "Confirm schedule"
      : "Confirm publication";
    confirm.hidden = false;
    edit.disabled = false;
    form.hidden = true;
    preview.hidden = false;
    preview.querySelector("h3").focus();
  });

  edit.addEventListener("click", () => {
    command = null;
    status.textContent = "";
    showDraft();
  });

  confirm.addEventListener("click", async () => {
    if (!command || confirm.disabled) return;
    confirm.disabled = edit.disabled = true;
    preview.setAttribute("aria-busy", "true");
    status.textContent = "Waiting for publication confirmation…";
    try {
      const data = await caseRequest("staff/announcements", {
        body: command,
        nonce,
      });
      if (
        !Number.isInteger(data.id) ||
        !Number.isInteger(data.revision) ||
        !["published", "scheduled", "expired"].includes(data.state)
      ) {
        throw new Error("Publication confirmation was incomplete");
      }
      const state = {
        published: "Published",
        scheduled: "Scheduled",
        expired: "Expired",
      }[data.state];
      find("result-text").textContent =
        state +
        " · Announcement " +
        data.id +
        " · Revision " +
        data.revision +
        " · " +
        formatIST(data.published_at) +
        (data.expires_at ? " · Expires " + formatIST(data.expires_at) : "");
      command = null;
      status.textContent = "";
      preview.hidden = true;
      result.hidden = false;
      result.querySelector("h3").focus();
    } catch (error) {
      const rejected = [400, 401, 403, 404, 409, 422].includes(error.status);
      status.textContent =
        error.detail ||
        (rejected
          ? "The server rejected this publication."
          : "Publication could not be confirmed. Retry the same request to check its result.");
      if (rejected) {
        confirm.hidden = true;
        edit.disabled = false;
        edit.focus();
      } else {
        confirm.textContent = "Retry publication";
      }
    } finally {
      confirm.disabled = false;
      if (!confirm.hidden && !preview.hidden) confirm.focus();
      preview.setAttribute("aria-busy", "false");
    }
  });

  find("new").addEventListener("click", () => {
    form.reset();
    syncFields();
    showDraft();
  });
  syncFields();
}

const consolePanel = document.querySelector("[data-announcement-console]");
if (consolePanel) mountAnnouncements(consolePanel);
