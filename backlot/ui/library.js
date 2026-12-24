import { el, fmtAgo, fmtDuration, getJSON, subscribe, thumbURL } from "/ui/lib.js";

const grid = document.getElementById("grid");
const initialParams = new URLSearchParams(location.search);
if (initialParams.has("bao_token")) {
  initialParams.delete("bao_token");
  const cleanQuery = initialParams.toString();
  history.replaceState(null, "", `${location.pathname}${cleanQuery ? `?${cleanQuery}` : ""}${location.hash}`);
}
let baoToken = "";
window.baoToken = baoToken;
window.baoCookieSession = false;
const mediaObjectURLs = new Map();
const expandedJobIds = new Set();
let cachedLibraryProjects = [];
let cachedJobs = [];
let hasVisibleJobs = false;
async function establishAuthSession(token) {
  const response = await fetch("/api/auth/session", { method: "POST", headers: { Authorization: `Bearer ${token}` }, credentials: "same-origin" });
  if (!response.ok) throw new Error("Phiên đăng nhập Bao Studio không hợp lệ");
  const session = await response.json();
  window.baoCookieSession = true;
  const codexOption = document.querySelector('#provider option[value="codex"]');
  if (codexOption) codexOption.hidden = !session.user?.is_admin;
  if (!session.user?.is_admin && providerSelect) providerSelect.value = "qwen-local";
  showProviderKeys();
  await render().catch(() => {});
  await renderJobs().catch(() => {});
}
window.addEventListener("message", (event) => {
  if (event.source !== window.parent || (event.origin !== "https://taovideoai.baobaooo.com" && event.origin !== "https://ai.baobaooo.com")) return;
  if (event.data?.type === "bao-studio-token" && typeof event.data.token === "string") {
    baoToken = event.data.token; window.baoToken = baoToken;
    if (baoToken) sessionStorage.setItem("bao_token", baoToken);
    if (baoToken) establishAuthSession(baoToken).catch((error) => { document.getElementById("jobList").textContent = error.message; });
    else { sessionStorage.removeItem("bao_token"); window.baoCookieSession = false; fetch("/api/auth/session", { method: "DELETE", credentials: "same-origin" }).finally(() => renderJobs().catch(() => {})); }
  }
});
if (!baoToken) baoToken = sessionStorage.getItem("bao_token") || "";
window.baoToken = baoToken;
const authHeaders = () => { if (window.baoCookieSession) return {}; const token=baoToken || sessionStorage.getItem("bao_token") || ""; return token ? { Authorization: `Bearer ${token}` } : {}; };
async function renderJobs() {
  const root = document.getElementById("jobList");
  if (!root) return;
  const token = baoToken || sessionStorage.getItem("bao_token") || "";
  if (!token) { root.replaceChildren(); root.style.display = "none"; return; }
  const response = await fetch("/api/jobs", { headers: authHeaders() });
  const jobs = await response.json();
  if (!response.ok) { root.style.display = "contents"; root.replaceChildren(el("p", { class: "hint" }, jobs.detail || "Không tải được danh sách job.")); return; }
  for (const job of jobs) {
    const savedTitle = localStorage.getItem(`backlot.job.title.${job.id}`);
    if (savedTitle) job.settings.display_title = savedTitle;
  }
  root.replaceChildren();
  if (!jobs.length) {
    root.style.display = "none";
    cachedJobs = [];
    hasVisibleJobs = false;
    root.append(el("p", { class: "hint" }, "Chưa có job."));
    const empty = document.getElementById("empty");
    if (empty) empty.style.display = cachedLibraryProjects.length ? "none" : "block";
    return;
  }
  root.style.display = "contents";
  const active = jobs.filter((job) => ["queued", "running", "paused", "cancel_requested", "awaiting_review"].includes(job.status));
  const recent = jobs.filter((job) => !["queued", "running", "paused", "cancel_requested", "awaiting_review"].includes(job.status)).slice(0, 4);
  const visibleJobs = [...active, ...recent].slice(0, 12);
  cachedJobs = visibleJobs;
  hasVisibleJobs = visibleJobs.length > 0;
  const empty = document.getElementById("empty");
  if (empty) empty.style.display = cachedLibraryProjects.length || hasVisibleJobs ? "none" : "block";
  const stageNames = { idea: "Ý tưởng", research: "Nghiên cứu", proposal: "Đề xuất", brief: "Tóm tắt yêu cầu", script: "Kịch bản", storyboard: "Storyboard", scene_plan: "Kế hoạch cảnh", assets: "Tư liệu", voice: "Giọng đọc", edit: "Dựng/chỉnh sửa", compose: "Ghép video", render: "Render", publish: "Xuất bản" };
  const pipelineStages = {
    "topic-broll": ["idea", "research", "proposal", "script", "scene_plan", "assets", "edit", "compose", "publish"],
    "documentary-montage": ["research", "proposal", "script", "scene_plan", "assets", "edit", "compose", "publish"],
    animation: ["idea", "script", "scene_plan", "assets", "edit", "compose", "publish"],
  };
  for (const job of visibleJobs) {
    const project = cachedLibraryProjects.find((item) => item.project_id === job.result_project);
    // Once a project exists, its library tile carries the current job state.
    // Rendering another job tile here made the same production look duplicated.
    if (project) continue;
    const titleText = job.settings?.display_title || `${job.settings?.pipeline || "Video job"} · ${String(job.id).slice(0, 7)}`;
    const detail = document.createElement("details"); detail.className = `lib-card job-card${["running", "queued", "awaiting_review"].includes(job.status) ? " live-card" : ""}`;
    detail.open = expandedJobIds.has(job.id);
    detail.addEventListener("toggle", () => detail.open ? expandedJobIds.add(job.id) : expandedJobIds.delete(job.id));
    const summary = document.createElement("summary"); summary.className = "job-card-summary";
    const poster = document.createElement("div"); poster.className = "lib-poster job-poster lib-poster-empty";
    poster.style.setProperty("--cover-hue", String(hashString(`${job.settings?.pipeline || "video"}:${job.id}`) % 360));
    poster.append(el("span", { class: "lp-txt" }, titleText));
    poster.append(el("span", { class: "lp-live" }, job.status === "awaiting_review" ? "◈ CHỜ BẠN DUYỆT" : `${(job.stage || job.status).replaceAll("_", " ").toUpperCase()} · ${job.progress || 0}%`));
    const body = document.createElement("div"); body.className = "lib-body";
    body.append(el("h3", {}, titleText.toUpperCase()));
    const meta = el("div", { class: "lb-meta" },
      el("span", { class: "chip" }, job.settings?.pipeline || "video"),
      el("span", { class: "chip job-state-chip" }, job.status === "awaiting_review" ? "Chờ duyệt" : job.status),
      el("span", { class: "when" }, `${job.progress || 0}%`));
    body.append(meta);
    if (project?.stage_states?.length) body.append(miniRail(project.stage_states));
    else {
      const stages = pipelineStages[job.settings?.pipeline] || ["brief", "storyboard", "assets", "voice", "edit", "render"];
      const current = stages.indexOf(job.stage);
      const rail = el("div", { class: "mini-rail" });
      stages.forEach((name, index) => rail.append(el("i", { class: job.status === "completed" ? "d" : current >= 0 && index < current ? "d" : current === index ? (job.status === "awaiting_review" ? "w" : "a") : "", title: stageNames[name] || name })));
      body.append(rail);
    }
    summary.append(poster, body); detail.append(summary);
    const contents = document.createElement("div"); contents.className = "job-card-details";
    const message = el("p", { class: "job-card-message" }, job.message || "");
    contents.append(message);
    const activePipelineSteps = project?.stage_states?.length ? project.stage_states : (pipelineStages[job.settings?.pipeline] || ["brief", "storyboard", "assets", "voice", "edit", "render"]).map((name) => ({ name, status: "pending" }));
    const currentIndex = activePipelineSteps.findIndex((step) => step.name === job.stage);
    const steps = el("ol", { class: "job-steps" });
    for (let index = 0; index < activePipelineSteps.length; index++) {
      const step = activePipelineSteps[index];
      let state = step.status || "pending";
      if (!project && job.status === "completed") state = "completed";
      else if (!project && currentIndex >= 0) state = index < currentIndex ? "completed" : index === currentIndex ? (job.status === "awaiting_review" ? "awaiting_human" : job.status === "failed" ? "failed" : "in_progress") : "pending";
      const label = stageNames[step.name] || step.name.replaceAll("_", " ");
      const suffix = state === "completed" ? "✓" : state === "in_progress" ? "Đang làm" : state === "awaiting_human" ? "Chờ duyệt" : state === "failed" ? "Lỗi" : "Chờ";
      steps.append(el("li", { class: `job-step ${state}` }, `${label} · ${suffix}`));
    }
    if (!project && currentIndex < 0 && job.status === "running") contents.append(el("small", { class: "hint" }, "Agent đang khởi chạy; các bước sẽ hiện theo checkpoint pipeline."));
    contents.append(steps);
    const progress = document.createElement("progress"); progress.max = 100; progress.value = job.progress || 0; contents.append(progress);
    contents.append(el("small", { class: "job-attempt" }, `${job.progress || 0}% · lượt ${job.attempts || 0}`));
    if (job.settings?.openai_usage) { const usage=job.settings.openai_usage; contents.append(el("small", { class: "job-cost" }, `OpenAI ${usage.model}: $${Number(usage.cost_usd||0).toFixed(6)} · ${Number(usage.input_tokens||0).toLocaleString()} input / ${Number(usage.output_tokens||0).toLocaleString()} output token`)); }
    const controls = document.createElement("div"); controls.className = "job-controls";
    const action = async (suffix) => { const result=await fetch(`/api/jobs/${encodeURIComponent(job.id)}/${suffix}`, { method: "POST", headers: authHeaders() }); const data=await result.json(); if(!result.ok){message.textContent=data.detail||"Không thực hiện được thao tác.";return;} await renderJobs(); };
    if (job.status === "running") { const b=document.createElement("button"); b.textContent="Tạm dừng"; b.onclick=()=>action("pause"); controls.append(b); }
    if (job.status === "paused") { const b=document.createElement("button"); b.textContent="Tiếp tục"; b.onclick=()=>action("resume"); controls.append(b); }
    if (["queued","running","paused","awaiting_review"].includes(job.status)) { const b=document.createElement("button"); b.textContent="Huỷ"; b.onclick=()=>action("cancel"); controls.append(b); }
    if (["failed","cancelled"].includes(job.status) && (job.retries || 0) < 4) { const b=document.createElement("button"); b.textContent="Chạy lại"; b.onclick=async()=>{ const headers={"Content-Type":"application/json",...authHeaders()}; const payload={}; if(job.settings?.provider==="qwen"){ payload.api_key=window.prompt("Nhập lại API key Qwen (chỉ giữ tạm trong RAM):")||""; if(!payload.api_key)return; } if(job.settings?.processing_mode==="api"){ const names=job.settings?.media_key_names||[]; const raw=window.prompt(`Nhập lại API media dạng JSON, dùng đúng các tên key sau: ${names.join(", ")}`)||""; if(!raw)return; try { payload.media_keys=JSON.parse(raw); } catch { message.textContent="JSON API key không hợp lệ."; return; } } const result=await fetch(`/api/jobs/${encodeURIComponent(job.id)}/retry`,{method:"POST",headers,body:JSON.stringify(payload)}); const data=await result.json(); if(!result.ok){message.textContent=data.detail||"Không đưa job vào hàng đợi được.";return;} await renderJobs(); }; controls.append(b); }
    if (job.status === "completed") {
      const outputURL = `/api/jobs/${encodeURIComponent(job.id)}/output`;
      let mediaURL = window.baoCookieSession ? outputURL : mediaObjectURLs.get(job.id);
      if (!mediaURL) { const out = await fetch(outputURL, { headers: authHeaders() }); if (out.ok) { mediaURL = URL.createObjectURL(await out.blob()); mediaObjectURLs.set(job.id, mediaURL); } }
      if (mediaURL) { const video=document.createElement("video"); video.controls=true; video.src=mediaURL; video.className="job-preview"; video.preload="auto"; const download=document.createElement("a"); download.href=mediaURL; download.download=`${job.result_project || "montage"}.mp4`; download.textContent="Tải video"; controls.append(video, download); }
    }
    if (job.result_project) { const a=document.createElement("a"); a.href=`/p/${encodeURIComponent(job.result_project)}`; a.textContent=job.status === "awaiting_review" ? "Mở storyboard để duyệt" : "Mở project"; controls.append(a); }
    contents.append(controls); detail.append(contents); root.append(detail);
  }
  // Keep active jobs in the same visual grid as projects. Linked jobs are
  // represented by their project tile above, so they are intentionally omitted.
  await render().catch(() => {});
}
setInterval(() => renderJobs().catch(() => {}), 3000);
const createForm = document.getElementById("createForm");
const estimateButton = document.getElementById("estimateButton");
const estimateBox = document.getElementById("estimateBox");
let estimateConfirmed = false;
let estimateToken = null;
let processingMode = "vps";
for (const card of document.querySelectorAll(".mode-card")) {
  card.addEventListener("click", () => {
    if (card.disabled) return;
    processingMode = card.dataset.mode || "vps";
    for (const item of document.querySelectorAll(".mode-card")) {
      const selected = item === card;
      item.classList.toggle("selected", selected);
      item.setAttribute("aria-pressed", String(selected));
    }
    estimateConfirmed = false; estimateToken = null;
    const keyPanel = document.getElementById("mediaKeysPanel");
    const modeStatus = document.getElementById("modeStatus");
    if (keyPanel) { keyPanel.hidden = processingMode !== "api"; if (processingMode === "api") keyPanel.open = true; }
    if (modeStatus) modeStatus.textContent = processingMode === "api"
      ? "API media: nhập key của ít nhất một dịch vụ cần cho pipeline. Chỉ các API có tool kết nối và key hợp lệ mới chạy được; phí do provider tính."
      : "VPS đang dùng công cụ dựng CPU. Các bước cần media ngoài sẽ dùng file tải lên và công cụ local/free khả dụng.";
    showPipelineGuide();
  });
}
function mediaKeys() {
  return Object.fromEntries([...document.querySelectorAll("[data-media-key]")]
    .filter((input) => !input.closest("label")?.hidden)
    .map((input) => [input.dataset.mediaKey, input.value.trim()]).filter(([, value]) => value));
}
const pipelineStyles = {
  animation: { recommended: ["flat-motion-graphics", "anime-ghibli"], also: ["clean-professional", "minimalist-diagram"] },
  "animated-explainer": { recommended: ["clean-professional", "flat-motion-graphics"], also: ["minimalist-diagram"] },
  "avatar-spokesperson": { recommended: ["clean-professional", "flat-motion-graphics"], also: [] },
  "character-animation": { recommended: ["flat-motion-graphics"], also: ["clean-professional", "minimalist-diagram"] },
  cinematic: { recommended: ["flat-motion-graphics"], also: ["clean-professional", "minimalist-diagram"] },
  "clip-factory": { recommended: ["clean-professional", "flat-motion-graphics"], also: [] },
  hybrid: { recommended: ["clean-professional", "flat-motion-graphics"], also: ["minimalist-diagram"] },
  "localization-dub": { recommended: ["clean-professional", "flat-motion-graphics"], also: [] },
  "podcast-repurpose": { recommended: ["clean-professional", "flat-motion-graphics"], also: [] },
  "screen-demo": { recommended: ["minimalist-diagram", "clean-professional"], also: [] },
  "talking-head": { recommended: ["clean-professional"], also: [] },
  "topic-broll": { recommended: ["flat-motion-graphics", "clean-professional"], also: ["premium-minimalist"] },
};
const styleLabels = {
  "flat-motion-graphics": "Flat motion graphics — đồ hoạ phẳng, màu đậm, chuyển động nhanh",
  "clean-professional": "Clean professional — gọn gàng, sáng rõ, chuyên nghiệp",
  "minimalist-diagram": "Minimalist diagram — sơ đồ tối giản, tập trung giải thích",
  "premium-minimalist": "Premium minimalist — tối giản, tương phản tinh tế, nhịp dựng sang",
  "anime-ghibli": "Anime Ghibli — minh hoạ vẽ tay, màu ấm, giàu chất kể chuyện",
  "footage-led-documentary": "Footage-led documentary — hình ảnh footage thật, dẫn dắt bằng tone phim",
};
function refreshPipelineStyles() {
  const pipeline = document.getElementById("pipeline")?.value || "animation";
  const select = document.getElementById("visualStyle");
  const help = document.getElementById("visualStyleHelp");
  const toneField = document.getElementById("documentaryToneField");
  const previous = select.value;
  select.replaceChildren();
  if (pipeline === "documentary-montage") {
    select.add(new Option(styleLabels["footage-led-documentary"], "footage-led-documentary"));
    toneField.hidden = false;
    help.textContent = "Pipeline này ưu tiên footage thật, không dùng playbook đồ hoạ; chọn tone kể chuyện ở mục bên dưới.";
  } else {
    toneField.hidden = true;
    const styles = pipelineStyles[pipeline] || pipelineStyles.animation;
    const recommended = document.createElement("optgroup");
    recommended.label = "Đề xuất cho pipeline này";
    for (const id of styles.recommended) recommended.append(new Option(styleLabels[id], id));
    select.append(recommended);
    if (styles.also.length) {
      const also = document.createElement("optgroup");
      also.label = "Phong cách tương thích khác";
      for (const id of styles.also) also.append(new Option(styleLabels[id], id));
      select.append(also);
    }
    help.textContent = "Danh sách theo cấu hình compatible_playbooks của pipeline.";
  }
  if ([...select.options].some(option => option.value === previous)) select.value = previous;
  else select.selectedIndex = 0;
  estimateConfirmed = false; estimateToken = null;
}
function workflowMode() { return document.querySelector('input[name="workflowMode"]:checked')?.value || "guided"; }
function jobOptions() { return { visual_style: document.getElementById("visualStyle").value, documentary_tone: document.getElementById("pipeline").value === "documentary-montage" ? document.getElementById("documentaryTone").value : "", aspect_ratio: document.getElementById("aspectRatio").value, resolution: document.getElementById("resolution").value, duration_seconds: Number(document.getElementById("duration").value), voice: document.getElementById("voice").value, language: document.getElementById("language").value, subtitles: document.getElementById("subtitles").checked, music_opt_out: Boolean(document.getElementById("musicOptOut")?.checked), qwen_region: document.getElementById("qwenRegion").value, workflow_mode: workflowMode() }; }
estimateButton?.addEventListener("click", async () => {
  estimateBox.hidden = false; estimateBox.textContent = "Đang lập kế hoạch…";
  estimateConfirmed = false; estimateToken = null;
  const files = [...uploadFields.querySelectorAll("input[type=file]")].flatMap((input) => [...input.files].map(({ name, size }) => ({ name, size, role: input.dataset.uploadRole })));
  const selectedProvider = document.getElementById("provider").value;
  const hasAgentKey = Boolean(apiKeyInput?.value.trim()) || (selectedProvider === "openai" && Boolean(savedOpenAIKeyLabel));
  const res = await fetch("/api/estimate", { method: "POST", headers: { "Content-Type": "application/json", ...authHeaders() }, body: JSON.stringify({ prompt: document.getElementById("prompt").value, pipeline: document.getElementById("pipeline").value, provider: selectedProvider, agent_key_present: ["qwen","openai"].includes(selectedProvider) && hasAgentKey, processing_mode: processingMode, media_key_names: processingMode === "api" ? Object.keys(mediaKeys()) : [], options: { ...jobOptions(), openai_model: document.getElementById("openaiModel")?.value || "gpt-6.1-sol", files } }) });
  const data = await res.json();
  if (!res.ok) { estimateConfirmed = false; estimateBox.style.whiteSpace = "pre-line"; estimateBox.textContent = data.detail || "Không lập được kế hoạch."; return; }
  estimateToken = data.confirmation_id;
  const agentProvider = document.getElementById("provider").value;
  const selectedOpenAIModel = document.getElementById("openaiModel")?.value || "gpt-6.1-sol";
  const price = agentProvider === "openai"
    ? `OpenAI ${selectedOpenAIModel}: $${selectedOpenAIModel === "gpt-6-luna" ? "0.10 input / 0.50 output" : "2 input / 10 output"} mỗi 1M token; chi phí job được đo sau khi chạy`
    : data.estimate.amount == null ? "Chưa thể tính chính xác trước khi chạy" : `$${data.estimate.amount} ${data.estimate.currency}`;
  const modeLabel = { vps: "VPS (media local/CPU)", api: "API media", gpu: "GPU" }[data.plan.processing_mode] || "VPS";
  const pipeline = document.getElementById("pipeline").value;
  const visualTreatment = pipeline === "documentary-montage"
    ? `Tone phim tài liệu: ${document.getElementById("documentaryTone").selectedOptions[0].textContent}`
    : `Phong cách hình ảnh: ${styleLabels[data.plan.visual_style] || data.plan.visual_style}`;
  const escapeHTML = (value) => String(value).replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);
  const preflight = data.plan.preflight || [];
  const preflightHtml = preflight.length ? `<br><b>Điều kiện bắt buộc đã kiểm tra:</b><ul>${preflight.map((check) => `<li>${check.ok ? "✓" : "✗"} ${escapeHTML(check.name)}: ${escapeHTML(check.detail)}</li>`).join("")}</ul>` : "";
  const workflowHtml = `<br><b>Cách chuẩn bị:</b> ${jobOptions().workflow_mode === "ai_all" ? "AI chuẩn bị tất cả nội dung; bạn duyệt tại từng chốt trong tab Montage" : "Chọn AI hoặc tự điền riêng tại từng bước trong tab Montage"}`;
  estimateBox.style.whiteSpace = "normal";
  estimateBox.innerHTML = `<b>Chế độ:</b> ${modeLabel}<br><b>${visualTreatment}</b>${workflowHtml}<br><b>Kế hoạch:</b> ${data.plan.stages.join(" → ")}<br><b>Chi phí dự kiến:</b> ${price}<br><span>${data.estimate.note}</span>${preflightHtml}<br><button type="button" id="confirmEstimate">Tôi đã xem kế hoạch và chi phí</button>`;
  document.getElementById("confirmEstimate").onclick = async () => {
    const response = await fetch("/api/estimate/confirm", { method: "POST", headers: { "Content-Type": "application/json", ...authHeaders() }, body: JSON.stringify({ confirmation_id: estimateToken }) });
    const result = await response.json();
    if (!response.ok) { estimateToken = null; estimateConfirmed = false; estimateBox.insertAdjacentText("beforeend", `\n${result.detail || "Không xác nhận được kế hoạch."}`); return; }
    estimateConfirmed = true; estimateBox.insertAdjacentHTML("beforeend", "<br>Đã xác nhận. Có thể bấm Create Project.");
  };
});
for (const field of document.querySelectorAll("#createForm input, #createForm select, #createForm textarea")) {
  const invalidateEstimate = () => { estimateConfirmed = false; estimateToken = null; };
  field.addEventListener("input", invalidateEstimate);
  field.addEventListener("change", invalidateEstimate);
}
const pipelineGuide = document.getElementById("pipelineGuide");
const uploadFields = document.getElementById("uploadFields");
const pipelineGuides = {
  "animation": { title: "Animation", api: "Ở chế độ API với key hình/video/voice: viết kịch bản → tạo cảnh → chuyển động → lồng tiếng → render.", local: "AI agent lập kế hoạch → tạo motion graphics bằng SVG/Canvas/Remotion và giọng Piper nếu đã cài → FFmpeg render. Không sinh cảnh video AI.", keys: "API mode gọi các provider đã có tool và key tương ứng; VPS mode chỉ dùng công cụ local/free và file tải lên." },
  "animated-explainer": { title: "Animated Explainer", api: "Ở chế độ API khi đã nhập key phù hợp: nghiên cứu → đề cương → kịch bản → cảnh minh hoạ → voice → phụ đề → render.", local: "AI agent lập nội dung → biểu đồ/chữ/đồ hoạ Remotion → Piper (nếu đã cài) → phụ đề → render.", keys: "API mode gọi các provider đã có tool và key tương ứng; VPS mode chỉ dùng công cụ local/free và file tải lên." },
  "avatar-spokesperson": { title: "Avatar Spokesperson", api: "Ở chế độ API với key HeyGen/voice: viết lời → tạo avatar nói → ghép voice/phụ đề → render.", local: "Dùng video avatar/giọng do bạn tải lên → ghép lời, phụ đề, nhạc và render; không tự sinh avatar.", keys: "API mode gọi các provider đã có tool và key tương ứng; VPS mode chỉ dùng công cụ local/free và file tải lên." },
  "character-animation": { title: "Character Animation", api: "Ở chế độ API với key ảnh/voice: thiết kế nhân vật → rig/chuyển động → voice → render.", local: "Tạo/hoạt hoạ nhân vật bằng SVG/Canvas/HyperFrames nếu môi trường cài đủ → voice local tuỳ chọn → render.", keys: "API mode gọi các provider đã có tool và key tương ứng; VPS mode chỉ dùng công cụ local/free và file tải lên." },
  "cinematic": { title: "Cinematic", api: "Ở chế độ API với key tạo video/nhạc: phân cảnh → tạo footage/nhạc → dựng màu/nhịp → trailer → render.", local: "Dùng clip/ảnh/nhạc tải lên → cắt cảnh, chuyển cảnh, chữ và màu → FFmpeg/Remotion render.", keys: "API mode gọi các provider đã có tool và key tương ứng; VPS mode chỉ dùng công cụ local/free và file tải lên." },
  "clip-factory": { title: "Clip Factory", api: "Có thể dùng API phiên âm/stock khi có key phù hợp → tìm đoạn hay → cắt clip dọc/ngang → captions → xuất.", local: "Dùng footage tải lên → trích/cắt đoạn, thêm chữ/phụ đề nếu công cụ local sẵn có → xuất clip.", keys: "API mode gọi các provider đã có tool và key tương ứng; VPS mode chỉ dùng công cụ local/free và file tải lên." },
  "documentary-montage": { title: "Documentary Montage", api: "Ở chế độ API với key stock/voice: nghiên cứu → tìm footage → chọn cảnh → narration/phụ đề → dựng → render.", local: "Dùng footage tải lên hoặc kho media đã có → xếp cảnh → narration local tuỳ cấu hình → phụ đề và render.", keys: "API mode gọi các provider đã có tool và key tương ứng; VPS mode chỉ dùng công cụ local/free và file tải lên." },
  "hybrid": { title: "Hybrid", api: "Ở chế độ API khi đã nhập key phù hợp: kết hợp footage thật với cảnh hình/video sinh → voice → dựng → render.", local: "Kết hợp media tải lên với đồ hoạ/chữ/chuyển động Remotion → voice local nếu có → render.", keys: "API mode gọi các provider đã có tool và key tương ứng; VPS mode chỉ dùng công cụ local/free và file tải lên." },
  "localization-dub": { title: "Localization & Dub", api: "Ở chế độ API với key dịch/voice: phiên âm → dịch → tạo voice → phụ đề → ghép audio → render.", local: "Dùng transcript/voice tải lên hoặc công cụ local đã cài → đồng bộ phụ đề/âm thanh → xuất.", keys: "API mode gọi các provider đã có tool và key tương ứng; VPS mode chỉ dùng công cụ local/free và file tải lên." },
  "podcast-repurpose": { title: "Podcast Repurpose", api: "Ở chế độ API với key phiên âm: nhận diện chủ đề → chọn highlight → cắt dọc/ngang → audiogram/captions → xuất.", local: "Dùng audio/video và transcript tải lên → cắt ghép, waveform/tiêu đề và phụ đề bằng công cụ local → xuất.", keys: "API mode gọi các provider đã có tool và key tương ứng; VPS mode chỉ dùng công cụ local/free và file tải lên." },
  "screen-demo": { title: "Screen Demo", api: "Ở chế độ API với key voice: lên lời dẫn → ghép voice → đánh dấu thao tác → chú thích → render.", local: "Dùng bản ghi màn hình tải lên → thêm tiêu đề/chú thích/voice local tuỳ cấu hình → render.", keys: "API mode gọi các provider đã có tool và key tương ứng; VPS mode chỉ dùng công cụ local/free và file tải lên." },
  "talking-head": { title: "Talking Head", api: "Ở chế độ API với key avatar/voice: viết lời → tạo người dẫn/voice → captions → ghép hình → render.", local: "Dùng video người dẫn và audio tải lên → cắt, cân âm, thêm phụ đề/chữ → render.", keys: "API mode gọi các provider đã có tool và key tương ứng; VPS mode chỉ dùng công cụ local/free và file tải lên." },
  "topic-broll": { title: "Topic B-roll Explainer", api: "Nghiên cứu chủ đề → viết lời thoại có nguồn → chia cảnh → tìm B-roll từ nguồn đã kết nối → bạn duyệt cảnh → voice/phụ đề → dựng video dọc.", local: "Lập kế hoạch và storyboard → dùng nguồn stock miễn phí trên VPS (không bắt buộc tải footage lên) hoặc footage bạn có quyền sử dụng → duyệt từng cảnh → Piper/TTS, phụ đề → Remotion/FFmpeg render dọc. Không tự lấy video TikTok/YouTube của người khác.", keys: "Trước khi tạo, hệ thống kiểm tra nguồn footage, giọng đọc và bộ dựng. Cảnh người/sự kiện cụ thể có thể không tìm được tư liệu phù hợp; khi đó sẽ dừng ở bước duyệt cảnh để bạn chọn tải footage hoặc dùng hình minh hoạ có nhãn." },
};
// Every pipeline has explicit upload slots. "Required" describes local/VPS source needs;
// API mode may generate some assets when a compatible provider tool and key exist.
const pipelineUploads = {
  "animation": [{ role:"reference", title:"Ảnh tham khảo / logo", accept:"image/*", help:"Tuỳ chọn; VPS có thể dựng motion graphics từ chữ nếu không có ảnh." }, { role:"narration", title:"Lời đọc có sẵn", accept:"audio/*", help:"Tuỳ chọn; nếu bỏ trống sẽ dùng giọng local/API theo cấu hình." }, { role:"music", title:"Nhạc nền", accept:"audio/*", help:"Tuỳ chọn." }],
  "animated-explainer": [{ role:"reference", title:"Ảnh / logo / biểu đồ tham khảo", accept:"image/*", help:"Tuỳ chọn; có thể tạo biểu đồ/chữ bằng đồ hoạ local." }, { role:"narration", title:"Lời đọc có sẵn", accept:"audio/*", help:"Tuỳ chọn." }],
  "avatar-spokesperson": [{ role:"avatar", title:"Video avatar/người dẫn", accept:"video/*", help:"VPS cần video nguồn; API có thể tạo avatar nếu đã cấu hình HeyGen và tool tương ứng.", required:"vps" }, { role:"narration", title:"Audio lời đọc", accept:"audio/*", help:"Tuỳ chọn." }, { role:"logo", title:"Logo", accept:"image/*", help:"Tuỳ chọn." }],
  "character-animation": [{ role:"reference", title:"Ảnh nhân vật / logo tham khảo", accept:"image/*", help:"Tuỳ chọn; VPS có thể dựng nhân vật vector đơn giản." }, { role:"narration", title:"Audio lời đọc", accept:"audio/*", help:"Tuỳ chọn." }],
  "cinematic": [{ role:"footage", title:"Footage video", accept:"video/*", help:"VPS cần clip nguồn; API có thể tạo footage nếu có provider/tool video.", required:"vps" }, { role:"music", title:"Nhạc nền", accept:"audio/*", help:"Tuỳ chọn." }, { role:"reference", title:"Ảnh tham khảo", accept:"image/*", help:"Tuỳ chọn; ảnh không thay thế footage nếu brief yêu cầu video." }],
  "clip-factory": [{ role:"footage", title:"Video dài nguồn", accept:"video/*", help:"Cần video/audio gốc để cắt các clip ngắn.", required:true }, { role:"transcript", title:"Transcript có sẵn", accept:".txt,.srt,.vtt,text/plain", help:"Tuỳ chọn; nếu không có, pipeline thử phiên âm bằng công cụ khả dụng." }],
  "documentary-montage": [{ role:"footage", title:"Footage cho các cảnh (bắt buộc)", accept:"video/*", help:"Tải nhiều clip có nội dung liên quan. Cần một clip video riêng cho mỗi cảnh storyboard; thường 8–15+ clip cho video 30 giây tuỳ nhịp. Tối đa 20 file mỗi project; agent sẽ báo thiếu cảnh nếu kho local/API không bù đủ.", required:true, max:20 }, { role:"music", title:"Nhạc nền", accept:"audio/*", help:"Bắt buộc theo pipeline; có thể chọn rõ chế độ không nhạc ở bên dưới.", required:true }, { role:"narration", title:"Lời thuyết minh thu sẵn", accept:"audio/*", help:"Tuỳ chọn; nếu có, pipeline dùng làm narration nguồn." }, { role:"reference", title:"Ảnh tham khảo", accept:"image/*", help:"Tuỳ chọn; chỉ để tham khảo, không tính là footage video." }],
  "hybrid": [{ role:"footage", title:"Footage video nguồn", accept:"video/*", help:"Khuyến nghị; VPS kết hợp footage với đồ hoạ/chữ local. API có thể bổ sung cảnh sinh nếu provider/tool sẵn có." }, { role:"reference", title:"Ảnh/logo tham khảo", accept:"image/*", help:"Tuỳ chọn." }, { role:"narration", title:"Audio lời đọc", accept:"audio/*", help:"Tuỳ chọn." }, { role:"music", title:"Nhạc nền", accept:"audio/*", help:"Tuỳ chọn." }],
  "localization-dub": [{ role:"source", title:"Video/audio gốc (bắt buộc)", accept:"video/*,audio/*", help:"Nguồn để phiên âm, dịch, lồng tiếng và ghép lại.", required:true }, { role:"transcript", title:"Transcript có sẵn", accept:".txt,.srt,.vtt,text/plain", help:"Tuỳ chọn; giúp dùng nội dung chính xác hơn." }, { role:"narration", title:"Audio lồng tiếng có sẵn", accept:"audio/*", help:"Tuỳ chọn." }],
  "podcast-repurpose": [{ role:"source", title:"Video/audio podcast gốc (bắt buộc)", accept:"video/*,audio/*", help:"Nguồn để tìm highlight và cắt clip.", required:true }, { role:"transcript", title:"Transcript có sẵn", accept:".txt,.srt,.vtt,text/plain", help:"Tuỳ chọn; nếu bỏ trống cần công cụ phiên âm." }, { role:"music", title:"Nhạc nền", accept:"audio/*", help:"Tuỳ chọn." }],
  "screen-demo": [{ role:"footage", title:"Bản ghi màn hình (bắt buộc trên VPS)", accept:"video/*", help:"Video màn hình để thêm tiêu đề, chú thích và lời dẫn.", required:"vps" }, { role:"narration", title:"Audio lời dẫn", accept:"audio/*", help:"Tuỳ chọn." }, { role:"logo", title:"Logo", accept:"image/*", help:"Tuỳ chọn." }],
  "talking-head": [{ role:"footage", title:"Video người dẫn (bắt buộc trên VPS)", accept:"video/*", help:"API avatar có thể thay thế nếu đã cấu hình provider/tool tương ứng.", required:"vps" }, { role:"narration", title:"Audio lời đọc", accept:"audio/*", help:"Tuỳ chọn." }, { role:"music", title:"Nhạc nền", accept:"audio/*", help:"Tuỳ chọn." }, { role:"logo", title:"Logo", accept:"image/*", help:"Tuỳ chọn." }],
  "topic-broll": [{ role:"footage", title:"B-roll/footage bạn có quyền sử dụng", accept:"video/*,image/*", help:"Tuỳ chọn khi nguồn footage miễn phí trên VPS khả dụng. Tải clip/ảnh tư liệu của bạn lên để ưu tiên nguồn đó; pipeline sẽ xếp cảnh rồi cho bạn duyệt.", max:20 }, { role:"narration", title:"Audio lời đọc có sẵn", accept:"audio/*", help:"Tuỳ chọn; nếu bỏ trống hệ thống cần Piper hoặc TTS API khả dụng." }, { role:"music", title:"Nhạc nền có quyền sử dụng", accept:"audio/*", help:"Tuỳ chọn." }, { role:"logo", title:"Logo/tên kênh", accept:"image/*", help:"Tuỳ chọn." }],
};
function renderUploadFields() {
  if (!uploadFields) return;
  const pipeline = document.getElementById("pipeline")?.value || "animation";
  if (uploadFields.dataset.pipeline === pipeline && uploadFields.querySelector("input[type=file]")) {
    updateUploadRequired(pipeline);
    return;
  }
  const fields = pipelineUploads[pipeline] || pipelineUploads.animation;
  uploadFields.dataset.pipeline = pipeline;
  uploadFields.innerHTML = `<h3>File đầu vào cho ${pipelineGuides[pipeline]?.title || pipeline}</h3><p class="upload-intro">Chọn đúng loại file vào từng ô. Các file được tải riêng lên VPS và gắn nhãn khi gửi cho runner.</p><div class="upload-grid">${fields.map((field, index) => {
    const musicOptOut = pipeline === "documentary-montage" && field.role === "music" && document.getElementById("musicOptOut")?.checked;
    const isRequired = !musicOptOut && (field.required === true || (field.required === "vps" && processingMode === "vps"));
    const requiredText = isRequired ? " · Bắt buộc" : " · Tuỳ chọn";
    return `<label class="upload-card"><span>${field.title}${requiredText}</span><small>${field.help}</small><input type="file" multiple accept="${field.accept}" data-upload-role="${field.role}" data-upload-required="${isRequired}" data-upload-index="${index}" ${field.max ? `data-upload-max="${field.max}"` : ""}><small class="upload-count" data-upload-count="${field.role}">Chưa chọn file</small></label>`;
  }).join("")}</div>${pipeline === "documentary-montage" ? `<label class="upload-optout"><input id="musicOptOut" type="checkbox" ${document.getElementById("musicOptOut")?.checked ? "checked" : ""}> Tôi chủ động chọn video không có nhạc nền</label>` : ""}`;
  document.getElementById("musicOptOut")?.addEventListener("change", () => { estimateConfirmed = false; estimateToken = null; updateUploadRequired(pipeline); });
  for (const input of uploadFields.querySelectorAll("input[type=file]")) input.addEventListener("change", () => {
    const count = input.files.length;
    const countLabel = input.closest("label")?.querySelector(".upload-count");
    if (countLabel) countLabel.textContent = count ? `${count} file đã chọn: ${[...input.files].map(file => file.name).join(", ")}` : "Chưa chọn file";
    estimateConfirmed = false; estimateToken = null;
  });
}
function updateUploadRequired(pipeline = document.getElementById("pipeline")?.value || "animation") {
  const fields = pipelineUploads[pipeline] || pipelineUploads.animation;
  for (const input of uploadFields?.querySelectorAll("input[type=file]") || []) {
    const field = fields[Number(input.dataset.uploadIndex)];
    if (!field) continue;
    const musicOptOut = pipeline === "documentary-montage" && field.role === "music" && document.getElementById("musicOptOut")?.checked;
    const required = !musicOptOut && (field.required === true || (field.required === "vps" && processingMode === "vps"));
    input.dataset.uploadRequired = String(required);
    const title = input.closest("label")?.querySelector("span");
    if (title) title.textContent = `${field.title}${required ? " · Bắt buộc" : " · Tuỳ chọn"}`;
  }
}
const mediaProviderCapabilities = {
  image: ["FAL_KEY", "ATLASCLOUD_API_KEY", "OPENAI_MEDIA_API_KEY", "GOOGLE_API_KEY", "REPLICATE_API_TOKEN", "KLING_API_KEY", "MINIMAX_API_KEY", "IDEOGRAM_API_KEY", "XAI_API_KEY", "TENCENT_TOKENHUB_API_KEY"],
  video: ["FAL_KEY", "ATLASCLOUD_API_KEY", "REPLICATE_API_TOKEN", "KLING_API_KEY", "MINIMAX_API_KEY", "XAI_API_KEY", "TENCENT_TOKENHUB_API_KEY", "HEYGEN_API_KEY", "RUNWAY_API_KEY", "LTX_API_KEY", "HIGGSFIELD_API_KEY", "HIGGSFIELD_API_SECRET", "VOLC_ACCESSKEY", "VOLC_SECRETKEY", "ARK_API_KEY"],
  avatar: ["HEYGEN_API_KEY", "KLING_API_KEY"],
  voice: ["FAL_KEY", "OPENAI_MEDIA_API_KEY", "GOOGLE_API_KEY", "ELEVENLABS_API_KEY", "CARTESIA_API_KEY", "FISH_AUDIO_API_KEY", "INWORLD_API_KEY", "AZURE_SPEECH_KEY", "AZURE_SPEECH_REGION", "DASHSCOPE_API_KEY", "DOUBAO_SPEECH_API_KEY", "KLING_API_KEY"],
  music: ["FAL_KEY", "ELEVENLABS_API_KEY", "GOOGLE_API_KEY", "SUNO_API_KEY", "PIXABAY_API_KEY", "FREESOUND_API_KEY"],
  stock: ["PEXELS_API_KEY", "PIXABAY_API_KEY", "COVERR_API_KEY", "FREESOUND_API_KEY", "NASA_API_KEY", "NARA_API_KEY", "POND5_API_KEY", "UNSPLASH_ACCESS_KEY", "VIDEVO_API_KEY"],
  transcription: ["AZURE_SPEECH_KEY", "AZURE_SPEECH_REGION", "DASHSCOPE_API_KEY", "HF_TOKEN"],
};
const pipelineMediaCapabilities = {
  "animation": ["image", "video", "voice", "music"],
  "animated-explainer": ["image", "voice", "stock", "transcription"],
  "avatar-spokesperson": ["avatar", "voice"],
  "character-animation": ["voice"],
  "cinematic": ["image", "video", "music", "stock"],
  "clip-factory": ["transcription", "stock"],
  "documentary-montage": ["image", "video", "voice", "stock", "transcription"],
  "hybrid": ["image", "video", "voice", "music", "stock"],
  "localization-dub": ["transcription", "voice"],
  "podcast-repurpose": ["transcription", "voice", "music", "stock"],
  "screen-demo": ["voice", "transcription"],
  "talking-head": ["avatar", "video", "voice"],
  "topic-broll": ["stock", "voice", "music", "transcription"],
};
// Build a key → capability index without exposing unrelated API fields for the selected pipeline.
for (const input of document.querySelectorAll("[data-media-key]")) {
  const key = input.dataset.mediaKey;
  const capabilities = Object.entries(mediaProviderCapabilities).filter(([, keys]) => keys.includes(key)).map(([capability]) => capability);
  input.closest("label").dataset.mediaCapabilities = capabilities.join(" ");
}
function showPipelineMediaKeys() {
  const pipeline = document.getElementById("pipeline")?.value || "animation";
  const needed = new Set(pipelineMediaCapabilities[pipeline] || []);
  let visible = 0;
  for (const input of document.querySelectorAll("[data-media-key]")) {
    const label = input.closest("label");
    label.hidden = !label.dataset.mediaCapabilities.split(" ").some((capability) => needed.has(capability));
    if (!label.hidden) visible++;
  }
  const hint = document.getElementById("pipelineProviderHint");
  if (hint) hint.textContent = `(${visible} ô phù hợp pipeline; chỉ nhập dịch vụ bạn định dùng)`;
}
function showPipelineGuide() {
  const g = pipelineGuides[document.getElementById("pipeline")?.value] || pipelineGuides.animation;
  showPipelineMediaKeys();
  const selectedAgent = document.getElementById("provider")?.value;
  const agent = selectedAgent === "qwen-local"
    ? "Qwen3.5 4B chạy local trên VPS, không cần API key; chạy CPU nên có thể chậm."
    : selectedAgent === "qwen"
      ? "Qwen Code dùng API key của bạn để điều khiển pipeline; phí theo nhà cung cấp model."
      : selectedAgent === "openai"
      ? `OpenAI API riêng (${document.getElementById("openaiModel")?.value || "gpt-6.1-sol"}) dùng key của bạn để điều khiển pipeline và tính phí trực tiếp theo token; Backlot hiển thị mức dùng và chi phí sau lượt chạy.`
        : "Codex dùng tài khoản đã cài trên VPS (chỉ admin).";
  const mediaStatus = processingMode === "api" ? "API media chỉ hiện key có liên quan tới pipeline đang chọn." : "VPS xử lý media và render trên CPU; không tự sinh footage/ảnh AI. Dùng file tải lên hoặc chọn API media.";
  pipelineGuide.innerHTML = `<h3>${g.title}: quy trình</h3><p><b>Chế độ API:</b> ${g.api}</p><p><b>Chế độ VPS:</b> ${g.local}</p><p class="hint"><b>AI agent:</b> ${agent} <b>Media:</b> ${mediaStatus}</p>`;
  renderUploadFields();
}
document.getElementById("pipeline")?.addEventListener("change", (event) => {
  if (event.target.value === "topic-broll") document.getElementById("aspectRatio").value = "9:16";
  refreshPipelineStyles(); renderStageInputChoices(); showPipelineGuide();
});
const providerSelect = document.getElementById("provider");
const apiKeyInput = document.getElementById("apiKey");
let savedOpenAIKeyLabel = "";
const saveAgentKeyButton = document.getElementById("saveAgentKey");
const deleteAgentKeyButton = document.getElementById("deleteAgentKey");
const agentKeyStatus = document.getElementById("agentKeyStatus");
function updateSavedKeyUI() {
  const isOpenAI = providerSelect?.value === "openai";
  if (saveAgentKeyButton) saveAgentKeyButton.style.display = isOpenAI ? "inline-block" : "none";
  if (deleteAgentKeyButton) deleteAgentKeyButton.style.display = isOpenAI && savedOpenAIKeyLabel ? "inline-block" : "none";
  if (agentKeyStatus) {
    agentKeyStatus.style.display = isOpenAI ? "block" : "none";
    agentKeyStatus.textContent = isOpenAI ? (savedOpenAIKeyLabel ? `Đã lưu key ${savedOpenAIKeyLabel} cho tài khoản này; để trống ô key để dùng lại.` : "Key chưa được lưu; bấm Lưu key để lần sau không phải nhập lại.") : "";
  }
  if (apiKeyInput) apiKeyInput.required = ["qwen", "openai"].includes(providerSelect?.value) && !(isOpenAI && savedOpenAIKeyLabel);
}
async function refreshSavedOpenAIKey() {
  if (providerSelect?.value !== "openai") { updateSavedKeyUI(); return; }
  try {
    const response = await fetch("/api/agent/openai-key", { headers: authHeaders(), credentials: "same-origin" });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Không kiểm tra được key đã lưu.");
    savedOpenAIKeyLabel = data.saved ? String(data.label || "đã lưu") : "";
  } catch (error) {
    savedOpenAIKeyLabel = "";
    if (agentKeyStatus) agentKeyStatus.textContent = `Không kiểm tra được key đã lưu: ${error.message}`;
  }
  updateSavedKeyUI();
}
saveAgentKeyButton?.addEventListener("click", async () => {
  const apiKey = apiKeyInput?.value.trim();
  if (!apiKey) { if (agentKeyStatus) agentKeyStatus.textContent = "Nhập key vào ô phía trên rồi bấm Lưu key."; return; }
  saveAgentKeyButton.disabled = true;
  try {
    const response = await fetch("/api/agent/openai-key", { method: "PUT", headers: { "Content-Type": "application/json", ...authHeaders() }, credentials: "same-origin", body: JSON.stringify({ api_key: apiKey }) });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Không lưu được key.");
    savedOpenAIKeyLabel = data.label || "đã lưu";
    apiKeyInput.value = "";
    estimateConfirmed = false; estimateToken = null;
    updateSavedKeyUI();
  } catch (error) {
    if (agentKeyStatus) agentKeyStatus.textContent = error.message;
  } finally { saveAgentKeyButton.disabled = false; }
});
deleteAgentKeyButton?.addEventListener("click", async () => {
  if (!window.confirm("Xóa OpenAI API key đã lưu cho tài khoản này?")) return;
  deleteAgentKeyButton.disabled = true;
  try {
    const response = await fetch("/api/agent/openai-key", { method: "DELETE", headers: authHeaders(), credentials: "same-origin" });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Không xóa được key.");
    savedOpenAIKeyLabel = "";
    estimateConfirmed = false; estimateToken = null;
    updateSavedKeyUI();
  } catch (error) {
    if (agentKeyStatus) agentKeyStatus.textContent = error.message;
  } finally { deleteAgentKeyButton.disabled = false; }
});
function showProviderKeys() {
  const isUserApi = ["qwen", "openai"].includes(providerSelect?.value);
  const isOpenAI = providerSelect?.value === "openai";
  if (apiKeyInput) {
    apiKeyInput.style.display = isUserApi ? "block" : "none";
    apiKeyInput.placeholder = isOpenAI ? "OpenAI API key (bấm Lưu key để dùng lại)" : isUserApi ? "QWEN_API_KEY (chỉ dùng cho job này)" : "";
    apiKeyInput.required = isUserApi && !(isOpenAI && savedOpenAIKeyLabel);
    if (!isUserApi) apiKeyInput.value = "";
  }
  const openaiModel = document.getElementById("openaiModel");
  if (openaiModel) openaiModel.style.display = isOpenAI ? "block" : "none";
  const region = document.getElementById("qwenRegion");
  if (region) region.style.display = providerSelect?.value === "qwen" ? "block" : "none";
  refreshSavedOpenAIKey();
}
providerSelect?.addEventListener("change", () => { estimateConfirmed = false; estimateToken = null; showProviderKeys(); showPipelineGuide(); });
document.getElementById("openaiModel")?.addEventListener("change", () => { estimateConfirmed = false; estimateToken = null; showPipelineGuide(); });
showProviderKeys();
refreshPipelineStyles();
showPipelineGuide();
createForm?.addEventListener("submit", async (event) => {
  event.preventDefault();
  const status = document.getElementById("createStatus");
  const uploadInputs = [...uploadFields.querySelectorAll("input[type=file]")];
  const missing = uploadInputs.filter((input) => input.dataset.uploadRequired === "true" && input.files.length === 0);
  if (missing.length) { status.textContent = `Thiếu file bắt buộc: ${missing.map(input => input.closest("label")?.querySelector("span")?.textContent?.replace(/ · Bắt buộc$/, "") || input.dataset.uploadRole).join(", ")}. Hãy tải file lên đúng ô.`; return; }
  const selectedCount = uploadInputs.reduce((count, input) => count + input.files.length, 0);
  if (selectedCount > 20) { status.textContent = "Tối đa 20 file cho một project (tổng các ô)."; return; }
  if (!estimateConfirmed) { document.getElementById("estimateButton")?.click(); return; }
  const agentName = ({ codex: "Codex (tài khoản)", qwen: "Qwen API", "qwen-local": "Qwen local", openai: "OpenAI API riêng" })[document.getElementById("provider").value] || "AI agent";
  status.textContent = `Đang chuẩn bị ${agentName}…`;
  try {
    const selectedFiles = uploadInputs.flatMap((input) => [...input.files].map((file) => ({ file, role: input.dataset.uploadRole })));
    let uploadedFiles = [];
    if (selectedFiles.length) {
      status.textContent = "Đang tải file lên VPS…";
      const uploadBody = new FormData();
      selectedFiles.forEach(({ file }) => uploadBody.append("files", file));
      const upload = await fetch("/api/upload", { method: "POST", headers: authHeaders(), body: uploadBody });
      const uploadData = await upload.json();
      if (!upload.ok) throw new Error(uploadData.detail || "Không thể tải file lên VPS");
      uploadedFiles = (uploadData.files || []).map((uploaded, index) => ({ ...uploaded, role: selectedFiles[index]?.role || "source" }));
    }
    status.textContent = `Đang gửi job cho ${agentName}…`;
    const response = await fetch("/api/create", { method: "POST", headers: { "Content-Type": "application/json", ...authHeaders() }, body: JSON.stringify({ prompt: document.getElementById("prompt").value, pipeline: document.getElementById("pipeline").value, provider: document.getElementById("provider").value, processing_mode: processingMode, api_key: document.getElementById("apiKey").value, media_keys: processingMode === "api" ? mediaKeys() : {}, confirmation_id: estimateToken, options: { ...jobOptions(), openai_model: document.getElementById("openaiModel")?.value || "gpt-6.1-sol", files: uploadedFiles } }) });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Không thể tạo project");
    const displayTitle = document.getElementById("prompt").value.replace(/\s+/g, " ").trim().slice(0, 72).replace(/[ ,.;:-]+$/, "");
    if (displayTitle) localStorage.setItem(`backlot.job.title.${data.job_id}`, displayTitle);
    status.textContent = `Đã thêm vào hàng đợi (job ${data.job_id}).`;
    document.getElementById("apiKey").value = "";
    document.querySelectorAll("[data-media-key]").forEach((input) => { input.value = ""; });
    estimateToken = null; estimateConfirmed = false;
    renderJobs().catch(() => {});
    document.getElementById("prompt").value = "";
  } catch (error) { status.textContent = error.message; }
});
const THEME_KEY = "backlot.theme";
let currentTheme = localStorage.getItem(THEME_KEY) === "light" ? "light" : "dark";

