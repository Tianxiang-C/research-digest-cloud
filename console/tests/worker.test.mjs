import test from "node:test";
import assert from "node:assert/strict";
import worker from "../src/worker.mjs";

test("console fails closed before deployment configuration is provided", async () => {
  const request = new Request("https://research-digest.example/api/config");
  const result = await worker.fetch(request, {});
  assert.equal(result.status, 503);
  assert.match((await result.json()).error, /尚未部署/);
  assert.match(result.headers.get("Content-Security-Policy"), /frame-ancestors/);
});

test("even configured request without a login is denied", async () => {
  const env = {
    PUBLIC_ORIGIN: "https://research-digest.example",
    GITHUB_CLIENT_ID: "test",
    GITHUB_CLIENT_SECRET: "not-real",
    SESSION_ENCRYPTION_KEY: "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
    ALLOWED_GITHUB_USER_ID: "123",
    REPO_OWNER: "owner",
    REPO_NAME: "repository",
  };
  const result = await worker.fetch(
    new Request("https://research-digest.example/api/config"), env);
  assert.equal(result.status, 401);
  assert.equal((await result.json()).code, "LOGIN_REQUIRED");
});

test("requests for another hostname are rejected", async () => {
  const env = {
    PUBLIC_ORIGIN: "https://research-digest.example",
    GITHUB_CLIENT_ID: "test",
    GITHUB_CLIENT_SECRET: "not-real",
    SESSION_ENCRYPTION_KEY: "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
    ALLOWED_GITHUB_USER_ID: "123",
    REPO_OWNER: "owner",
    REPO_NAME: "repository",
  };
  const result = await worker.fetch(
    new Request("https://unknown.invalid/api/config"), env);
  assert.equal(result.status, 421);
});


test("authorized GitHub OAuth callback creates a short encrypted session", async () => {
  const e = {
    PUBLIC_ORIGIN: "https://research-digest.example",
    GITHUB_CLIENT_ID: "test", GITHUB_CLIENT_SECRET: "test",
    SESSION_ENCRYPTION_KEY: Buffer.from("X".repeat(32)).toString("base64url"),
    ALLOWED_GITHUB_USER_ID: "123",
    REPO_OWNER: "owner", REPO_NAME: "repository",
  };
  const before = globalThis.fetch;
  globalThis.fetch = async (url, options = {}) => {
    assert.equal(options.redirect, "manual",
      "Cloudflare Workers rejects redirect:error, even before the HTTP call");
    const u = String(url);
    if (u.includes("login/oauth/access_token")) {
      return Response.json({ access_token: "example", expires_in: 3600 });
    }
    if (u === "https://api.github.com/user") {
      return Response.json({ id: 123, login: "example-user" });
    }
    throw Error("unexpected GitHub route");
  };
  try {
    const start = await worker.fetch(new Request(e.PUBLIC_ORIGIN + "/auth/login"), e);
    assert.equal(start.status, 302);
    const stateCookie = start.headers.getSetCookie().find(c => c.startsWith("__Host-digest_oauth="));
    assert.ok(stateCookie);
    const rawState = stateCookie.split(";")[0];
    const state = rawState.split("=")[1];
    const callback = await worker.fetch(new Request(
      e.PUBLIC_ORIGIN + "/auth/callback?code=example&state=" + state,
      { headers: { Cookie: rawState } }), e);
    assert.equal(callback.status, 302);
    const sessionCookie = callback.headers.getSetCookie().find(c =>
      c.startsWith("__Host-digest_session="));
    assert.ok(sessionCookie);
    assert.ok(!sessionCookie.includes("example-user"));
    const me = await worker.fetch(new Request(e.PUBLIC_ORIGIN + "/api/me", {
      headers: { Cookie: sessionCookie.split(";")[0] },
    }), e);
    assert.equal(me.status, 200);
    assert.equal((await me.json()).login, "example-user");
  } finally { globalThis.fetch = before; }
});


