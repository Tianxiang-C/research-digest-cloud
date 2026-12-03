/**
 * Single-user Cloudflare Worker for Research Digest subscription management.
 *
 * GitHub App OAuth flow -> verified numeric GitHub user ID -> authenticated
 * GitHub App user access token; one-hour encrypted HttpOnly session cookie.
 * This Worker can ONLY read/write config/subscriptions.yaml on one fixed repo.
 * No Actions or Secrets API calls. No AI provider or SMTP credentials here.
 */
import YAML from "yaml";
import {
  validateSubscriptions, validateSettings, isValidIssn,
  editableSettings, writeEditableSettings,
} from "./schema.mjs";
import { classifyPreviewRecord } from "./preview-recency.mjs";
import { lookupPubmed } from "./pubmed.mjs";

const encoder = new TextEncoder();
const decoder = new TextDecoder();
const SESSION_COOKIE = "__Host-digest_session";
const STATE_COOKIE = "__Host-digest_oauth";
const SESSION_SECONDS = 3600;

function base64Url(bytes) {
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
}
function decode64Url(value) {
  const encoded = String(value).replace(/-/g, "+").replace(/_/g, "/");
  const raw = atob(encoded + "=".repeat((4 - (encoded.length % 4)) % 4));
  return Uint8Array.from(raw, char => char.charCodeAt(0));
}
function newId() {
  return base64Url(crypto.getRandomValues(new Uint8Array(32)));
}
function equalTokens(a, b) {
  if (typeof a !== "string" || typeof b !== "string") return false;
  const x = encoder.encode(a), y = encoder.encode(b);
  let diff = x.length ^ y.length;
  for (let i = 0; i < Math.max(x.length, y.length); i++) diff |= (x[i] || 0) ^ (y[i] || 0);
  return diff === 0;
}
function cookie(request, name) {
  const text = request.headers.get("Cookie") || "";
  const pair = text.split(";").map(x => x.trim()).find(x => x.startsWith(name + "="));
  return pair ? pair.slice(name.length + 1) : "";
}
function makeCookie(name, value, age) {
  return name + "=" + value +
    "; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=" + age;
}
function reply(data, status = 200, extra = {}) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
      "X-Content-Type-Options": "nosniff",
      ...extra,
    },
  });
}
function redirect(path, cookies = []) {
  const r = new Response(null, {
    status: 302, headers: { Location: path, "Cache-Control": "no-store" },
  });
  for (const c of cookies) r.headers.append("Set-Cookie", c);
  return r;
}
function publicOrigin(env) {
  const raw = String(env.PUBLIC_ORIGIN || "").replace(/\/+$/, "");
  if (!/^https:\/\/[^/]+$/i.test(raw)) throw new Error("PUBLIC_ORIGIN 未配置为 HTTPS 域名");
  return raw;
}
function configured(env) {
  return Boolean(env.GITHUB_CLIENT_ID && env.GITHUB_CLIENT_SECRET &&
    env.SESSION_ENCRYPTION_KEY && env.ALLOWED_GITHUB_USER_ID &&
    env.PUBLIC_ORIGIN && env.REPO_OWNER && env.REPO_NAME);
}
async function aesKey(env) {
  const raw = decode64Url(env.SESSION_ENCRYPTION_KEY || "");
  if (raw.length !== 32) throw new Error("SESSION_ENCRYPTION_KEY 必须是 32 字节 base64url 密钥");
  return crypto.subtle.importKey("raw", raw, "AES-GCM", false, ["encrypt", "decrypt"]);
}
async function encryptSession(data, env) {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const cipher = await crypto.subtle.encrypt({
    name: "AES-GCM", iv, additionalData: encoder.encode("research-digest-console-v1"),
  }, await aesKey(env), encoder.encode(JSON.stringify(data)));
  return base64Url(iv) + "." + base64Url(new Uint8Array(cipher));
}
async function decryptSession(raw, env) {
  try {
    if (!raw || raw.length > 3000) return null;
    const parts = raw.split(".");
    if (parts.length !== 2) return null;
    const iv = decode64Url(parts[0]);
    if (iv.length !== 12) return null;
    const bytes = await crypto.subtle.decrypt({
      name: "AES-GCM", iv, additionalData: encoder.encode("research-digest-console-v1"),
    }, await aesKey(env), decode64Url(parts[1]));
    const obj = JSON.parse(decoder.decode(bytes));
    if (obj.exp < Date.now() || obj.userId !== String(env.ALLOWED_GITHUB_USER_ID) ||
        !obj.token || !obj.csrf) return null;
    return obj;
  } catch {
    return null;
  }
}

