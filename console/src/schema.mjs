/**
 * Research Digest v0.6: strict, transport-agnostic subscription validation.
 * All user-controlled values are validated again before GitHub commit.
 */
export const WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];
export const FREQUENCIES = ["daily", "weekly", "monthly"];
export const MODES = ["query", "journal", "both", "scholar", "multi"];

const MAX_SUBSCRIPTIONS = 40;
const MAX_JOURNALS = 30;
const asciiSlug = /^[a-z][a-z0-9-]{1,63}$/;
const hhmm = /^([01]\d|2[0-3]):([0-5]\d)$/;

function string(value, name, max, required = false) {
  if (typeof value !== "string" || value.length > max) {
    throw new Error(name + " 必须是长度不超过 " + max + " 的字符串");
  }
  const trimmed = value.trim();
  if (required && !trimmed) throw new Error(name + " 不能为空");
  return trimmed;
}

export function isValidIssn(input) {
  const value = String(input || "").toUpperCase();
  if (!/^\d{4}-\d{3}[\dX]$/.test(value)) return false;
  const chars = value.replace("-", "");
  const sum = Array.from(chars).reduce((sum, ch, idx) =>
    sum + (ch === "X" ? 10 : Number(ch)) * (8 - idx), 0);
  return sum % 11 === 0;
}

