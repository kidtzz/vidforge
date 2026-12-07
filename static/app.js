const moduleListEl = document.getElementById("module-list");
const moduleTitleEl = document.getElementById("module-title");
const moduleDescEl = document.getElementById("module-desc");
const moduleFormEl = document.getElementById("module-form");

const statusBoxEl = document.getElementById("status-box");
const statusBadgeEl = document.getElementById("status-badge");
const statusStageEl = document.getElementById("status-stage");
const statusPercentEl = document.getElementById("status-percent");
const progressBarEl = document.getElementById("progress-bar");
const statusLogsEl = document.getElementById("status-logs");
const statusErrorEl = document.getElementById("status-error");
const btnCancelJobEl = document.getElementById("btn-cancel-job");
const btnNewJobEl = document.getElementById("btn-new-job");

btnCancelJobEl.onclick = async () => {
  if (!activeModule) return;
  const mJob = jobsByModule[activeModule.id];
  if (!mJob?.jobId) return;
  btnCancelJobEl.disabled = true;
  await fetch(`/api/jobs/${mJob.jobId}/cancel`, { method: "POST" });
};

btnNewJobEl.onclick = () => {
  if (!activeModule) return;
  const modId = activeModule.id;
  if (jobsByModule[modId]?.timer) clearInterval(jobsByModule[modId].timer);
  delete jobsByModule[modId];
  saveActiveJobs();
  statusBoxEl.classList.add("hidden");
  resultsSectionEl.classList.add("hidden");
  resultsGridEl.innerHTML = "";
  moduleFormEl.reset();
  const btn = moduleFormEl.querySelector("button[type='submit']");
  if (btn) btn.disabled = false;
};

const resultsSectionEl = document.getElementById("results-section");
const resultsGridEl = document.getElementById("results-grid");
const btnDownloadZipEl = document.getElementById("btn-download-zip");

document.getElementById("nav-history").onclick = () => showHistory();
const AI_FIELD_NAMES = new Set([
  "llm_provider",
  "llm_model",
  "image_provider",
  "parallel_render",
  "video_encoder",
]);
const aiSettingsByModule = JSON.parse(localStorage.getItem("vidforge_ai_settings") || "{}");
const btnAiSettingsEl = document.getElementById("btn-ai-settings");
const btnUploadCookiesEl = document.getElementById("btn-upload-cookies");
btnUploadCookiesEl.onclick = () => {
  const inp = document.createElement("input");
  inp.type = "file";
  inp.accept = ".txt";
  inp.onchange = async () => {
    if (!inp.files?.[0]) return;
    const fd = new FormData();
    fd.append("file", inp.files[0]);
    const r = await fetch("/api/cookies/upload", { method: "POST", body: fd });
    if (r.ok) alert("cookies.txt tersimpan!");
  };
  inp.click();
};
const aiModalEl = document.getElementById("ai-modal");
const aiModalFieldsEl = document.getElementById("ai-modal-fields");

btnAiSettingsEl.onclick = () => openAiModal();
document.getElementById("btn-close-ai").onclick = () => aiModalEl.classList.add("hidden");
document.getElementById("btn-save-ai").onclick = () => saveAiModal();
const workspaceEl = document.getElementById("workspace");
const historySectionEl = document.getElementById("history-section");
const historyListEl = document.getElementById("history-list");
const analyticsSectionEl = document.getElementById("analytics-section");
const analyticsContentEl = document.getElementById("analytics-content");
const analyticsAccountEl = document.getElementById("analytics-account");
const ttAnalyticsContentEl = document.getElementById("tiktok-analytics-content");
const ttAnalyticsAccountEl = document.getElementById("tiktok-analytics-account");
document.getElementById("nav-analytics").onclick = () => showAnalytics();
analyticsAccountEl.onchange = () => showAnalytics();
ttAnalyticsAccountEl.onchange = () => loadTikTokAnalytics();

let modules = [];
let activeModule = null;
const jobsByModule = {};
const formDraftsByModule = {};

