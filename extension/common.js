/* Shared by the popup and the settings page. */
// eslint-disable-next-line no-unused-vars
const JobPilot = (() => {
  const DEFAULT_URL = "https://job-pilot-green-six.vercel.app";

  async function getConfig() {
    const { appUrl, token } = await chrome.storage.local.get(["appUrl", "token"]);
    return { appUrl: (appUrl || DEFAULT_URL).replace(/\/+$/, ""), token: token || "" };
  }

  /** The website forwards /api/* to the backend; a bare backend (local dev on :8000) is used as-is. */
  function apiBase(appUrl) {
    const u = new URL(appUrl);
    if (u.port === "8000" || u.pathname.replace(/\/+$/, "").endsWith("/api")) return appUrl.replace(/\/+$/, "");
    return `${u.origin}/api`;
  }

  function originPattern(appUrl) {
    const u = new URL(appUrl);
    return `${u.protocol}//${u.hostname}/*`;
  }

  async function call(path, { method = "GET", body } = {}) {
    const { appUrl, token } = await getConfig();
    if (!token) throw Object.assign(new Error("Not connected"), { code: "setup" });
    let res;
    try {
      res = await fetch(`${apiBase(appUrl)}${path}`, {
        method,
        headers: { Authorization: `Bearer ${token}`, ...(body ? { "Content-Type": "application/json" } : {}) },
        body: body ? JSON.stringify(body) : undefined,
        credentials: "omit", // never send the website's cookies
      });
    } catch {
      throw new Error("Couldn't reach JobPilot. Check the address in the extension settings.");
    }
    if (res.status === 401) throw Object.assign(new Error("Your token is invalid or was revoked."), { code: "setup" });
    if (!res.ok) {
      let detail = `Something went wrong (${res.status}).`;
      try {
        const data = await res.json();
        if (typeof data.detail === "string") detail = data.detail;
        else if (Array.isArray(data.detail)) detail = data.detail.map((d) => d.msg).join("; ");
      } catch {
        /* not JSON */
      }
      throw new Error(detail);
    }
    return res.json();
  }

  return { DEFAULT_URL, getConfig, apiBase, originPattern, call };
})();
