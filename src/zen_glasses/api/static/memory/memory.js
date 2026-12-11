import { request } from "../js/api.js";

const timeFormat = new Intl.DateTimeFormat("en-GB", {
  hour: "2-digit", minute: "2-digit", hourCycle: "h23",
});
const dateFormat = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short" });
const countLabels = {
  entities: ["item or person", "items and people"],
  fingerprints: ["fingerprint", "fingerprints"],
  sightings: ["sighting", "sightings"],
  reminders: ["reminder", "reminders"],
  files: ["saved picture", "saved pictures"],
  other_sightings_without_picture: ["other sighting without a picture", "other sightings without pictures"],
  sessions: ["capture session", "capture sessions"],
};
const personNotice = "They may still be visible in pictures where the app did not recognise them. " +
  "Snapshots are deleted at the first brain start after 7 days. " +
  "Teaching close-ups are kept until their item is forgotten.";
const itemNotice = "Other pictures may still show it. Its name may stay inside other names and reminder text.";
const reportKey = "zen.memory.forgetReport";

export function lastSeenText(value, now = new Date()) {
  if (!value) return "Not seen yet";
  const seen = new Date(value);
  if (Number.isNaN(seen.getTime())) return "Not seen yet";
  const day = seen.toDateString() === now.toDateString() ? "today" : `${dateFormat.format(seen)},`;
  return `Last seen ${day} ${timeFormat.format(seen)}`;
}

export function isYes(value) {
  return value.trim().toLowerCase() === "yes";
}

function counted(count, singular, plural) {
  return `${count} ${count === 1 ? singular : plural}`;
}

function describeCounts(counts) {
  return Object.entries(countLabels)
    .filter(([key]) => counts[key] > 0)
    .map(([key, labels]) => counted(counts[key], ...labels));
}

function reportText(report, entity) {
  const { other_sightings_without_picture: affected, ...deleted } = report.counts;
  const counts = describeCounts({ ...deleted, files: report.files.deleted });
  const summary = counts.length ? ` Deleted ${counts.join(", ")}.` : " Nothing needed deleting.";
  const changed = affected
    ? ` ${counted(affected, "other sighting lost its picture", "other sightings lost their pictures")}.`
    : "";
  const missing = report.files.missing
    ? ` ${counted(report.files.missing, "file was", "files were")} already missing.`
    : "";
  return `Forgot ${entity?.name ?? "everything"}.${summary}${changed}${missing} ` +
    `${counted(report.files.left, "file", "files")} left.` +
    (report.status === "files_left" ? " The brain will retry file cleanup at its next start." : "") +
    (report.notice ? ` ${report.notice}` : entity ? ` ${entity.kind === "person" ? personNotice : itemNotice}` : "");
}

const find = (hook, root = document) => root.querySelector(`[data-${hook}]`);
const template = (id) => document.getElementById(id).content.firstElementChild.cloneNode(true);
const getJson = async (path) => (await request(path)).json();

async function showSnapshot(card, url, name) {
  const image = find("snapshot", card);
  let objectUrl;
  try {
    const response = await request(url);
    const picture = await response.blob();
    if (!card.isConnected) return;
    objectUrl = URL.createObjectURL(picture);
    image.alt = `Last time the glasses saw ${name}`;
    image.loading = "eager";
    image.src = objectUrl;
    await image.decode();
    image.hidden = false;
    find("snapshot-empty", card).hidden = true;
  } catch {
    image.removeAttribute("src");
    // If a picture was removed or cannot be read, keep the placeholder.
  } finally {
    if (objectUrl) URL.revokeObjectURL(objectUrl);
  }
}

