import test from "node:test";
import assert from "node:assert/strict";
import YAML from "yaml";
import {
  isValidIssn, validateSubscriptions, validateSettings,
  editableSettings, writeEditableSettings,
} from "../src/schema.mjs";

const sample = {
  id: "body-image", name: "身体意象与进食行为", enabled: true,
  mode: "query", query: '"body image" AND "eating disorder"', journals: [],
  delivery: { frequency: "weekly", weekday: "sunday", time: "09:15" },
  custom_instructions: "请说明研究设计与效应量。",
};

test("official journal ISSN check digit is validated", () => {
  assert.equal(isValidIssn("1740-1445"), true);
  assert.equal(isValidIssn("0140-6736"), true);
  assert.equal(isValidIssn("1740-1444"), false);
  assert.equal(isValidIssn("not-an-issn"), false);
});

test("topic subscriptions and journal-only collection are both supported", () => {
  const a = validateSubscriptions([sample]);
  assert.equal(a[0].mode, "query");
  const b = validateSubscriptions([{
    ...sample, id: "body-image-journal", mode: "journal", query: "",
    journals: [{ name: "Body Image", issn: "1740-1445" }],
  }]);
  assert.equal(b[0].journals[0].issn, "1740-1445");
  assert.equal(b[0].query, "");
  const c = validateSubscriptions([{
    ...sample, id: "journal-restrict", mode: "both",
    journals: [{ name: "Body Image", issn: "1740-1445" }],
  }]);
  assert.equal(c[0].mode, "both");
});

test("scholar monitoring validates stable OpenAlex author IDs", () => {
  const s = validateSubscriptions([{ ...sample, mode: "scholar", query: "",
    scholars: [{name: "Professor Test", openalex_id: "https://openalex.org/A5023888391"}],
    track_citations: false }])[0];
  assert.deepEqual(s.scholars, [{name: "Professor Test", openalex_id: "A5023888391"}]);
  assert.equal(s.track_citations, false);
  assert.throws(() => validateSubscriptions([{ ...sample, mode: "scholar",
    query: "", scholars: [] }]), /1–10/);
  assert.throws(() => validateSubscriptions([{ ...sample, mode: "scholar",
    query: "", scholars: [{name: "A Person", openalex_id: "name-only"}] }]), /OpenAlex/);
});


test("one research topic can union keyword, journal and scholar sources", () => {
  const multi = {
    ...sample, mode: "multi", query: "",
    sources: [
      {id:"topic-query",name:"全库关键词",enabled:true,type:"query",
       query:'"body image"',journals:[],scholars:[]},
      {id:"topic-journal",name:"完整期刊",enabled:true,type:"journal",
       query:"", journals:[{name:"Body Image",issn:"1740-1445"}],scholars:[]},
      {id:"topic-scholar",name:"研究者新论文",enabled:true,type:"scholar",
       query:'"body image"', journals:[],
       scholars:[{name:"Professor Example",openalex_id:"https://openalex.org/A5023888391"}],
       track_citations:true,track_citing_papers:false}
    ]
  };
  const checked=validateSubscriptions([multi])[0];
  assert.equal(checked.mode, "multi");
  assert.equal(checked.sources.length, 3);
  assert.equal(checked.sources[1].query, "");
  assert.equal(checked.sources[2].scholars[0].openalex_id,"A5023888391");
  assert.equal(checked.sources[0].id, "topic-query");
  assert.throws(() => validateSubscriptions([{
    ...multi, sources:[multi.sources[0],multi.sources[0]]
  }]), /来源 ID/);
  assert.throws(() => validateSubscriptions([{
    ...multi, sources:[{...multi.sources[0],query:""}]
  }]), /关键词来源/);
  assert.throws(() => validateSubscriptions([{
    ...multi, sources:[{...multi.sources[1],journals:[]}]
  }]), /期刊来源/);
  assert.throws(() => validateSubscriptions([{
    ...multi, sources:multi.sources.map(s=>({...s,enabled:false}))
  }]), /至少需要一个启用/);
});

test("inactive new multi-source draft may be saved until sources are filled", () => {
  const draft = { ...sample, mode:"multi",enabled:false,query:"",sources:[] };
  const saved=validateSubscriptions([draft])[0];
  assert.deepEqual(saved.sources,[]);
});