test("a protected edit updates only subscriptions and keeps advanced settings", async () => {
  const origin = "https://research-digest.example";
  const env = {
    PUBLIC_ORIGIN: origin, GITHUB_CLIENT_ID: "test",
    GITHUB_CLIENT_SECRET: "test",
    SESSION_ENCRYPTION_KEY: Buffer.from("X".repeat(32)).toString("base64url"),
    ALLOWED_GITHUB_USER_ID: "123", REPO_OWNER: "owner", REPO_NAME: "repository",
  };
  const initialYaml = [
    "settings:",
    "  timezone: Asia/Shanghai",
    "  max_detailed_papers: 8",
    "  ai:",
    "    provider: gemini",
    "subscriptions:",
    "  - id: body-image",
    "    name: First",
    "    enabled: true",
    "    mode: query",
    "    query: body image",
    "    journals: []",
    "    ranking:",
    "      enabled: true",
    "    delivery:",
    "      frequency: weekly",
    "      weekday: sunday",
    "      time: '09:15'",
    "    custom_instructions: Notes",
  ].join("\n");
  const originalSha = "a".repeat(40);
  let updateBody;
  const oldFetch = globalThis.fetch;
  globalThis.fetch = async (url, options = {}) => {
    assert.equal(options.redirect, "manual",
      "GitHub requests must not use unsupported redirect:error");
    const path = String(url);
    if (path.includes("login/oauth/access_token")) {
      return Response.json({ access_token: "example", expires_in: 3600 });
    }
    if (path === "https://api.github.com/user") {
      return Response.json({ id: 123, login: "example" });
    }
    if (path.includes("/contents/config/subscriptions.yaml")) {
      if (options.method === "PUT") {
        updateBody = JSON.parse(options.body);
        return Response.json({ content: { sha: "b".repeat(40) },
          commit: { sha: "c".repeat(40) } });
      }
      return Response.json({ encoding: "base64", sha: originalSha,
        content: Buffer.from(initialYaml).toString("base64") });
    }
    throw Error("Unsupported mock URL");
  };
  try {
    const login = await worker.fetch(new Request(origin + "/auth/login"), env);
    const oauthCookie = login.headers.getSetCookie().find(x => x.startsWith("__Host-digest_oauth=")).split(";")[0];
    const state = oauthCookie.split("=")[1];
    const callback = await worker.fetch(new Request(
      origin + "/auth/callback?code=example&state=" + state,
      { headers: { Cookie: oauthCookie } }), env);
    const session = callback.headers.getSetCookie().find(x => x.startsWith("__Host-digest_session=")).split(";")[0];
    const me = await (await worker.fetch(new Request(origin + "/api/me", {
      headers: { Cookie: session } }), env)).json();
    const config = await (await worker.fetch(new Request(origin + "/api/config", {
      headers: { Cookie: session } }), env)).json();
    const payload = { sha: config.sha, settings: { max_detailed_papers: 6 },
      subscriptions: [{ ...config.subscriptions[0], name: "Updated",
        ranking: { enabled: false } }] };
    const request = (csrf, requestOrigin, json) => worker.fetch(new Request(
      origin + "/api/config", { method: "PUT", headers: {
        Cookie: session, Origin: requestOrigin, "Content-Type": "application/json",
        "X-Digest-CSRF": csrf,
      }, body: JSON.stringify(json) }), env);
    assert.equal((await request("incorrect", origin, payload)).status, 403);
    assert.equal((await request(me.csrf, "https://elsewhere.invalid", payload)).status, 403);
    assert.equal((await request(me.csrf, origin,
      { ...payload, sha: "f".repeat(40) })).status, 409);
    const result = await request(me.csrf, origin, payload);
    assert.equal(result.status, 200);
    assert.equal(updateBody.sha, originalSha);
    const posted = Buffer.from(updateBody.content, "base64").toString("utf8");
    assert.match(posted, /name: Updated/);
    assert.match(posted, /provider: gemini/);
    assert.match(posted, /ranking:\s+enabled: true/);
    assert.match(posted, /max_detailed_papers: 6/);
  } finally {
    globalThis.fetch = oldFetch;
  }
});


test("journal preview is blocked without a GitHub session and does not query Crossref", async () => {
  const origin = "https://research-digest.example";
  const env = {
    PUBLIC_ORIGIN: origin,
    GITHUB_CLIENT_ID: "test", GITHUB_CLIENT_SECRET: "test",
    SESSION_ENCRYPTION_KEY: Buffer.from("X".repeat(32)).toString("base64url"),
    ALLOWED_GITHUB_USER_ID: "123",
    REPO_OWNER: "owner", REPO_NAME: "repository",
  };
  const result = await worker.fetch(new Request(origin + "/api/journal-preview", {
    method: "POST",
    headers: { Origin: origin, "Content-Type": "application/json" },
    body: JSON.stringify({ issn: "1740-1445" }),
  }), env);
  assert.equal(result.status, 401);
  assert.equal((await result.json()).code, "LOGIN_REQUIRED");
});


