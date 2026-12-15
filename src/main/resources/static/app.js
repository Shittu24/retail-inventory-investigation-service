"use strict";

// No framework or browser storage: credentials live only in this page's memory.
// Every API operation still passes through Spring Security on the server.
const ui = (id) => document.getElementById(id);
const state = {
  authorization: null,
  user: null,
  page: 0,
  selected: null,
  historyCursor: 0,
  sessionVersion: 0,
  busy: false,
};
const statusNames = {
  OPEN: "Open",
  IN_PROGRESS: "In progress",
  RESOLVED: "Resolved",
};
const formatDate = (value) =>
  value
    ? new Date(value).toLocaleString([], {
        year: "numeric",
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      })
    : "—";
const signedNumber = (value) => (value > 0 ? `+${value}` : String(value));

// Render all API-supplied content as text, never HTML (including notes/history).
function element(tag, text = "", className = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}

function message(id, text) {
  ui(id).textContent = text;
  ui(id).hidden = !text;
}

function notice(text, isError = false) {
  ui("notice").className = isError ? "notice error" : "notice";
  message("notice", text);
}

function signOut(reason = "") {
  state.sessionVersion += 1;
  state.authorization = null;
  state.user = null;
  state.selected = null;
  state.page = 0;
  document.querySelectorAll("dialog[open]").forEach((dialog) => dialog.close());
  ui("workspace").hidden = true;
  ui("login-view").hidden = false;
  ui("login-form").elements.password.value = "";
  ui("investigation-rows").replaceChildren();
  ui("history-list").replaceChildren();
  ui("outbox-list").replaceChildren();
  ui("receipt-list").replaceChildren();
  ui("detail-facts").replaceChildren();
  ui("source-evidence-facts").replaceChildren();
  ui("source-evidence-note").textContent = "";
  ui("analytics-content").hidden = true;
  ui("analytics-review-form").hidden = true;
  ui("analytics-message").textContent = "";
  ui("analytics-facts").replaceChildren();
  ui("analytics-days").replaceChildren();
  for (const id of [
    "detail-description",
    "detail-resolution",
    "detail-title",
    "detail-status",
    "detail-priority",
    "detail-expected",
    "detail-counted",
    "detail-variance",
  ])
    ui(id).textContent = "";
  for (const id of [
    "create-form",
    "assignment-form",
    "comment-form",
    "resolution-form",
  ])
    ui(id).reset();
  ui("detail-content").hidden = true;
  message("login-error", reason);
  ui("login-form").elements.username.focus();
}

async function request(path, method = "GET", body = null) {
  const version = state.sessionVersion;
  const headers = {
    Authorization: state.authorization,
    "X-Requested-With": "XMLHttpRequest",
  };
  // Basic authentication can clear a prior token. Obtain a fresh token and
  // retain the same-origin session cookie before each write.
  if (method !== "GET") {
    const csrf = await request("/csrf");
    headers[csrf.headerName] = csrf.token;
    headers["Content-Type"] = "application/json";
  }
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 20000);
  try {
    const response = await fetch(path, {
      method,
      headers,
      credentials: "same-origin",
      cache: "no-store",
      signal: controller.signal,
      body: body === null ? undefined : JSON.stringify(body),
    });
    const text = await response.text();
    if (version !== state.sessionVersion)
      throw new Error("The account changed. Sign in again to continue.");
    let data = null;
    try {
      data = text ? JSON.parse(text) : null;
    } catch (_) {
      /* Some security failures have no JSON. */
    }
    if (!response.ok) {
      if (response.status === 401) {
        signOut(
          "Sign-in failed or expired. Check your configured username and password.",
        );
      }
      const fallback = {
        401: "Check your username and password.",
        403: "You do not have access to this action, or the security token is no longer valid. Refresh and try again.",
        404: "This investigation could not be found.",
        409: "The record conflicts with an existing record or has changed. Refresh before trying again.",
        503: "The investigation store is unavailable. Try refreshing when service is restored.",
      };
      throw new Error(
        data?.detail ||
          fallback[response.status] ||
          `Request failed (HTTP ${response.status}).`,
      );
    }
    return data;
  } catch (error) {
    if (error.name === "AbortError" || error instanceof TypeError) {
      throw new Error(
        method === "GET"
          ? "Cannot reach the service. Check that the local application is running, then refresh."
          : "The response was interrupted. The change may have saved. Check the queue or history before retrying; no automatic retry was made.",
      );
    }
    throw error;
  } finally {
    clearTimeout(timeout);
  }
}

