const state = {
  limit: 24,
  offset: 0,
  total: 0,
  pollTimer: null,
};

const $ = (id) => document.getElementById(id);

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function formatSalary(job) {
  if (!job.has_salary_info) return null;
  const cur = job.currency || "";
  if (job.salary_min != null && job.salary_max != null) {
    return `${Number(job.salary_min).toLocaleString()} - ${Number(job.salary_max).toLocaleString()} ${cur}`;
  }
  if (job.salary_min != null) {
    return `${Number(job.salary_min).toLocaleString()}+ ${cur}`;
  }
  return null;
}

function formatDate(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "—" : d.toISOString().slice(0, 16).replace("T", " ");
}

async function apiGet(path) {
  const res = await fetch(path);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

function switchTab(tabName) {
  document.querySelectorAll(".nav-tab").forEach((btn) => {
    const active = btn.dataset.tab === tabName;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-selected", String(active));
  });
  document.querySelectorAll(".tab-panel").forEach((panel) => {
    panel.classList.toggle("active", panel.id === `tab-${tabName}`);
  });
}

async function loadHealth() {
  try {
    const data = await apiGet("/api/health");
    const pill = $("health-pill");
    const text = $("health-text");
    if (data.pipeline_running) {
      pill.classList.add("status-running");
      text.textContent = "Pipeline Running";
      if (!state.pollTimer) {
        state.pollTimer = setInterval(async () => {
          await loadHealth();
          await loadRuns();
          await loadAnalytics();
          await loadJobs();
        }, 3000);
      }
    } else {
      pill.classList.remove("status-running");
      text.textContent = "Ready";
      if (state.pollTimer) {
        clearInterval(state.pollTimer);
        state.pollTimer = null;
      }
    }
  } catch {
    $("health-text").textContent = "Offline";
  }
}

async function loadAnalytics() {
  const data = await apiGet("/api/analytics");
  $("kpi-active").textContent = data.active_jobs.toLocaleString();
  $("kpi-companies").textContent = data.total_companies.toLocaleString();
  $("kpi-remote").textContent = data.remote_jobs.toLocaleString();
  $("kpi-salary").textContent = data.jobs_with_salary.toLocaleString();

  renderBarChart("chart-skills", data.top_skills, (skillName) => {
    $("filter-skill").value = skillName;
    state.offset = 0;
    switchTab("explorer");
    loadJobs();
  });
  renderBarChart("chart-countries", data.by_country);
  renderBarChart("chart-seniority", data.by_seniority);
  renderBarChart("chart-companies", data.top_companies);

  const tbody = $("table-salary");
  if (!data.salary_by_currency.length) {
    tbody.innerHTML = '<tr><td colspan="4" class="muted">No disclosed salaries yet.</td></tr>';
  } else {
    tbody.innerHTML = data.salary_by_currency
      .map(
        (row) => `
        <tr>
          <td><strong>${escapeHtml(row.currency)}</strong></td>
          <td>${row.count}</td>
          <td>${row.avg_min != null ? Number(row.avg_min).toLocaleString() : "—"}</td>
          <td>${row.avg_max != null ? Number(row.avg_max).toLocaleString() : "—"}</td>
        </tr>`
      )
      .join("");
  }
}

function renderBarChart(containerId, buckets, onClickItem) {
  const el = $(containerId);
  if (!buckets || !buckets.length) {
    el.innerHTML = '<div class="muted">No data available yet. Run the pipeline to populate analytics.</div>';
    return;
  }
  const max = Math.max(...buckets.map((b) => b.count), 1);
  el.innerHTML = buckets
    .map((b) => {
      const pct = Math.round((b.count / max) * 100);
      return `
        <div class="bar-row ${onClickItem ? "clickable" : ""}" data-name="${escapeHtml(b.name)}">
          <div class="bar-label" title="${escapeHtml(b.name)}">${escapeHtml(b.name)}</div>
          <div class="bar-track"><div class="bar-fill" style="width:${pct}%"></div></div>
          <div class="bar-count">${b.count}</div>
        </div>`;
    })
    .join("");

  if (onClickItem) {
    el.querySelectorAll(".bar-row.clickable").forEach((row) => {
      row.addEventListener("click", () => onClickItem(row.dataset.name));
    });
  }
}

async function loadJobs() {
  const params = new URLSearchParams({
    limit: String(state.limit),
    offset: String(state.offset),
  });
  const q = $("filter-q").value.trim();
  const country = $("filter-country").value;
  const seniority = $("filter-seniority").value;
  const skill = $("filter-skill").value.trim();
  const remote = $("filter-remote").checked;

  if (q) params.set("q", q);
  if (country) params.set("country", country);
  if (seniority) params.set("seniority", seniority);
  if (skill) params.set("skill", skill);
  if (remote) params.set("remote", "true");

  const data = await apiGet(`/api/jobs?${params.toString()}`);
  state.total = data.total;

  const pageNum = Math.floor(state.offset / state.limit) + 1;
  const totalPages = Math.max(1, Math.ceil(data.total / state.limit));
  $("results-count").textContent = `Showing ${data.items.length} of ${data.total} active job(s)`;
  $("page-info").textContent = `Page ${pageNum} of ${totalPages}`;
  $("page-prev").disabled = state.offset === 0;
  $("page-next").disabled = state.offset + state.limit >= data.total;

  const grid = $("jobs-grid");
  if (!data.items.length) {
    grid.innerHTML = `
      <div class="empty-state">
        <h3>No matching jobs found</h3>
        <p>Try adjusting filters or head to <strong>Pipeline Control</strong> to run a fresh scrape.</p>
      </div>`;
    return;
  }

  grid.innerHTML = data.items
    .map((job) => {
      const salary = formatSalary(job);
      const loc = [job.city, job.country].filter(Boolean).join(", ") || job.location || "MENA";
      const skillsHtml = (job.skills || [])
        .slice(0, 5)
        .map((s) => `<span class="badge badge-accent">${escapeHtml(s)}</span>`)
        .join("");
      return `
        <article class="job-card" data-job-id="${escapeHtml(job.job_id)}">
          <div class="job-card-top">
            <div>
              <h3 class="job-title">${escapeHtml(job.title)}</h3>
              <div class="job-company">${escapeHtml(job.company)} · ${escapeHtml(loc)}</div>
            </div>
            <span class="badge">${escapeHtml(job.source)}</span>
          </div>
          <div class="badges">
            ${job.seniority ? `<span class="badge">${escapeHtml(job.seniority)}</span>` : ""}
            ${job.is_remote ? `<span class="badge badge-success">Remote</span>` : ""}
            ${job.work_arrangement && !job.is_remote ? `<span class="badge">${escapeHtml(job.work_arrangement)}</span>` : ""}
            ${salary ? `<span class="badge badge-warning">${escapeHtml(salary)}</span>` : ""}
          </div>
          <div class="badges">${skillsHtml}</div>
        </article>`;
    })
    .join("");

  grid.querySelectorAll(".job-card").forEach((card) => {
    card.addEventListener("click", () => openJobDrawer(card.dataset.jobId));
  });
}

async function openJobDrawer(jobId) {
  const job = await apiGet(`/api/jobs/${encodeURIComponent(jobId)}`);
  $("drawer-title").textContent = job.title;
  const loc = [job.city, job.country].filter(Boolean).join(", ") || job.location || "MENA";
  $("drawer-subtitle").textContent = `${job.company} · ${loc} · Source: ${job.source}`;

  const salary = formatSalary(job) || "Not disclosed";
  const skillsHtml = (job.skills || [])
    .map((s) => `<span class="badge badge-accent">${escapeHtml(s)}</span>`)
    .join(" ");

  $("drawer-body").innerHTML = `
    <div class="badges">
      ${job.seniority ? `<span class="badge">Seniority: ${escapeHtml(job.seniority)}</span>` : ""}
      ${job.job_type ? `<span class="badge">${escapeHtml(job.job_type)}</span>` : ""}
      ${job.work_arrangement ? `<span class="badge badge-success">${escapeHtml(job.work_arrangement)}</span>` : ""}
      <span class="badge badge-warning">Salary: ${escapeHtml(salary)}</span>
    </div>
    <div>
      <strong>Skills</strong>
      <div class="badges" style="margin-top:6px;">${skillsHtml || '<span class="muted">None extracted</span>'}</div>
    </div>
    <div>
      <strong>Description</strong>
      <div class="drawer-desc" style="margin-top:6px;">${escapeHtml(job.description)}</div>
    </div>
    <div class="muted">
      First seen: ${formatDate(job.first_seen_at)} UTC · Last seen: ${formatDate(job.last_seen_at)} UTC
    </div>
    <div>
      <a href="${escapeHtml(job.source_url)}" target="_blank" rel="noopener" class="btn btn-primary">
        View Original Posting ↗
      </a>
    </div>
  `;

  $("drawer-backdrop").classList.remove("hidden");
  $("job-drawer").classList.remove("hidden");
  $("job-drawer").setAttribute("aria-hidden", "false");
}

function closeDrawer() {
  $("drawer-backdrop").classList.add("hidden");
  $("job-drawer").classList.add("hidden");
  $("job-drawer").setAttribute("aria-hidden", "true");
}

async function loadSites() {
  const sites = await apiGet("/api/sites");
  $("table-sites").innerHTML = sites
    .map(
      (s) => `
      <tr>
        <td><strong>${escapeHtml(s.name)}</strong></td>
        <td><span class="badge ${s.registered ? "badge-success" : ""}">${s.registered ? "registered" : "planned"}</span></td>
        <td><span class="badge ${s.enabled ? "badge-accent" : ""}">${s.enabled ? "enabled" : "disabled"}</span></td>
        <td>${escapeHtml(s.fetch_mode)}</td>
        <td>${s.rate_limit}</td>
      </tr>`
    )
    .join("");
}

async function loadRuns() {
  const runs = await apiGet("/api/runs?limit=20");
  const tbody = $("table-runs");
  if (!runs.length) {
    tbody.innerHTML = '<tr><td colspan="8" class="muted">No pipeline runs recorded yet.</td></tr>';
    return;
  }
  tbody.innerHTML = runs
    .map((r) => {
      const badgeCls =
        r.status === "success"
          ? "badge-success"
          : r.status === "failed"
          ? "badge-danger"
          : "badge-warning";
      return `
        <tr>
          <td><code>${escapeHtml(r.run_id)}</code></td>
          <td><span class="badge ${badgeCls}">${escapeHtml(r.status)}</span></td>
          <td>${escapeHtml((r.scrapers_run || []).join(", "))}</td>
          <td>${r.jobs_extracted}</td>
          <td>${r.jobs_transformed}</td>
          <td>${r.jobs_loaded}</td>
          <td>${r.errors_count}</td>
          <td>${formatDate(r.start_time)}</td>
        </tr>`;
    })
    .join("");
}

function wireEvents() {
  document.querySelectorAll(".nav-tab").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  $("theme-toggle").addEventListener("click", () => {
    const html = document.documentElement;
    html.dataset.theme = html.dataset.theme === "dark" ? "light" : "dark";
  });

  $("filter-apply").addEventListener("click", () => {
    state.offset = 0;
    loadJobs();
  });
  $("filter-q").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      state.offset = 0;
      loadJobs();
    }
  });
  $("filter-reset").addEventListener("click", () => {
    $("filter-q").value = "";
    $("filter-country").value = "";
    $("filter-seniority").value = "";
    $("filter-skill").value = "";
    $("filter-remote").checked = false;
    state.offset = 0;
    loadJobs();
  });

  $("page-prev").addEventListener("click", () => {
    state.offset = Math.max(0, state.offset - state.limit);
    loadJobs();
  });
  $("page-next").addEventListener("click", () => {
    state.offset += state.limit;
    loadJobs();
  });

  $("drawer-close").addEventListener("click", closeDrawer);
  $("drawer-backdrop").addEventListener("click", closeDrawer);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeDrawer();
  });

  $("runs-refresh").addEventListener("click", () => {
    loadRuns();
    loadHealth();
  });

  $("pipeline-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const feedback = $("run-feedback");
    const btn = $("run-submit");
    btn.disabled = true;
    feedback.textContent = "Queuing pipeline run...";
    try {
      const res = await fetch("/api/pipeline/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          pages: Number($("run-pages").value) || 1,
          export_csv: $("run-csv").checked,
          mark_stale: $("run-stale").checked,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        feedback.textContent = data.detail || "Failed to start pipeline.";
      } else {
        feedback.textContent = data.message;
        await loadHealth();
        await loadRuns();
      }
    } catch (err) {
      feedback.textContent = `Error: ${err.message}`;
    } finally {
      btn.disabled = false;
    }
  });
}

async function init() {
  wireEvents();
  await Promise.all([loadHealth(), loadAnalytics(), loadJobs(), loadSites(), loadRuns()]);
}

init();
