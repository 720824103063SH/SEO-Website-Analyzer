function buildModulePages() {
  const content = document.querySelector(".page-content");
  const analyzeBanner = content.querySelector(".analyze-banner");
  const overviewHeading = content.querySelector(":scope > .section-heading:not(#technical)");
  const overviewGrid = content.querySelector(":scope > .overview-grid");
  const scoreAnalysisPanel = content.querySelector("#score-analysis-panel");
  const healthGrid = content.querySelector(":scope > .health-grid");
  const lowerGrid = content.querySelector(":scope > .lower-grid");

  const modules = [
    { id: "technical-audit", title: "Technical SEO", description: "Review crawlability, indexing signals, metadata, mobile indicators, and measured page performance.", node: healthGrid.querySelector("#technical-audit") },
    { id: "broken-links", title: "Broken Links", description: "Inspect internal URLs that the live crawl found unreachable or returning HTTP errors.", node: healthGrid.querySelector("#broken-links") },
    { id: "keywords", key: "content-gaps", title: "Content Gaps", description: "Explore topics found on your pages and compare them with user-submitted competitor pages. These are observations, not rankings.", node: overviewGrid.querySelector("#keywords") },
    { id: "competitors", title: "Competitors", description: "Compare topic phrases found on competitor URLs that you provide in analysis settings.", node: lowerGrid.querySelector("#competitors") },
    { id: "recommendations", title: "AI Recommendations", description: "Prioritized next steps derived from actual audit findings. Effort values are explicitly estimates.", node: lowerGrid.querySelector("#recommendations") },
    { id: "performance", title: "Search Performance", description: "View clicks, impressions, query positions, and page changes from an authorized Google Search Console property.", node: content.querySelector("#performance") },
    { id: "local-seo", title: "Local SEO", description: "Validate local business structured data and compare it with the business details you provide.", node: content.querySelector("#local-seo") },
    { id: "content-calendar", title: "Content Calendar", description: "Schedule only topics and dates you enter. Saved calendars require a configured MongoDB database.", node: content.querySelector("#content-calendar") },
  ];

  const overview = document.createElement("section");
  overview.className = "app-page is-active";
  overview.id = "overview";
  overview.dataset.pageView = "overview";
  overview.setAttribute("aria-hidden", "false");
  overview.append(
    content.querySelector(".welcome-row"),
    overviewHeading,
    overviewGrid,
    scoreAnalysisPanel,
  );

  const pages = [overview];
  modules.forEach(({ id, key = id, title, description, node }) => {
    const page = document.createElement("section");
    page.className = "app-page";
    page.id = id;
    page.dataset.pageView = key;
    page.setAttribute("aria-hidden", "true");
    const header = document.createElement("header");
    header.className = "module-page-header";
    const heading = document.createElement("h1");
    heading.textContent = title;
    const copy = document.createElement("p");
    copy.textContent = description;
    header.append(heading, copy);
    node.removeAttribute("id");
    page.append(header, node);
    pages.push(page);
  });

  healthGrid.remove();
  lowerGrid.remove();
  content.querySelector("#technical").remove();
  analyzeBanner.classList.add("shared-analysis-toolbar");
  analyzeBanner.remove();
  content.prepend(analyzeBanner, ...pages);
  return pages;
}

const appPages = buildModulePages();
const navigationLinks = [...document.querySelectorAll(".nav-link")];
const sidebar = document.querySelector("#sidebar");
const menuButton = document.querySelector("#mobile-menu-button");
const backdrop = document.querySelector("#sidebar-backdrop");
const analyzeForm = document.querySelector("#analyze-form");
const analyzeButton = document.querySelector("#analyze-button");
const websiteInput = document.querySelector("#website-url");
const toast = document.querySelector("#toast");
const currentDate = document.querySelector("#current-date");
const noData = "No data available";
let toastTimeout;
let currentAnalysisUrl = "";
let lastAnalyzedUrl = "";
const refreshAnalysisButton = document.querySelector("#refresh-analysis-button");

currentDate.textContent = new Intl.DateTimeFormat(undefined, {
  weekday: "long",
  year: "numeric",
  month: "long",
  day: "numeric",
}).format(new Date());

function showToast(message, type = "info") {
  toast.textContent = message;
  toast.classList.remove("error", "success");
  if (type !== "info") toast.classList.add(type);
  toast.setAttribute("role", type === "error" ? "alert" : "status");
  toast.setAttribute("aria-live", type === "error" ? "assertive" : "polite");
  toast.classList.add("visible");
  window.clearTimeout(toastTimeout);
  toastTimeout = window.setTimeout(() => toast.classList.remove("visible"), 5200);
}

function closeMobileMenu() {
  sidebar.classList.remove("open");
  backdrop.classList.remove("visible");
  menuButton.setAttribute("aria-expanded", "false");
  menuButton.setAttribute("aria-label", "Open navigation");
}

menuButton.addEventListener("click", () => {
  const isOpen = sidebar.classList.toggle("open");
  backdrop.classList.toggle("visible", isOpen);
  menuButton.setAttribute("aria-expanded", String(isOpen));
  menuButton.setAttribute("aria-label", isOpen ? "Close navigation" : "Open navigation");
});

backdrop.addEventListener("click", closeMobileMenu);

