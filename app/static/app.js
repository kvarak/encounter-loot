// Small helpers around HTMX: encounter picker, Markdown copy and errors.

document.addEventListener("change", (event) => {
  if (event.target.matches("select[data-autosubmit]")) {
    event.target.form.submit();
  }
});

document.addEventListener("click", async (event) => {
  if (!event.target.matches("#copy-md")) return;
  const text = document.getElementById("md-text").textContent;
  const feedback = document.getElementById("copy-feedback");
  try {
    await navigator.clipboard.writeText(text);
    feedback.textContent = "Copied!";
  } catch {
    feedback.textContent = "Copy failed - select the preview and copy it manually.";
  }
  clearTimeout(feedback.timer);
  feedback.timer = setTimeout(() => (feedback.textContent = ""), 2000);
});

function errorMessage(xhr) {
  const fallback = {
    404: "Not found. The draft may have expired or the server restarted; reload the page and roll again.",
    409: "Rolling is disabled until the data errors are fixed.",
    422: "Invalid request.",
  }[xhr.status] || `Request failed (${xhr.status}).`;
  try {
    const detail = JSON.parse(xhr.responseText).detail;
    if (Array.isArray(detail)) return `Invalid request: ${detail.map((d) => d.msg).join("; ")}`;
    if (xhr.status === 404 && /unknown result/.test(detail)) return fallback;
    return detail || fallback;
  } catch {
    return fallback;
  }
}

function showError(message) {
  const banner = document.getElementById("error-banner");
  banner.textContent = message;
  banner.hidden = false;
  clearTimeout(banner.timer);
  banner.timer = setTimeout(() => (banner.hidden = true), 6000);
}

document.addEventListener("htmx:responseError", (event) => showError(errorMessage(event.detail.xhr)));
document.addEventListener("htmx:sendError", () => showError("Cannot reach the server. Is it still running?"));

// --- Quick items page: wealth sliders and removing batches ---

function wealthLabel(slider) {
  const output = document.querySelector(`output[for="${slider.id}"]`);
  const labels = JSON.parse(slider.dataset.labels);
  const hints = JSON.parse(slider.dataset.hints);
  const name = labels[slider.value];
  output.innerHTML = "";
  const strong = document.createElement("strong");
  strong.textContent = name[0].toUpperCase() + name.slice(1);
  output.append(strong, ` · ${hints[slider.value]}`);
  slider.style.setProperty("--fill", `${(slider.value / slider.max) * 100}%`);
}

document.addEventListener("input", (event) => {
  if (event.target.matches('.generator input[type="range"]')) wealthLabel(event.target);
});

document.addEventListener("click", (event) => {
  const target = event.target;
  if (target.matches("#quick-clear")) {
    document.getElementById("quick-results").replaceChildren();
  } else if (target.matches(".remove-batch")) {
    target.closest(".quick-batch").remove();
  } else if (target.matches(".remove-item")) {
    target.closest(".quick-item").remove();
  }
});

document.querySelectorAll('.generator input[type="range"]').forEach(wealthLabel);

// Double-click a source pill to select only it; double-click it again to select all.
document.addEventListener("dblclick", (event) => {
  const pill = event.target.closest("#quick-sources .pill");
  if (!pill) return;
  const boxes = [...document.querySelectorAll('#quick-sources input[type="checkbox"]')];
  const mine = pill.querySelector("input");
  // The two clicks of the double-click have toggled it twice, so its state is back where it started.
  const onlyMine = boxes.every((box) => box.checked === (box === mine));
  boxes.forEach((box) => (box.checked = onlyMine || box === mine));
});
