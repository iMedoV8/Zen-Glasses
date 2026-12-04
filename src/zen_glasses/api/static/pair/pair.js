import { BrainError, nextPage, pair } from "/js/api.js";

const scannedCode = /^#code=([0-9]{6})$/.exec(window.location.hash)?.[1];
if (window.location.href.includes("#")) {
  history.replaceState(null, "", location.pathname + location.search);
}

const form = document.querySelector("#pair-form");
const code = document.querySelector("#pair-code");
const codeBox = document.querySelector(".pair-code");
const digits = document.querySelectorAll(".pair-digits span");
const submit = form.querySelector("button");
const message = document.querySelector("#pair-message");
const feedback = message.parentElement;
const warning = feedback.querySelector('[data-icon="warning"]');
const lock = feedback.querySelector('[data-icon="lock"]');

let retry = false;

function showMessage(text = "", icon) {
  feedback.toggleAttribute("data-message", Boolean(text));
  warning.hidden = icon !== "warning";
  lock.hidden = icon !== "lock";
  message.textContent = text;
}

function drawDigits() {
  const start = code.selectionStart;
  const end = code.selectionEnd;
  const active = Math.min(start, digits.length - 1);
  codeBox.toggleAttribute("data-at-end", start === digits.length);
  digits.forEach((cell, index) => {
    cell.textContent = code.value[index] ?? "";
    cell.toggleAttribute("data-active", index === active);
    cell.toggleAttribute("data-caret", index === active && start === end);
    cell.toggleAttribute("data-selected", index >= start && index < end);
  });
}

function updateForm(state) {
  form.dataset.state = state;
  code.disabled = state !== "ready";
  submit.disabled = code.disabled || !code.validity.valid;
  submit.textContent = retry ? "Try again" : "Pair";
  if (state === "sending") submit.textContent = "Pairing…";
  drawDigits();
}

code.addEventListener("input", () => {
  if (code.disabled) return;
  const digitsOnly = code.value.replace(/[^0-9]/g, "");
  if (code.value !== digitsOnly) code.value = digitsOnly;
  code.removeAttribute("aria-invalid");
  showMessage();
  updateForm("ready");
});

for (const event of ["focus", "click", "keyup", "select"]) {
  code.addEventListener(event, drawDigits);
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (submit.disabled) return;
  code.removeAttribute("aria-invalid");
  showMessage();
  updateForm("sending");

  try {
    await pair(code.value);
  } catch (error) {
    if (error instanceof BrainError && error.status === 401 && error.retryAfter !== null) {
      code.value = "";
      retry = false;
      updateForm("locked");
      showMessage(error.message, "lock");
      window.setTimeout(() => {
        showMessage();
        updateForm("ready");
        code.focus();
      }, error.retryAfter * 1000);
      return;
    }

    retry = true;
    updateForm("ready");
    code.focus();
    if (error instanceof BrainError && error.status === 401) {
      code.setAttribute("aria-invalid", "true");
      code.select();
    }
    showMessage(error instanceof BrainError ? error.message : "The brain could not pair this device.", "warning");
    return;
  }

  code.value = "";
  retry = false;
  updateForm("paired");
  // A typed code opens the headset view too, the same as a scanned one.
  window.location.replace(nextPage() ?? "/headset/");
});

updateForm("ready");

if (scannedCode) {
  updateForm("sending");
  try {
    await pair(scannedCode);
    updateForm("paired");
    window.location.replace("/headset/");
  } catch {
    updateForm("ready");
    showMessage("That code did not work. Type the code shown on the laptop.", "warning");
  }
}