function activatePage(pageId, updateHistory = false) {
  const page = appPages.find((item) => item.dataset.pageView === pageId)
    || appPages.find((item) => item.id === pageId)
    || appPages[0];
  appPages.forEach((item) => {
    const selected = item === page;
    item.classList.toggle("is-active", selected);
    item.setAttribute("aria-hidden", String(!selected));
  });

  navigationLinks.forEach((link) => {
    const active = link.hash === `#${page.id}`;
    link.classList.toggle("active", active);
    if (active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });

  const selectedLink = navigationLinks.find((link) => link.hash === `#${page.id}`);
  const pageTitle = page.querySelector(".module-page-header h1")?.textContent
    || page.querySelector(".welcome-row h1")?.textContent
    || "Overview";
  const breadcrumb = document.querySelector(".breadcrumb strong");
  breadcrumb.textContent = pageTitle;
  document.querySelector(".page-content").scrollTop = 0;
  document.querySelector(".analysis-options").open = ["competitors", "local-seo"].includes(page.dataset.pageView);
  closeMobileMenu();
  page.classList.remove("is-entering");
  window.requestAnimationFrame(() => page.classList.add("is-entering"));

  if (updateHistory && selectedLink && window.location.hash !== selectedLink.hash) {
    window.location.hash = `page=${encodeURIComponent(page.dataset.pageView)}`;
  }
}

document.addEventListener("click", (event) => {
  const anchor = event.target.closest("a[href^='#']");
  if (!anchor) return;
  const destination = document.querySelector(anchor.hash);
  if (!destination) return;
  const page = destination.matches("[data-page-view]") ? destination : destination.closest("[data-page-view]");
  if (!page) return;
  event.preventDefault();
  activatePage(page.dataset.pageView, true);
});

function activateLocationPage() {
  const route = new URLSearchParams(window.location.hash.slice(1)).get("page");
  if (route) {
    activatePage(route);
    return;
  }
  const destination = window.location.hash ? document.querySelector(window.location.hash) : null;
  const page = destination?.matches("[data-page-view]") ? destination : destination?.closest("[data-page-view]");
  activatePage(page?.dataset.pageView || "overview");
}

window.addEventListener("popstate", activateLocationPage);
window.addEventListener("hashchange", activateLocationPage);
activateLocationPage();

function getWebsiteUrlError(value) {
  if (!value) return "Enter a website URL before starting an analysis.";

  let url;
  try {
    url = new URL(value);
  } catch {
    return "Enter a valid website URL beginning with http:// or https://.";
  }

  if (!["http:", "https:"].includes(url.protocol) || !url.hostname) {
    return "Use a website URL beginning with http:// or https://.";
  }

  if (url.username || url.password) {
    return "Remove any username or password from the website URL.";
  }

  return "";
}

function getAnalysisEndpoint() {
  const configuredEndpoint = document.querySelector('meta[name="seo-analysis-endpoint"]')?.content.trim();
  if (!configuredEndpoint) {
    throw new Error("The SEO analysis backend is not configured. Set the seo-analysis-endpoint meta content in index.html.");
  }

  let endpoint;
  try {
    endpoint = new URL(configuredEndpoint, window.location.href);
  } catch {
    throw new Error("The configured SEO analysis endpoint is not a valid URL.");
  }

  if (!["http:", "https:"].includes(endpoint.protocol)) {
    throw new Error("The SEO analysis endpoint must use HTTP or HTTPS.");
  }

  return endpoint.href;
}

function getTechnicalAuditEndpoint() {
  const configuredEndpoint = document.querySelector('meta[name="seo-technical-audit-endpoint"]')?.content.trim();
  if (!configuredEndpoint) {
    throw new Error("The technical audit endpoint is not configured in index.html.");
  }

  let endpoint;
  try {
    endpoint = new URL(configuredEndpoint, window.location.href);
  } catch {
    throw new Error("The configured technical audit endpoint is not a valid URL.");
  }

  if (!["http:", "https:"].includes(endpoint.protocol)) {
    throw new Error("The technical audit endpoint must use HTTP or HTTPS.");
  }

  return endpoint.href;
}

function setText(selector, value) {
  const element = document.querySelector(selector);
  if (element) element.textContent = value;
}

function formatValue(value) {
  if (typeof value === "number" && Number.isFinite(value)) {
    return new Intl.NumberFormat().format(value);
  }
  if (typeof value === "string" && value.trim()) return value.trim();
  return noData;
}

function getNumericValue(value) {
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (typeof value === "string" && value.trim() !== "") {
    const parsed = Number(value);
    if (Number.isFinite(parsed)) return parsed;
  }
  return null;
}

function hasActualValue(value) {
  if (value === null || value === undefined) return false;
  if (typeof value === "number") return Number.isFinite(value);
  if (typeof value === "string") return value.trim().length > 0;
  if (Array.isArray(value)) return value.some(hasActualValue);
  if (typeof value === "object") return Object.values(value).some(hasActualValue);
  return typeof value === "boolean";
}

function getMetricValue(value, keys = ["value", "total", "count"]) {
  if (typeof value === "number" || typeof value === "string") return value;
  if (!value || typeof value !== "object") return null;
  for (const key of keys) {
    if (value[key] !== undefined && value[key] !== null) return value[key];
  }
  return null;
}

function createElement(tagName, className, text) {
  const element = document.createElement(tagName);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function resetDashboard(clearAnalysisUrl = true) {
  if (clearAnalysisUrl) currentAnalysisUrl = "";
  document.querySelector("#seo-score-ring").classList.add("empty");
  document.querySelector("#seo-score-ring").style.background = "";
  document.querySelector("#seo-score-ring").setAttribute("aria-label", noData);
  setText(".score-ring-inner strong", "—");
  setText(".score-ring-inner span", noData);
  setText("#seo-score-status", noData);
  document.querySelector("#seo-score-status").classList.add("pending-status");
  setText(".score-footer span", noData);
  setText(".updated-label", noData);
  setText("#organic-traffic-value", noData);
  setText(".traffic-card .metric-caption", noData);
  const trafficChart = document.querySelector("#organic-traffic-chart");
  trafficChart.className = "chart-wrap empty-chart";
  trafficChart.setAttribute("role", "img");
  trafficChart.setAttribute("aria-label", noData);
  trafficChart.replaceChildren(createElement("span", "", noData));
  setText("#keyword-rankings-value", noData);
  setText(".keywords-card .metric-caption", noData);
  setText("#keyword-rankings-details", noData);
  setText("#backlinks-value", noData);
  setText(".backlinks-card .metric-caption", noData);
  setText("#backlinks-details", noData);
  setText("#technical-audit-score", noData);
  setText("#page-speed-detail", noData);
  document.querySelector(".audit-progress").classList.add("empty-progress");
  document.querySelector(".audit-progress span").style.width = "0";
  document.querySelector("#audit-items").replaceChildren(
    ...["HTTPS enabled", "Mobile friendly", "Page speed", "Meta descriptions"].map((name) => {
      const row = createElement("div", "audit-item");
      row.append(createElement("span", "audit-indicator pending-indicator", "·"));
      row.append(createElement("span", "", name));
      row.append(createElement("strong", "audit-result pending-result", noData));
      return row;
    }),
  );
  document.querySelector("#broken-links-summary").replaceChildren(createElement("strong", "", noData));
  document.querySelector("#broken-links-list").replaceChildren(createElement("div", "empty-card-message", noData));
  setText("#competitor-results", noData);
  document.querySelector("#competitor-results").className = "empty-visualization";
  setText(".competitors-card .card-description", noData);
  setText("#recommendation-results", noData);
  document.querySelector("#recommendation-results").className = "empty-visualization";
  setText(".recommendations-card .card-description", noData);
  setText(".recommendations-card .new-badge", noData);
  ["#score-technical", "#score-content", "#score-on-page", "#score-mobile", "#score-speed"].forEach((selector) => setText(selector, noData));
  setText("#score-analysis-summary", "Data unavailable · Analyze a website to see score calculations and audit findings.");
  setText("#score-formula-summary", noData);
  document.querySelector("#score-breakdown-chart").replaceChildren(createElement("p", "score-panel-empty", noData));
  document.querySelector("#score-category-explanations").replaceChildren(createElement("p", "", noData));
  ["passed", "warning", "failed"].forEach((status) => {
    setText(`#${status}-check-count`, noData);
    document.querySelector(`#${status}-checks`).replaceChildren(createElement("p", "", noData));
  });
  setText("#analysis-history-status", "Data unavailable · Analysis history appears after a website is analyzed.");
  document.querySelector("#analysis-history-list").replaceChildren(createElement("p", "", noData));
  refreshAnalysisButton.disabled = !lastAnalyzedUrl;
  setText("#keyword-rankings-details", noData);
  setText("#local-results", noData);
  setText("#performance-results", noData);
  setText("#calendar-results", noData);
  setText("#gsc-monthly-report", noData);
  setText("#gsc-connection-detail", noData);
  setText("#backlinks-value", noData);
  setText(".backlinks-card .metric-caption", "No data available · No backlink data provider is connected.");
  document.querySelector("#all-recommendations-button").disabled = true;
  const analysisStatus = document.querySelector(".analysis-status");
  analysisStatus.classList.add("no-data");
  analysisStatus.classList.remove("analysis-complete");
  analysisStatus.lastChild.textContent = ` ${noData.toUpperCase()}`;
  setText(".welcome-subtitle", "Analyze a website to view its SEO data.");
}

function renderTrafficHistory(history) {
  const container = document.querySelector("#organic-traffic-chart");
  const points = Array.isArray(history)
    ? history.map((item) => getNumericValue(item?.value)).filter((value) => value !== null)
    : [];

  if (!points.length) {
    container.className = "chart-wrap empty-chart";
    container.setAttribute("role", "img");
    container.setAttribute("aria-label", noData);
    container.replaceChildren(createElement("span", "", noData));
    return;
  }

  const width = 500;
  const height = 126;
  const max = Math.max(...points);
  const min = Math.min(...points);
  const range = max - min || 1;
  const coordinates = points.map((value, index) => ({
    x: points.length === 1 ? width / 2 : (index / (points.length - 1)) * width,
    y: height - 12 - ((value - min) / range) * (height - 24),
  }));
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", "traffic-chart");
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  svg.setAttribute("preserveAspectRatio", "none");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", coordinates.map((point, index) => `${index ? "L" : "M"}${point.x},${point.y}`).join(" "));
  path.setAttribute("fill", "none");
  path.setAttribute("stroke", "#8b6ceb");
  path.setAttribute("stroke-width", "2.5");
  path.setAttribute("vector-effect", "non-scaling-stroke");
  path.setAttribute("stroke-linecap", "round");
  svg.append(path);

  container.className = "chart-wrap";
  container.setAttribute("role", "img");
  container.setAttribute("aria-label", "Organic traffic history returned by the analysis service");
  container.replaceChildren(svg);
}

function renderAudit(technicalAudit) {
  const score = getMetricValue(technicalAudit?.score, ["value"]);
  const numericScore = getNumericValue(score);
  const validScore = numericScore !== null && numericScore >= 0 && numericScore <= 100;
  setText("#technical-audit-score", validScore ? formatValue(numericScore) : noData);
  const progress = document.querySelector(".audit-progress");
  const progressValue = validScore ? numericScore : null;
  progress.classList.toggle("empty-progress", progressValue === null);
  progress.querySelector("span").style.width = progressValue === null ? "0" : `${progressValue}%`;

  const checks = Array.isArray(technicalAudit?.checks) ? technicalAudit.checks : [];
  const rows = checks.map((check) => {
    const name = typeof check?.name === "string" ? check.name : noData;
    const status = typeof check?.status === "string" ? check.status : noData;
    const passed = ["pass", "passed", "ok"].includes(status.toLowerCase());
    const failed = ["fail", "failed", "error"].includes(status.toLowerCase());
    const indicatorClass = passed ? "passed" : failed ? "needs-work" : "pending-indicator";
    const resultClass = passed ? "" : failed ? "needs-work-text" : "pending-result";
    const row = createElement("div", "audit-item");
    if (typeof check?.detail === "string") row.title = check.detail;
    row.append(createElement("span", `audit-indicator ${indicatorClass}`, passed ? "✓" : failed ? "!" : "·"));
    row.append(createElement("span", "", name));
    row.append(createElement("strong", `audit-result ${resultClass}`, status));
    return row;
  });
  if (!rows.length) {
    rows.push(createElement("div", "empty-card-message", noData));
  }
  document.querySelector("#audit-items").replaceChildren(...rows);
  setText("#page-speed-detail", technicalAudit?.pageSpeed?.detail || noData);
}

function renderBrokenLinks(brokenLinks) {
  const total = getMetricValue(brokenLinks?.total);
  const critical = getMetricValue(brokenLinks?.critical);
  const links = Array.isArray(brokenLinks?.links) ? brokenLinks.links : [];
  const unverified = links.filter((link) => link?.status !== 404).length;
  const summary = document.querySelector("#broken-links-summary");
  summary.replaceChildren(
    createElement("strong", "", total === null ? noData : formatValue(total)),
    createElement(
      "span",
      "",
      `${critical === null ? noData : `${formatValue(critical)} confirmed 404`}${unverified ? ` · ${formatValue(unverified)} not confirmed` : ""}`,
    ),
  );

  if (!links.length) {
    document.querySelector("#broken-links-list").replaceChildren(createElement("div", "empty-card-message", noData));
    return;
  }

  const rows = links.map((link) => {
    const row = createElement("div");
    const confirmed404 = link?.status === 404;
    row.append(createElement("span", `link-status${confirmed404 ? "" : " warning-status"}`));
    row.append(createElement("span", "truncated-url", typeof link?.url === "string" ? link.url : noData));
    const statusText = confirmed404
      ? "HTTP 404"
      : typeof link?.status === "number"
        ? `Not a 404 · HTTP ${link.status}`
        : `Not verified · ${formatValue(link?.status)}`;
    row.append(createElement("span", `http-code${confirmed404 ? "" : " unverified-status"}`, statusText));
    return row;
  });
  document.querySelector("#broken-links-list").replaceChildren(...rows);
}

function renderCompetitors(competitors) {
  const container = document.querySelector("#competitor-results");
  if (!Array.isArray(competitors) || competitors.length === 0) {
    container.className = "empty-visualization";
    container.textContent = noData;
    return;
  }

  const list = createElement("div", "data-list");
  competitors.forEach((competitor) => {
    const row = createElement("div", "data-row");
    row.append(createElement("strong", "", typeof competitor?.domain === "string" ? competitor.domain : noData));
    row.append(createElement("span", "", `Visibility: ${formatValue(competitor?.visibility)}`));
    list.append(row);
  });
  container.className = "";
  container.replaceChildren(list);
}

function renderRecommendations(recommendations, canResolve) {
  const container = document.querySelector("#recommendation-results");
  if (!Array.isArray(recommendations) || recommendations.length === 0) {
    container.className = "empty-visualization";
    container.textContent = noData;
    document.querySelector("#all-recommendations-button").disabled = true;
    setText(".recommendations-card .new-badge", noData);
    return;
  }

  const list = createElement("div", "data-list");
  recommendations.forEach((recommendation) => {
    const row = createElement("article", "recommendation-item");
    row.append(createElement("div", "recommendation-result-copy"));
    const copy = row.firstElementChild;
    copy.append(createElement("h4", "", typeof recommendation?.title === "string" ? recommendation.title : noData));
    copy.append(createElement("p", "", typeof recommendation?.description === "string" ? recommendation.description : noData));
    if (Array.isArray(recommendation?.steps) && recommendation.steps.length) {
      const steps = createElement("ol", "recommendation-steps");
      recommendation.steps.forEach((step) => steps.append(createElement("li", "", step)));
      copy.append(steps);
    }
    if (recommendation?.estimated_effort) {
      copy.append(createElement("p", "effort-estimate", `${recommendation.estimated_effort}${recommendation.effort_is_estimate ? " (estimate)" : ""}`));
    }
    const priority = typeof recommendation?.priority === "string" ? recommendation.priority : "";
    if (priority) copy.append(createElement("span", `priority-label ${priority.toLowerCase()}-priority`, priority));
    const resolveButton = createElement("button", "resolve-issue-button", recommendation.resolved ? "Mark unresolved" : "Mark resolved");
    resolveButton.type = "button";
    resolveButton.dataset.issueId = recommendation.issue_id || "";
    resolveButton.dataset.resolved = String(Boolean(recommendation.resolved));
    resolveButton.dataset.canResolve = String(canResolve);
    resolveButton.disabled = !recommendation.issue_id || !canResolve;
    copy.append(resolveButton);
    list.append(row);
  });
  container.className = "";
  container.replaceChildren(list);
  document.querySelector("#all-recommendations-button").disabled = false;
  setText(".recommendations-card .new-badge", `${recommendations.length} issues`);
  setText(".recommendations-card .card-description", "Rule-based recommendations derived from actual audit findings. Effort values are estimates.");
}

function renderContent(content) {
  const topicDetails = document.querySelector("#keyword-rankings-details");
  const topicClusters = Array.isArray(content?.topicClusters) ? content.topicClusters : [];
  const blogTopicSuggestions = Array.isArray(content?.blogTopicSuggestions) ? content.blogTopicSuggestions : [];
  setText(
    "#keyword-rankings-value",
    topicClusters.length ? `${topicClusters.length} observed topics` : blogTopicSuggestions.length ? `${blogTopicSuggestions.length} suggested topics` : noData,
  );
  setText(
    ".keywords-card .metric-caption",
    topicClusters.length ? "Extracted from crawled titles and headings; not ranking data." : blogTopicSuggestions.length ? "Suggestions derived from user-provided competitor pages." : noData,
  );
  topicDetails.replaceChildren();
  if (!topicClusters.length && !blogTopicSuggestions.length) {
    topicDetails.textContent = noData;
  } else {
    topicClusters.slice(0, 12).forEach((topic) => {
      const row = createElement("div", "data-row");
      row.append(createElement("strong", "", topic.topic || noData));
      row.append(createElement("span", "", "Observed topic"));
      topicDetails.append(row);
    });
  }
  blogTopicSuggestions.slice(0, 8).forEach((suggestion) => {
    const row = createElement("div", "data-row");
    row.append(createElement("strong", "", suggestion.topic || noData));
    row.append(createElement("span", "", suggestion.source || "Suggested topic"));
    topicDetails.append(row);
  });

  const competitorResults = document.querySelector("#competitor-results");
  const gaps = Array.isArray(content?.contentGaps) ? content.contentGaps : [];
  const competitors = Array.isArray(content?.competitors) ? content.competitors : [];
  competitorResults.replaceChildren();
  if (!competitors.length && !gaps.length) {
    competitorResults.className = "empty-visualization";
    competitorResults.textContent = noData;
  } else {
    competitorResults.className = "data-list";
    competitors.forEach((competitor) => {
      const row = createElement("div", "data-row");
      row.append(createElement("strong", "", competitor.domain || noData));
      row.append(createElement("span", "", competitor.error || "Crawled competitor page"));
      competitorResults.append(row);
    });
    gaps.forEach((topic) => {
      const row = createElement("div", "data-row");
      row.append(createElement("strong", "", topic));
      row.append(createElement("span", "", "Observed competitor topic — suggestion, not ranking data"));
      competitorResults.append(row);
    });
  }
  setText(".competitors-card .card-description", content?.sourceNote || noData);
}

function renderLocalSeo(localSeo) {
  const container = document.querySelector("#local-results");
  container.replaceChildren();
  const structuredData = localSeo?.structured_data;
  if (structuredData?.valid && Array.isArray(structuredData.records)) {
    structuredData.records.forEach((record) => {
      const row = createElement("div", "data-row");
      const detail = [record.name, record.address, record.telephone].filter(Boolean).join(" · ");
      row.append(createElement("strong", "", detail || noData));
      row.append(createElement("span", "", "Extracted from website JSON-LD"));
      container.append(row);
    });
  }

  Object.entries(localSeo?.consistency || {}).forEach(([field, result]) => {
    const label = field === "telephone" ? "Phone" : field[0].toUpperCase() + field.slice(1);
    const values = Array.isArray(result.values) ? result.values.join(" · ") : "";
    const row = createElement("div", "data-row");
    row.append(createElement("strong", "", `${label}: ${values || noData}`));
    row.append(createElement("span", "", result.consistent === null ? noData : result.consistent ? "Consistent across crawled pages" : "Inconsistent across crawled pages"));
    container.append(row);
  });

  Object.entries(localSeo?.provided_detail_comparison || {}).forEach(([field, result]) => {
    const row = createElement("div", "data-row");
    row.append(createElement("strong", "", `${field.replace("business_", "")}: ${result.provided}`));
    row.append(createElement("span", "", result.matches_site === null ? "No structured data to compare" : result.matches_site ? "Matches website data" : "Does not match website data"));
    container.append(row);
  });

  (localSeo?.suggestions || []).forEach((suggestion) => {
    const row = createElement("div", "data-row");
    row.append(createElement("strong", "", suggestion.suggestion));
    row.append(createElement("span", "", `${suggestion.type} · ${suggestion.source}`));
    container.append(row);
  });
  if (!container.childElementCount) container.textContent = noData;
  if (localSeo?.directory_consistency?.detail) {
    container.append(createElement("p", "module-note", localSeo.directory_consistency.detail));
  }
}

function renderPerformance(performance, monthlyReport) {
  const container = document.querySelector("#performance-results");
  container.replaceChildren();
  const summary = createElement("div", "performance-summary");
  [
    ["Clicks", performance.clicks],
    ["Impressions", performance.impressions],
    ["CTR", typeof performance.ctr === "number" ? `${(performance.ctr * 100).toFixed(2)}%` : null],
    ["Average position", performance.averagePosition],
  ].forEach(([label, value]) => {
    const item = createElement("div", "performance-metric");
    item.append(createElement("span", "", label));
    item.append(createElement("strong", "", formatValue(value)));
    summary.append(item);
  });
  container.append(summary);
  const report = document.querySelector("#gsc-monthly-report");
  if (report) {
    report.textContent = monthlyReport?.available
      ? `Monthly Search Console report · ${formatValue(monthlyReport.summary?.clicks)} clicks · ${formatValue(monthlyReport.summary?.impressions)} impressions · ${monthlyReport.period}`
      : `No full-month report for this date range. Select a complete calendar month. Source: Google Search Console.`;
  }

  const losing = Array.isArray(performance.pagesLosingClicks) ? performance.pagesLosingClicks : [];
  container.append(createElement("h4", "performance-subheading", "Pages losing clicks compared with the previous period"));
  if (!losing.length) container.append(createElement("div", "empty-card-message", noData));
  losing.forEach((page) => {
    const row = createElement("div", "data-row");
    row.append(createElement("strong", "", page.page));
    row.append(createElement("span", "", `${formatValue(page.clickChange)} clicks · Google Search Console`));
    container.append(row);
  });

  const queries = Array.isArray(performance.queries) ? performance.queries : [];
  setText("#keyword-rankings-value", queries.length ? `${queries.length} Search Console queries` : noData);
  setText(".keywords-card .metric-caption", queries.length ? "Real query impressions and average positions from Search Console." : noData);
  const queryDetails = document.querySelector("#keyword-rankings-details");
  queryDetails.replaceChildren();
  queries.slice(0, 12).forEach((query) => {
    const row = createElement("div", "data-row");
    row.append(createElement("strong", "", query.keys?.[0] || noData));
    row.append(createElement("span", "", `Position ${formatValue(query.position)} · ${formatValue(query.clicks)} clicks`));
    queryDetails.append(row);
  });
  if (!queries.length) queryDetails.textContent = noData;
  setText("#organic-traffic-value", formatValue(performance.clicks));
  setText(".traffic-card .metric-caption", "Clicks reported by Google Search Console.");
  renderTrafficHistory((performance.daily || []).map((item) => ({ value: item.clicks })));
  setText(".updated-label", `${performance.startDate} – ${performance.endDate} · Google Search Console`);
}

async function apiRequest(url, options = {}) {
  const response = await fetch(url, {
    credentials: "same-origin",
    headers: { Accept: "application/json", ...(options.body ? { "Content-Type": "application/json" } : {}) },
    ...options,
  });
  let data;
  try {
    data = await response.json();
  } catch {
    throw new Error("The API returned an invalid response.");
  }
  if (!response.ok) {
    const detail = typeof data.detail === "string" ? data.detail : typeof data.error === "string" ? data.error : `Request failed (HTTP ${response.status}).`;
    throw new Error(detail);
  }
  return data;
}

function renderScoreAnalysis(data) {
  const scores = data.scores || {};
  const breakdown = scores.breakdown || {};
  const categories = [
    ["technical", "Technical SEO"],
    ["content", "Content SEO"],
    ["onPage", "On-page SEO"],
    ["mobilePerformance", "Mobile performance"],
    ["websiteSpeed", "Website speed"],
  ];
  const chart = document.querySelector("#score-breakdown-chart");
  const categoryExplanations = document.querySelector("#score-category-explanations");
  const chartRows = [];
  const explanationCards = [];

  categories.forEach(([key, label]) => {
    const category = breakdown[key] || {};
    const value = getNumericValue(category.score ?? scores[key]);
    const row = createElement("div", "score-chart-row");
    const heading = createElement("div", "score-chart-label");
    heading.append(
      createElement("span", "", label),
      createElement("strong", "", value === null ? "Data unavailable" : `${value}/100`),
    );
    const track = createElement("div", "score-chart-track");
    track.setAttribute("role", "progressbar");
    track.setAttribute("aria-label", `${label} score`);
    track.setAttribute("aria-valuemin", "0");
    track.setAttribute("aria-valuemax", "100");
    if (value === null || value < 0 || value > 100) {
      track.setAttribute("aria-valuetext", "Data unavailable");
    } else {
      track.setAttribute("aria-valuenow", String(value));
    }
    const fill = createElement("span", "score-chart-fill");
    if (value !== null && value >= 0 && value <= 100) fill.style.width = `${value}%`;
    track.append(fill);
    row.append(heading, track);
    chartRows.push(row);

    const explanation = createElement("article", "score-category-card");
    explanation.append(
      createElement("h4", "", label),
      createElement("p", "score-category-value", value === null ? "Data unavailable" : `${value}/100`),
      createElement("p", "score-category-formula", category.formula || "Data unavailable"),
      createElement("p", "score-category-copy", category.explanation || "Data unavailable"),
    );
    explanationCards.push(explanation);
  });
  chart.replaceChildren(...chartRows);

  const overall = breakdown.overall || {};
  setText("#score-formula-summary", overall.formula || "Data unavailable");
  categoryExplanations.replaceChildren(...explanationCards);
  const checkedAt = typeof data.createdAt === "string" ? new Date(data.createdAt) : null;
  const dateLabel = checkedAt && !Number.isNaN(checkedAt.getTime())
    ? new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(checkedAt)
    : "Analysis date unavailable";
  setText("#score-analysis-summary", `${data.url || "Website URL unavailable"} · ${dateLabel}`);

  const checks = Array.isArray(data.checks) ? data.checks : [];
  const groups = [
    ["passed", (check) => check.passed === true, "Passed"],
    ["warning", (check) => check.passed === null, "Warning"],
    ["failed", (check) => check.passed === false, "Failed"],
  ];
  groups.forEach(([key, predicate, label]) => {
    const matches = checks.filter(predicate);
    setText(`#${key}-check-count`, String(matches.length));
    const container = document.querySelector(`#${key}-checks`);
    if (matches.length === 0) {
      container.replaceChildren(createElement("p", "", `No ${label.toLowerCase()} checks returned.`));
      return;
    }
    container.replaceChildren(...matches.map((check) => {
      const item = createElement("article", "score-check-item");
      item.append(
        createElement("strong", "", check.name || check.code || "Audit check"),
        createElement("p", "", check.detail || "Finding unavailable"),
      );
      return item;
    }));
  });
}

async function loadAnalysisHistory(url) {
  const requestedUrl = url;
  const status = document.querySelector("#analysis-history-status");
  const container = document.querySelector("#analysis-history-list");
  if (!url) {
    setText(status, "Data unavailable · Analysis URL is missing.");
    container.replaceChildren(createElement("p", "", noData));
    return;
  }
  setText(status, "Loading saved analyses…");
  try {
    const response = await apiRequest(`/api/analysis-history?url=${encodeURIComponent(url)}`);
    if (currentAnalysisUrl !== requestedUrl) return;
    const history = Array.isArray(response.history) ? response.history : [];
    if (history.length === 0) {
      setText(status, "No saved analyses are available for this website.");
      container.replaceChildren(createElement("p", "", "No data available"));
      return;
    }
    setText(status, `Saved analyses for ${url}`);
    container.replaceChildren(...history.map((item) => {
      const row = createElement("article", "analysis-history-row");
      const date = item.createdAt ? new Date(item.createdAt) : null;
      const dateText = date && !Number.isNaN(date.getTime())
        ? new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(date)
        : "Analysis date unavailable";
      const score = getNumericValue(item.scores?.overall);
      row.append(
        createElement("span", "", dateText),
        createElement("span", "", score === null ? "Overall score unavailable" : `Overall score: ${score}/100`),
      );
      return row;
    }));
  } catch (error) {
    if (currentAnalysisUrl !== requestedUrl) return;
    setText(status, `Analysis history unavailable: ${error.message}`);
    container.replaceChildren(createElement("p", "", "Saved history could not be retrieved."));
  }
}

function renderResults(responseData, hostname, analyzedUrl) {
  const data = responseData?.results && typeof responseData.results === "object"
    ? responseData.results
    : responseData?.data && typeof responseData.data === "object"
      ? responseData.data
      : responseData;
  const fields = ["scores", "checks", "technicalAudit", "recommendations", "localSeo", "content", "brokenLinks"];
  const hasData = fields.some((field) => {
    const value = data?.[field];
    return hasActualValue(value);
  });
  if (!data || typeof data !== "object" || !hasData) {
    throw new Error("The analysis service returned no SEO result data.");
  }
  currentAnalysisUrl = typeof data.url === "string" ? data.url : analyzedUrl;
  lastAnalyzedUrl = currentAnalysisUrl;
  refreshAnalysisButton.disabled = !lastAnalyzedUrl;

  const score = getMetricValue(data.scores?.overall, ["value"]);
  const numericScoreValue = getNumericValue(score);
  const numericScore = numericScoreValue !== null && numericScoreValue >= 0 && numericScoreValue <= 100
    ? numericScoreValue
    : null;
  if (numericScore !== null) {
    const ring = document.querySelector("#seo-score-ring");
    const degrees = numericScore * 3.6;
    ring.classList.remove("empty");
    ring.style.background = `conic-gradient(#8b6ceb 0deg ${degrees}deg, #eee9fa ${degrees}deg 360deg)`;
    ring.setAttribute("aria-label", `SEO score: ${numericScore} out of 100`);
    setText(".score-ring-inner strong", formatValue(numericScore));
    setText(".score-ring-inner span", "out of 100");
    setText("#seo-score-status", "Analysis result");
    document.querySelector("#seo-score-status").classList.remove("pending-status");
    setText(".score-footer span", data.scores?.overall_method || hostname);
  }
  [
    ["#score-technical", data.scores?.technical],
    ["#score-content", data.scores?.content],
    ["#score-on-page", data.scores?.onPage],
    ["#score-mobile", data.scores?.mobilePerformance],
    ["#score-speed", data.scores?.websiteSpeed],
  ].forEach(([selector, value]) => setText(selector, value === null || value === undefined ? noData : `${formatValue(value)}/100`));

  renderScoreAnalysis(data);
  loadAnalysisHistory(currentAnalysisUrl);
  renderAudit(data.technicalAudit);
  renderBrokenLinks(data.brokenLinks);
  renderRecommendations(data.recommendations, responseData.persistence === "MongoDB");
  renderContent(data.content);
  renderLocalSeo(data.localSeo);

  setText(".updated-label", data.createdAt || noData);
  setText("#backlinks-value", noData);
  setText(".backlinks-card .metric-caption", "No data available · No backlink data provider is connected.");
  setText(".welcome-subtitle", `Analysis results for ${hostname}`);
  const analysisStatus = document.querySelector(".analysis-status");
  analysisStatus.classList.remove("no-data");
  analysisStatus.classList.add("analysis-complete");
  analysisStatus.lastChild.textContent = " ANALYSIS COMPLETE";
  setText(".traffic-card .metric-caption", `No Search Console clicks available · Crawl response latency ${formatValue(data.crawl?.responseTimeMs)} ms (not a speed score)`);
  if (responseData.persistence === "disabled") showToast("Analysis complete. MongoDB is not configured; analysis history, issues, and calendars will not persist.", "success");
  else showToast(`Analysis results received for ${hostname}.`, "success");
}

function setLoading(isLoading) {
  analyzeButton.disabled = isLoading;
  analyzeButton.classList.toggle("is-loading", isLoading);
  analyzeButton.setAttribute("aria-busy", String(isLoading));
  analyzeButton.querySelector("span:not(.button-spinner)").textContent = isLoading
    ? "Analyzing website…"
    : "Analyze website";
}

websiteInput.addEventListener("input", () => {
  websiteInput.removeAttribute("aria-invalid");
  currentAnalysisUrl = "";
  lastAnalyzedUrl = "";
  refreshAnalysisButton.disabled = true;
});

function setRefreshLoading(isLoading) {
  refreshAnalysisButton.disabled = isLoading || !lastAnalyzedUrl;
  refreshAnalysisButton.classList.toggle("is-loading", isLoading);
  refreshAnalysisButton.setAttribute("aria-busy", String(isLoading));
}

async function analyzeWebsite(websiteUrl, isRefresh = false) {
  const validationError = getWebsiteUrlError(websiteUrl);
  if (validationError) {
    if (!isRefresh) {
      websiteInput.setAttribute("aria-invalid", "true");
      websiteInput.focus();
    }
    showToast(validationError, "error");
    return;
  }

  let endpoint;
  try {
    endpoint = getAnalysisEndpoint();
  } catch (error) {
    resetDashboard(!isRefresh);
    showToast(error.message, "error");
    return;
  }

  const normalizedUrl = new URL(websiteUrl).href;
  if (!isRefresh) lastAnalyzedUrl = "";
  resetDashboard(!isRefresh);
  setLoading(true);
  setRefreshLoading(true);
  const controller = new AbortController();
  const requestTimeout = window.setTimeout(() => controller.abort(), 360000);
  try {
    const response = await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({
        url: normalizedUrl,
        competitor_urls: document.querySelector("#competitor-urls").value.split(/\r?\n/).map((value) => value.trim()).filter(Boolean),
        business_name: document.querySelector("#business-name").value.trim() || null,
        business_address: document.querySelector("#business-address").value.trim() || null,
        business_phone: document.querySelector("#business-phone").value.trim() || null,
        business_location: document.querySelector("#business-location").value.trim() || null,
      }),
      credentials: "same-origin",
      signal: controller.signal,
    });

    let responseData;
    try {
      responseData = await response.json();
    } catch {
      throw new Error("The analysis service returned an invalid response.");
    }

    if (!response.ok) {
      const serverMessage = typeof responseData?.detail === "string" ? responseData.detail : typeof responseData?.error === "string" ? responseData.error : "";
      throw new Error(serverMessage || `Analysis failed (HTTP ${response.status}).`);
    }

    if (responseData?.success === false) {
      throw new Error(typeof responseData.error === "string" ? responseData.error : "The analysis service could not analyze this website.");
    }

    const hostname = new URL(websiteUrl).hostname;
    renderResults(responseData, hostname, normalizedUrl);
    lastAnalyzedUrl = currentAnalysisUrl;
  } catch (error) {
    if (!isRefresh) lastAnalyzedUrl = "";
    resetDashboard(!isRefresh);
    const message = error?.name === "AbortError"
      ? "The analysis request timed out. Please try again."
      : error instanceof Error
        ? error.message
        : "The analysis could not be completed.";
    showToast(message, "error");
  } finally {
    window.clearTimeout(requestTimeout);
    setLoading(false);
    setRefreshLoading(false);
  }
}

analyzeForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  await analyzeWebsite(websiteInput.value.trim());
});

refreshAnalysisButton.addEventListener("click", async () => {
  if (lastAnalyzedUrl) await analyzeWebsite(lastAnalyzedUrl, true);
});

const technicalAuditForm = document.querySelector("#technical-audit-form");
const technicalAuditInput = document.querySelector("#technical-audit-url");
const technicalAuditButton = document.querySelector("#technical-audit-button");
const technicalAuditEmpty = document.querySelector("#technical-audit-empty");
const technicalAuditMessage = document.querySelector("#technical-audit-message");
const technicalAuditTableWrap = document.querySelector("#technical-audit-table-wrap");
const technicalAuditRows = document.querySelector("#technical-audit-results");

function renderTechnicalAudit(audit) {
  if (!audit || !Array.isArray(audit.checks) || audit.checks.length === 0) {
    throw new Error("The audit service returned no check results.");
  }

  const rows = audit.checks.map((check) => {
    const row = document.createElement("tr");
    const name = createElement("td", "", typeof check.name === "string" ? check.name : noData);
    const status = createElement("td", "", typeof check.status === "string" ? check.status : noData);
    status.dataset.status = typeof check.status === "string" ? check.status : "";
    const finding = createElement("td", "", typeof check.finding === "string" ? check.finding : noData);
    const correction = createElement(
      "td",
      "",
      typeof check.recommendedCorrection === "string" ? check.recommendedCorrection : noData,
    );
    row.append(name, status, finding, correction);
    return row;
  });
  technicalAuditRows.replaceChildren(...rows);
  technicalAuditEmpty.hidden = true;
  technicalAuditMessage.hidden = true;
  technicalAuditTableWrap.hidden = false;

  renderAudit({
    score: audit.score,
    checks: audit.checks.map((check) => ({
      name: check.name,
      status: check.status,
      detail: check.finding,
    })),
  });

  const auditedHost = new URL(audit.url).hostname;
  const scoreText = typeof audit.score === "number" ? ` Rule-based technical score: ${audit.score}/100.` : "";
  technicalAuditEmpty.textContent = `Audit complete for ${auditedHost}.${scoreText}`;
  technicalAuditEmpty.classList.add("is-complete");
  technicalAuditEmpty.hidden = false;
}