function saveActiveJobs() {
  const toSave = {};
  for (const [mid, info] of Object.entries(jobsByModule)) {
    if (info.jobId && (!info.data || info.data.status === "queued" || info.data.status === "running")) {
      toSave[mid] = info.jobId;
    }
  }
  localStorage.setItem("vidforge_active_jobs", JSON.stringify(toSave));
}

async function init() {
  const res = await fetch("/api/modules");
  modules = await res.json();
  renderSidebar();
  if (modules.length > 0) {
    const saved = JSON.parse(localStorage.getItem("vidforge_active_jobs") || "{}");
    for (const [mid, jid] of Object.entries(saved)) {
      jobsByModule[mid] = { jobId: jid, timer: null, data: null };
      pollModuleJob(mid, jid);
    }
    const lastView = localStorage.getItem("vidforge_last_view");
    if (lastView === "history") {
      showHistory();
    } else if (lastView && lastView.startsWith("module:")) {
      const mid = lastView.slice(7);
      selectModule(modules.some((m) => m.id === mid) ? mid : modules[0].id);
    } else {
      selectModule(modules[0].id);
    }
  } else {
    moduleTitleEl.textContent = "Tidak ada modul";
    moduleDescEl.textContent = "Tambahkan folder modul di direktori modules/.";
  }
}

function renderSidebar() {
  const order = ["youtube_clips", "ai_animation", "affiliate_video"];
  modules.sort((a, b) => {
    const ia = order.indexOf(a.id);
    const ib = order.indexOf(b.id);
    return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib);
  });
  moduleListEl.innerHTML = "";
  modules.forEach((mod) => {
    if (mod.id === "live_clipper") {
      const sep = document.createElement("div");
      sep.style.cssText = "border-top:1px solid var(--border);margin:6px 0;";
      moduleListEl.appendChild(sep);
    }
    const btn = document.createElement("button");
    btn.className = "module-btn";
    btn.textContent = mod.name;
    btn.dataset.id = mod.id;
    btn.onclick = () => selectModule(mod.id);
    moduleListEl.appendChild(btn);
  });
}

function saveCurrentDraft() {
  if (!activeModule) return;
  const draft = {};
  for (const field of activeModule.input_schema) {
    if (AI_FIELD_NAMES.has(field.name) || field.type === "file") continue;
    const el = moduleFormEl.elements[field.name];
    if (el) draft[field.name] = el.value;
  }
  formDraftsByModule[activeModule.id] = draft;
}

function selectModule(moduleId) {
  saveCurrentDraft();
  localStorage.setItem("vidforge_last_view", `module:${moduleId}`);
  resultsSectionEl.style.gridColumn = "";
  workspaceEl.classList.remove("hidden");
  historySectionEl.classList.add("hidden");
  analyticsSectionEl.classList.add("hidden");

  activeModule = modules.find((m) => m.id === moduleId);
  if (!activeModule) return;

  document.querySelectorAll(".module-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.id === moduleId);
  });

  moduleTitleEl.textContent = activeModule.name;
  moduleDescEl.textContent = "";
  btnUploadCookiesEl.classList.toggle("hidden", moduleId !== "live_clipper");
  renderForm(activeModule.input_schema);

  const mJob = jobsByModule[moduleId];
  const submitBtn = moduleFormEl.querySelector("button[type='submit']");
  if (mJob && mJob.data) {
    statusBoxEl.classList.remove("hidden");
    updateStatusUI(mJob.data);
    if (mJob.data.status === "queued" || mJob.data.status === "running") {
      if (submitBtn) submitBtn.disabled = true;
      resultsSectionEl.classList.add("hidden");
    } else if (mJob.data.status === "done") {
      if (submitBtn) submitBtn.disabled = false;
      renderResults(mJob.data.result?.videos || [], mJob.jobId);
    } else {
      if (submitBtn) submitBtn.disabled = false;
      resultsSectionEl.classList.add("hidden");
    }
  } else {
    statusBoxEl.classList.add("hidden");
    resultsSectionEl.classList.add("hidden");
    if (submitBtn) submitBtn.disabled = false;
  }
}

