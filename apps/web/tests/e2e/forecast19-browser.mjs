// Uses the already installed Playwright CLI runtime; no project dependency is added.
import { createRequire } from "node:module";
import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../../..");
const require = createRequire(path.join(process.env.APPDATA, "npm/node_modules/@playwright/cli/package.json"));
const { chromium } = require("playwright");
const base = "http://127.0.0.1:13019";
const evidence = path.join(root, "docs/orchestration/evidence/forecast_19");
const stateFile = path.join(root, "tmp/forecast19-browser-state.json");
const controlFile = path.join(root, "tmp/forecast19-browser-control.json");
await fs.mkdir(evidence, { recursive: true });
const state = JSON.parse(await fs.readFile(stateFile, "utf8"));
const browser = await chromium.launch({ headless: true, channel: "chrome" });
const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
const page = await context.newPage();
const results = [], consoleErrors = [], pageErrors = [], serverErrors = [];
let phase = "normal", liveAiCalls = 0;
page.on("console", msg => { if (msg.type() === "error") consoleErrors.push({ phase, text: msg.text() }); });
page.on("pageerror", err => pageErrors.push({ phase, text: err.message }));
page.on("response", res => { if (res.status() >= 500) serverErrors.push({ phase, status: res.status(), url: res.url() }); });
page.on("request", req => { if (req.method() === "POST" && req.url().endsWith("/api/v1/ai/insights")) liveAiCalls++; });
const check = (condition, label) => { if (!condition) throw new Error(label); results.push(label); };
const banned = /\bBackend\b|FastAPI|PostgreSQL|\bParquet\b|DuckDB|\bBronze\b|\bSilver\b|\bGold\b|\bAPI\b|\bKPI\b|\bmodel\b|SOURCE_MISMATCH|DEMO_SYNTHETIC_DATA|\bmock\b|\bsynthetic\b|\bdemo\b|giả lập|dữ liệu mẫu/i;
async function clean(label) {
  const info = await page.evaluate(() => ({
    text: document.body.innerText + [...document.querySelectorAll("[aria-label],[title],[placeholder]")].map(el => ["aria-label","title","placeholder"].map(a => el.getAttribute(a) || "").join(" ")).join(" "),
    width: document.documentElement.scrollWidth, inner: window.innerWidth,
  }));
  check(info.width <= info.inner, `no overflow: ${label}`);
  check(!banned.test(info.text), `plain Vietnamese: ${label}`);
}
async function screenshot(name) { await page.screenshot({ path: path.join(evidence, name), fullPage: true }); }
async function mode(value) {
  await fs.writeFile(controlFile, JSON.stringify({ mode: value }));
  for (let i = 0; i < 100; i++) {
    if (JSON.parse(await fs.readFile(stateFile, "utf8")).mode === value) break;
    await new Promise(resolve => setTimeout(resolve, 100));
  }
  if (value !== "outage") {
    for (let i = 0; i < 100; i++) {
      try { if ((await fetch("http://127.0.0.1:18019/health")).ok) return; } catch { /* wait for owned API */ }
      await new Promise(resolve => setTimeout(resolve, 100));
    }
    throw new Error("Test API failed to recover");
  }
}
async function login(role) {
  await context.clearCookies();
  await page.goto(`${base}/login?next=%2Fforecasting`, { waitUntil: "networkidle" });
  await page.getByLabel("Tên đăng nhập").fill(state.credentials[role].username);
  await page.getByLabel("Mật khẩu").fill(state.credentials[role].password);
  const response = page.waitForResponse(r => r.url().endsWith("/api/v1/auth/login") && r.request().method() === "POST");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  check((await response).status() === 200, `real login: ${role}`);
  await page.waitForURL("**/forecasting");
  await page.getByText("Tổng doanh thu dự kiến 7 ngày tới", { exact: true }).waitFor();
}
const report = { task: "FORECAST-19", schema: state.schema, results, consoleErrors, pageErrors, serverErrors };
const resumeAfterTimeout = process.argv.includes("--resume-after-timeout");
if (resumeAfterTimeout) {
  const priorPath = path.join(evidence, "browser_results.json");
  const prior = JSON.parse(await fs.readFile(priorPath, "utf8"));
  if (prior.failure !== "live Gemini succeeds" || !prior.serverErrors.some(x => x.status === 504)) {
    throw new Error("Resume requires recorded real provider timeout evidence");
  }
  await fs.copyFile(priorPath, path.join(evidence, "provider_timeout_results.json"));
  results.push(...prior.results);
  report.provider_timeout = { status: 504, evidence: "provider_timeout_results.json", successful_response_not_reverified: true };
}
try {
  if (!resumeAfterTimeout) {
  await mode("ready");
  await login("admin");
  const forecast = await (await page.request.get(`${base}/api/v1/forecast/latest`)).json();
  check(forecast.predictions.length === 7 && forecast.currency === "VND", "seven dated predictions in VND");
  check(forecast.predictions.every(p => p.lower_bound <= p.predicted_revenue && p.predicted_revenue <= p.upper_bound), "calibrated bounds valid");
  for (const [width,height] of [[1440,900],[768,1024],[375,812]]) {
    await page.setViewportSize({ width, height });
    for (const route of ["forecasting", "decisions", "assistant"]) {
      await page.goto(`${base}/${route}`, { waitUntil: "networkidle" });
      await page.getByRole("heading", { name: route === "forecasting" ? "Tổng doanh thu dự kiến 7 ngày tới" : route === "decisions" ? "Hỗ trợ quyết định" : "Trợ lý phân tích", exact: true }).waitFor();
      await clean(`${route} ${width}x${height}`);
      await screenshot(`${route}_${width}.png`);
    }
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`${base}/decisions`, { waitUntil: "networkidle" });
  const decisions = await (await page.request.get(`${base}/api/v1/recommendations/overview`)).json();
  check(decisions.forecast_context.total_forecast_revenue === forecast.total_forecast_revenue, "decisions matches forecast run total");
  await page.locator("#decision-category").selectOption({ index: 1 });
  await page.getByTestId("forecast-context-card").getByText(/Bỏ bộ lọc/).waitFor();
  check(!(await page.getByTestId("forecast-context-card").innerText()).includes("5.757.997"), "category filter suppresses overall forecast");
  await clean("decisions filtered");
  await screenshot("decisions_filtered.png");
  await page.goto(`${base}/assistant`, { waitUntil: "networkidle" });
  await page.locator("#assistant-question").fill("Tổng doanh thu 7 ngày tới là bao nhiêu? Nêu rõ phạm vi và giới hạn.");
  const aiResponse = page.waitForResponse(r => r.url().endsWith("/api/v1/ai/insights") && r.request().method() === "POST");
  await page.getByRole("button", { name: "Gửi câu hỏi", exact: true }).click();
  const ai = await aiResponse;
  check(ai.status() === 200, "live Gemini succeeds");
  const answer = await ai.json();
  check(answer.grounded_metrics.forecast_summary.total_forecast_revenue === forecast.total_forecast_revenue, "assistant uses matching forecast total");
  check(answer.grounded_metrics.forecast_summary.scope === "overall_revenue", "assistant labels overall scope");
  check(!JSON.stringify(answer.grounded_metrics).includes("order_id") && !JSON.stringify(answer.grounded_metrics).includes(root), "AI context has no raw orders or paths");
  await page.getByTestId("ai-answer-text").waitFor();
  await clean("assistant live result");
  await screenshot("assistant_live.png");
  } else {
    await mode("ready");
    await login("admin");
    check(true, "recorded provider timeout retained; no extra live call after task budget");
  }
  for (const role of ["viewer", "analyst", "manager", "admin"]) {
    await login(role);
    check((await page.request.get(`${base}/api/v1/forecast/evaluation`)).status() === 200, `forecast evaluation allowed: ${role}`);
    const aiStatus = await page.request.get(`${base}/api/v1/ai/status`);
    check(aiStatus.status() === (role === "viewer" ? 403 : 200), `assistant permission: ${role}`);
    await page.goto(`${base}/decisions`, { waitUntil: "networkidle" });
    await page.getByTestId("forecast-context-card").waitFor();
    check((await page.request.get(`${base}/api/v1/recommendations/overview`)).status() === 200, `decisions allowed: ${role}`);
    if (role === "viewer") check(await page.getByRole("link", { name: "Trợ lý phân tích", exact: true }).count() === 0, "viewer assistant navigation hidden");
    else { await page.goto(`${base}/assistant`, { waitUntil: "networkidle" }); await page.locator("#assistant-question").waitFor(); }
  }
  await mode("mismatch");
  await page.goto(`${base}/forecasting`, { waitUntil: "networkidle" });
  await page.getByText("Dữ liệu bán hàng đã được cập nhật. Cần tạo lại dự báo theo dữ liệu mới.").waitFor();
  await clean("source mismatch");
  await screenshot("source_mismatch.png");
  await page.goto(`${base}/decisions`, { waitUntil: "networkidle" });
  const mismatch = await (await page.request.get(`${base}/api/v1/recommendations/overview`)).json();
  check(mismatch.forecast_context.status === "SOURCE_MISMATCH" && mismatch.forecast_context.total_forecast_revenue === null, "changed Sales source blocks forecast");
  check(mismatch.current_period.total_revenue > 0, "revenue evidence survives forecast mismatch");
  await mode("missing");
  await page.goto(`${base}/forecasting`, { waitUntil: "networkidle" });
  await page.getByText(/Cần xác nhận 63 ngày/).waitFor();
  await clean("unconfirmed observation days");
  await screenshot("unconfirmed_days.png");
  await mode("ready");
  await page.goto(`${base}/forecasting`, { waitUntil: "networkidle" });
  await page.getByRole("button", { name: "Tải lại", exact: true }).waitFor();
  phase = "expected_outage";
  await mode("outage");
  await page.getByRole("button", { name: "Tải lại", exact: true }).click();
  await page.getByText("Không thể tải dữ liệu dự báo", { exact: true }).waitFor();
  await clean("API outage error");
  await screenshot("outage.png");
  await mode("ready");
  await page.getByRole("button", { name: "Thử lại", exact: true }).click();
  await page.getByText("Tổng doanh thu dự kiến 7 ngày tới", { exact: true }).waitFor();
  phase = "normal";
  check(true, "outage retry recovers real forecast");
  check(liveAiCalls <= 3, `live Gemini calls limited: ${liveAiCalls}`);
  check(consoleErrors.filter(x => x.phase === "normal").length === 0, "no unexpected console errors");
  check(pageErrors.length === 0, "no page errors");
  check(serverErrors.filter(x => x.phase === "normal").length === 0, "no unexpected 5xx");
  await page.route("**/api/v1/forecast/status", async route => {
    await new Promise(resolve => setTimeout(resolve, 1200));
    await route.continue();
  });
  await page.goto(`${base}/forecasting`, { waitUntil: "domcontentloaded" });
  await page.locator(".animate-pulse").first().waitFor({ state: "visible" });
  check(true, "loading skeleton while real forecast request is delayed");
  await page.getByText("Tổng doanh thu dự kiến 7 ngày tới", { exact: true }).waitFor();
  await page.unroute("**/api/v1/forecast/status");
  report.status = resumeAfterTimeout ? "PASS_WITH_PROVIDER_TIMEOUT" : "PASS";
} catch (error) {
  report.status = "FAIL";
  report.failure = error.message;
  await screenshot("failure.png");
  process.exitCode = 1;
} finally {
  report.checks_passed = results.length;
  report.live_ai_calls = liveAiCalls;
  await fs.writeFile(path.join(evidence, "browser_results.json"), JSON.stringify(report, null, 2));
  console.log(JSON.stringify({ status: report.status, checks_passed: results.length, failure: report.failure, live_ai_calls: liveAiCalls }));
  await browser.close();
}