async function ghRequest(token, path, options = {}) {
  const headers = {
    "Accept": "application/vnd.github+json",
    "Authorization": "Bearer " + token,
    "X-GitHub-Api-Version": "2026-03-10",
    "User-Agent": "ResearchDigestPersonalConsole",
    ...(options.headers || {}),
  };
  return fetch("https://api.github.com" + path, { ...options, headers, redirect: "manual" });
}
function repoContentPath(env) {
  const owner = encodeURIComponent(env.REPO_OWNER);
  const repo = encodeURIComponent(env.REPO_NAME);
  return "/repos/" + owner + "/" + repo + "/contents/config/subscriptions.yaml";
}
function validateOAuthEnvironment(env) {
  if (!configured(env)) return "在线控制台尚未部署：需要设置 GitHub App 和加密密钥";
  return "";
}

async function login(env) {
  const state = newId();
  const origin = publicOrigin(env);
  const params = new URLSearchParams({
    client_id: env.GITHUB_CLIENT_ID,
    redirect_uri: origin + "/auth/callback",
    state,
    allow_signup: "false",
  });
  return redirect("https://github.com/login/oauth/authorize?" + params,
    [makeCookie(STATE_COOKIE, state, 600)]);
}

async function callback(request, env) {
  const url = new URL(request.url);
  const state = url.searchParams.get("state");
  const expected = cookie(request, STATE_COOKIE);
  const clearState = makeCookie(STATE_COOKIE, "", 0);
  const code = url.searchParams.get("code");
  if (!expected || !equalTokens(state, expected) || !code) {
    return reply({ error: "GitHub 登录校验失败，请重新登录" }, 403, { "Set-Cookie": clearState });
  }
  const origin = publicOrigin(env);
  let response;
  try {
    response = await fetch("https://github.com/login/oauth/access_token", {
      method: "POST",
      headers: {
        "Accept": "application/json",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        client_id: env.GITHUB_CLIENT_ID,
        client_secret: env.GITHUB_CLIENT_SECRET,
        code, redirect_uri: origin + "/auth/callback",
      }),
      redirect: "manual",
    });
  } catch (error) {
    console.error("Digest login issue:", { stage: "oauth_exchange_network", type: error?.name || "unknown" });
    return reply({ error: "无法连接 GitHub 授权服务", code: "OAUTH_EXCHANGE_NETWORK" },
      502, { "Set-Cookie": clearState });
  }
  if (!response.ok) return reply({ error: "GitHub 授权交换失败", code: "OAUTH_EXCHANGE_HTTP",
    http_status: response.status }, 502, { "Set-Cookie": clearState });
  const credentials = await response.json();
  if (credentials.error || !credentials.access_token) {
    // Expose only the public GitHub error category; never credentials or tokens.
    const safeError = ["bad_verification_code", "incorrect_client_credentials",
      "redirect_uri_mismatch", "expired_token", "access_denied"].includes(credentials.error)
      ? credentials.error : "OAUTH_TOKEN_UNAVAILABLE";
    return reply({ error: "GitHub 未返回有效授权，请检查 Client ID、Client Secret 和 Redirect URI",
      code: safeError }, 403, { "Set-Cookie": clearState });
  }
  let gh;
  try {
    gh = await ghRequest(credentials.access_token, "/user");
  } catch (error) {
    console.error("Digest login issue:", { stage: "github_user_network", type: error?.name || "unknown" });
    return reply({ error: "无法联系 GitHub 用户接口", code: "GITHUB_USER_NETWORK" }, 502);
  }
  if (!gh.ok) return reply({ error: "无法验证 GitHub 用户身份" }, 502, { "Set-Cookie": clearState });
  const user = await gh.json();
  if (String(user.id) !== String(env.ALLOWED_GITHUB_USER_ID)) {
    return reply({ error: "此 GitHub 账户无权管理 Research Digest" }, 403,
      { "Set-Cookie": clearState });
  }
  const validity = Number(credentials.expires_in) > 0
    ? Math.max(60, Math.min(SESSION_SECONDS, Number(credentials.expires_in) - 120))
    : SESSION_SECONDS;
  const data = {
    token: credentials.access_token,
    userId: String(user.id), login: user.login,
    csrf: newId(), exp: Date.now() + validity * 1000,
  };
  let encrypted;
  try {
    encrypted = await encryptSession(data, env);
  } catch (error) {
    console.error("Digest login issue:", { stage: "encrypt_session", type: error?.name || "unknown" });
    return reply({
      error: "登录验证已完成，但无法建立安全会话。请检查 Cloudflare 的 SESSION_ENCRYPTION_KEY",
      code: "SESSION_ENCRYPTION_FAILED",
    }, 500, { "Set-Cookie": clearState });
  }
  return redirect(origin + "/", [
    clearState, makeCookie(SESSION_COOKIE, encrypted, validity),
  ]);
}