async function loadModuleHistory(moduleId) {
  const el = document.getElementById("module-history");
  if (!el) return;
  const jobs = (await (await fetch("/api/jobs")).json()).filter(
    (j) => j.module_name === moduleId && j.status === "done"
  );
  if (!jobs.length) {
    el.innerHTML = "";
    return;
  }
  el.innerHTML = `<p class="sidebar-label" style="margin:4px 0 0;">RIWAYAT ${escapeHtml(moduleId.toUpperCase())}</p>`;
  jobs.slice(0, 5).forEach((j) => {
    const src = j.input_data?.source_title || j.input_data?.url || j.input_data?.product_name || j.input_data?.topic || j.id;
    const row = document.createElement("div");
    row.className = "status-box";
    row.style.marginTop = "0";
    row.style.padding = "10px 12px";
    row.innerHTML = `
      <div class="status-row" style="margin-bottom:0;">
        <span class="muted" style="margin:0;flex:1;font-size:0.82rem;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escapeHtml(src)}</span>
        <span class="pill">${formatBytes(j.size_bytes || 0)}</span>
        <button type="button" class="btn-icon" onclick="openJobResult('${j.id}')">Buka</button>
        <button type="button" class="btn-icon" style="color:var(--error);" onclick="deleteModuleJob('${j.id}','${moduleId}')">✕</button>
      </div>
    `;
    el.appendChild(row);
  });
}

async function deleteModuleJob(jobId, moduleId) {
  await fetch(`/api/jobs/${jobId}`, { method: "DELETE" });
  loadModuleHistory(moduleId);
}

function buildFieldEl(field, savedVal) {
  const wrapper = document.createElement("div");
  wrapper.className = "field";

  const label = document.createElement("label");
  label.textContent = field.label || field.name;
  label.htmlFor = `field-${field.name}`;
  wrapper.appendChild(label);

  const val = savedVal !== undefined ? savedVal : (field.default ?? "");
  let input;
  if (field.type === "select") {
    input = document.createElement("select");
    (field.options || []).forEach((opt) => {
      const option = document.createElement("option");
      option.value = opt.value;
      option.textContent = opt.label;
      if (opt.value === val) option.selected = true;
      input.appendChild(option);
    });
  } else if (field.type === "textarea") {
    input = document.createElement("textarea");
    input.rows = 3;
    input.value = val;
  } else if (field.type === "file") {
    input = document.createElement("input");
    input.type = "file";
    if (field.multiple) input.multiple = true;
    if (field.accept) input.accept = field.accept;
  } else {
    input = document.createElement("input");
    input.type = field.type || "text";
    input.value = val;
    if (field.min !== undefined) input.min = field.min;
    if (field.max !== undefined) input.max = field.max;
  }

  input.id = `field-${field.name}`;
  input.name = field.name;
  if (field.placeholder) input.placeholder = field.placeholder;
  if (field.required) input.required = true;

  wrapper.appendChild(input);
  return wrapper;
}

function renderForm(schema) {
  moduleFormEl.innerHTML = "";
  const hasAi = schema.some((f) => AI_FIELD_NAMES.has(f.name));
  btnAiSettingsEl.classList.toggle("hidden", !hasAi);

  const draft = (activeModule && formDraftsByModule[activeModule.id]) || {};
  schema
    .filter((f) => !AI_FIELD_NAMES.has(f.name))
    .forEach((field) => {
      moduleFormEl.appendChild(buildFieldEl(field, draft[field.name]));
    });

  const submitBtn = document.createElement("button");
  submitBtn.type = "submit";
  submitBtn.className = "btn-primary";
  submitBtn.textContent = "Buat Video";
  moduleFormEl.appendChild(submitBtn);
}

function openAiModal() {
  if (!activeModule) return;
  aiModalFieldsEl.innerHTML = "";
  const saved = aiSettingsByModule[activeModule.id] || {};
  activeModule.input_schema
    .filter((f) => AI_FIELD_NAMES.has(f.name))
    .forEach((field) => {
      aiModalFieldsEl.appendChild(buildFieldEl(field, saved[field.name]));
    });
  aiModalEl.classList.remove("hidden");
}