function startMemoryPage() {
  const form = find("reminder-form");
  const select = find("reminder-for", form);
  const addReminder = form.querySelector('button[type="submit"]');
  const allButton = find("forget-all");
  const status = find("status");
  let entities = [];
  let reminders = [];
  let adding = false;

  function showStatus(message) {
    status.textContent = message;
    status.hidden = !message;
  }

  function showReminderError(message) {
    const error = find("reminder-error", form);
    error.textContent = message;
    error.hidden = !message;
  }

  function renderEntities() {
    for (const [kind, listName, singular, plural] of [
      ["item", "items", "item", "items"],
      ["person", "people", "person", "people"],
    ]) {
      const list = find(listName);
      const rows = entities.filter((entity) => entity.kind === kind);
      list.replaceChildren();
      for (const entity of rows) {
        const card = template(`mm-${kind}`);
        card.dataset.entity = entity.id;
        find("name", card).textContent = entity.name;
        find("last-seen", card).textContent = lastSeenText(entity.last_seen?.seen_at);
        find("forget", card).addEventListener("click", () => openForget(entity));
        if (kind === "item") {
          find("kind", card).textContent = entity.item_kind ?? "";
        } else {
          const initial = find("initial", card);
          initial.dataset.initial = initial.textContent = [...entity.name][0] ?? "";
        }
        list.append(card);
        if (kind === "item" && entity.last_seen?.snapshot_url) {
          void showSnapshot(card, entity.last_seen.snapshot_url, entity.name);
        }
      }
      find(`${kind}-count`).textContent = counted(rows.length, singular, plural);
      find(`${listName}-empty`).hidden = rows.length > 0;
    }

    const selected = select.value;
    const options = entities.map((entity) => {
      const option = document.createElement("option");
      option.value = String(entity.id);
      option.textContent = entity.name;
      return option;
    });
    select.replaceChildren(...options);
    if (options.some((option) => option.value === selected)) select.value = selected;
    select.disabled = options.length === 0;
    addReminder.disabled = select.disabled || adding;
  }

  function renderReminders() {
    const names = new Map(entities.map((entity) => [entity.id, entity.name]));
    const rows = reminders.map((reminder) => {
      const row = template("mm-reminder");
      row.dataset.reminder = reminder.id;
      find("reminder-text", row).textContent = reminder.text;
      find("reminder-entity", row).textContent = names.get(reminder.entity_id) ?? "Item or person";
      find("reminder-repeat", row).textContent = reminder.repeat ? "every time" : "once";
      find("reminder-delete", row).addEventListener("click", (event) => {
        void deleteReminder(reminder.id, event.currentTarget);
      });
      return row;
    });
    find("reminders").replaceChildren(...rows);
    find("reminders-empty").hidden = rows.length > 0;
  }

  async function loadMemory() {
    ({ entities } = await getJson("/api/entities"));
    renderEntities();
    ({ reminders } = await getJson("/api/reminders"));
    renderReminders();
  }

  async function deleteReminder(id, button) {
    showStatus("");
    showReminderError("");
    button.disabled = true;
    try {
      await request(`/api/reminders/${id}`, { method: "DELETE" });
      reminders = reminders.filter((reminder) => reminder.id !== id);
      renderReminders();
    } catch (error) {
      showReminderError(error.message);
    } finally {
      button.disabled = false;
    }
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (adding || !select.value) return;
    showStatus("");
    showReminderError("");
    adding = true;
    addReminder.disabled = true;
    const { text, repeat } = form.elements;
    try {
      const response = await request("/api/reminders", {
        method: "POST",
        json: { entity_id: Number(select.value), text: text.value, repeat: repeat.checked },
      });
      reminders.push(await response.json());
      renderReminders();
      text.value = "";
      repeat.checked = false;
    } catch (error) {
      showReminderError(error.message);
    } finally {
      adding = false;
      addReminder.disabled = select.disabled;
    }
  });

  async function finishForget(report, entity) {
    const message = reportText(report, entity);
    if (entity) {
      entities = entities.filter((row) => row.id !== entity.id);
      if (entity.kind === "person") {
        // Other items' pictures may also have been deleted. Read their latest URLs again.
        entities = entities.map((row) => row.last_seen
          ? { ...row, last_seen: { seen_at: row.last_seen.seen_at } }
          : row);
      }
      reminders = reminders.filter((row) => row.entity_id !== entity.id);
    } else {
      entities = [];
      reminders = [];
    }
    renderEntities();
    renderReminders();
    showStatus(message);
    if (!entity) {
      try {
        sessionStorage.setItem(reportKey, message);
        window.location.reload();
        return;
      } catch {
        // Refresh the lists in place if the browser cannot carry the report across a reload.
      }
    }
    try {
      await loadMemory();
    } catch (error) {
      showStatus(`${message} Could not refresh memory. ${error.message}`);
    }
  }

  function wireForget(dialog, input = null) {
    const dialogForm = dialog.querySelector("form");
    const confirm = find(input ? "forget-all-confirm" : "forget-confirm", dialog);
    const counts = find("forget-counts", dialog);
    const remains = find("forget-remains", dialog);
    let target;

    remains.setAttribute("aria-live", "polite");
    function updateConfirm() {
      confirm.disabled = !target?.ready || target.saving || Boolean(input && !isYes(input.value));
    }

    input?.addEventListener("input", updateConfirm);
    input?.addEventListener("keydown", (event) => {
      if (event.key !== "Enter") return;
      event.preventDefault();
      if (!confirm.disabled) dialogForm.requestSubmit(confirm);
    });
    dialog.addEventListener("cancel", (event) => {
      if (target?.saving) event.preventDefault();
    });

    dialogForm.addEventListener("submit", async (event) => {
      if (event.submitter !== confirm && !target?.saving) return;
      event.preventDefault();
      if (event.submitter !== confirm || confirm.disabled) return;
      target.saving = true;
      updateConfirm();
      try {
        const response = await request(`${target.path}?confirm=true`, { method: target.method });
        await finishForget(await response.json(), target.entity);
        dialog.close();
      } catch (error) {
        remains.textContent = [target.notice, error.message].filter(Boolean).join(" ");
        remains.hidden = false;
      } finally {
        target.saving = false;
        updateConfirm();
      }
    });

    return async (entity = null) => {
      showStatus("");
      showReminderError("");
      const current = {
        entity,
        path: entity ? `/api/entities/${entity.id}` : "/api/admin/forget-everything",
        method: entity ? "DELETE" : "POST",
        ready: false,
        saving: false,
        notice: "",
      };
      target = current;
      if (input) {
        input.value = "";
      } else {
        find("forget-name", dialog).textContent = entity.name;
        find("forget-what", dialog).textContent = entity.kind === "item"
          ? "Its fingerprints, sightings, reminders and saved pictures are deleted."
          : "Their fingerprints, sightings, reminders and every picture where the app recognised them are deleted.";
      }
      counts.replaceChildren();
      counts.hidden = true;
      remains.hidden = false;
      remains.textContent = "Checking what will be deleted…";
      updateConfirm();
      dialog.showModal();

      try {
        await request(current.path, { method: current.method });
        if (target === current && dialog.open) remains.textContent = "The brain did not send a deletion preview.";
      } catch (error) {
        if (target !== current || !dialog.open) return;
        if (error.code !== "CONFIRMATION_REQUIRED" || !error.details?.counts) {
          remains.textContent = error.message;
          return;
        }
        for (const description of describeCounts(error.details.counts)) {
          const row = document.createElement("li");
          row.textContent = description;
          counts.append(row);
        }
        counts.hidden = counts.childElementCount === 0;
        current.notice = error.details.notice ??
          (entity ? (entity.kind === "person" ? personNotice : itemNotice) : "");
        remains.textContent = current.notice;
        remains.hidden = !current.notice;
        current.ready = true;
        updateConfirm();
      }
    };
  }

  const forget = find("forget-dialog");
  const forgetAll = find("forget-all-dialog");
  const yesInput = find("forget-all-input", forgetAll);
  yesInput.labels[0].before(
    find("forget-counts", forget).cloneNode(false), find("forget-remains", forget).cloneNode(false),
  );
  const openForget = wireForget(forget);
  const openForgetAll = wireForget(forgetAll, yesInput);
  addReminder.disabled = true;
  allButton.addEventListener("click", () => openForgetAll());

  try {
    const report = sessionStorage.getItem(reportKey);
    sessionStorage.removeItem(reportKey);
    if (report) showStatus(report);
  } catch {
    // The page can still load when browser storage is disabled.
  }
  loadMemory()
    .catch((error) => showStatus(error.message))
    .finally(() => find("items").removeAttribute("aria-busy"));
}

if (typeof document !== "undefined") startMemoryPage();