// Serialize user operations to avoid overlapping CSRF writes and double clicks.
async function task(action, errorId = null, button = null) {
  if (state.busy) return;
  state.busy = true;
  document.body.classList.add("is-busy");
  ui("workspace").setAttribute("aria-busy", "true");
  if (button) button.disabled = true;
  if (errorId) message(errorId, "");
  try {
    await action();
  } catch (error) {
    if (!state.user) message("login-error", error.message);
    else if (errorId) message(errorId, error.message);
    else notice(error.message, true);
  } finally {
    state.busy = false;
    document.body.classList.remove("is-busy");
    ui("workspace").setAttribute("aria-busy", "false");
    if (button) button.disabled = false;
  }
}

ui("login-form").addEventListener("submit", (event) => {
  event.preventDefault();
  task(
    async () => {
      const form = event.target;
      const username = form.elements.username.value.trim();
      // Encode UTF-8 before Base64 so non-ASCII passwords work too.
      const bytes = new TextEncoder().encode(
        `${username}:${form.elements.password.value}`,
      );
      state.authorization =
        "Basic " +
        btoa(Array.from(bytes, (byte) => String.fromCharCode(byte)).join(""));
      try {
        state.user = await request("/api/me");
      } catch (error) {
        state.authorization = null;
        throw error;
      }
      form.elements.password.value = "";
      state.page = 0;
      ui("filters").reset();
      ui("login-view").hidden = true;
      ui("workspace").hidden = false;
      ui("account-name").textContent = state.user.username;
      ui("account-role").textContent =
        state.user.role === "MANAGER" ? "MANAGER" : "ASSOCIATE";
      ui("new-investigation").hidden = state.user.role !== "MANAGER";
      ui("nav-notifications").hidden = state.user.role !== "MANAGER";
      ui("scope-note").textContent =
        state.user.role === "MANAGER"
          ? "Preserve the evidence. Give every discrepancy a clear next step."
          : "Your assigned investigations. Keep each follow-up documented.";
      switchView("investigations");
      await loadList();
      ui("nav-investigations").focus();
    },
    "login-error",
    event.submitter,
  );
});
ui("sign-out").addEventListener("click", () => signOut());

function switchView(name) {
  for (const view of ["investigations", "notifications"]) {
    ui(`${view}-view`).hidden = name !== view;
    ui(`nav-${view}`).classList.toggle("active", name === view);
    if (name === view) ui(`nav-${view}`).setAttribute("aria-current", "page");
    else ui(`nav-${view}`).removeAttribute("aria-current");
  }
  ui("breadcrumb").textContent =
    name === "investigations"
      ? "Workspace / Investigations"
      : "Workspace / Notification activity";
  notice("");
}