function saveAiModal() {
  if (!activeModule) return;
  const saved = {};
  aiModalFieldsEl.querySelectorAll("input, select").forEach((el) => {
    saved[el.name] = el.value;
  });
  aiSettingsByModule[activeModule.id] = saved;
  localStorage.setItem("vidforge_ai_settings", JSON.stringify(aiSettingsByModule));
  aiModalEl.classList.add("hidden");
}

moduleFormEl.onsubmit = async (e) => {
  e.preventDefault();
  if (!activeModule) return;

  const inputData = { ...(aiSettingsByModule[activeModule.id] || {}) };
  for (const field of activeModule.input_schema) {
    if (AI_FIELD_NAMES.has(field.name)) continue;
    const el = moduleFormEl.elements[field.name];
    if (!el) continue;
    if (field.type === "file") {
      if (el.files && el.files.length > 0) {
        const upForm = new FormData();
        for (const f of el.files) upForm.append("files", f);
        const upRes = await fetch("/api/upload", { method: "POST", body: upForm });
        const upJson = await upRes.json();
        inputData[field.name] = upJson.paths || [];
      } else {
        inputData[field.name] = [];
      }
    } else {
      inputData[field.name] = el.value;
    }
  }

  const modId = activeModule.id;
  resultsSectionEl.classList.add("hidden");
  resultsGridEl.innerHTML = "";
  statusBoxEl.classList.remove("hidden");
  statusErrorEl.classList.add("hidden");
  updateStatusUI({ status: "queued", progress: 0, stage: "Mengirim job..." });

  const submitBtn = moduleFormEl.querySelector("button[type='submit']");
  submitBtn.disabled = true;

  try {
    const res = await fetch("/api/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ module_id: modId, input_data: inputData }),
    });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.detail || "Gagal membuat job");
    }
    if (jobsByModule[modId]?.timer) clearInterval(jobsByModule[modId].timer);
    jobsByModule[modId] = { jobId: data.id, timer: null, data };
    saveActiveJobs();
    pollModuleJob(modId, data.id);
  } catch (err) {
    updateStatusUI({
      status: "error",
      progress: 0,
      stage: "Gagal memulai job",
      error: err.message,
    });
    submitBtn.disabled = false;
  }
};

function pollModuleJob(moduleId, jobId) {
  if (jobsByModule[moduleId]?.timer) clearInterval(jobsByModule[moduleId].timer);
  const timer = setInterval(async () => {
    try {
      const res = await fetch(`/api/jobs/${jobId}`);
      if (!res.ok) {
        clearInterval(timer);
        delete jobsByModule[moduleId];
        saveActiveJobs();
        return;
      }
      const job = await res.json();
      jobsByModule[moduleId].data = job;

      if (activeModule && activeModule.id === moduleId) {
        statusBoxEl.classList.remove("hidden");
        updateStatusUI(job);
      }

      if (job.status === "done" || job.status === "error") {
        clearInterval(timer);
        jobsByModule[moduleId].timer = null;
        saveActiveJobs();
        if (activeModule && activeModule.id === moduleId) {
          const btn = moduleFormEl.querySelector("button[type='submit']");
          if (btn) btn.disabled = false;
          if (job.status === "done") renderResults(job.result?.videos || [], jobId);
        }
      }
    } catch (err) {
      clearInterval(timer);
    }
  }, 600);
  jobsByModule[moduleId].timer = timer;
}

function updateStatusUI(job) {
  statusBadgeEl.textContent = job.status;
  statusBadgeEl.className = `pill ${job.status}`;
  statusStageEl.textContent = job.stage || "";
  statusPercentEl.textContent = `${job.progress ?? 0}%`;
  progressBarEl.style.width = `${job.progress ?? 0}%`;

  const isRunning = job.status === "queued" || job.status === "running";
  btnCancelJobEl.classList.toggle("hidden", !isRunning);
  btnCancelJobEl.disabled = false;
  btnNewJobEl.classList.toggle("hidden", isRunning);

  if (job.logs && job.logs.length > 0) {
    statusLogsEl.textContent = job.logs.join("\n");
    statusLogsEl.classList.remove("hidden");
    statusLogsEl.scrollTop = statusLogsEl.scrollHeight;
  } else {
    statusLogsEl.classList.add("hidden");
  }

  if (job.error) {
    statusErrorEl.textContent = job.error;
    statusErrorEl.classList.remove("hidden");
  }
}