test("journal preview crosschecks new deposits, index updates and Europe PMC", async () => {
  const origin = "https://research-digest.example";
  const env = {
    PUBLIC_ORIGIN: origin, GITHUB_CLIENT_ID: "test", GITHUB_CLIENT_SECRET: "test",
    SESSION_ENCRYPTION_KEY: Buffer.from("X".repeat(32)).toString("base64url"),
    ALLOWED_GITHUB_USER_ID: "123", REPO_OWNER: "owner", REPO_NAME: "repository",
  };
  const previousFetch = globalThis.fetch;
  // Keep the fixture dates stable when CI executes days/months later.
  const RealDate = globalThis.Date;
  const fixed = RealDate.parse("2026-11-23T08:00:00Z");
  globalThis.Date = class extends RealDate {
    constructor(...args) { super(...(args.length ? args : [fixed])); }
    static now() { return fixed; }
  };
  const visited = [];
  globalThis.fetch = async (url, opts = {}) => {
    const u = String(url);
    visited.push(u);
    if (u.endsWith("/login/oauth/access_token")) {
      return Response.json({ access_token: "test-user-token", expires_in: 3600 });
    }
    if (u.endsWith("/user")) {
      return Response.json({ id: 123, login: "test" });
    }
    if (u.includes("api.crossref.org/journals/") && !u.includes("/works?")) {
      return Response.json({ message: { ISSN: ["1740-1445", "1873-6807"] } });
    }
    if (u.includes("api.crossref.org/journals/") && u.includes("/works?")) {
      const params = new URL(u).searchParams;
      const filter = params.get("filter");
      const isOnlineIssn = u.includes("/1873-6807/");
      const isRecentDeposit = filter.startsWith("from-created-date:");
      const isRecentIndex = filter.startsWith("from-index-date:");
      const item = {
        DOI: "10.1016/j.bodyim.2026.102224", type: "journal-article",
        title: ["Risk factors predicting onset of overvaluation"],
        "published-online": { "date-parts": [[2026, 11, 19]] },
        "container-title": ["Body Image"],
      };
      const oldIndexed = {
        DOI: "10.1016/j.bodyim.2023.04.007", type: "journal-article",
        title: ["Body image concerns across different sports and sporting levels"],
        "published-online": { "date-parts": [[2023, 9]] },
        indexed: { "date-parts": [[2026, 11, 20]] },
      };
      const futureIssue = {
        DOI: "10.1016/j.bodyim.2026.102220", type: "journal-article",
        title: ["Article assigned to a future December issue"],
        "published-online": { "date-parts": [[2026, 12]] },
        created: { "date-parts": [[2026, 11, 20]] },
      };
      const works = !isOnlineIssn ? [] : isRecentDeposit ?
        [item, futureIssue] : isRecentIndex ? [item, oldIndexed] : [];
      return Response.json({ message: { items: works, "total-results": works.length } });
    }
    if (u.includes("eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi")) {
      return Response.json({ esearchresult: { idlist: [] } });
    }
    if (u.includes("ebi.ac.uk/europepmc/webservices/rest/search")) {
      const query = new URL(u).searchParams.get("query");
      assert.match(query, /ISSN:1740-1445/);
      assert.match(query, /ISSN:1873-6807/);
      assert.match(query, /FIRST_PDATE/);
      return Response.json({
        hitCount: 2, resultList: { result: [
          { doi: "10.1016/j.bodyim.2026.102221",
            title: "Social media and body image: New insights",
            firstPublicationDate: "2026-11-16", journalTitle: "Body Image" },
          { doi: "10.1016/j.bodyim.2026.102224",
            title: "Risk factors predicting onset of overvaluation",
            firstPublicationDate: "2026-11-19", journalTitle: "Body Image" },
        ] },
      });
    }
    throw Error("Unexpected external URL in journal test");
  };
  try {
    const login = await worker.fetch(new Request(origin + "/auth/login"), env);
    const stateCookie = login.headers.getSetCookie().find(x =>
      x.startsWith("__Host-digest_oauth=")).split(";")[0];
    const state = stateCookie.split("=")[1];
    const redirect = await worker.fetch(new Request(
      origin + "/auth/callback?code=test&state=" + state,
      { headers: { Cookie: stateCookie } }), env);
    assert.equal(redirect.status, 302);
    const session = redirect.headers.getSetCookie().find(x =>
      x.startsWith("__Host-digest_session=")).split(";")[0];
    const me = await (await worker.fetch(new Request(origin + "/api/me", {
      headers: { Cookie: session },
    }), env)).json();

    const request = values => worker.fetch(new Request(origin + "/api/journal-preview", {
      method: "POST",
      headers: { Cookie: session, Origin: origin, "X-Digest-CSRF": me.csrf,
        "Content-Type": "application/json" },
      body: JSON.stringify(values),
    }), env);
    const bad = await request({ issn: "1740-1444", days: 7 });
    assert.equal(bad.status, 400);
    const result = await request({ issn: "1740-1445", days: 7 });
    assert.equal(result.status, 200);
    const data = await result.json();
    assert.equal(data.counts.published, 0);
    assert.equal(data.counts.created, 2);
    assert.equal(data.counts.indexed, 2);
    assert.equal(data.counts.europePmc, 2);
    assert.equal(data.matchedInSample, 2);
    assert.deepEqual(data.issnAliases, ["1740-1445", "1873-6807"]);
    assert.equal(data.items.length, 2);
    assert.equal(data.historicalExcluded, 1);
    assert.equal(data.reviewCount, 1);
    assert.equal(data.reviewItems.length, 1);
    assert.equal(data.reviewItems[0].doi, "10.1016/j.bodyim.2026.102220");
    assert.ok(data.items.every(x => !x.doi.includes("2023.04.007")));
    const latest = data.items.find(x => x.doi.endsWith("102224"));
    assert.ok(latest.sources.includes("Europe PMC·首次发表"));
    assert.ok(latest.sources.includes("Crossref·新登记 DOI"));
    assert.equal(visited.filter(x => x.includes("/works?")).length, 6);
    assert.equal(visited.filter(x => x.includes("europepmc/webservices")).length, 1);
    assert.ok(!visited.some(x => x.includes("/contents/")), "preview must not write GitHub data");
  } finally {
    globalThis.Date = RealDate;
    globalThis.fetch = previousFetch;
  }
});
