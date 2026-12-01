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

document.addEventListener("htmx:responseError", (event) => {
  const banner = document.getElementById("error-banner");
  let message = `Request failed (${event.detail.xhr.status})`;
  try {
    message = JSON.parse(event.detail.xhr.responseText).detail || message;
  } catch {}
  banner.textContent = message;
  banner.hidden = false;
  setTimeout(() => (banner.hidden = true), 5000);
});