async function loadList() {
  ui("investigation-table").hidden = true;
  ui("investigation-rows").replaceChildren();
  message("list-message", "Loading investigations…");
  for (const id of ["total", "open", "progress", "resolved"])
    ui(`metric-${id}`).textContent = "—";
  ui("next-page").disabled = true;
  ui("previous-page").disabled = true;
  const query = new URLSearchParams({ page: state.page, size: 10 });
  for (const [key, value] of new FormData(ui("filters"))) {
    if (value.trim()) query.set(key, value.trim());
  }
  let result;
  try {
    result = await request(`/investigations?${query}`);
  } catch (error) {
    message("list-message", "Queue unavailable. Refresh to try again.");
    throw error;
  }
  const items = result.items;
  ui("metric-total").textContent = items.length;
  for (const [id, status] of [
    ["open", "OPEN"],
    ["progress", "IN_PROGRESS"],
    ["resolved", "RESOLVED"],
  ]) {
    ui(`metric-${id}`).textContent = items.filter(
      (item) => item.status === status,
    ).length;
  }
  message(
    "list-message",
    items.length
      ? ""
      : "No investigations on this page. Try different filters, go back a page, or create a new investigation if you are a manager.",
  );
  ui("investigation-table").hidden = items.length === 0;
  for (const item of items) {
    const row = element("tr");
    const product = element("td");
    product.append(element("strong", item.sku), element("small", item.storeId));
    const status = element("td");
    status.append(
      element("span", statusNames[item.status], `badge ${item.status}`),
    );
    const created = element("td", formatDate(item.createdAt));
    const action = element("td");
    const button = element("button", "View →", "row-button");
    button.setAttribute("aria-label", `View ${item.sku} at ${item.storeId}`);
    button.addEventListener("click", () =>
      task(async () => {
        ui("detail-content").hidden = true;
        message("detail-error", "");
        ui("detail-title").textContent = "Loading investigation…";
        ui("detail-dialog").showModal();
        await loadDetail(item.id);
      }, "detail-error"),
    );
    action.append(button);
    row.append(
      product,
      status,
      element("td", item.priority, `priority-${item.priority}`),
      element(
        "td",
        signedNumber(item.varianceQuantity),
        item.varianceQuantity < 0 ? "variance-negative" : "variance-positive",
      ),
      element("td", item.assignee || "Unassigned"),
      created,
      action,
    );
    ui("investigation-rows").append(row);
  }
  ui("page-label").textContent =
    `Page ${result.page + 1} · ${items.length} shown`;
  ui("previous-page").disabled = result.page === 0;
  ui("next-page").disabled = !result.hasNext || result.page >= 100000;
}

ui("filters").addEventListener("submit", (event) => {
  event.preventDefault();
  task(async () => {
    state.page = 0;
    notice("");
    await loadList();
  });
});
ui("reset-filters").addEventListener("click", () =>
  task(async () => {
    ui("filters").reset();
    state.page = 0;
    notice("");
    await loadList();
  }),
);
ui("refresh-list").addEventListener("click", () =>
  task(async () => {
    notice("");
    await loadList();
  }),
);
ui("previous-page").addEventListener("click", () =>
  task(async () => {
    state.page = Math.max(0, state.page - 1);
    await loadList();
  }),
);
ui("next-page").addEventListener("click", () =>
  task(async () => {
    state.page += 1;
    await loadList();
  }),
);
ui("nav-investigations").addEventListener("click", () =>
  task(async () => {
    switchView("investigations");
    await loadList();
  }),
);

function localDateInput() {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 16);
}

document
  .querySelectorAll("[data-close]")
  .forEach((button) =>
    button.addEventListener("click", () => ui(button.dataset.close).close()),
  );
ui("new-investigation").addEventListener("click", () => {
  if (state.busy) return;
  ui("create-form").reset();
  ui("create-form").elements.observedAt.value = localDateInput();
  message("create-error", "");
  previewVariance();
  ui("create-dialog").showModal();
});
ui("fill-sample").addEventListener("click", () => {
  const form = ui("create-form");
  const sample = {
    storeId: "ST-0001",
    sku: "SKU-00001",
    expectedQuantity: 92,
    countedQuantity: 89,
    priority: "HIGH",
    observedAt: localDateInput(),
    description:
      "Sample count: 89 units found against 92 expected. Cause not yet established.",
    sourceSystem: "browser-demo",
    sourceRunId: `demo-${crypto.randomUUID()}`,
    reconciliationId: "count-001",
  };
  for (const [key, value] of Object.entries(sample))
    form.elements[key].value = value;
  previewVariance();
});
function previewVariance() {
  const form = ui("create-form");
  const expected = form.elements.expectedQuantity.value;
  const counted = form.elements.countedQuantity.value;
  ui("variance-preview").textContent =
    expected === "" || counted === ""
      ? "Enter both counts to preview the variance."
      : `Variance: ${signedNumber(Number(counted) - Number(expected))} units · counted minus expected`;
}
ui("create-form").addEventListener("input", previewVariance);
ui("create-form").addEventListener("submit", (event) => {
  event.preventDefault();
  task(
    async () => {
      const form = event.target;
      const body = Object.fromEntries(new FormData(form));
      body.expectedQuantity = Number(body.expectedQuantity);
      body.countedQuantity = Number(body.countedQuantity);
      if (body.expectedQuantity === body.countedQuantity)
        throw new Error(
          "The counts agree. An investigation requires a discrepancy.",
        );
      if (!body.description.trim())
        throw new Error("Please describe the count difference.");
      body.observedAt = new Date(body.observedAt).toISOString();
      await request("/investigations", "POST", body);
      ui("create-dialog").close();
      form.reset();
      ui("filters").reset();
      state.page = 0;
      try {
        await loadList();
        notice(
          "Investigation created. Open the record to assign its follow-up.",
        );
      } catch (error) {
        notice(
          `Investigation created, but the queue could not refresh. ${error.message}`,
          true,
        );
      }
    },
    "create-error",
    event.submitter,
  );
});