function renderResults(videos, jobId) {
  resultsGridEl.innerHTML = "";
  if (!videos.length) {
    btnDownloadZipEl.classList.add("hidden");
    return;
  }
  const jid = jobId || (activeModule && jobsByModule[activeModule.id]?.jobId);
  if (jid) {
    btnDownloadZipEl.href = `/api/jobs/${jid}/download-zip`;
    btnDownloadZipEl.classList.remove("hidden");
  }

  videos.forEach((v) => {
    const card = document.createElement("div");
    card.className = "video-card";
    const thumbBtn = v.thumbnail_url
      ? `<a class="btn-download" style="background:#334155" href="${v.thumbnail_url}" download="${v.filename.replace('.mp4', '_thumb.jpg')}">Download Thumbnail</a>`
      : "";
    const regenBtns = v.scenes_count
      ? `<div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:6px;">${Array.from(
          { length: v.scenes_count },
          (_, i) =>
            `<button type="button" class="btn-download" style="background:#475569;border:none;cursor:pointer;font-size:0.75rem;padding:4px 8px;" onclick="regenScene(${i}, this)">Regen Scene ${i + 1}</button>`
        ).join("")}</div>`
      : "";
    const ytBtn = v.youtube_url
      ? `<a class="btn-download" style="background:#16a34a;color:#fff;" href="${escapeHtml(v.youtube_url)}" target="_blank">✓ Uploaded (Buka Shorts)</a>`
      : (jid
          ? `<div style="display:flex;gap:6px;margin-top:4px;">
               <select class="yt-account" style="background:var(--surface);border:1px solid var(--border);color:var(--text);border-radius:8px;padding:6px 8px;font-size:0.82rem;">
                 <option value="akun1">Akun 1</option>
                 <option value="akun2">Akun 2</option>
                 <option value="akun3">Akun 3</option>
               </select>
               <button type="button" class="btn-download" style="flex:1;margin-top:0;background:#dc2626;color:#fff;border:none;cursor:pointer;" onclick="uploadShort('${jid}', '${escapeHtml(v.filename)}', '${escapeHtml(v.title || v.filename)}', '${escapeHtml((v.caption || '') + ' ' + (v.hashtags || ''))}', this)">Upload ke YouTube</button>
             </div>`
          : "");
    const ttBtn = v.tiktok_uploaded
      ? `<span class="btn-download" style="background:#16a34a;color:#fff;">✓ Sent to TikTok Draft</span>`
      : (jid
          ? `<div style="display:flex;gap:6px;margin-top:4px;">
               <select class="tt-account" style="background:var(--surface);border:1px solid var(--border);color:var(--text);border-radius:8px;padding:6px 8px;font-size:0.82rem;">
                 <option value="akun1">Akun 1</option>
                 <option value="akun2">Akun 2</option>
                 <option value="akun3">Akun 3</option>
               </select>
               <button type="button" class="btn-download" style="flex:1;margin-top:0;background:#0f172a;color:#fff;border:1px solid var(--border);cursor:pointer;" onclick="uploadTikTok('${jid}', '${escapeHtml(v.filename)}', this)">Upload ke TikTok</button>
             </div>`
          : "");
    card.innerHTML = `
      <video src="${v.url}" ${v.thumbnail_url ? `poster="${v.thumbnail_url}"` : ""} controls playsinline></video>
      <div class="video-meta">
        <h4>${escapeHtml(v.title || v.filename)}</h4>
        <p>${escapeHtml(v.caption || "")}</p>
        <div class="hashtags">${escapeHtml(v.hashtags || "")}</div>
        <a class="btn-download" href="${v.url}" download="${v.filename}">Download Video</a>
        ${thumbBtn}
        ${ytBtn}
        ${ttBtn}
        ${regenBtns}
      </div>
    `;
    resultsGridEl.appendChild(card);
  });
  resultsSectionEl.classList.remove("hidden");
}

