// Small helpers around HTMX: encounter picker, Markdown copy/download and errors.

document.addEventListener("change", (event) => {
  if (event.target.matches("select[data-autosubmit]")) {
    event.target.form.submit();
  }
  if (event.target.matches("#md-format input[name=format]")) {
    const link = document.getElementById("download-md");
    if (link) {
      const url = new URL(link.href);
      url.searchParams.set("format", event.target.value);
      link.href = url.toString();
    }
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