test("time, monthly, duplicate id, malformed ISSN, and empty query are rejected", () => {
  assert.throws(() => validateSubscriptions([{ ...sample, delivery: {
    frequency: "weekly", weekday: "sunday", time: "25:25",
  }}]), /时间/);
  assert.throws(() => validateSubscriptions([{ ...sample, delivery: {
    frequency: "monthly", month_day: 31, time: "09:15",
  }}]), /月度日期/);
  assert.throws(() => validateSubscriptions([sample, sample]), /重复/);
  assert.throws(() => validateSubscriptions([{ ...sample, query: "" }]), /检索式/);
  assert.throws(() => validateSubscriptions([{
    ...sample, mode: "journal", query: "", journals: [],
  }]), /至少一本/);
  assert.throws(() => validateSubscriptions([{
    ...sample, mode: "journal",
    journals: [{ name: "Fake", issn: "1740-1444" }],
  }]), /校验位/);
});

test("existing advanced fields are preserved and browser cannot forge them", () => {
  const original = { ...sample, ranking: { enabled: true, priority_terms: ["body image"] },
    ai: { provider: "gemini" } };
  const edited = { ...sample, name: "新的名称",
    ranking: { enabled: false }, ai: { provider: "openai" },
    unrelated_field: "do-not-store" };
  const result = validateSubscriptions([edited], [original])[0];
  assert.equal(result.name, "新的名称");
  assert.deepEqual(result.ranking, original.ranking);
  assert.deepEqual(result.ai, original.ai);
  assert.equal(Object.hasOwn(result, "unrelated_field"), false);
});

test("multiple weekdays are saved and invalid lists rejected", () => {
  const chosen = validateSubscriptions([{ ...sample, delivery: {
    frequency: "weekly", weekdays: ["monday", "thursday"], time: "09:15",
  }}])[0];
  assert.deepEqual(chosen.delivery.weekdays, ["monday", "thursday"]);
  assert.equal(chosen.delivery.weekday, "monday");
  assert.throws(() => validateSubscriptions([{ ...sample, delivery: {
    frequency: "weekly", weekdays: [], time: "09:15",
  }}]), /每周推送日/);
  assert.throws(() => validateSubscriptions([{ ...sample, delivery: {
    frequency: "weekly", weekdays: ["monday", "monday"], time: "09:15",
  }}]), /每周推送日/);
});


test("scholar subscription can be independent and carry topic links and keyword labels", () => {
  const watched = {
    ...sample, id: "follow-example", name: "研究者 Example",
    mode: "scholar", query: "",
    scholars: [{name:"Researcher", openalex_id:"A5023888391"}],
    linked_topics: ["body-image", "psychometrics"],
    topic_tags: [
      {name:"身体意象", keywords:["body image", "body dissatisfaction"]},
      {name:"研究方法", keywords:["psychometric", "measurement invariance"]},
    ],
  };
  const result=validateSubscriptions([watched])[0];
  assert.deepEqual(result.linked_topics, ["body-image", "psychometrics"]);
  assert.equal(result.topic_tags.length, 2);
  assert.equal(result.topic_tags[1].keywords[1], "measurement invariance");
  assert.throws(()=>validateSubscriptions([{...watched,
    linked_topics:["follow-example"]}]),/关联专题/);
  assert.throws(()=>validateSubscriptions([{...watched,
    topic_tags:[{name:"身体意象",keywords:[]}]}]),/1–15/);
  assert.throws(()=>validateSubscriptions([{...watched,
    topic_tags:[{name:"A",keywords:["body"]},{name:"a",keywords:["image"]}]}]),/不能重复/);
});

test("a legacy scholar subscription without topic tags remains valid", () => {
  const result=validateSubscriptions([{
    ...sample, mode:"scholar", query:"",
    scholars:[{name:"Researcher",openalex_id:"A5023888391"}],
  }])[0];
  assert.deepEqual(result.linked_topics, []);
  assert.deepEqual(result.topic_tags, []);
});

test("citing-paper discovery is explicitly opt-in and validates boolean", () => {
  const scholar = { ...sample, mode:"scholar", query:"",
    scholars:[{name:"X", openalex_id:"A5023888391"}],
    track_citations:true, track_citing_papers:true };
  const value=validateSubscriptions([scholar])[0];
  assert.equal(value.track_citing_papers,true);
  assert.throws(()=>validateSubscriptions([
    {...scholar,track_citing_papers:"yes"}
  ]),/引用监测开关/);
});