async function readConfig(session, env) {
  const path = repoContentPath(env);
  const result = await ghRequest(session.token, path + "?ref=main");
  if (!result.ok) {
    return reply({ error: result.status === 404 ?
      "找不到仓库配置文件：请检查 GitHub App 是否安装在指定私有仓库并拥有 Contents 权限" :
      "GitHub 配置读取失败", status: result.status }, result.status === 404 ? 404 : 502);
  }
  const file = await result.json();
  if (file.encoding !== "base64" || !file.content || !file.sha) {
    return reply({ error: "GitHub 返回的配置文件格式错误" }, 502);
  }
  const yamlText = decoder.decode(decode64Url(file.content.replace(/\s/g, "")));
  const doc = YAML.parseDocument(yamlText);
  if (doc.errors.length) return reply({ error: "仓库 YAML 解析失败" }, 422);
  const config = doc.toJS();
  if (!config || !Array.isArray(config.subscriptions) || !config.settings) {
    return reply({ error: "现有订阅配置缺少 settings 或 subscriptions" }, 422);
  }
  return { doc, config, sha: file.sha };
}

async function saveConfig(request, session, env) {
  if (!equalTokens(request.headers.get("X-Digest-CSRF"), session.csrf)) {
    return reply({ error: "CSRF 校验失败，请刷新页面重新登录" }, 403);
  }
  if (request.headers.get("Origin") !== publicOrigin(env)) {
    return reply({ error: "请求来源不可信" }, 403);
  }
  if (!(request.headers.get("Content-Type") || "").toLowerCase().startsWith("application/json")) {
    return reply({ error: "仅允许 JSON 请求" }, 415);
  }
  const raw = await request.text();
  if (raw.length > 100000) return reply({ error: "配置数据过大" }, 413);
  let input;
  try { input = JSON.parse(raw); }
  catch { return reply({ error: "JSON 格式无效" }, 400); }
  if (!input || typeof input.sha !== "string" || !/^[0-9a-f]{40}$/.test(input.sha)) {
    return reply({ error: "缺少 GitHub 文件版本 SHA" }, 400);
  }

  const current = await readConfig(session, env);
  if (current instanceof Response) return current;
  if (current.sha !== input.sha) {
    return reply({ error: "GitHub 配置在你编辑期间发生变化；请重新加载后再保存", code: "STALE_SHA" }, 409);
  }
  let subscriptions, settings;
  try {
    subscriptions = validateSubscriptions(input.subscriptions, current.config.subscriptions);
    settings = validateSettings(input.settings, current.config.settings);
  } catch (error) {
    return reply({ error: error.message }, 400);
  }
  current.doc.set("subscriptions", subscriptions);
  writeEditableSettings(current.doc, settings);
  const output = current.doc.toString({ lineWidth: 0 });
  const content = btoa(String.fromCharCode(...encoder.encode(output)));
  // GitHub's SHA precondition rejects concurrent changes, preventing lost edits.
  const update = await ghRequest(session.token, repoContentPath(env), {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      message: "config: update subscriptions via personal console",
      content, sha: current.sha, branch: "main",
    }),
  });
  if (update.status === 409 || update.status === 422) {
    return reply({ error: "GitHub 拒绝更新：配置可能刚被其他操作修改，请重新加载", code: "GITHUB_CONFLICT" }, 409);
  }
  if (!update.ok) {
    return reply({ error: "配置未保存：GitHub 没有接受此修改。请检查 GitHub App 的 Contents 写入权限" }, 502);
  }
  const result = await update.json();
  return reply({ ok: true, sha: result.content?.sha || "",
    commit: result.commit?.sha || "", message: "配置已提交到私有仓库" });
}