function applyTheme(theme) {
  currentTheme = theme === "light" ? "light" : "dark";
  document.documentElement.dataset.theme = currentTheme;
  localStorage.setItem(THEME_KEY, currentTheme);
}

function renderThemeToggle() {
  const next = currentTheme === "light" ? "dark" : "light";
  return el("button", {
    class: "theme-toggle",
    type: "button",
    title: `Switch to ${next} theme`,
    "aria-label": `Switch to ${next} theme`,
    "aria-pressed": currentTheme === "light" ? "true" : "false",
    onclick: () => {
      applyTheme(next);
      const replacement = renderThemeToggle();
      document.querySelector(".theme-toggle").replaceWith(replacement);
    },
  }, el("span", { class: "theme-toggle-icon", "aria-hidden": "true" }, currentTheme === "light" ? "☾" : "☀"));
}

applyTheme(currentTheme);
document.getElementById("liveBadge").before(renderThemeToggle());

function miniRail(states) {
  const rail = el("div", { class: "mini-rail" });
  for (const s of states) {
    const cls = s.status === "completed" ? "d"
      : s.status === "in_progress" ? "a"
      : s.status === "awaiting_human" ? "w" : "";
    rail.append(el("i", { class: cls, title: `${s.name}: ${s.status}` }));
  }
  return rail;
}

