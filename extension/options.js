/* global JobPilot */
const $ = (id) => document.getElementById(id);

function setStatus(text, kind = "") {
  $("status").textContent = text;
  $("status").className = `small ${kind}`;
}

async function load() {
  const { appUrl, token } = await JobPilot.getConfig();
  $("appUrl").value = appUrl;
  $("token").value = token;
  if (token) {
    try {
      const me = await JobPilot.call("/extension/me");
      setStatus(`Connected as ${me.name || me.email}.`, "success");
    } catch (err) {
      setStatus(err.message, "error");
    }
  }
}

$("form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const appUrl = $("appUrl").value.trim().replace(/\/+$/, "");
  const token = $("token").value.trim();
  let url;
  try {
    url = new URL(appUrl);
  } catch {
    return setStatus("That address doesn't look right.", "error");
  }
  if (url.protocol !== "https:" && url.hostname !== "localhost") {
    return setStatus("Use the https:// address of your JobPilot site.", "error");
  }
  if (!token.startsWith("jp_")) return setStatus("Tokens start with jp_. Copy it again from JobPilot Settings.", "error");

  // Ask for access to this one site only (least privilege), from the click itself.
  const granted = await chrome.permissions.request({ origins: [JobPilot.originPattern(appUrl)] });
  if (!granted) return setStatus("The extension needs permission to reach your JobPilot site.", "error");

  await chrome.storage.local.set({ appUrl, token });
  setStatus("Checking…");
  try {
    const me = await JobPilot.call("/extension/me");
    setStatus(`Connected as ${me.name || me.email}. You're all set: open a job ad and click the JobPilot button.`, "success");
  } catch (err) {
    setStatus(err.message, "error");
  }
});

$("disconnect").addEventListener("click", async () => {
  await chrome.storage.local.remove("token");
  $("token").value = "";
  setStatus("Disconnected. The token is no longer stored in this browser.");
});

load();