function setTechnicalAuditLoading(isLoading) {
  technicalAuditButton.disabled = isLoading;
  technicalAuditButton.setAttribute("aria-busy", String(isLoading));
  technicalAuditForm.classList.toggle("is-loading", isLoading);
  if (!isLoading) {
    technicalAuditButton.querySelector("span:first-child").textContent = "Start audit";
  }
}

technicalAuditInput.addEventListener("input", () => {
  technicalAuditInput.removeAttribute("aria-invalid");
});

technicalAuditForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const websiteUrl = technicalAuditInput.value.trim();
  const validationError = getWebsiteUrlError(websiteUrl);
  if (validationError) {
    technicalAuditInput.setAttribute("aria-invalid", "true");
    technicalAuditInput.focus();
    technicalAuditMessage.textContent = validationError;
    technicalAuditMessage.hidden = false;
    return;
  }

  let endpoint;
  try {
    endpoint = getTechnicalAuditEndpoint();
  } catch (error) {
    technicalAuditMessage.textContent = error.message;
    technicalAuditMessage.hidden = false;
    return;
  }

  technicalAuditInput.removeAttribute("aria-invalid");
  technicalAuditMessage.hidden = true;
  technicalAuditTableWrap.hidden = true;
  technicalAuditEmpty.classList.remove("is-complete");
  technicalAuditEmpty.textContent = "Checking the submitted website. Unreachable links are reported as unverified, not broken.";
  technicalAuditEmpty.hidden = false;
  setTechnicalAuditLoading(true);
  const controller = new AbortController();
  const requestTimeout = window.setTimeout(() => controller.abort(), 360000);

  try {
    const response = await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      credentials: "same-origin",
      signal: controller.signal,
      body: JSON.stringify({ url: new URL(websiteUrl).href }),
    });

    let responseData;
    try {
      responseData = await response.json();
    } catch {
      throw new Error("The technical audit service returned an invalid response.");
    }

    if (!response.ok) {
      const detail = typeof responseData?.detail === "string"
        ? responseData.detail
        : `The technical audit failed (HTTP ${response.status}).`;
      throw new Error(detail);
    }

    renderTechnicalAudit(responseData.audit);
    showToast(`Technical audit completed for ${new URL(responseData.audit.url).hostname}.`, "success");
  } catch (error) {
    const message = error?.name === "AbortError"
      ? "The technical audit request timed out. Please try again."
      : error instanceof Error
        ? error.message
        : "The technical audit could not be completed.";
    technicalAuditTableWrap.hidden = true;
    technicalAuditEmpty.hidden = true;
    technicalAuditMessage.textContent = message;
    technicalAuditMessage.hidden = false;
  } finally {
    window.clearTimeout(requestTimeout);
    setTechnicalAuditLoading(false);
  }
});

