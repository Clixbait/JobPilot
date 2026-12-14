"""Runs extract.js in a real Chromium against job pages modelled on each site.

    pip install pytest playwright && playwright install chromium
    pytest extension/tests
"""

import json
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

EXTRACT_JS = (Path(__file__).parent.parent / "extract.js").read_text()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def run(browser, url: str, html: str) -> dict:
    page = browser.new_page()
    page.route("**/*", lambda route: route.fulfill(status=200, content_type="text/html", body=html))
    page.goto(url)
    result = page.evaluate(EXTRACT_JS + "\nextractJob()")
    page.close()
    return result


def ld(data) -> str:
    return f'<script type="application/ld+json">{json.dumps(data)}</script>'


def test_seek_structured_data(browser):
    html = ld({
        "@context": "https://schema.org", "@type": "JobPosting", "title": "Graduate Software Engineer",
        "hiringOrganization": {"@type": "Organization", "name": "Bluegum Software"},
        "jobLocation": {"@type": "Place", "address": {"addressLocality": "Sydney", "addressRegion": "NSW"}},
        "description": "<p>Join our team.</p><ul><li>Python</li><li>React</li></ul><img src=x onerror=\"window.pwned=1\">",
    }) + '<h1 data-automation="job-detail-title">Ignored when structured data exists</h1>'
    job = run(browser, "https://www.seek.com.au/job/81234567?type=standard", html)
    assert job["role"] == "Graduate Software Engineer"
    assert job["company"] == "Bluegum Software"
    assert job["location"] == "Sydney, NSW"
    assert job["source"] == "seek" and job["method"] == "structured"
    assert "• Python" in job["description"] and "<" not in job["description"]


def test_description_html_is_inert(browser):
    """The job ad's HTML is parsed without loading or running anything."""
    page = browser.new_page()
    html = ld({"@type": "JobPosting", "title": "X", "description": '<img src=x onerror="window.pwned=1">'})
    page.route("**/*", lambda r: r.fulfill(status=200, content_type="text/html", body=html))
    page.goto("https://careers.example.com/jobs/1")
    page.evaluate(EXTRACT_JS + "\nextractJob()")
    page.wait_for_timeout(300)
    assert page.evaluate("window.pwned") is None
    page.close()


def test_graph_and_broken_json_ld(browser):
    html = '<script type="application/ld+json">{ not json</script>' + ld({
        "@context": "https://schema.org",
        "@graph": [{"@type": "WebPage"}, {"@type": ["JobPosting"], "title": "Data Analyst",
                                           "hiringOrganization": "Koala Analytics", "jobLocationType": "TELECOMMUTE"}],
    })
    job = run(browser, "https://careers.koala.example/jobs/42", html)
    assert (job["role"], job["company"], job["location"]) == ("Data Analyst", "Koala Analytics", "Remote")
    assert job["source"] == "company"


def test_linkedin_search_page(browser):
    html = """
      <div class="job-details-jobs-unified-top-card__job-title"><h1>Junior Data Engineer</h1></div>
      <div class="job-details-jobs-unified-top-card__company-name"><a href="#">Koala Analytics</a></div>
      <div class="job-details-jobs-unified-top-card__primary-description-container"><span class="tvm__text">Sydney, New South Wales, Australia</span></div>
      <div id="job-details"><p>Build pipelines.</p><p>SQL and Python.</p></div>"""
    job = run(browser, "https://www.linkedin.com/jobs/search/?currentJobId=3998877665&keywords=data", html)
    assert job["role"] == "Junior Data Engineer"
    assert job["company"] == "Koala Analytics"
    assert job["location"].startswith("Sydney")
    assert job["url"] == "https://www.linkedin.com/jobs/view/3998877665/"
    assert job["source"] == "linkedin" and job["method"] == "page"
    assert "Build pipelines." in job["description"]


def test_indeed_page(browser):
    html = """<title>Graduate Developer - job post | Indeed</title>
      <h1 data-testid="jobsearch-JobInfoHeader-title"><span>Graduate Developer - job post</span></h1>
      <div data-testid="inlineHeader-companyName"><a>Wombat Works</a></div>
      <div data-testid="inlineHeader-companyLocation">Parramatta NSW</div>
      <div id="jobDescriptionText">Help us build things.</div>"""
    job = run(browser, "https://au.indeed.com/viewjob?jk=abc123&from=serp", html)
    assert (job["role"], job["company"], job["location"]) == ("Graduate Developer", "Wombat Works", "Parramatta NSW")
    assert job["source"] == "indeed"


def test_unknown_page_falls_back_to_title(browser):
    html = """<head><title>Backend Engineer | Careers</title><meta property="og:site_name" content="Tasman Robotics"></head>
      <body><h1>Backend Engineer</h1></body>"""
    job = run(browser, "https://tasman.example/careers/backend", html)
    assert job["role"] == "Backend Engineer" and job["company"] == "Tasman Robotics"
    assert job["method"] == "basic"
    assert job["url"] == "https://tasman.example/careers/backend"