/** Read-only, deliberately sampled Crossref preview of one ISSN.
 * It does not call AI, alter subscriptions, or claim to be an exhaustive feed.
 * No OpenAlex keys are required in the Worker.
 */
/** Read-only, multi-date, cross-source sample of a journal's newest records.
 * Pub date is NOT the same as a DOI creation/index event or online publication.
 * Neither Crossref nor Europe PMC guarantees a publisher-complete catalogue.
 */
async function previewJournal(request, session, env) {
  if (!equalTokens(request.headers.get("X-Digest-CSRF"), session.csrf) ||
      request.headers.get("Origin") !== publicOrigin(env)) {
    return reply({ error: "请求授权校验失败" }, 403);
  }
  if (!(request.headers.get("Content-Type") || "").startsWith("application/json")) {
    return reply({ error: "只接受 JSON 格式" }, 415);
  }
  const body = await request.text();
  if (body.length > 2000) return reply({ error: "试检参数过长" }, 413);
  let options;
  try { options = JSON.parse(body); }
  catch { return reply({ error: "无效的试检请求" }, 400); }
  const issn = String(options?.issn || "").trim().toUpperCase();
  if (!isValidIssn(issn)) return reply({ error: "期刊 ISSN 格式或校验位不正确" }, 400);
  const days = Number(options?.days ?? 7);
  if (![7, 30].includes(days)) {
    return reply({ error: "只支持最近 7 天或 30 天试检" }, 400);
  }
  const now = new Date();
  const start = new Date(now.getTime() - days * 86400000).toISOString().slice(0, 10);
  const end = now.toISOString().slice(0, 10);
  const crossrefBase = "https://api.crossref.org/journals/";
  const crossrefHeaders = {
    "Accept": "application/json",
    "User-Agent": "ResearchDigestPersonalConsole/0.7",
  };
  async function jsonGet(url, headers = {}) {
    const response = await fetch(url, {
      headers, redirect: "manual", signal: AbortSignal.timeout(15000),
    });
    if (!response.ok) throw new Error("UPSTREAM_HTTP_" + response.status);
    return response.json();
  }
  // Include the electronic ISSN for journals that use a different print ISSN.
  // Metadata resolution is optional: if it fails, the selected ISSN still works.
  let aliases = [issn];
  try {
    const journal = await jsonGet(crossrefBase + encodeURIComponent(issn), crossrefHeaders);
    const listed = journal?.message?.ISSN;
    if (Array.isArray(listed)) {
      aliases = [...new Set([issn, ...listed.filter(isValidIssn)])].slice(0, 3);
    }
  } catch {
    // Nonfatal; the user-entered ISSN remains available.
  }

  const windows = [
    { id: "published", label: "Crossref·发表日期",
      filter: "from-pub-date:" + start + ",until-pub-date:" + end, sort: "published" },
    { id: "created", label: "Crossref·新登记 DOI",
      filter: "from-created-date:" + start + ",until-created-date:" + end, sort: "created" },
    { id: "indexed", label: "Crossref·索引更新",
      filter: "from-index-date:" + start + ",until-index-date:" + end, sort: "indexed" },
  ];
  const resultByDoi = new Map();
  const counts = { published: null, created: null, indexed: null, europePmc: null, pubmed: null };
  const warnings = [];
  let successes = 0;

  function upsert(paper, label) {
    if (!paper.doi || !/^10\.\d{4,9}\/\S+$/i.test(paper.doi)) return;
    const doi = paper.doi.toLowerCase();
    const current = resultByDoi.get(doi);
    if (current) {
      if (!current.sources.includes(label)) current.sources.push(label);
      if ((!current.title || current.title === "（无标题）") && paper.title) current.title = paper.title;
      for (const field of ["publishedOnline", "publishedIssue", "firstPublication", "created", "indexed",
        "abstract", "abstractSource", "pmid", "pubmedUrl"]) {
        if (!current[field] && paper[field]) current[field] = paper[field];
      }
      if ((!current.authors || !current.authors.length) && paper.authors?.length)
        current.authors = paper.authors;
      if ((!current.affiliations || !current.affiliations.length) && paper.affiliations?.length)
        current.affiliations = paper.affiliations;
      return;
    }
    resultByDoi.set(doi, {
      title: String(paper.title || "（无标题）").slice(0, 350),
      doi,
      publishedOnline: String(paper.publishedOnline || "").slice(0, 10),
      publishedIssue: String(paper.publishedIssue || "").slice(0, 10),
      firstPublication: String(paper.firstPublication || "").slice(0, 10),
      created: String(paper.created || "").slice(0, 10),
      indexed: String(paper.indexed || "").slice(0, 10),
      journal: String(paper.journal || "").slice(0, 120),
      authors: Array.isArray(paper.authors) ? paper.authors.slice(0, 80) : [],
      affiliations: Array.isArray(paper.affiliations) ? paper.affiliations.slice(0, 80) : [],
      abstract: String(paper.abstract || "").slice(0, 8000),
      abstractSource: String(paper.abstractSource || ""),
      pmid: String(paper.pmid || ""), pubmedUrl: String(paper.pubmedUrl || ""),
      sources: [label],
    });
  }
  function crossrefDate(data) {
    const parts = data?.["date-parts"]?.[0];
    if (!Array.isArray(parts)) return "";
    return parts.map((part, index) => index ?
      String(part).padStart(2, "0") : String(part)).join("-").slice(0, 10);
  }

  function crossrefAuthors(raw) {
    return (Array.isArray(raw) ? raw : []).slice(0, 80).map(person => {
      const name = [person?.given, person?.family].filter(Boolean).join(" ") || person?.name || "";
      const affiliations = (person?.affiliation || []).map(a => String(a?.name || ""))
        .filter(Boolean).slice(0, 12);
      return { name: String(name), affiliations };
    }).filter(x => x.name);
  }
  // Limit each query to 10 records. The preview is intentionally a sample;
  // real journal scanning is a separate, cursor-paginated GitHub Action.
  for (const window of windows) {
    for (const alias of aliases) {
      const params = new URLSearchParams({
        filter: window.filter, rows: "10", sort: window.sort, order: "desc",
      });
      try {
        const data = await jsonGet(
          crossrefBase + encodeURIComponent(alias) + "/works?" + params,
          crossrefHeaders);
        const message = data?.message || {};
        const total = message["total-results"];
        if (Number.isInteger(total)) counts[window.id] = Math.max(counts[window.id] ?? 0, total);
        const works = Array.isArray(message.items) ? message.items : [];
        for (const x of works) {
          if (!x || x.type !== "journal-article") continue;
          upsert({
            doi: String(x.DOI || ""),
            title: Array.isArray(x.title) ? x.title[0] : x.title,
            publishedOnline: crossrefDate(x["published-online"]),
            publishedIssue: crossrefDate(x.published || x["published-print"]),
            created: crossrefDate(x.created),
            indexed: crossrefDate(x.indexed),
            journal: Array.isArray(x["container-title"]) ? x["container-title"][0] : "",
            authors: crossrefAuthors(x.author),
            affiliations: crossrefAuthors(x.author).flatMap(a => a.affiliations)
              .filter((a, index, all) => all.indexOf(a) === index),
            abstract: String(x.abstract || "").replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim(),
            abstractSource: x.abstract ? "Crossref" : "",
          }, window.label);
        }
        successes++;
      } catch {
        warnings.push(window.label + "（ISSN " + alias + "）暂不可用");
      }
    }
  }

  // Europe PMC's FIRST_PDATE represents first electronic/print publication,
  // unlike Crossref's journal-issue-level date. This helps detect ahead-of-print
  // articles, such as the user's Body Image examples.
  const europeQuery = "(" + aliases.map(x => "ISSN:" + x).join(" OR ") + ")" +
    " AND FIRST_PDATE:[" + start + " TO " + end + "]" +
    " AND (SRC:MED OR SRC:PMC)";
  const europeParams = new URLSearchParams({
    query: europeQuery, format: "json", resultType: "core", pageSize: "20",
  });
  try {
    const data = await jsonGet(
      "https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + europeParams,
      { "Accept": "application/json" });
    const total = data?.hitCount;
    if (Number.isInteger(total)) counts.europePmc = total;
    const items = data?.resultList?.result;
    if (Array.isArray(items)) {
      for (const x of items) {
        if (!x || !x.doi) continue;
        upsert({
          doi: String(x.doi),
          title: x.title,
          firstPublication: x.firstPublicationDate || x.electronicPublicationDate || "",
          journal: x.journalTitle || "",
          authors: (x.authorList?.author || []).map(a => ({
            name: a.fullName || [a.firstName, a.lastName].filter(Boolean).join(" "),
            affiliations: (a.authorAffiliationDetailsList?.authorAffiliation || [])
              .map(info => info.affiliation).filter(Boolean),
          })).filter(a => a.name),
          affiliations: [x.affiliation, ...(x.authorList?.author || []).flatMap(a =>
            (a.authorAffiliationDetailsList?.authorAffiliation || []).map(info => info.affiliation))]
            .filter(Boolean),
          abstract: String(x.abstractText || "").replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim(),
          abstractSource: x.abstractText ? "Europe PMC" : "",
        }, "Europe PMC·首次发表");
      }
    }
    successes++;
  } catch {
    warnings.push("Europe PMC 首次发表检索暂不可用");
  }

  if (!successes) {
    return reply({ error: "Crossref 与 Europe PMC 均无法响应，当前无法判断是否有新论文",
      code: "ALL_PREVIEW_SOURCES_FAILED" }, 503);
  }
  // PubMed supplies an independent DOI-exact first-online date and abstracts.
  // Never use the PubMed indexing date as publication evidence.
  const candidates = [...resultByDoi.values()]
    .filter(p => classifyPreviewRecord(p, start, end).category !== "historical")
    .sort((a, b) => (b.created || b.firstPublication || "").localeCompare(
      a.created || a.firstPublication || "")).slice(0, 24);
  if (candidates.length) {
    const getText = async url => {
      const response = await fetch(url, { redirect: "manual", signal: AbortSignal.timeout(15000),
        headers: { "Accept": "application/xml" } });
      if (!response.ok) throw new Error("UPSTREAM_HTTP_" + response.status);
      return response.text();
    };
    const verified = await lookupPubmed(candidates.map(x => x.doi), jsonGet, getText);
    counts.pubmed = verified.found.size;
    if (verified.errors.length) warnings.push("PubMed DOI 核验暂不可用：" +
      [...new Set(verified.errors)].join("、"));
    for (const paper of verified.found.values()) {
      upsert(paper, "PubMed·DOI 精确核验");
    }
  }
  const recent = [];
  const review = [];
  let historicalExcluded = 0;
  for (const paper of resultByDoi.values()) {
    const classification = classifyPreviewRecord(paper, start, end);
    const item = {
      ...paper,
      date: classification.date, dateBasis: classification.basis,
    };
    if (classification.category === "new") recent.push(item);
    else if (classification.category === "review") review.push(item);
    else historicalExcluded++;
  }
  const sortByEvent = (a, b) =>
    (b.date || "").localeCompare(a.date || "") || a.doi.localeCompare(b.doi);
  recent.sort(sortByEvent);
  review.sort(sortByEvent);
  return reply({
    issn, issnAliases: aliases, window: { from: start, through: end },
    counts, matchedInSample: recent.length, items: recent.slice(0, 20),
    reviewCount: review.length, reviewItems: review.slice(0, 20),
    historicalExcluded,
    sampleLimit: 20, warnings,
    disclaimer: "“新发表”需有明确日期依据；近期 DOI 登记与旧论文索引更新不视为新发表。PubMed 按 DOI 精确匹配，补充首次在线日期、作者及摘要；出版社原文仍请点击 DOI 核对。Crossref 每次最多 10 条、Europe PMC 最多 20 条、PubMed 最多核验 24 条候选，试检非完整期刊目录，不保存订阅、不调用 AI、不发送邮件。",
  });
}