document.querySelector("#all-recommendations-button").addEventListener("click", () => {
  document.querySelector("#recommendation-results").scrollIntoView({ behavior: "smooth", block: "nearest" });
});

document.querySelector(".profile-button").addEventListener("click", () => {
  showToast("No account is connected.");
});

document.querySelector("#recommendation-results").addEventListener("click", async (event) => {
  const button = event.target.closest(".resolve-issue-button");
  if (!button) return;
  const validationError = getWebsiteUrlError(websiteInput.value.trim());
  if (!currentAnalysisUrl || validationError) {
    showToast("Run an analysis before updating an issue.", "error");
    return;
  }
  const resolved = button.dataset.resolved !== "true";
  button.disabled = true;
  try {
    await apiRequest(`/api/issues/${encodeURIComponent(button.dataset.issueId)}?url=${encodeURIComponent(currentAnalysisUrl)}`, {
      method: "PATCH",
      body: JSON.stringify({ resolved }),
    });
    button.dataset.resolved = String(resolved);
    button.textContent = resolved ? "Mark unresolved" : "Mark resolved";
    showToast(resolved ? "Issue marked as resolved." : "Issue reopened.", "success");
  } catch (error) {
    showToast(error.message, "error");
  } finally {
    button.disabled = false;
  }
});