export function validateSubscriptions(values, existing = []) {
  if (!Array.isArray(values) || values.length > MAX_SUBSCRIPTIONS) {
    throw new Error("订阅数量不能超过 " + MAX_SUBSCRIPTIONS);
  }
  const known = new Map((existing || []).map(s => [s.id, s]));
  const seen = new Set();
  return values.map((s, i) => {
    if (!s || typeof s !== "object" || Array.isArray(s)) {
      throw new Error("第 " + (i + 1) + " 个订阅格式无效");
    }
    const id = string(s.id, "订阅 ID", 64, true);
    if (!asciiSlug.test(id)) throw new Error("订阅 ID 不合法：" + id);
    if (seen.has(id)) throw new Error("重复的订阅 ID：" + id);
    seen.add(id);
    const name = string(s.name, "订阅名称", 100, true);
    const enabled = s.enabled === true;
    if (typeof s.enabled !== "boolean") throw new Error(name + " 的启用状态无效");
    const mode = string(s.mode, "检索模式", 20, true);
    if (!MODES.includes(mode)) throw new Error(name + " 的检索模式无效");
    const query = string(s.query ?? "", "检索式", 1500);
    if ((mode === "query" || mode === "both") && !query) {
      throw new Error(name + " 缺少关键词／检索式");
    }
    const list = s.journals ?? [];
    if (!Array.isArray(list) || list.length > MAX_JOURNALS) {
      throw new Error(name + " 的期刊数量最多 " + MAX_JOURNALS + " 本");
    }
    const journals = list.map((j, index) => {
      if (!j || typeof j !== "object" || Array.isArray(j)) {
        throw new Error(name + " 的第 " + (index + 1) + " 本期刊格式有误");
      }
      const title = string(j.name ?? "", "期刊名称", 160, true);
      const issn = string(j.issn ?? "", "ISSN", 9, true).toUpperCase();
      if (!isValidIssn(issn)) throw new Error(title + " 的 ISSN 校验位不正确：" + issn);
      return { name: title, issn };
    });
    if (new Set(journals.map(j => j.issn)).size !== journals.length) {
      throw new Error(name + " 中有重复的期刊 ISSN");
    }
    if ((mode === "journal" || mode === "both") && !journals.length) {
      throw new Error(name + " 必须选择至少一本期刊");
    }
    const scholars = (s.scholars ?? []).map(person => {
      if (!person || typeof person !== "object" || Array.isArray(person)) {
        throw new Error(name + " 的学者条目不合法");
      }
      const scholarName = string(person.name || "", "学者姓名", 160, true);
      const raw = string(person.openalex_id || "", "OpenAlex Author ID", 64, true);
      const authorId = raw.toUpperCase().replace(/^HTTPS?:\/\/OPENALEX\.ORG\//, "").replace(/\/$/, "");
      if (!/^A\d{4,}$/.test(authorId)) {
        throw new Error(name + " 的学者必须使用 OpenAlex Author ID（A 开头）");
      }
      return { name: scholarName, openalex_id: authorId };
    });
    if (scholars.length > 10 || (mode === "scholar" && !scholars.length)) {
      throw new Error(name + " 需要 1–10 位受监测的学者");
    }
    if (new Set(scholars.map(x => x.openalex_id)).size !== scholars.length) {
      throw new Error(name + " 中存在重复的学者 ID");
    }
    const track_citations = s.track_citations ?? true;
    const track_citing_papers = s.track_citing_papers ?? false;
    if (typeof track_citations !== "boolean" || typeof track_citing_papers !== "boolean") {
      throw new Error(name + " 的引用监测开关无效");
    }
    const linked_topics = s.linked_topics ?? [];
    if (!Array.isArray(linked_topics) || linked_topics.length > 20 ||
        linked_topics.some(id => typeof id !== "string" ||
          !asciiSlug.test(id) || id === s.id) ||
        new Set(linked_topics).size !== linked_topics.length) {
      throw new Error(name + " 的关联专题需为不重复的有效订阅 ID（最多 20 个）");
    }
    const rules = s.topic_tags ?? [];
    if (!Array.isArray(rules) || rules.length > 20) {
      throw new Error(name + " 最多可定义 20 个研究标签");
    }
    const tagNames = new Set();
    const topic_tags = rules.map(rule => {
      if (!rule || typeof rule !== "object" || Array.isArray(rule)) {
        throw new Error(name + " 的研究标签格式不合法");
      }
      const label = string(rule.name ?? "", "研究标签名称", 80, true);
      if (tagNames.has(label.toLocaleLowerCase())) {
        throw new Error(name + " 的研究标签名称不能重复");
      }
      tagNames.add(label.toLocaleLowerCase());
      const keywords = rule.keywords;
      if (!Array.isArray(keywords) || !keywords.length || keywords.length > 15) {
        throw new Error(name + " 的每个标签需要 1–15 个关键词");
      }
      return { name: label, keywords: keywords.map(
        word => string(word, "研究标签关键词", 80, true)) };
    });
    const sourcesInput = s.sources ?? [];
    if (!Array.isArray(sourcesInput) || sourcesInput.length > 30) {
      throw new Error(name + " 最多包含 30 个检索来源");
    }
    const sourceIds = new Set();
    const sources = sourcesInput.map((source, index) => {
      if (!source || typeof source !== "object" || Array.isArray(source)) {
        throw new Error(name + " 第 " + (index + 1) + " 个来源格式无效");
      }
      const sourceId = string(source.id, "来源 ID", 64, true);
      if (!asciiSlug.test(sourceId) || sourceIds.has(sourceId)) {
        throw new Error(name + " 的来源 ID 不合法或重复：" + sourceId);
      }
      sourceIds.add(sourceId);
      const type = string(source.type, "来源类型", 16, true);
      if (!["query", "journal", "scholar"].includes(type)) {
        throw new Error(name + " 的检索来源类型无效");
      }
      const sourceName = string(source.name ?? "", "来源名称", 100);
      if (typeof source.enabled !== "boolean") {
        throw new Error(name + " 的来源启用状态不合法");
      }
      const sourceQuery = string(source.query ?? "", "来源检索式", 1500);
      if (type === "query" && !sourceQuery) {
        throw new Error(name + " 的关键词来源缺少检索式");
      }
      const sourceJournals = (source.journals ?? []);
      if (!Array.isArray(sourceJournals) || sourceJournals.length > 30) {
        throw new Error(name + " 的期刊来源最多 30 本");
      }
      const journalItems = sourceJournals.map(j => {
        const title = string(j?.name ?? "", "期刊名称", 160, true);
        const issn = string(j?.issn ?? "", "ISSN", 9, true).toUpperCase();
        if (!isValidIssn(issn)) throw new Error(title + " 的 ISSN 校验位不正确");
        return {name: title, issn};
      });
      if (type === "journal" && !journalItems.length) {
        throw new Error(name + " 的期刊来源至少需要一本期刊");
      }
      if (new Set(journalItems.map(j => j.issn)).size !== journalItems.length) {
        throw new Error(name + " 的期刊来源有重复 ISSN");
      }
      const sourceScholars = source.scholars ?? [];
      if (!Array.isArray(sourceScholars) || sourceScholars.length > 10) {
        throw new Error(name + " 的学者来源最多 10 位");
      }
      const scholarItems = sourceScholars.map(person => {
        const authorName = string(person?.name ?? "", "学者姓名", 160, true);
        const authorRaw = string(person?.openalex_id ?? "", "OpenAlex ID", 64, true);
        const id = authorRaw.toUpperCase()
          .replace(/^HTTPS?:\/\/OPENALEX\.ORG\//, "").replace(/\/$/, "");
        if (!/^A\d{4,}$/.test(id)) throw new Error(name + " 的学者 OpenAlex ID 不合法");
        return {name: authorName, openalex_id: id};
      });
      if (type === "scholar" && !scholarItems.length) {
        throw new Error(name + " 的学者来源至少需要一位学者");
      }
      if (new Set(scholarItems.map(p => p.openalex_id)).size !== scholarItems.length) {
        throw new Error(name + " 的学者来源有重复 ID");
      }
      const track_citations = source.track_citations ?? true;
      const track_citing_papers = source.track_citing_papers ?? false;
      if (typeof track_citations !== "boolean" || typeof track_citing_papers !== "boolean") {
        throw new Error(name + " 的来源引用追踪选项无效");
      }
      return {
        id: sourceId, name: sourceName, enabled: source.enabled, type,
        query: sourceQuery, journals: journalItems, scholars: scholarItems,
        track_citations, track_citing_papers,
      };
    });
    if (mode === "multi" && enabled &&
        (!sources.length || !sources.some(s => s.enabled))) {
      throw new Error(name + " 的多来源专题至少需要一个启用的来源");
    }
    if (!s.delivery || typeof s.delivery !== "object") {
      throw new Error(name + " 缺少推送计划");
    }
    const frequency = string(s.delivery.frequency ?? "", "推送频率", 10, true);
    if (!FREQUENCIES.includes(frequency)) throw new Error(name + " 的推送频率无效");
    const time = string(s.delivery.time ?? "", "推送时间", 5, true);
    if (!hhmm.test(time)) throw new Error(name + " 的推送时间需要 HH:MM 格式");
    const delivery = { frequency, time };
    if (frequency === "weekly") {
      const days = s.delivery.weekdays ?? [s.delivery.weekday ?? "sunday"];
      if (!Array.isArray(days) || days.length < 1 || days.length > 7 ||
          days.some(day => !WEEKDAYS.includes(day)) ||
          new Set(days).size !== days.length) {
        throw new Error(name + " 每周推送日必须选择 1–7 个不同星期");
      }
      delivery.weekday = days[0];
      delivery.weekdays = days;
    }
    if (frequency === "monthly") {
      const day = Number(s.delivery.month_day ?? 1);
      if (!Number.isInteger(day) || day < 1 || day > 28) {
        throw new Error(name + " 的月度日期必须介于 1–28");
      }
      delivery.month_day = day;
    }
    const custom_instructions = string(
      s.custom_instructions ?? "", "AI 提示词补充", 1600
    );
    // Preserve existing advanced fields (ranking, model overrides, etc.)
    // while ignoring unrecognized privileged fields supplied by the browser.
    const base = known.get(id) || {};
    return {
      ...base,
      id, name, enabled, mode, query, journals, scholars, track_citations,
      track_citing_papers, linked_topics, topic_tags, sources, delivery,
      custom_instructions,
    };
  });
}

/** The only global settings the web UI is permitted to view and edit. */
export function editableSettings(settings) {
  return {
    scan_interval_hours: settings.scan_interval_hours ??
      (settings.scan_once_per_day === false ? 1 : 24),
    max_detailed_papers: settings.max_detailed_papers ?? 8,
    max_records_per_digest: settings.max_records_per_digest ?? 60,
    brief_excerpt_chars: settings.brief_excerpt_chars ?? 200,
    delivery_strategy: settings.delivery_strategy ?? "legacy",
    legacy_schedule_mode: settings.legacy_schedule_mode ?? "per_subscription",
    legacy_global_delivery: settings.legacy_global_delivery ?? {
      frequency: "weekly", weekday: "sunday", weekdays: ["sunday"], time: "09:15",
    },
    editorial_priority: {
      enabled: settings.editorial_priority?.enabled ?? false,
      openalex_metrics: settings.editorial_priority?.openalex_metrics ?? true,
    },
    scholar_citing_strategy: settings.scholar_citing_strategy ?? "snapshot",
    scholar_citing_lookback_days: settings.scholar_citing_lookback_days ?? 90,
    scholar_recent_citing_targets: settings.scholar_recent_citing_targets ?? 10,
    dual_delivery: {
      review_style: settings.dual_delivery?.review_style ?? false,
      review_daily_max_papers: settings.dual_delivery?.review_daily_max_papers ?? 15,
      citation_growth_max_records: settings.dual_delivery?.citation_growth_max_records ?? 20,
      daily_time: settings.dual_delivery?.daily_time ?? "09:15",
      daily_max_records: settings.dual_delivery?.daily_max_records ?? 30,
      weekly_weekday: settings.dual_delivery?.weekly_weekday ?? "sunday",
      weekly_time: settings.dual_delivery?.weekly_time ?? "10:15",
      weekly_max_detailed_papers: settings.dual_delivery?.weekly_max_detailed_papers ?? 8,
      weekly_lookback_days: settings.dual_delivery?.weekly_lookback_days ?? 7,
      brief_excerpt_chars: settings.dual_delivery?.brief_excerpt_chars ?? 120,
      daily_ai_enabled: settings.dual_delivery?.daily_ai_enabled ?? false,
      daily_ai_max_records: settings.dual_delivery?.daily_ai_max_records ?? 30,
      daily_ai_batch_size: settings.dual_delivery?.daily_ai_batch_size ?? 8,
    },
    email_delivery: settings.email_delivery ??
      {mode: "per_subscription", time: "09:15"},
  };
}

/** Apply validated, strictly whitelisted settings to the original YAML AST. */
export function writeEditableSettings(doc, settings) {
  doc.setIn(["settings", "scan_interval_hours"], settings.scan_interval_hours);
  doc.setIn(["settings", "max_detailed_papers"], settings.max_detailed_papers);
  doc.setIn(["settings", "max_records_per_digest"], settings.max_records_per_digest);
  doc.setIn(["settings", "brief_excerpt_chars"], settings.brief_excerpt_chars);
  doc.setIn(["settings", "delivery_strategy"], settings.delivery_strategy);
  doc.setIn(["settings", "legacy_schedule_mode"], settings.legacy_schedule_mode);
  doc.setIn(["settings", "legacy_global_delivery"], settings.legacy_global_delivery);
  doc.setIn(["settings", "dual_delivery"], settings.dual_delivery);
  for (const key of ["enabled", "openalex_metrics"]) {
    doc.setIn(["settings", "editorial_priority", key], settings.editorial_priority[key]);
  }
  for (const key of ["scholar_citing_strategy", "scholar_citing_lookback_days",
                     "scholar_recent_citing_targets"]) doc.setIn(["settings", key], settings[key]);
  doc.setIn(["settings", "email_delivery"], settings.email_delivery);
}

export function validateSettings(value, original) {
  if (!value || typeof value !== "object") throw new Error("全局设置格式无效");
  const scanHours = Number(value.scan_interval_hours ??
    original.scan_interval_hours ?? (original.scan_once_per_day === false ? 1 : 24));
  if (![1, 3, 6, 12, 24].includes(scanHours)) {
    throw new Error("检索间隔只能选 1、3、6、12 或 24 小时");
  }
  const max = Number(value.max_detailed_papers);
  if (!Number.isInteger(max) || max < 1 || max > 20) {
    throw new Error("每期详细解读篇数需要为 1–20");
  }
  const records = Number(value.max_records_per_digest ?? original.max_records_per_digest ?? 60);
  if (!Number.isInteger(records) || records < 5 || records > 200) {
    throw new Error("每封邮件论文总数上限需要为 5–200");
  }
  const snippet = Number(value.brief_excerpt_chars ??
    original.brief_excerpt_chars ?? 200);
  if (!Number.isInteger(snippet) || snippet < 0 || snippet > 500) {
    throw new Error("简要摘要原文节选长度只能设置为 0–500 字符");
  }
  const legacyMode = value.legacy_schedule_mode ??
    original.legacy_schedule_mode ?? "per_subscription";
  if (!["per_subscription", "global"].includes(legacyMode)) {
    throw new Error("原有订阅计划只能选逐订阅或全局统一");
  }
  const rawCalendar = value.legacy_global_delivery ??
    original.legacy_global_delivery ??
    {frequency:"weekly",weekday:"sunday",weekdays:["sunday"],time:"09:15"};
  if (!rawCalendar || typeof rawCalendar !== "object" ||
      !FREQUENCIES.includes(rawCalendar.frequency) ||
      typeof rawCalendar.time !== "string" || !hhmm.test(rawCalendar.time)) {
    throw new Error("全局统一推送计划的频率或时间无效");
  }
  const globalCalendar = {frequency:rawCalendar.frequency,time:rawCalendar.time};
  if (globalCalendar.frequency === "weekly") {
    const days = rawCalendar.weekdays ?? [rawCalendar.weekday ?? "sunday"];
    if (!Array.isArray(days) || days.length < 1 || days.length > 7 ||
        days.some(day => !WEEKDAYS.includes(day)) ||
        new Set(days).size !== days.length) {
      throw new Error("全局统一周计划需要 1–7 个不同星期");
    }
    globalCalendar.weekdays = days;
    globalCalendar.weekday = days[0];
  }
  if (globalCalendar.frequency === "monthly") {
    const day = Number(rawCalendar.month_day ?? 1);
    if (!Number.isInteger(day) || day < 1 || day > 28) {
      throw new Error("全局统一月计划日期只能为 1–28");
    }
    globalCalendar.month_day = day;
  }
  const strategy = value.delivery_strategy ?? original.delivery_strategy ?? "legacy";
  if (!["legacy", "dual"].includes(strategy)) {
    throw new Error("推送策略只能选择旧模式或每日简报＋每周综述");
  }
  const defaults = {
    review_style:false, review_daily_max_papers:15, citation_growth_max_records:20,
    daily_time:"09:15", daily_max_records:30,
    weekly_weekday:"sunday", weekly_time:"10:15",
    weekly_max_detailed_papers:8, weekly_lookback_days:7,
    brief_excerpt_chars:120,
    daily_ai_enabled:false, daily_ai_max_records:30, daily_ai_batch_size:8,
  };
  const dual = {...defaults, ...(original.dual_delivery || {})};
  for (const key of Object.keys(defaults)) {
    if (Object.hasOwn(value.dual_delivery || {}, key)) dual[key] = value.dual_delivery[key];
  }
  for (const key of ["daily_time", "weekly_time"]) {
    if (typeof dual[key] !== "string" || !hhmm.test(dual[key])) {
      throw new Error("双层推送时间必须符合 HH:MM 格式");
    }
  }
  if (!WEEKDAYS.includes(dual.weekly_weekday)) {
    throw new Error("每周综述日期无效");
  }
  if (typeof dual.daily_ai_enabled !== "boolean" || typeof dual.review_style !== "boolean") {
    throw new Error("日报 AI 快读启用状态必须为布尔值");
  }
  for (const [key, lower, upper] of [
    ["daily_ai_max_records",0,200], ["daily_ai_batch_size",1,10],
    ["daily_max_records",1,200], ["review_daily_max_papers",1,30],
    ["citation_growth_max_records",1,100], ["weekly_max_detailed_papers",1,8],
    ["weekly_lookback_days",1,30], ["brief_excerpt_chars",0,500]
  ]) {
    if (!Number.isInteger(dual[key]) || dual[key] < lower || dual[key] > upper) {
      throw new Error("双层推送设置 " + key + " 必须在 " + lower + "–" + upper + " 之间");
    }
  }
  const editorial = {...(original.editorial_priority || {})};
  for (const [key, fallback] of [["enabled",false],["openalex_metrics",true]]) {
    const flag = value.editorial_priority?.[key] ?? editorial[key] ?? fallback;
    if (typeof flag !== "boolean") throw new Error("影响力排序开关必须为布尔值");
    editorial[key] = flag;
  }
  const citingStrategy = value.scholar_citing_strategy ?? original.scholar_citing_strategy ?? "snapshot";
  if (!["snapshot","recent_window"].includes(citingStrategy)) throw new Error("施引追踪模式无效");
  const citingDays = value.scholar_citing_lookback_days ?? original.scholar_citing_lookback_days ?? 90;
  const citingTargets = value.scholar_recent_citing_targets ?? original.scholar_recent_citing_targets ?? 10;
  if (!Number.isInteger(citingDays) || citingDays < 7 || citingDays > 180 ||
      !Number.isInteger(citingTargets) || citingTargets < 1 || citingTargets > 10) {
    throw new Error("近期施引窗口须为 7–180 天，代表作数量须为 1–10");
  }
  const email = value.email_delivery ?? original.email_delivery ??
    { mode: "per_subscription", time: "09:15" };
  if (!email || !["per_subscription", "daily_bundle"].includes(email.mode) ||
      typeof email.time !== "string" || !hhmm.test(email.time)) {
    throw new Error("邮件汇总模式／时间设置不正确");
  }
  return {
    ...original, scan_interval_hours: scanHours,
    max_detailed_papers: max, max_records_per_digest: records,
    brief_excerpt_chars: snippet, delivery_strategy: strategy,
    legacy_schedule_mode: legacyMode, legacy_global_delivery: globalCalendar,
    dual_delivery: dual, editorial_priority: editorial,
    scholar_citing_strategy: citingStrategy, scholar_citing_lookback_days: citingDays,
    scholar_recent_citing_targets: citingTargets,
    email_delivery: { mode: email.mode, time: email.time },
  };
}