async function readDashboardStatus(session, env) {
  // Small derived snapshot only. Never return data/state.json to the browser.
  const owner = encodeURIComponent(env.REPO_OWNER);
  const repo = encodeURIComponent(env.REPO_NAME);
  const path = "/repos/" + owner + "/" + repo + "/contents/data/status.json?ref=main";
  const response = await ghRequest(session.token, path);
  if (response.status === 404) return reply({ available: false });
  if (!response.ok) return reply({ error: "状态读取暂时不可用" }, 502);
  const file = await response.json();
  if (!file || file.encoding !== "base64" || !file.content ||
      !Number.isInteger(file.size) || file.size > 20000) {
    return reply({ error: "状态摘要格式不符合安全限制" }, 502);
  }
  let data;
  try {
    data = JSON.parse(decoder.decode(decode64Url(file.content.replace(/\s/g, ""))));
  } catch {
    return reply({ error: "状态摘要内容无效" }, 502);
  }
  const backlog = data.backlog || {};
  const usage = data.scan_api_usage || {};
  const oa = data.openalex_quota || {};
  const health = data.openalex_scan_health || {};
  const dual = data.dual_delivery_status || {};
  const allowedKeyStates = new Set(["missing", "verified", "invalid", "limited", "unavailable"]);
  const total = backlog.total_unique_pending;
  const counts = {};
  const ageByFeed = {};
  const rawCounts = backlog.per_subscription || {};
  const rawAges = backlog.oldest_pending_days_by_subscription || {};
  for (const id of Object.keys(rawCounts).slice(0, 100)) {
    // The dashboard is read-only: only expose count statistics keyed by
    // subscription IDs, never paper titles, emails, queries or credentials.
    if (!/^[a-z][a-z0-9-]{1,63}$/.test(id)) continue;
    const count = rawCounts[id];
    if (!Number.isSafeInteger(count) || count < 0 || count > 10000000) continue;
    counts[id] = count;
    const age = rawAges[id];
    ageByFeed[id] = Number.isSafeInteger(age) && age >= 0 && age < 100000 ?
      age : null;
  }
  const days = backlog.oldest_pending_days;
  const lastScan = data.last_scan_at || null;
  return reply({
    available: true,
    last_scan_at: typeof lastScan === "string" ? lastScan.slice(0, 40) : null,
    total_unique_pending: Number.isInteger(total) && total >= 0 ? total : null,
    oldest_pending_days: Number.isInteger(days) && days >= 0 ? days : null,
    per_subscription_pending: counts,
    per_subscription_oldest_days: ageByFeed,
    duplicate_memberships: Number.isSafeInteger(backlog.overlap_memberships) &&
      backlog.overlap_memberships >= 0 ? backlog.overlap_memberships : null,
    api_requests_last_scan:
      Number.isInteger(usage.total) && usage.total >= 0 ? usage.total : null,
    openalex: {
      key_configured: oa.key_configured === true,
      key_status: allowedKeyStates.has(oa.key_status) ? oa.key_status : "unavailable",
      daily_budget_usd: Number.isFinite(oa.daily_budget_usd) ?
        oa.daily_budget_usd : null,
      daily_used_usd: Number.isFinite(oa.daily_used_usd) ?
        oa.daily_used_usd : null,
      daily_remaining_usd: Number.isFinite(oa.daily_remaining_usd) ?
        oa.daily_remaining_usd : null,
      usage_percent: Number.isFinite(oa.usage_percent) ?
        oa.usage_percent : null,
      resets_at: typeof oa.resets_at === "string" ? oa.resets_at.slice(0, 48) : null,
      warning_level: ["unknown", "normal", "warning", "critical",
        "key_invalid", "rate_limited"].includes(oa.warning_level) ?
        oa.warning_level : "unknown",
    },
    last_scan_status: ["complete", "deferred"].includes(health.status) ?
      health.status : "unknown",
    dual_delivery: {
      activated_at: typeof dual.activated_at === "string" ?
        dual.activated_at.slice(0, 40) : null,
      last_daily_at: typeof dual.last_daily_at === "string" ?
        dual.last_daily_at.slice(0, 40) : null,
      last_weekly_at: typeof dual.last_weekly_at === "string" ?
        dual.last_weekly_at.slice(0, 40) : null,
    },
    updated_at: typeof backlog.updated_at === "string" ?
      backlog.updated_at.slice(0, 40) : null,
  });
}

