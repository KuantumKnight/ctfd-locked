import { caseRequest } from "./case-api.js";

const maxFile = 512 * 1024;
const maxRequest = 5 * 1024 * 1024;
const formats = {
  png: "image/png",
  jpg: "image/jpeg",
  jpeg: "image/jpeg",
  webp: "image/webp",
  txt: "application/octet-stream",
};

export const field = (root, name) =>
  root.querySelector('[name="' + name + '"]');
export function element(tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}

export function errorMessage(error) {
  if (error.status === 401) return "Sign in again to continue.";
  if (error.status === 403) return "This account does not have permission.";
  if (error.status === 404) return "This draft is unavailable.";
  if (error.status === 413)
    return "The request exceeds 5 MiB. Remove or replace large assets.";
  return (
    error.detail ||
    "The agency service could not confirm the request. Try again."
  );
}

export function reportValidation(root, message, details = []) {
  const status = root.querySelector("[data-author-validation]");
  const list = root.querySelector("[data-author-errors]");
  const inputs = [...root.querySelectorAll("[data-path]")];
  inputs.forEach((input) => input.removeAttribute("aria-invalid"));
  list.replaceChildren();
  for (const issue of details) {
    const line = element("li", "");
    const path = element("strong", issue.path);
    path.dataset.errorPath = "";
    line.append(path, " · " + issue.message);
    list.append(line);
    const target =
      inputs.find((input) => input.dataset.path === issue.path) ||
      inputs.find((input) => input.dataset.path.startsWith(issue.path + "."));
    target?.setAttribute("aria-invalid", "true");
  }
  list.hidden = !details.length;
  status.textContent = message;
}

async function encodeAsset(file) {
  const extension = file.name.split(".").at(-1)?.toLowerCase();
  const mediaType = Object.hasOwn(formats, extension) && formats[extension];
  if (!mediaType || !file.size || file.size > maxFile) {
    throw new Error(
      "Choose a PNG, JPEG, WebP or UTF-8 text file up to 512 KiB.",
    );
  }
  const bytes = new Uint8Array(await file.arrayBuffer());
  const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
  let content = "";
  for (let offset = 0; offset < bytes.length; offset += 8192) {
    content += String.fromCharCode(...bytes.subarray(offset, offset + 8192));
  }
  return {
    kind: extension === "txt" ? "attachment" : "illustration",
    filename: file.name,
    media_type: mediaType,
    content_base64: btoa(content),
    sha256: Array.from(hash, (byte) => byte.toString(16).padStart(2, "0")).join(
      "",
    ),
  };
}