function escapeHtml(str) {
  return String(str)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

async function regenScene(sceneIndex, btn) {
  if (!currentJobId) return;
  btn.disabled = true;
  const orig = btn.textContent;
  btn.textContent = "Regenerating...";
  try {
    const res = await fetch(`/api/jobs/${currentJobId}/regenerate-scene`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ scene_index: sceneIndex }),
    });
    if (!res.ok) throw new Error("Gagal regenerate scene");
    const vid = btn.closest(".video-card").querySelector("video");
    vid.src = vid.src.split("?")[0] + "?t=" + Date.now();
  } catch (err) {
    alert(err.message);
  } finally {
    btn.disabled = false;
    btn.textContent = orig;
  }
}

function formatBytes(bytes) {
  if (!bytes || bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  const i = Math.min(units.length - 1, Math.floor(Math.log(bytes) / Math.log(1024)));
  return `${(bytes / Math.pow(1024, i)).toFixed(i === 0 ? 0 : 1)} ${units[i]}`;
}

async function showHistory() {
  localStorage.setItem("vidforge_last_view", "history");
  workspaceEl.classList.add("hidden");
  resultsSectionEl.classList.add("hidden");
  analyticsSectionEl.classList.add("hidden");
  historySectionEl.classList.remove("hidden");
  document.querySelectorAll(".module-btn").forEach((b) => b.classList.remove("active"));
  document.getElementById("nav-history").classList.add("active");

  const res = await fetch("/api/jobs");
  const jobs = await res.json();
  const totalBytes = jobs.reduce((acc, j) => acc + (j.size_bytes || 0), 0);

  historyListEl.innerHTML = jobs.length
    ? `<div class="status-box" style="margin-top:0;display:flex;justify-content:space-between;align-items:center;">
         <span>Total Job: <strong>${jobs.length}</strong></span>
         <span>Total Penyimpanan: <strong>${formatBytes(totalBytes)}</strong></span>
       </div>`
    : '<p class="muted">Belum ada riwayat job.</p>';

  jobs.forEach((j) => {
    const card = document.createElement("div");
    card.className = "status-box";
    const errHtml = j.error
      ? `<pre class="error-text" style="white-space:pre-wrap;max-height:120px;overflow:auto;background:#11131a;padding:8px;border-radius:6px;">${escapeHtml(j.error)}</pre>`
      : "";
    const openBtn = j.status === "done" && j.result?.videos?.length
      ? `<button type="button" class="btn-download" style="border:none;cursor:pointer;" onclick="openJobResult('${j.id}')">Buka Hasil</button>`
      : "";
    const src = j.input_data?.source_title || j.input_data?.url || j.input_data?.product_name || j.input_data?.topic || "";
    const titleTxt = src ? `${j.module_name} — ${src}` : j.module_name;
    card.innerHTML = `
      <div class="status-row">
        <span class="pill ${j.status}">${j.status}</span>
        <strong style="flex:1;">${escapeHtml(titleTxt)}</strong>
        <span class="pill">${formatBytes(j.size_bytes || 0)}</span>
        ${openBtn}
        <button type="button" class="btn-download" style="background:#ef4444;border:none;cursor:pointer;" onclick="deleteJob('${j.id}')">Hapus</button>
      </div>
      ${errHtml}
    `;
    historyListEl.appendChild(card);
  });
}

async function openJobResult(jobId) {
  const res = await fetch(`/api/jobs/${jobId}`);
  const job = await res.json();
  historySectionEl.classList.add("hidden");
  workspaceEl.classList.add("hidden");
  resultsSectionEl.style.gridColumn = "1 / -1";
  renderResults(job.result?.videos || [], jobId);
  resultsSectionEl.classList.remove("hidden");
}

async function deleteJob(jobId) {
  await fetch(`/api/jobs/${jobId}`, { method: "DELETE" });
  showHistory();
}

async function showSettings() {
  workspaceEl.classList.add("hidden");
  resultsSectionEl.classList.add("hidden");
  historySectionEl.classList.add("hidden");
  settingsSectionEl.classList.remove("hidden");
  document.querySelectorAll(".module-btn").forEach((b) => b.classList.remove("active"));
  document.getElementById("nav-settings").classList.add("active");

  const res = await fetch("/api/settings");
  const cfg = await res.json();
  settingsFormEl.innerHTML = "";

  const fields = [
    { key: "LLM_PROVIDER", label: "LLM Provider (mock / openai)" },
    { key: "LLM_API_KEY", label: "LLM API Key", type: "password" },
    { key: "LLM_BASE_URL", label: "LLM Base URL" },
    { key: "LLM_MODEL", label: "LLM Model" },
    { key: "TTS_PROVIDER", label: "TTS Provider (mock / openai)" },
    { key: "TTS_API_KEY", label: "TTS API Key", type: "password" },
    { key: "IMAGE_PROVIDER", label: "Image Provider (placeholder / openai)" },
    { key: "IMAGE_API_KEY", label: "Image API Key", type: "password" },
    { key: "FFMPEG_PATH", label: "FFmpeg Path" },
  ];

  fields.forEach((f) => {
    const div = document.createElement("div");
    div.className = "field";
    div.innerHTML = `<label>${f.label}</label><input type="${f.type || "text"}" name="${f.key}" value="${escapeHtml(cfg[f.key] || "")}" />`;
    settingsFormEl.appendChild(div);
  });

  const btn = document.createElement("button");
  btn.type = "submit";
  btn.className = "btn-primary";
  btn.textContent = "Simpan Pengaturan";
  settingsFormEl.appendChild(btn);

  settingsFormEl.onsubmit = async (e) => {
    e.preventDefault();
    const payload = {};
    new FormData(settingsFormEl).forEach((v, k) => { payload[k] = v; });
    const r = await fetch("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (r.ok) alert("Pengaturan disimpan ke .env!");
  };
}

async function uploadShort(jobId, filename, title, description, btn) {
  const accSel = btn.parentElement?.querySelector(".yt-account");
  const account = accSel ? accSel.value : "akun1";
  btn.disabled = true;
  const orig = btn.textContent;
  btn.textContent = "Uploading...";
  try {
    const res = await fetch("/api/youtube/upload", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ job_id: jobId, filename, title, description, privacy_status: "public", account }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Gagal upload ke YouTube");
    btn.textContent = "Terkirim! Buka Shorts";
    btn.style.background = "#16a34a";
    btn.onclick = () => window.open(data.url, "_blank");
  } catch (err) {
    alert(err.message);
    btn.textContent = orig;
  } finally {
    btn.disabled = false;
  }
}

async function uploadTikTok(jobId, filename, btn) {
  const accSel = btn.parentElement?.querySelector(".tt-account");
  const account = accSel ? accSel.value : "akun1";
  btn.disabled = true;
  const orig = btn.textContent;
  btn.textContent = "Uploading...";
  try {
    const res = await fetch("/api/tiktok/upload", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ job_id: jobId, filename, account }),
    });
    if (res.status === 401) {
      window.open(`/api/tiktok/auth?account=${encodeURIComponent(account)}`, "_blank");
      btn.textContent = orig;
      return;
    }
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Gagal upload ke TikTok");
    btn.textContent = "✓ Sent to TikTok Draft";
    btn.style.background = "#16a34a";
  } catch (err) {
    alert(err.message);
    btn.textContent = orig;
  } finally {
    btn.disabled = false;
  }
}