async function loadDetail(id) {
  ui("detail-content").hidden = true;
  const item = await request(`/investigations/${id}`);
  const history = await request(`/investigations/${id}/history?size=20`);
  state.selected = item;
  ui("ai-section").hidden = state.user.role !== "MANAGER";
  ui("ai-result").replaceChildren();
  ui("ai-error").textContent = "";
  ui("detail-title").textContent = item.sku;
  ui("detail-status").textContent = statusNames[item.status];
  ui("detail-status").className = `badge ${item.status}`;
  ui("detail-priority").textContent = `${item.priority} PRIORITY`;
  ui("detail-expected").textContent = item.expectedQuantity;
  ui("detail-counted").textContent = item.countedQuantity;
  ui("detail-variance").textContent = signedNumber(item.varianceQuantity);
  ui("detail-description").textContent = item.description;
  ui("detail-facts").replaceChildren();
  for (const [label, value] of [
    ["Store", item.storeId],
    ["Assigned to", item.assignee || "Unassigned"],
    ["Observed", formatDate(item.observedAt)],
    ["Created", formatDate(item.createdAt)],
    ["Record ID", item.id],
  ]) {
    ui("detail-facts").append(element("dt", label), element("dd", value));
  }
  // Source labels describe provenance, not a model's opinion about the case.
  const fromPhase1 = item.sourceSystem === "phase1-reconciliation";
  const fromPhase2 = item.sourceSystem === "phase2-reconciliation";
  ui("source-evidence-note").textContent = fromPhase1
    ? "Imported Phase 1 count evidence. Expected stock is the balance before count correction. Priority is an import setting, not a risk prediction."
    : fromPhase2
      ? "Imported Phase 2 observed count evidence. Expected stock includes receipts and sales before correction. Predictions are separate context below."
      : "Evidence supplied by the creating client. The source reference identifies the original count; it does not establish the cause of the discrepancy.";
  ui("source-evidence-facts").replaceChildren();
  for (const [label, value] of [
    ["Source system", item.sourceSystem],
    [fromPhase1 ? "Dataset ID (import namespace)" : "Source run", item.sourceRunId],
    ["Original count ID", item.reconciliationId],
    ["Observation timestamp (with offset)", item.observedAt],
  ]) {
    ui("source-evidence-facts").append(element("dt", label), element("dd", value));
  }
  ui("resolution-section").hidden = item.status !== "RESOLVED";
  ui("detail-resolution").textContent = item.resolution || "";
  ui("workflow-section").hidden = item.status === "RESOLVED";
  ui("assignment-form").hidden = state.user.role !== "MANAGER";
  ui("assignment-form").elements.assignee.value = item.assignee || "";
  ui("start-investigation").hidden = item.status !== "OPEN" || !item.assignee;
  ui("start-hint").textContent =
    item.status === "OPEN" && !item.assignee
      ? "Assign an associate before starting this investigation."
      : "";
  ui("resolution-form").hidden = item.status !== "IN_PROGRESS";
  ui("comment-form").reset();
  ui("resolution-form").reset();
  ui("history-list").replaceChildren();
  if (!history.length)
    ui("history-list").append(
      element(
        "li",
        "No workflow activity yet. The original count is recorded above.",
      ),
    );
  appendHistory(history);
  ui("detail-content").hidden = false;
  await loadAnalytics(id);
}