function hashString(value) {
  let hash = 2166136261;
  for (let index = 0; index < value.length; index++) hash = Math.imul(hash ^ value.charCodeAt(index), 16777619);
  return hash >>> 0;
}

function card(p, linkedJob = null) {
  const poster = el("div", { class: `lib-poster${p.poster ? "" : " lib-poster-empty"}` });
  poster.style.setProperty("--cover-hue", String(hashString(p.project_id || p.title || "project") % 360));
  if (p.poster) {
    poster.append(el("img", { src: thumbURL(p.project_id, p.poster, 640), loading: "lazy", alt: "" }));
  } else {
    poster.append(el("span", { class: "lp-txt" }, p.pipeline_type || "PROJECT"));
  }
  if (linkedJob) {
    const stage = (linkedJob.stage || linkedJob.status).replaceAll("_", " ").toUpperCase();
    poster.append(el("span", { class: "lp-live" }, linkedJob.status === "awaiting_review" ? "◈ CHỜ BẠN DUYỆT" : `${stage} · ${linkedJob.progress || 0}%`));
  } else if (p.live && p.active_stage) {
    poster.append(el("span", { class: "lp-live" },
      el("span", { class: "dot" }),
      p.awaiting_human ? "◈ AWAITING YOU" : `LIVE · ${p.active_stage.toUpperCase()}`));
  } else if (p.awaiting_human) {
    poster.append(el("span", { class: "lp-live" }, "◈ AWAITING YOU"));
  }

  const meta = el("div", { class: "lb-meta" },
    el("span", { class: "chip" }, p.pipeline_type || "unknown"),
    linkedJob ? el("span", { class: "chip job-state-chip" }, linkedJob.status === "awaiting_review" ? "Chờ duyệt" : linkedJob.status) : null,
    linkedJob ? el("span", { class: "chip" }, `${linkedJob.progress || 0}%`) : null,
    p.scene_count ? el("span", { class: "chip" }, `${p.scene_count} scenes`) : null,
    p.render_count ? el("span", { class: "chip" }, `${p.render_count} renders`) : null,
    p.duration_seconds ? el("span", { class: "chip" }, `⏱ ${fmtDuration(p.duration_seconds)}`) : null,
    el("span", { class: "when" }, fmtAgo(p.last_activity)),
  );

  const staticSuffix = new URLSearchParams(location.search).has("static") ? "?static=1" : "";
  return el("a", { class: `lib-card${p.live ? " live-card" : ""}`, href: `/p/${p.project_id}${staticSuffix}`, style: "text-decoration:none;color:inherit" },
    poster,
    el("div", { class: "lib-body" },
      el("h3", {}, (p.title || p.project_id).toUpperCase()),
      meta,
      p.stage_states.length ? miniRail(p.stage_states) : null,
    ),
  );
}

async function render() {
  const projects = await getJSON("/api/projects");
  cachedLibraryProjects = projects;
  document.getElementById("count").textContent = `${projects.length} projects`;
  const liveCount = projects.filter((p) => p.live).length;
  const badge = document.getElementById("liveBadge");
  badge.classList.toggle("idle", liveCount === 0);
  document.getElementById("liveText").textContent = liveCount ? `${liveCount} LIVE` : "IDLE";
  const jobRoot = document.getElementById("jobList");
  grid.replaceChildren(jobRoot);
  document.getElementById("empty").style.display = projects.length || hasVisibleJobs ? "none" : "block";
  const latestByProject = new Map();
  for (const job of cachedJobs) if (job.result_project && !latestByProject.has(job.result_project)) latestByProject.set(job.result_project, job);
  for (const p of projects) grid.append(card(p, latestByProject.get(p.project_id) || null));
}

if (baoToken) establishAuthSession(baoToken).catch((error) => { document.getElementById("jobList").textContent = error.message; });
else { render().then(() => renderJobs()).catch(() => {}); }
if (!new URLSearchParams(location.search).has("static")) {
  subscribe("/api/library/events", () => render().catch(console.error));
}