async function api(request, env, url) {
  if (url.pathname === "/api/health") {
    return reply({ configured: configured(env), service: "Research Digest Console v0.9.4" });
  }
  const session = await decryptSession(cookie(request, SESSION_COOKIE), env);
  if (!session) return reply({ error: "需要 GitHub 登录", code: "LOGIN_REQUIRED" }, 401);
  if (url.pathname === "/api/me" && request.method === "GET") {
    return reply({ login: session.login, userId: session.userId, csrf: session.csrf });
  }
  if (url.pathname === "/api/status" && request.method === "GET") {
    return readDashboardStatus(session, env);
  }
  if (url.pathname === "/api/config" && request.method === "GET") {
    const current = await readConfig(session, env);
    if (current instanceof Response) return current;
    return reply({
      sha: current.sha,
      subscriptions: current.config.subscriptions,
      settings: editableSettings(current.config.settings),
      repo: env.REPO_OWNER + "/" + env.REPO_NAME,
      timezone: current.config.settings.timezone || "Asia/Shanghai",
    });
  }
  if (url.pathname === "/api/config" && request.method === "PUT") {
    return saveConfig(request, session, env);
  }
  if (url.pathname === "/api/journal-preview" && request.method === "POST") {
    return previewJournal(request, session, env);
  }
  return reply({ error: "未找到此接口" }, 404);
}