async function loadAnalytics(id, reviewDate = "") {
  ui("ai-result").replaceChildren();
  ui("ai-error").textContent = "";
  ui("analytics-content").hidden = true;
  ui("analytics-facts").replaceChildren();
  ui("analytics-days").replaceChildren();
  ui("analytics-message").textContent = "Loading analytical context…";
  try {
    const suffix = reviewDate ? `?reviewDate=${encodeURIComponent(reviewDate)}` : "";
    const view = await request(`/investigations/${id}/analytics-context${suffix}`);
    if (!view.snapshot) {
      ui("analytics-review-form").hidden = !reviewDate;
      ui("analytics-message").textContent = reviewDate
        ? "No prediction snapshot was available on this simulation review date."
        : "No compatible prediction snapshot is attached. Missing context does not mean low risk.";
      return;
    }
    const data = view.snapshot.data;
    ui("analytics-review-form").hidden = false;
    ui("analytics-review-date").value = view.reviewDate;
    ui("analytics-message").textContent = "Reviewing saved model output using the simulation date below, not today's calendar date.";
    for (const [label, value] of [
      ["Simulation run", data.runId], ["Snapshot as of (day end)", data.asOf],
      ["Training labels end", data.trainingLabelsEnd],
      ["Attached by", view.snapshot.attachedBy],
      ["Risk model SHA-256", data.risk.modelSha256],
      ["Forecast model SHA-256", data.forecast.modelSha256],
    ]) {
      ui("analytics-facts").append(element("dt", label), element("dd", value));
    }
    const risk = data.risk;
    const riskFreshness = view.riskFreshness === "EXPIRED" ? "EXPIRED - historical context only" : "Within its target window";
    ui("analytics-risk").textContent = risk.coverage === "UNKNOWN"
      ? "UNKNOWN - no completed counts in the prior 28 days; no risk class is presented."
      : `${risk.riskClass} predicted risk · ${riskFreshness}. Target: ${risk.targetStart} to ${risk.targetEnd}. Prior 28-day completed counts: ${risk.completedCountsLast28Days}.`;
    ui("analytics-probabilities").textContent = risk.coverage === "UNKNOWN" ? "" :
      `Model probabilities: LOW ${(risk.pLow * 100).toFixed(1)}% · MEDIUM ${(risk.pMedium * 100).toFixed(1)}% · HIGH ${(risk.pHigh * 100).toFixed(1)}%.`;
    const forecast = data.forecast;
    const sum = forecast.days.reduce((total, day) => total + day.predictedUnits, 0);
    ui("analytics-forecast").textContent = forecast.coverage === "UNAVAILABLE"
      ? "Forecast unavailable; no zero forecast is substituted."
      : `${sum.toFixed(1)} predicted units across the original 14-day horizon. ${view.forecastFreshness === "EXPIRED" ? "EXPIRED - historical context only." : "Within its target window."}`;
    for (const day of forecast.days) {
      const row = element("tr");
      row.append(element("td", day.targetDate), element("td", day.predictedUnits.toFixed(2)));
      ui("analytics-days").append(row);
    }
    ui("analytics-content").hidden = false;
  } catch {
    // The original evidence remains usable if this optional read fails.
    ui("analytics-review-form").hidden = true;
    ui("analytics-message").textContent = "Analytical context is temporarily unavailable. Original count evidence remains visible.";
  }
}

ui("analytics-review-form").addEventListener("submit", (event) => {
  event.preventDefault();
  task(() => loadAnalytics(state.selected.id, ui("analytics-review-date").value), "detail-error");
});

function appendHistory(history) {
  for (const event of history) {
    const entry = element("li");
    entry.append(
      element(
        "strong",
        `${event.eventType.replaceAll("_", " ")} · ${event.actor}`,
      ),
      element("small", formatDate(event.createdAt)),
      element("p", event.details),
    );
    ui("history-list").append(entry);
  }
  state.historyCursor = history.length
    ? history[history.length - 1].id
    : state.historyCursor;
  ui("more-history").hidden = history.length < 20;
  ui("more-history").textContent = "Load more activity";
}
ui("more-history").addEventListener("click", () =>
  task(async () => {
    appendHistory(
      await request(
        `/investigations/${state.selected.id}/history?size=20&afterId=${state.historyCursor}`,
      ),
    );
  }, "detail-error"),
);
ui("refresh-detail").addEventListener("click", () =>
  task(() => loadDetail(state.selected.id), "detail-error"),
);