test("worker YAML serialization persists both global email settings without touching secrets", () => {
  const source = `settings:
  timezone: Asia/Shanghai
  max_detailed_papers: 8
  max_records_per_digest: 30
  email_delivery:
    mode: per_subscription
    time: '09:15'
  ai:
    provider: gemini
    model: dont-edit
subscriptions: []
`;
  const doc = YAML.parseDocument(source);
  const settings = validateSettings({
    max_detailed_papers: 5,
    max_records_per_digest: 45,
    email_delivery: {mode:"daily_bundle",time:"07:30"}
  }, doc.toJS().settings);
  writeEditableSettings(doc, settings);
  const next = YAML.parse(doc.toString());
  assert.equal(next.settings.max_detailed_papers, 5);
  assert.equal(next.settings.max_records_per_digest, 45);
  assert.deepEqual(next.settings.email_delivery, {mode:"daily_bundle", time:"07:30"});
  assert.equal(next.settings.ai.model, "dont-edit");
  assert.equal(next.settings.timezone, "Asia/Shanghai");
  assert.deepEqual(editableSettings(next.settings), {
    scan_interval_hours:24,
    max_detailed_papers:5, max_records_per_digest:45,
    brief_excerpt_chars:200,
    delivery_strategy:"legacy",
    legacy_schedule_mode:"per_subscription",
    legacy_global_delivery:{
      frequency:"weekly",weekday:"sunday",weekdays:["sunday"],time:"09:15",
    },
    editorial_priority:{enabled:false,openalex_metrics:true},
    scholar_citing_strategy:"snapshot",scholar_citing_lookback_days:90,scholar_recent_citing_targets:10,
    dual_delivery:{
      review_style:false,review_daily_max_papers:15,citation_growth_max_records:20,
      daily_time:"09:15",daily_max_records:30,
      weekly_weekday:"sunday",weekly_time:"10:15",
      weekly_max_detailed_papers:8,weekly_lookback_days:7,
      brief_excerpt_chars:120,
      daily_ai_enabled:false,daily_ai_max_records:30,daily_ai_batch_size:8,
    },
    email_delivery:{mode:"daily_bundle",time:"07:30"}
  });
});

test("journal feeds retain all works and accept optional categorization without a text filter", () => {
  const journal = {
    ...sample, id:"tracked-journal",mode:"journal",query:"",
    journals:[{name:"Body Image",issn:"1740-1445"}],
    linked_topics:["body-image"],
    topic_tags:[{name:"心理测量",keywords:["psychometric","measurement invariance"]}],
  };
  const checked=validateSubscriptions([journal])[0];
  assert.equal(checked.mode,"journal");
  assert.equal(checked.query,"");
  assert.deepEqual(checked.linked_topics,["body-image"]);
  assert.equal(checked.topic_tags[0].keywords.length,2);
  assert.throws(()=>validateSubscriptions([{
    ...journal, linked_topics:["tracked-journal"]
  }]),/关联/);
});

test("scan interval is separate from newsletter cadence and saved safely", () => {
  const original={
    max_detailed_papers:8, max_records_per_digest:30,
    email_delivery:{mode:"per_subscription",time:"09:15"},
  };
  const updated=validateSettings({
    ...original,scan_interval_hours:6
  },original);
  assert.equal(updated.scan_interval_hours,6);
  const doc=YAML.parseDocument("settings:\n  timezone: Asia/Shanghai\n  ai:\n    model: dont-edit\n");
  writeEditableSettings(doc,updated);
  const parsed=doc.toJS();
  assert.equal(parsed.settings.scan_interval_hours,6);
  assert.equal(parsed.settings.ai.model,"dont-edit");
  assert.throws(()=>validateSettings({
    ...original,scan_interval_hours:2
  },original),/检索间隔/);
});

test("independent journal, topic and scholar controls exist as scoped entries", async () => {
  const {readFileSync}=await import("node:fs");
  const html=readFileSync(new URL("../public/index.html",import.meta.url),"utf8");
  const js=readFileSync(new URL("../public/app.js",import.meta.url),"utf8");
  for(const id of ["add-journal-sub","add-scholar-sub","add","scan-interval",
                   "classification-wrap","pending-total","last-scan"]){
    assert.match(html,new RegExp('id="'+id+'"'));
  }
  assert.match(js,/createSubscription\("journal"\)/);
  assert.match(js,/createSubscription\("scholar"\)/);
});