function securityHeaders(response) {
  const h = new Headers(response.headers);
  h.set("X-Content-Type-Options", "nosniff");
  h.set("Referrer-Policy", "no-referrer");
  h.set("X-Frame-Options", "DENY");
  h.set("Permissions-Policy", "camera=(), microphone=(), geolocation=()");
  h.set("Content-Security-Policy",
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'");
  return new Response(response.body, { status: response.status, headers: h });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    try {
      if (!configured(env)) {
        return securityHeaders(reply({ error: validateOAuthEnvironment(env) }, 503));
      }
      // Do not permit aliases or unexpected Host/Origin combinations.
      if (url.origin !== publicOrigin(env)) {
        return securityHeaders(reply({ error: "请求域名与 PUBLIC_ORIGIN 不一致" }, 421));
      }
      let result;
      if (url.pathname === "/auth/login" && request.method === "GET") {
        result = await login(env);
      } else if (url.pathname === "/auth/callback" && request.method === "GET") {
        result = await callback(request, env);
      } else if (url.pathname === "/auth/logout" && request.method === "POST") {
        if (request.headers.get("Origin") !== publicOrigin(env)) {
          result = reply({ error: "请求来源不可信" }, 403);
        } else {
          result = redirect("/", [makeCookie(SESSION_COOKIE, "", 0)]);
        }
      } else if (url.pathname.startsWith("/api/")) {
        result = await api(request, env, url);
      } else if (request.method === "GET" || request.method === "HEAD") {
        result = await env.ASSETS.fetch(request);
      } else {
        result = reply({ error: "不支持的操作" }, 405);
      }
      return securityHeaders(result);
    } catch (error) {
      // Do not include exception messages, request URL (OAuth code!), cookies,
      // token responses, or headers. Only a fixed, non-sensitive stage label.
      const stage = url.pathname === "/auth/login" ? "LOGIN_START" :
        url.pathname === "/auth/callback" ? "OAUTH_CALLBACK" :
        url.pathname.startsWith("/api/") ? "API_REQUEST" : "STATIC_ASSETS";
      console.error("Research Digest console error:", {
        stage, type: typeof error?.name === "string" ? error.name : "UnknownError",
      });
      return securityHeaders(reply({
        error: "控制台服务异常，请根据错误代码排查；不要分享包含 code 参数的完整回调网址",
        code: stage + "_EXCEPTION",
      }, 500));
    }
  },
};