async function changeWorkflow(suffix, body) {
  const id = state.selected.id;
  for (const value of Object.values(body))
    if (typeof value === "string" && !value.trim())
      throw new Error("Please enter a value, not only spaces.");
  await request(`/investigations/${id}/${suffix}`, "POST", body);
  try {
    await loadDetail(id);
    await loadList();
    notice("Investigation updated. Its original count evidence is unchanged.");
  } catch (error) {
    throw new Error(
      `The change was saved, but the view could not refresh. ${error.message}`,
    );
  }
}
for (const [id, endpoint] of [
  ["assignment-form", "assignment"],
  ["comment-form", "comments"],
  ["resolution-form", "resolution"],
]) {
  ui(id).addEventListener("submit", (event) => {
    event.preventDefault();
    task(
      () =>
        changeWorkflow(
          endpoint,
          Object.fromEntries(new FormData(event.target)),
        ),
      "detail-error",
      event.submitter,
    );
  });
}
ui("start-investigation").addEventListener("click", (event) =>
  task(() => changeWorkflow("start", {}), "detail-error", event.currentTarget),
);

async function loadNotifications() {
  ui("outbox-list").replaceChildren();
  ui("receipt-list").replaceChildren();
  message("notification-message", "Loading activity…");
  let outbox, receipts;
  try {
    [outbox, receipts] = await Promise.all([
      request("/operations/outbox"),
      request("/operations/notifications"),
    ]);
  } catch (error) {
    message(
      "notification-message",
      "Activity unavailable. Refresh to try again.",
    );
    throw error;
  }
  message("notification-message", "");
  if (!outbox.length)
    ui("outbox-list").append(
      element(
        "p",
        "No resolution events yet. Resolve an investigation to create an event.",
        "empty-state",
      ),
    );
  if (!receipts.length)
    ui("receipt-list").append(
      element(
        "p",
        "No worker receipts yet. The notification worker and RabbitMQ must be running to process events.",
        "empty-state",
      ),
    );
  for (const event of outbox) {
    const row = element("div", "", "activity-item");
    row.append(
      element(
        "span",
        event.published_at ? "Broker confirmed" : "Awaiting publisher",
        "badge",
      ),
      element("strong", `Retry attempts: ${event.attempts}`),
      element("p", `Investigation: ${event.investigation_id}`),
      element("p", `Event: ${event.event_id}`),
      element("p", `Created ${formatDate(event.created_at)}`),
    );
    if (event.last_error)
      row.append(element("p", `Last publish error: ${event.last_error}`));
    ui("outbox-list").append(row);
  }
  for (const receipt of receipts) {
    const row = element("div", "", "activity-item");
    row.append(
      element("strong", "Simulated notification recorded"),
      element("p", `Investigation: ${receipt.investigation_id}`),
      element("p", `Event: ${receipt.event_id}`),
      element("p", formatDate(receipt.recorded_at)),
    );
    ui("receipt-list").append(row);
  }
}
ui("nav-notifications").addEventListener("click", () =>
  task(async () => {
    switchView("notifications");
    await loadNotifications();
  }),
);
ui("refresh-notifications").addEventListener("click", () =>
  task(async () => {
    notice("");
    await loadNotifications();
  }),
);

// The server returns validated, fixed wording rather than arbitrary model text.
ui("ai-generate").addEventListener("click", (event) => {
  task(async () => {
    ui("ai-result").replaceChildren();
    const id = state.selected.id;
    const date = ui("analytics-review-form").hidden ? "" : ui("analytics-review-date").value;
    const suffix = date ? `?reviewDate=${encodeURIComponent(date)}` : "";
    const draft = await request(`/investigations/${id}/ai-briefing${suffix}`, "POST", {});
    if (state.selected?.id !== id) return;
    ui("ai-result").append(element("p", `Draft generated ${formatDate(draft.generatedAt)}. Review before acting.`));
    const facts = element("ul");
    for (const fact of draft.facts) facts.append(element("li", `[${fact.reference}] ${fact.text}`));
    ui("ai-result").append(facts, element("h4", "Suggested checks - not actions taken"));
    const checks = element("ol");
    for (const check of draft.suggestedChecks) checks.append(element("li", `${check.text} [${check.references.join(", ")}]`));
    ui("ai-result").append(checks);
  }, "ai-error", event.currentTarget);
});
