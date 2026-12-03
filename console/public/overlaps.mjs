/** Pure, browser-safe helpers for explaining subscription nesting and overlaps.
 *
 * These are advisory only: a shared author/ISSN can be intentional when
 * the surrounding subscriptions have different AI instructions or filters.
 * Never modify user configuration or historical delivery receipts here.
 */
export function normalAuthorId(raw) {
  return String(raw || "").trim().replace(/\/+$/, "").split("/").pop().toUpperCase();
}

function normalQuery(raw) {
  return String(raw || "").trim().replace(/\s+/g, " ").toLowerCase();
}

export function monitoredTargets(sub) {
  const targets = [];
  const addPeople = (people, source, active) => {
    for (const p of people || []) {
      const key = normalAuthorId(p.openalex_id);
      if (/^A\d{4,}$/.test(key)) {
        targets.push({kind: "scholar", key, label: p.name || key, source, active});
      }
    }
  };
  const addJournals = (journals, source, active, filtered = false) => {
    for (const j of journals || []) {
      const key = String(j.issn || "").trim().toUpperCase();
      if (/^\d{4}-\d{3}[\dX]$/.test(key)) {
        targets.push({kind: "journal", key, label: j.name || key,
          source, active, filtered});
      }
    }
  };
  const addQuery = (query, source, active) => {
    const key = normalQuery(query);
    if (key) targets.push({kind: "query", key,
      label: String(query).trim().slice(0, 85), source, active});
  };

  if (sub.mode === "scholar") addPeople(sub.scholars, "", sub.enabled);
  if (sub.mode === "journal" || sub.mode === "both") {
    addJournals(sub.journals, "", sub.enabled, sub.mode === "both");
  }
  if (sub.mode === "query") addQuery(sub.query, "", sub.enabled);
  if (sub.mode === "multi") {
    for (const source of sub.sources || []) {
      const active = Boolean(sub.enabled && source.enabled !== false);
      const name = source.name || source.id || "未命名来源";
      if (source.type === "scholar") addPeople(source.scholars, name, active);
      if (source.type === "journal") addJournals(
        source.journals, name, active, Boolean(String(source.query || "").trim()));
      if (source.type === "query") addQuery(source.query, name, active);
    }
  }
  return targets;
}

export function subscriptionScope(sub) {
  if (sub.mode === "scholar") {
    const people = sub.scholars || [];
    return {count: people.length, countText: people.length + " 位学者",
      detail: people.map(p => p.name || normalAuthorId(p.openalex_id))
        .filter(Boolean).slice(0, 3).join("、") +
        (people.length > 3 ? " 等" : "")};
  }
  if (sub.mode === "journal" || sub.mode === "both") {
    const journals = sub.journals || [];
    return {count: journals.length, countText: journals.length + " 本期刊",
      detail: journals.map(j => j.name || j.issn)
        .filter(Boolean).slice(0, 3).join("、") +
        (journals.length > 3 ? " 等" : "")};
  }
  if (sub.mode === "multi") {
    const sources = sub.sources || [];
    const active = sources.filter(s => s.enabled !== false).length;
    return {count: sources.length, countText: active + "/" + sources.length + " 个来源",
      detail: sources.map(s => s.name || s.id || "未命名来源")
        .slice(0, 3).join("、") + (sources.length > 3 ? " 等" : "")};
  }
  return {count: 1, countText: "关键词检索", detail: ""};
}

export function findSubscriptionOverlaps(subscriptions, selectedId) {
  const all = (subscriptions || []).flatMap(sub =>
    monitoredTargets(sub).map((target, index) => ({
      ...target,
      ownerId: sub.id, ownerName: sub.name, index,
    })));
  const owned = all.filter(x => x.ownerId === selectedId);
  const hits = [];
  const seen = new Set();
  for (const current of owned) {
    const token = current.kind + ":" + current.key;
    if (seen.has(token)) continue;
    seen.add(token);
    const matches = all.filter(x =>
      x.kind === current.kind && x.key === current.key &&
      (x.ownerId !== selectedId || x.index !== current.index));
    if (matches.length) hits.push({
      kind: current.kind, key: current.key, label: current.label,
      filtered: Boolean(current.filtered),
      matches: matches.map(other => ({
        ownerId: other.ownerId, ownerName: other.ownerName,
        source: other.source, active: other.active,
        filtered: Boolean(other.filtered),
      })),
    });
  }
  return hits;
}