export function mountAuthor(root) {
  const get = (name) => root.querySelector("[data-author-" + name + "]");
  const status = get("status");
  const editor = get("editor");
  const draftList = get("drafts");
  const create = get("create");
  const form = get("manifest");
  const stages = get("stages");
  const sections = get("sections");
  const conflict = get("conflict");
  const files = new WeakMap();
  const pendingFiles = new Map();
  const request = (path, options) =>
    caseRequest("author/" + path, {
      nonce: root.dataset.nonce,
      ...options,
    });
  let draft;
  let latest;
  let dirty = false;
  let busy = false;
  let granted = false;
  let conflicted = false;

  const notify = () => root.dispatchEvent(new Event("author:change"));
  const editable = () => draft && draft.state !== "submitted";

  function sync() {
    editor.setAttribute("aria-busy", String(busy));
    get("fields").disabled = busy || !editable();
    get("save").disabled =
      busy || !editable() || conflicted || pendingFiles.size > 0;
    get("validate").disabled = busy || !draft || pendingFiles.size > 0;
    get("refresh").disabled = busy;
    get("open").disabled = busy || !draftList.value;
    draftList.disabled = busy || !draftList.options.length;
    create.querySelector("button").disabled = busy;
    get("server").disabled = busy || !latest;
    get("local").disabled = busy || !latest || latest.state === "submitted";
    get("retry").disabled = busy;
    conflict.hidden = !conflicted;
    notify();
  }

  function changed() {
    dirty = true;
    reportValidation(
      root,
      "Manifest changed. Validate or save to check it again.",
    );
    sync();
  }

  function renumber() {
    const rows = [...stages.children];
    rows.forEach((row, index) => {
      const label = "Stage " + (index + 1);
      row.querySelector("[data-stage-label]").textContent =
        label + " challenge ID";
      field(row, "challenge").dataset.path =
        "stages." + index + ".challenge_id";
      const buttons = [...row.querySelectorAll("button")];
      for (const button of buttons)
        button.setAttribute(
          "aria-label",
          button.textContent + " " + label.toLowerCase(),
        );
      buttons[0].disabled = index === 0;
      buttons[1].disabled = index === rows.length - 1;
    });
    [...sections.children].forEach((section, index) => {
      const path = "sections." + index + ".";
      section.querySelector("[data-section-title]").textContent =
        "Section " + (index + 1);
      for (const key of ["heading", "body", "release"])
        field(section, key).dataset.path = path + key;
      field(section, "releaseStage").dataset.path = path + "release.stage";
      [...section.querySelectorAll("[data-asset]")].forEach(
        (asset, position) => {
          const prefix = path + "assets." + position + ".";
          asset.querySelector("[data-asset-title]").textContent =
            "Asset " + (position + 1);
          for (const key of ["label", "source", "license"])
            field(asset, key).dataset.path = prefix + key;
          field(asset, "sourceUrl").dataset.path = prefix + "source_url";
          field(asset, "file").dataset.path = prefix + "content_base64";
        },
      );
    });
    get("add-stage").disabled = rows.length >= 100;
    get("add-section").disabled = sections.childElementCount >= 30;
    const limitReached = sections.querySelectorAll("[data-asset]").length >= 6;
    sections
      .querySelectorAll("[data-add-asset]")
      .forEach((button) => (button.disabled = limitReached));
  }

  function addStage(challengeId = "") {
    const row = get("stage-template").content.firstElementChild.cloneNode(true);
    field(row, "challenge").value = challengeId;
    for (const button of row.querySelectorAll("[data-move]")) {
      button.addEventListener("click", () => {
        const sibling =
          button.dataset.move === "-1"
            ? row.previousElementSibling
            : row.nextElementSibling;
        if (!sibling) return;
        if (button.dataset.move === "-1") sibling.before(row);
        else sibling.after(row);
        renumber();
        (button.disabled ? field(row, "challenge") : button).focus();
        changed();
      });
    }
    row.querySelector("[data-remove-stage]").addEventListener("click", () => {
      row.remove();
      renumber();
      get("add-stage").focus();
      changed();
    });
    stages.append(row);
    return row;
  }

  function addAsset(section, asset = {}) {
    const row = get("asset-template").content.firstElementChild.cloneNode(true);
    const input = field(row, "file");
    const caption = row.querySelector("[data-asset-file]");
    const { label, source, license, source_url, ...file } = asset;
    if (file.filename) files.set(row, file);
    field(row, "label").value = label || "";
    field(row, "source").value = source || "";
    field(row, "license").value = license || "";
    field(row, "sourceUrl").value = source_url || "";
    caption.textContent = file.filename
      ? "Attached file · " + file.filename
      : "Choose a file to attach.";
    input.addEventListener("change", async () => {
      const selected = input.files[0];
      if (!selected) return;
      const operation = encodeAsset(selected);
      pendingFiles.set(row, operation);
      sync();
      try {
        const encoded = await operation;
        if (pendingFiles.get(row) !== operation) return;
        files.set(row, encoded);
        caption.textContent = "Attached file · " + encoded.filename;
      } catch (error) {
        if (pendingFiles.get(row) !== operation) return;
        input.value = "";
        const saved = files.get(row);
        caption.textContent =
          error.message + (saved ? " Still attached · " + saved.filename : "");
      } finally {
        if (pendingFiles.get(row) === operation) {
          pendingFiles.delete(row);
          changed();
        }
      }
    });
    row.querySelector("[data-remove-asset]").addEventListener("click", () => {
      pendingFiles.delete(row);
      row.remove();
      renumber();
      section.querySelector("[data-add-asset]").focus();
      changed();
    });
    section.querySelector("[data-assets]").append(row);
    return row;
  }

  function addSection(section = {}) {
    const row =
      get("section-template").content.firstElementChild.cloneNode(true);
    field(row, "heading").value = section.heading || "";
    field(row, "body").value = section.body || "";
    const release = field(row, "release");
    release.value = section.release?.state || "";
    field(row, "releaseStage").value = section.release?.stage || "";
    const syncRelease = () =>
      (row.querySelector("[data-release-stage]").hidden = !release.value);
    release.addEventListener("change", syncRelease);
    syncRelease();
    row.querySelector("[data-add-asset]").addEventListener("click", () => {
      const asset = addAsset(row);
      renumber();
      field(asset, "file").focus();
      changed();
    });
    row.querySelector("[data-remove-section]").addEventListener("click", () => {
      for (const asset of row.querySelectorAll("[data-asset]"))
        pendingFiles.delete(asset);
      row.remove();
      renumber();
      get("add-section").focus();
      changed();
    });
    for (const asset of section.assets || []) addAsset(row, asset);
    sections.append(row);
    return row;
  }

  const value = (container, name) => field(container, name).value.trim();
  function manifest() {
    const teaser = {
      title: value(form, "teaserTitle"),
      teaser: value(form, "teaser"),
    };
    const scene = { body: value(form, "scene"), exit: value(form, "exit") };
    return {
      title: value(form, "title"),
      public_teaser: teaser.title || teaser.teaser ? teaser : null,
      stages: [...stages.children].map((row, index) => ({
        ordinal: index + 1,
        challenge_id: field(row, "challenge").valueAsNumber,
      })),
      sections: [...sections.children].map((section) => ({
        heading: value(section, "heading"),
        body: value(section, "body"),
        ...(value(section, "release") && {
          release: {
            stage: field(section, "releaseStage").valueAsNumber,
            state: value(section, "release"),
          },
        }),
        assets: [...section.querySelectorAll("[data-asset]")].map((row) => ({
          ...files.get(row),
          label: value(row, "label"),
          source: value(row, "source"),
          license: value(row, "license"),
          ...(value(row, "sourceUrl") && {
            source_url: value(row, "sourceUrl"),
          }),
        })),
      })),
      ...(scene.body || scene.exit ? { scene } : {}),
    };
  }

  function showVersion() {
    get("heading").textContent = draft.slug;
    get("version").textContent =
      "Version " + draft.version + " · " + draft.state;
  }

  function showDraft(next) {
    draft = next;
    dirty = conflicted = false;
    latest = null;
    pendingFiles.clear();
    const content = next.manifest;
    field(form, "title").value = content?.title || "";
    field(form, "teaserTitle").value = content?.public_teaser?.title || "";
    field(form, "teaser").value = content?.public_teaser?.teaser || "";
    field(form, "scene").value = content?.scene?.body || "";
    field(form, "exit").value = content?.scene?.exit || "";
    stages.replaceChildren();
    sections.replaceChildren();
    for (const stage of content?.stages ||
      Array.from({ length: 5 }, () => ({})))
      addStage(stage.challenge_id);
    for (const section of content?.sections || [{}]) addSection(section);
    showVersion();
    renumber();
    reportValidation(
      root,
      "Validate or save the manifest to check its fields.",
    );
    editor.hidden = false;
    sync();
  }

  function setOption(item) {
    const id = String(item.id);
    const option = [...draftList.options].find((row) => row.value === id);
    const label = item.slug + " · " + item.state;
    if (option) option.textContent = label;
    else draftList.add(new Option(label, id));
    draftList.value = id;
  }

  async function list() {
    const selected = draftList.value;
    const data = await request("drafts");
    draftList.replaceChildren();
    for (const item of data.items) setOption(item);
    draftList.value = [...draftList.options].some(
      (option) => option.value === selected,
    )
      ? selected
      : draftList.options[0]?.value || "";
    granted = true;
    create.hidden = false;
    status.textContent = data.items.length ? "" : "No drafts yet.";
  }

  async function checkLatest() {
    conflicted = true;
    latest = null;
    get("retry").hidden = true;
    get("conflict-text").textContent = "Checking the current server version…";
    sync();
    try {
      latest = await request("drafts/" + draft.id);
      get("conflict-text").textContent =
        "Server version " +
        latest.version +
        " is " +
        latest.state +
        ". Load it to replace this form" +
        (latest.state === "submitted"
          ? "."
          : ", or keep your edits and review before saving again.");
    } catch (error) {
      if ([401, 403, 404].includes(error.status)) throw error;
      get("conflict-text").textContent =
        "Could not check the server version. Your edits are still here.";
      get("retry").hidden = false;
    }
  }

  async function run(action, validation = false) {
    if (busy) return;
    busy = true;
    sync();
    status.textContent = "Working…";
    try {
      status.textContent = "";
      await action();
    } catch (error) {
      if ([401, 403, 404].includes(error.status) && draft) {
        editor.hidden = true;
        form.reset();
        stages.replaceChildren();
        sections.replaceChildren();
        pendingFiles.clear();
        draft = latest = null;
        dirty = conflicted = false;
      }
      if ([401, 403].includes(error.status)) {
        draftList.replaceChildren();
        create.hidden = true;
        granted = false;
      }
      if (validation && !editor.hidden) {
        reportValidation(root, errorMessage(error), error.details);
      } else status.textContent = errorMessage(error);
    } finally {
      busy = false;
      sync();
    }
  }

  const canLeave = () =>
    (!dirty && !pendingFiles.size) ||
    window.confirm("Discard unsaved changes to this draft?");
  const bodyFor = (body) => {
    if (new TextEncoder().encode(JSON.stringify(body)).length > maxRequest) {
      throw Object.assign(new Error("Request exceeds size limit"), {
        status: 413,
      });
    }
    return body;
  };

  form.addEventListener("input", changed);
  get("add-stage").addEventListener("click", () => {
    const row = addStage();
    renumber();
    field(row, "challenge").focus();
    changed();
  });
  get("add-section").addEventListener("click", () => {
    const row = addSection();
    renumber();
    field(row, "heading").focus();
    changed();
  });
  draftList.addEventListener("change", sync);
  get("refresh").addEventListener("click", () => run(list));
  get("open").addEventListener("click", () => {
    if (!granted || !canLeave()) return;
    run(async () => {
      showDraft(await request("drafts/" + draftList.value));
      get("heading").focus();
    });
  });
  create.addEventListener("submit", (event) => {
    event.preventDefault();
    if (!granted || !canLeave()) return;
    run(async () => {
      const next = await request("drafts", {
        body: { slug: value(create, "slug") },
      });
      setOption(next);
      showDraft(next);
      create.reset();
      get("heading").focus();
    });
  });
  get("validate").addEventListener("click", () =>
    run(async () => {
      const checked = await request("validate", {
        body: bodyFor({ manifest: manifest() }),
      });
      if (checked.valid === true) reportValidation(root, "Manifest is valid.");
    }, true),
  );
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    if (get("save").disabled) return;
    run(async () => {
      try {
        const next = await request("drafts/" + draft.id, {
          method: "PATCH",
          body: bodyFor({
            expected_version: draft.version,
            manifest: manifest(),
          }),
        });
        showDraft(next);
        setOption(next);
        reportValidation(root, "Draft saved. Manifest is valid.");
      } catch (error) {
        if (error.status !== 409) throw error;
        await checkLatest();
      }
    }, true);
  });
  get("retry").addEventListener("click", () => run(checkLatest));
  get("server").addEventListener("click", () => {
    if (!latest) return;
    setOption(latest);
    showDraft(latest);
    get("heading").focus();
  });
  get("local").addEventListener("click", () => {
    if (!latest || latest.state === "submitted") return;
    draft = latest;
    latest = null;
    conflicted = false;
    dirty = true;
    setOption(draft);
    showVersion();
    sync();
    get("save").focus();
  });
  run(list);
  return {
    get draft() {
      return draft;
    },
    get busy() {
      return busy;
    },
    get canSubmit() {
      return Boolean(
        draft?.manifest &&
          draft.state === "draft" &&
          !dirty &&
          !conflicted &&
          !busy,
      );
    },
    get previewVersion() {
      return draft?.id + ":" + draft?.version;
    },
    submit: () =>
      run(async () => {
        try {
          const next = await request("drafts/" + draft.id + "/submit", {
            body: { expected_version: draft.version },
          });
          showDraft(next);
          setOption(next);
          status.textContent = "Submitted for operator review.";
        } catch (error) {
          if (error.status !== 409) throw error;
          await checkLatest();
        }
      }, true),
  };
}

for (const root of document.querySelectorAll("[data-author]"))
  mountAuthor(root);