test("global legacy cadence is stored separately, without mutating feed schedules", () => {
  const original = {
    scan_interval_hours:24,max_detailed_papers:8,max_records_per_digest:60,
    delivery_strategy:"legacy",
    legacy_schedule_mode:"per_subscription",
    legacy_global_delivery:{frequency:"weekly",weekday:"sunday",
      weekdays:["sunday"],time:"09:15"},
  };
  const settings=editableSettings(original);
  const chosen=validateSettings({...settings,
    legacy_schedule_mode:"global",
    legacy_global_delivery:{frequency:"weekly",time:"11:15",
      weekday:"tuesday",weekdays:["tuesday","friday"]}},original);
  assert.deepEqual(chosen.legacy_global_delivery,{
    frequency:"weekly",time:"11:15",
    weekday:"tuesday",weekdays:["tuesday","friday"]});
  const doc=YAML.parseDocument("settings:\n  timezone: Asia/Shanghai\nsubscriptions:\n" +
    "  - id: topic\n    delivery:\n      frequency: monthly\n      month_day: 5\n      time: '14:00'\n");
  writeEditableSettings(doc,chosen);
  const output=doc.toJS();
  assert.equal(output.settings.legacy_schedule_mode,"global");
  assert.equal(output.settings.legacy_global_delivery.time,"11:15");
  assert.deepEqual(output.subscriptions[0].delivery,
    {frequency:"monthly",month_day:5,time:"14:00"});
  assert.throws(()=>validateSettings({...settings, legacy_schedule_mode:"bad"},original),
    /逐订阅或全局/);
  assert.throws(()=>validateSettings({...settings,legacy_global_delivery:{
    frequency:"weekly",time:"12:00",weekdays:["monday","monday"]}},original),
    /不同星期/);
  assert.throws(()=>validateSettings({...settings,legacy_global_delivery:{
    frequency:"monthly",time:"12:00",month_day:31}},original),/1–28/);
});

