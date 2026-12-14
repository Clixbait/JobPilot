/* global JobPilot, extractJob */
const $ = (id) => document.getElementById(id);
const STATUS_LABELS = {
  lead: "Saved for later",
  applied: "Applied",
  followed_up: "Followed up",
  assessment: "Assessment",
  interview: "Interview",
  offer: "Offer",
  rejected: "Rejected",
};

let job = null;

function show(id) {
  for (const s of ["setup", "unsupported", "form"]) $(s).hidden = s !== id;
}

function showError(message) {
  $("error").textContent = message;
  $("error").hidden = !message;
}

function ago(iso) {
  const days = Math.floor((Date.now() - new Date(iso).getTime()) / 864e5);
  return days <= 0 ? "today" : days === 1 ? "yesterday" : `${days} days ago`;
}

function showExisting(app) {
  const box = $("existing");
  if (!app) {
    box.hidden = true;
    $("save").textContent = "Save to JobPilot";
    return;
  }
  box.textContent = "";
  const strong = document.createElement("strong");
  strong.textContent = "Already on your board";
  box.append(strong, ` · ${STATUS_LABELS[app.status] || app.status} · added ${ago(app.created_at)}`);
  box.hidden = false;
  $("save").textContent = "Update details";
}

async function readTab() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab?.id || !/^https?:/.test(tab.url || "")) return null;
  try {
    const [{ result }] = await chrome.scripting.executeScript({ target: { tabId: tab.id }, func: extractJob });
    return result;
  } catch {
    return null; // e.g. the Chrome Web Store, PDFs, pages the browser protects
  }
}

async function init() {
  const { appUrl, token } = await JobPilot.getConfig();
  $("openApp").href = `${appUrl}/dashboard`;
  $("openOptions").addEventListener("click", () => chrome.runtime.openOptionsPage());
  if (!token) return show("setup");

  job = await readTab();
  if (!job) return show("unsupported");

  $("company").value = job.company;
  $("role").value = job.role;
  $("location").value = job.location;
  $("source").value = job.source;
  $("descInfo").textContent = job.description
    ? `✓ Job description captured (${job.description.length.toLocaleString()} characters)`
    : "No job description found on this page. You can add it later in JobPilot.";
  show("form");
  (job.company ? $("role") : $("company")).focus();

  try {
    const { match } = await JobPilot.call("/extension/lookup", {
      method: "POST",
      body: { job_url: job.url, company: job.company || null, role: job.role || null },
    });
    showExisting(match);
  } catch (err) {
    if (err.code === "setup") return show("setup");
    showError(err.message);
  }
}

$("form").addEventListener("submit", async (e) => {
  e.preventDefault();
  showError("");
  const button = $("save");
  button.disabled = true;
  button.textContent = "Saving…";
  try {
    const status = document.querySelector('input[name="status"]:checked').value;
    const { created, application } = await JobPilot.call("/extension/applications", {
      method: "POST",
      body: {
        company: $("company").value.trim(),
        role: $("role").value.trim(),
        location: $("location").value.trim() || null,
        source: $("source").value,
        status,
        job_url: job.url,
        job_description: job.description || null,
      },
    });
    $("result").className = "small success";
    $("result").textContent = created
      ? `Saved! ${application.company} is on your board under “${STATUS_LABELS[application.status]}”.`
      : "Updated the existing application with anything that was missing.";
    showExisting(application);
    button.textContent = "Saved ✓";
  } catch (err) {
    if (err.code === "setup") return show("setup");
    showError(err.message);
    button.disabled = false;
    button.textContent = "Try again";
  }
});

init();
