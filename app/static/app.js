// Small helpers around HTMX: error messages, wealth sliders, removing batches and source pills.

function errorMessage(xhr) {
  const fallback = {
    422: "Invalid request.",
  }[xhr.status] || `Request failed (${xhr.status}).`;
  try {
    const detail = JSON.parse(xhr.responseText).detail;
    if (Array.isArray(detail)) return `Invalid request: ${detail.map((d) => d.msg).join("; ")}`;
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

// Double-click a kind or source pill to select only it; double-click it again to select all in its group.
document.addEventListener("dblclick", (event) => {
  const pill = event.target.closest(".sources .pill");
  if (!pill) return;
  const boxes = [...pill.closest(".sources").querySelectorAll('input[type="checkbox"]')];
  const mine = pill.querySelector("input");
  // The two clicks of the double-click have toggled it twice, so its state is back where it started.
  const onlyMine = boxes.every((box) => box.checked === (box === mine));
  boxes.forEach((box) => (box.checked = onlyMine || box === mine));
  pill.closest(".sources").dispatchEvent(new Event("change", { bubbles: true }));
});