async function showAnalytics() {
  localStorage.setItem("vidforge_last_view", "analytics");
  workspaceEl.classList.add("hidden");
  resultsSectionEl.classList.add("hidden");
  historySectionEl.classList.add("hidden");
  analyticsSectionEl.classList.remove("hidden");
  document.querySelectorAll(".module-btn").forEach((b) => b.classList.remove("active"));
  document.getElementById("nav-analytics").classList.add("active");

  const acc = analyticsAccountEl.value || "akun1";
  analyticsContentEl.innerHTML = '<p class="muted">Memuat analitik...</p>';
  loadTikTokAnalytics();
  try {
    const res = await fetch(`/api/youtube/analytics?account=${encodeURIComponent(acc)}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Gagal memuat analitik");
    if (!data.channel) {
      analyticsContentEl.innerHTML = '<p class="muted">Channel tidak ditemukan.</p>';
      return;
    }
    const ch = data.channel;
    const vids = [...(data.videos || [])].sort((a, b) => b.views - a.views).slice(0, 5);
    let html = `
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px;">
        <div class="status-box" style="margin-top:0;"><div class="muted" style="margin:0;">Channel</div><strong>${escapeHtml(ch.title)}</strong></div>
        <div class="status-box" style="margin-top:0;"><div class="muted" style="margin:0;">Subscriber</div><strong style="color:var(--accent);font-size:1.25rem;">${ch.subscribers.toLocaleString()}</strong></div>
        <div class="status-box" style="margin-top:0;"><div class="muted" style="margin:0;">Total Views</div><strong style="color:var(--accent);font-size:1.25rem;">${ch.views.toLocaleString()}</strong></div>
        <div class="status-box" style="margin-top:0;"><div class="muted" style="margin:0;">Total Video</div><strong style="font-size:1.25rem;">${ch.videos_count.toLocaleString()}</strong></div>
      </div>
    `;
    vids.forEach((v) => {
      html += `
        <div class="status-box" style="margin-top:0;padding:10px 12px;">
          <div class="status-row" style="margin-bottom:0;">
            <strong style="flex:1;">${escapeHtml(v.title)}</strong>
            <span class="pill">${v.views.toLocaleString()} views</span>
            <span class="pill">${v.likes.toLocaleString()} likes</span>
            <span class="pill">${v.comments.toLocaleString()} comments</span>
            <a class="btn-icon" href="${escapeHtml(v.url)}" target="_blank" style="text-decoration:none;">Buka</a>
          </div>
        </div>
      `;
    });
    analyticsContentEl.innerHTML = html;
  } catch (err) {
    analyticsContentEl.innerHTML = `<pre class="error-text">${escapeHtml(err.message)}</pre>`;
  }
}

function filterAnalytics(q) {
  const term = (q || "").toLowerCase();
  document.querySelectorAll(".analytics-item").forEach((el) => {
    el.classList.toggle("hidden", !el.dataset.title.includes(term));
  });
}

async function loadTikTokAnalytics() {
  const acc = ttAnalyticsAccountEl.value || "akun1";
  ttAnalyticsContentEl.innerHTML = '<p class="muted">Memuat analitik TikTok...</p>';
  try {
    const res = await fetch(`/api/tiktok/analytics?account=${encodeURIComponent(acc)}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Gagal memuat analitik TikTok");
    if (!data.connected) {
      ttAnalyticsContentEl.innerHTML = `<p class="muted">Akun TikTok belum login.</p>`;
      return;
    }
    const vids = [...(data.videos || [])].sort((a, b) => b.views - a.views).slice(0, 5);
    if (!vids.length) {
      ttAnalyticsContentEl.innerHTML = `<p class="muted">Belum ada video di akun ini.</p>`;
      return;
    }
    let html = "";
    vids.forEach((v) => {
      html += `
        <div class="status-box" style="margin-top:0;padding:10px 12px;">
          <div class="status-row" style="margin-bottom:0;">
            <strong style="flex:1;">${escapeHtml(v.title)}</strong>
            <span class="pill">${v.views.toLocaleString()} views</span>
            <span class="pill">${v.likes.toLocaleString()} likes</span>
            <span class="pill">${v.comments.toLocaleString()} comments</span>
            <a class="btn-icon" href="${escapeHtml(v.url)}" target="_blank" style="text-decoration:none;">Buka</a>
          </div>
        </div>
      `;
    });
    ttAnalyticsContentEl.innerHTML = html;
  } catch (err) {
    ttAnalyticsContentEl.innerHTML = `<pre class="error-text">${escapeHtml(err.message)}</pre>`;
  }
}

init();