test("global schedule controls hide individual dates when dual or legacy global is selected", async () => {
  const {readFileSync}=await import("node:fs");
  const html=readFileSync(new URL("../public/index.html",import.meta.url),"utf8");
  const js=readFileSync(new URL("../public/app.js",import.meta.url),"utf8");
  for(const id of ["individual-delivery-options","legacy-schedule-mode",
    "legacy-global-controls","legacy-global-frequency","legacy-global-weekdays",
    "legacy-global-time","legacy-global-month-day","sidebar-delivery-hint"])
    assert.match(html,new RegExp('id="'+id+'"'));
  assert.match(js,/\$\("individual-delivery-options"\)\.hidden = dual \|\| legacyGlobal/);
  assert.match(js,/if \(\$\("delivery-strategy"\)\.value === "legacy"/);
  assert.match(js,/model\.settings\.legacy_global_delivery =/);
});

test("v0.9.0 opt-in dual schedule preserves legacy without hidden mutations", () => {
  const base = { max_detailed_papers:8,max_records_per_digest:60,
    delivery_strategy:"legacy",
    dual_delivery:{ daily_time:"09:15",daily_max_records:30,
      weekly_weekday:"sunday",weekly_time:"10:15",
      weekly_max_detailed_papers:8,weekly_lookback_days:7,brief_excerpt_chars:120 },
  };
  const current=editableSettings(base);
  assert.equal(current.delivery_strategy,"legacy");
  assert.equal(current.dual_delivery.weekly_max_detailed_papers,8);
  const dual=validateSettings({...current, delivery_strategy:"dual",
    dual_delivery:{...current.dual_delivery,daily_max_records:20}},
    base);
  const doc=YAML.parseDocument("settings:\n  ai:\n    model: keep\n");
  writeEditableSettings(doc,dual);
  const output=doc.toJS().settings;
  assert.equal(output.delivery_strategy,"dual");
  assert.equal(output.dual_delivery.daily_max_records,20);
  assert.equal(output.ai.model,"keep");
  assert.throws(()=>validateSettings({...current,delivery_strategy:"unknown"},base),
    /推送策略/);
  assert.throws(()=>validateSettings({...current,dual_delivery:
    {...current.dual_delivery,weekly_max_detailed_papers:9}},base),
    /weekly_max_detailed_papers/);
  assert.throws(()=>validateSettings({...current,dual_delivery:
    {...current.dual_delivery, daily_time:"25:00"}},base), /HH:MM/);
});

test("new dual controls are present and wired into authenticated editor", async () => {
  const {readFileSync}=await import("node:fs");
  const html=readFileSync(new URL("../public/index.html",import.meta.url),"utf8");
  const js=readFileSync(new URL("../public/app.js",import.meta.url),"utf8");
  for(const id of ["delivery-strategy","dual-delivery-options",
    "dual-daily-time","dual-daily-limit","dual-weekday",
    "dual-weekly-time","dual-weekly-limit","dual-brief-chars"])
    assert.match(html,new RegExp('id="'+id+'"'));
  assert.match(js,/model.settings.delivery_strategy =/);
  assert.match(js,/model.settings.dual_delivery =/);
});

test("daily bundled delivery mode validates and saves its time", () => {
  const prior = {max_detailed_papers:8, max_records_per_digest:30};
  const ok = validateSettings({
    max_detailed_papers: 8, max_records_per_digest: 30,
    email_delivery: {mode:"daily_bundle",time:"08:30"},
  }, prior);
  assert.deepEqual(ok.email_delivery,{mode:"daily_bundle",time:"08:30"});
  assert.throws(()=>validateSettings({
    max_detailed_papers:8,
    email_delivery:{mode:"unknown",time:"08:30"}
  },prior),/邮件汇总/);
});

test("v0.8.8 keeps 60 references but 8 AI detailed studies by default", () => {
  const old = {max_detailed_papers:8};
  const settings = editableSettings(old);
  assert.equal(settings.max_records_per_digest,60);
  assert.equal(settings.max_detailed_papers,8);
  assert.equal(settings.brief_excerpt_chars,200);
  const valid = validateSettings({...settings, brief_excerpt_chars:240},old);
  const doc = YAML.parseDocument("settings:\n  ai:\n    model: gemini\n");
  writeEditableSettings(doc,valid);
  assert.equal(doc.toJS().settings.brief_excerpt_chars,240);
  assert.equal(doc.toJS().settings.ai.model,"gemini");
  assert.throws(()=>validateSettings(
    {...settings,brief_excerpt_chars:501},old),/0–500/);
  assert.equal(validateSettings({...settings,brief_excerpt_chars:0},old)
    .brief_excerpt_chars,0);
});

test("read-only per-subscription backlog is present in the console", async () => {
  const {readFileSync}=await import("node:fs");
  const page=readFileSync(new URL("../public/index.html",import.meta.url),"utf8");
  const code=readFileSync(new URL("../public/app.js",import.meta.url),"utf8");
  for(const id of ["backlog-subscriptions","backlog-explanation","brief-chars"]){
    assert.match(page,new RegExp('id="'+id+'"'));
  }
  assert.match(code,/function showBacklog\(info\)/);
  assert.match(code,/per_subscription_pending/);
  assert.match(code,/document\.createElement/);
});

test("global max detailed paper count is bounded and AI settings retained", () => {
  const original = { max_detailed_papers: 8, ai: { model: "existing-private-choice" },
    email_empty_digests: false };
  const result = validateSettings({ max_detailed_papers: 12,
    ai: { model: "injected" } }, original);
  assert.equal(result.max_detailed_papers, 12);
  assert.equal(result.max_records_per_digest, 60);
  assert.throws(() => validateSettings({ max_detailed_papers: 8,
    max_records_per_digest: 201 }, original), /5–200/);
  assert.deepEqual(result.ai, original.ai);
  assert.throws(() => validateSettings({ max_detailed_papers: 99 }, original), /1–20/);
});

test("console keeps daily AI enabled after editing unrelated subscriptions", () => {
  const previous = {
    max_detailed_papers:8,max_records_per_digest:60,
    dual_delivery:{
      daily_time:"09:15",daily_max_records:30,weekly_weekday:"sunday",
      weekly_time:"10:15",weekly_max_detailed_papers:8,weekly_lookback_days:7,
      brief_excerpt_chars:120,
      daily_ai_enabled:true,daily_ai_max_records:30,daily_ai_batch_size:8,
    },
  };
  const view = editableSettings(previous);
  assert.equal(view.dual_delivery.daily_ai_enabled,true);
  const validated = validateSettings({...view,max_detailed_papers:7},previous);
  const doc = YAML.parseDocument("settings:\n  ai:\n    provider: gemini\n");
  writeEditableSettings(doc,validated);
  assert.equal(doc.toJS().settings.dual_delivery.daily_ai_enabled,true);
  assert.equal(doc.toJS().settings.dual_delivery.daily_ai_max_records,30);
  assert.equal(doc.toJS().settings.dual_delivery.daily_ai_batch_size,8);
  assert.throws(() => validateSettings({...view,dual_delivery:{
    ...view.dual_delivery,daily_ai_enabled:"false",
  }},previous),/布尔值/);
  assert.throws(() => validateSettings({...view,dual_delivery:{
    ...view.dual_delivery,daily_ai_batch_size:11,
  }},previous),/daily_ai_batch_size/);
});

test("control panel shows distinct membership entry points and keeps AI fields", async () => {
  const {readFileSync} = await import("node:fs");
  const html = readFileSync(new URL("../public/index.html",import.meta.url),"utf8");
  const js = readFileSync(new URL("../public/app.js",import.meta.url),"utf8");
  assert.match(html,/\+ 独立学者/);
  assert.match(html,/\+ 独立期刊/);
  assert.match(html,/id="subscription-overlaps"/);
  assert.match(html,/type="module"/);
  assert.match(html,/支持 AI 中文快读/);
  assert.match(js,/findSubscriptionOverlaps/);
  assert.match(js,/subscriptionScope/);
  assert.match(js,/\.\.\.\(model\.settings\.dual_delivery \|\| \{\}\)/);
});


test("editorial preferences are explicit and advanced server fields are preserved", () => {
  const original={max_detailed_papers:8,editorial_priority:{enabled:false,
    journal_quartiles:{"1234-5678":{quartile:1}},priority_author_ids:["A1234"]},
    dual_delivery:{review_style:false,extra_internal:"keep"}};
  const view=editableSettings(original);
  assert.equal(view.dual_delivery.review_style,false);
  assert.equal(view.dual_delivery.review_daily_max_papers,15);
  assert.equal(view.scholar_citing_strategy,"snapshot");
  const next=validateSettings({...view,
    dual_delivery:{...view.dual_delivery,review_style:true,daily_ai_enabled:true,
      review_daily_max_papers:12,extra_internal:"overwrite"},
    editorial_priority:{enabled:true,openalex_metrics:true,journal_quartiles:{}},
    scholar_citing_strategy:"recent_window",scholar_citing_lookback_days:120,
    scholar_recent_citing_targets:5},original);
  assert.equal(next.dual_delivery.extra_internal,"keep");
  const doc=YAML.parseDocument(YAML.stringify({settings:original}));
  writeEditableSettings(doc,next);
  const saved=doc.toJS().settings;
  assert.equal(saved.dual_delivery.review_style,true);
  assert.equal(saved.dual_delivery.review_daily_max_papers,12);
  assert.equal(saved.scholar_citing_strategy,"recent_window");
  assert.deepEqual(saved.editorial_priority.journal_quartiles,original.editorial_priority.journal_quartiles);
  assert.deepEqual(saved.editorial_priority.priority_author_ids,["A1234"]);
  assert.throws(()=>validateSettings({...view,scholar_citing_strategy:"unknown"},original),/施引追踪/);
  assert.throws(()=>validateSettings({...view,scholar_recent_citing_targets:11},original),/1–10/);
  assert.throws(()=>validateSettings({...view,dual_delivery:{...view.dual_delivery,review_daily_max_papers:31}},original),/review_daily_max_papers/);
  assert.throws(()=>validateSettings({...view,editorial_priority:{enabled:"false"}},original),/布尔值/);
});

test("review and citing settings controls are rendered and wired", async () => {
  const {readFileSync}=await import("node:fs");
  const html=readFileSync(new URL("../public/index.html",import.meta.url),"utf8");
  const js=readFileSync(new URL("../public/app.js",import.meta.url),"utf8");
  for(const id of ["review-style","review-paper-limit","review-citation-limit","daily-ai-enabled",
    "editorial-priority","editorial-metrics","citing-strategy","citing-days","citing-targets"]){
    assert.match(html,new RegExp('id="'+id+'"'));
    assert.ok(js.includes('$("'+id+'")'));
  }
});


test("console has a local branded favicon matching the header", async () => {
  const {readFileSync}=await import("node:fs");
  const html=readFileSync(new URL("../public/index.html",import.meta.url),"utf8");
  const svg=readFileSync(new URL("../public/favicon.svg",import.meta.url),"utf8");
  assert.ok(html.includes('rel="icon" type="image/svg+xml" href="/favicon.svg?v=2"'));
  assert.ok(html.includes('src="/favicon.svg?v=2"'));
  assert.ok(svg.includes('viewBox="0 0 64 64"'));
  assert.ok(svg.includes('#4338ca'));
  assert.match(svg, /<circle /);
  assert.doesNotMatch(svg,/<script|<image|<foreignObject|onload=/i);
});