document.querySelector("#gsc-connect").addEventListener("click", async () => {
  try {
    const status = await apiRequest("/api/search-console/status");
    if (status.connected) {
      showToast("Google Search Console is already connected.");
    } else if (!status.configured) {
      showToast(status.detail, "error");
    } else {
      window.location.assign("/api/search-console/connect");
    }
  } catch (error) {
    showToast(error.message, "error");
  }
});

document.querySelector("#gsc-performance-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  if (!form.reportValidity()) return;
  const submitButton = form.querySelector('button[type="submit"]');
  submitButton.disabled = true;
  try {
    const result = await apiRequest("/api/search-console/performance", {
      method: "POST",
      body: JSON.stringify({
        site_url: document.querySelector("#gsc-site-url").value.trim(),
        start_date: document.querySelector("#gsc-start-date").value,
        end_date: document.querySelector("#gsc-end-date").value,
      }),
    });
    renderPerformance(result.performance, result.monthlyReport);
    showToast("Search Console performance loaded.", "success");
  } catch (error) {
    showToast(error.message, "error");
  } finally {
    submitButton.disabled = false;
  }
});

document.querySelector("#content-calendar-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  if (!form.reportValidity()) return;
  const submitButton = form.querySelector('button[type="submit"]');
  submitButton.disabled = true;
  try {
    const result = await apiRequest("/api/content-calendar", {
      method: "POST",
      body: JSON.stringify({
        topics: document.querySelector("#calendar-topics").value.split(/\r?\n/).map((topic) => topic.trim()).filter(Boolean),
        first_publish_date: document.querySelector("#calendar-start-date").value,
        interval_days: Number(document.querySelector("#calendar-interval").value),
      }),
    });
    const container = document.querySelector("#calendar-results");
    container.replaceChildren();
    result.calendar.forEach((item) => {
      const row = createElement("div", "data-row");
      row.append(createElement("strong", "", item.topic));
      row.append(createElement("span", "", item.publishDate));
      container.append(row);
    });
    if (result.persistence === "disabled") showToast("Calendar created from your topics; MongoDB is not configured, so it was not saved.", "info");
    else showToast("Content calendar saved.", "success");
  } catch (error) {
    showToast(error.message, "error");
  } finally {
    submitButton.disabled = false;
  }
});

apiRequest("/api/search-console/status")
  .then((status) => {
    const element = document.querySelector("#gsc-status");
    element.textContent = status.connected ? "Connected" : status.configured ? "Not connected" : "Setup required";
    element.classList.toggle("connected", status.connected);
    setText("#gsc-connection-detail", status.detail);
  })
  .catch(() => {
    document.querySelector("#gsc-status").textContent = "Backend unavailable";
  });
