/* Reads the job ad on the current page. Injected into the tab (only when you click
 * the toolbar button) via chrome.scripting.executeScript, so it must be one
 * self-contained function with no outside references.
 *
 * Order of trust:
 *   1. schema.org JobPosting data (JSON-LD) that job sites publish for Google
 *   2. site-specific page elements (Seek, LinkedIn, Indeed, GradConnection, Prosple)
 *   3. generic page title / headings
 */
// eslint-disable-next-line no-unused-vars
function extractJob() {
  const MAX_DESCRIPTION = 20000;
  const clean = (s) => (s || "").replace(/\s+/g, " ").trim();
  const htmlToText = (html) => {
    if (!html) return "";
    // DOMParser builds an inert document: nothing in it loads or runs.
    const doc = new DOMParser().parseFromString(String(html), "text/html");
    doc.querySelectorAll("br").forEach((br) => br.replaceWith("\n"));
    doc.querySelectorAll("p, li, div, h1, h2, h3, h4, tr").forEach((el) => el.append("\n"));
    doc.querySelectorAll("li").forEach((li) => li.prepend("• "));
    return (doc.body.textContent || "").replace(/[ \t]+/g, " ").replace(/\n\s*\n\s*\n+/g, "\n\n").trim();
  };
  const textOf = (el) => (el ? htmlToText(el.innerHTML) : "");
  const first = (selectors) => {
    for (const sel of selectors) {
      const el = document.querySelector(sel);
      if (el && clean(el.textContent)) return el;
    }
    return null;
  };
  const meta = (name) =>
    document.querySelector(`meta[property="${name}"], meta[name="${name}"]`)?.getAttribute("content") || "";

  const host = location.hostname.replace(/^www\./, "");
  const source =
    /(^|\.)seek\.(com\.au|co\.nz)$/.test(host) ? "seek"
    : /(^|\.)linkedin\.com$/.test(host) ? "linkedin"
    : /(^|\.)indeed\./.test(host) ? "indeed"
    : /gradconnection\./.test(host) ? "gradconnection"
    : /prosple\./.test(host) ? "prosple"
    : "company";

  // --- 1. structured data -----------------------------------------------------------
  let posting = null;
  const flatten = (node, out) => {
    if (!node || typeof node !== "object") return out;
    if (Array.isArray(node)) node.forEach((n) => flatten(n, out));
    else {
      out.push(node);
      if (node["@graph"]) flatten(node["@graph"], out);
    }
    return out;
  };
  for (const script of document.querySelectorAll('script[type="application/ld+json"]')) {
    try {
      const nodes = flatten(JSON.parse(script.textContent), []);
      posting = nodes.find((n) => [].concat(n["@type"] || []).includes("JobPosting"));
      if (posting) break;
    } catch {
      /* broken JSON-LD on the page: ignore */
    }
  }
  const structured = { role: "", company: "", location: "", description: "" };
  if (posting) {
    structured.role = clean(posting.title);
    const org = posting.hiringOrganization;
    structured.company = clean(typeof org === "string" ? org : org?.name);
    const loc = [].concat(posting.jobLocation || [])[0];
    const addr = loc?.address || {};
    structured.location = clean(
      typeof addr === "string" ? addr : [addr.addressLocality, addr.addressRegion].filter(Boolean).join(", "),
    );
    if (!structured.location && posting.jobLocationType === "TELECOMMUTE") structured.location = "Remote";
    structured.description = htmlToText(posting.description);
  }

  // --- 2. site-specific elements ------------------------------------------------------
  const SITES = {
    seek: {
      role: ['[data-automation="job-detail-title"]', "h1"],
      company: ['[data-automation="advertiser-name"]'],
      location: ['[data-automation="job-detail-location"]'],
      description: ['[data-automation="jobAdDetails"]'],
    },
    linkedin: {
      role: [".job-details-jobs-unified-top-card__job-title", ".top-card-layout__title", "h1"],
      company: [
        ".job-details-jobs-unified-top-card__company-name",
        ".topcard__org-name-link",
        ".top-card-layout__second-subline a",
      ],
      location: [
        ".job-details-jobs-unified-top-card__primary-description-container .tvm__text",
        ".job-details-jobs-unified-top-card__bullet",
        ".topcard__flavor--bullet",
      ],
      description: ["#job-details", ".jobs-description__content", ".show-more-less-html__markup", ".description__text"],
    },
    indeed: {
      role: ['[data-testid="jobsearch-JobInfoHeader-title"]', "h1.jobsearch-JobInfoHeader-title", "h1"],
      company: ['[data-testid="inlineHeader-companyName"]', "[data-company-name]", ".jobsearch-CompanyInfoContainer a"],
      location: ['[data-testid="inlineHeader-companyLocation"]', '[data-testid="job-location"]'],
      description: ["#jobDescriptionText"],
    },
    gradconnection: {
      role: ["h1.employers-profile-h1", "h1"],
      company: [".employers-panel-title", ".employer-name", '[class*="employer"] h2'],
      location: ['[class*="location"]'],
      description: [".campaign-content-container", ".job-description", "main"],
    },
    prosple: {
      role: ["h1"],
      company: ['[class*="OrganisationName"]', '[class*="organisation-name"]', 'a[href*="/graduate-employers/"]'],
      location: ['[class*="Location"]'],
      description: ['[class*="Description"]', "main"],
    },
  };
  const site = SITES[source] || {};
  const fromPage = {
    role: clean(first(site.role || [])?.textContent),
    company: clean(first(site.company || [])?.textContent),
    location: clean(first(site.location || [])?.textContent),
    description: textOf(first(site.description || [])),
  };

  // --- 3. generic fallbacks ----------------------------------------------------------
  const stripSuffix = (t) =>
    clean(t)
      .replace(/\s*[|–—-]\s*(LinkedIn|SEEK|Seek|Indeed(\.com)?|GradConnection|Prosple).*$/i, "")
      .replace(/\s*-\s*job post$/i, "");
  const generic = {
    role: stripSuffix(clean(document.querySelector("h1")?.textContent) || meta("og:title") || document.title),
    company: source === "company" ? clean(meta("og:site_name")) : "",
    location: "",
    description: "",
  };

  const pick = (field) => structured[field] || fromPage[field] || generic[field] || "";
  let url = location.href;
  const linkedInId = new URLSearchParams(location.search).get("currentJobId");
  if (source === "linkedin" && linkedInId && /^\d+$/.test(linkedInId)) {
    url = `https://www.linkedin.com/jobs/view/${linkedInId}/`;
  } else {
    const canonical = document.querySelector('link[rel="canonical"]')?.href;
    if (canonical && new URL(canonical).hostname === location.hostname) url = canonical;
  }

  return {
    role: stripSuffix(pick("role")).slice(0, 200),
    company: pick("company").replace(/\s*\(.*?logo.*?\)\s*$/i, "").slice(0, 200),
    location: pick("location").slice(0, 200),
    description: pick("description").slice(0, MAX_DESCRIPTION),
    url,
    source,
    method: posting ? "structured" : fromPage.role || fromPage.company ? "page" : "basic",
  };
}
