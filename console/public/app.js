/* Research Digest personal console. Never handles GitHub tokens or secrets. */
import { subscriptionScope, findSubscriptionOverlaps } from "./overlaps.mjs";
(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  let model = null;
  let csrf = "";
  let selected = "";
  let dirty = false;
  let originalIds = new Set();
  let sourceSequence = 0;

  const weekdayNames = {
    monday: "周一", tuesday: "周二", wednesday: "周三",
    thursday: "周四", friday: "周五", saturday: "周六", sunday: "周日",
  };
  const modeNames = { query: "主题", journal: "完整期刊目录", both: "期刊+主题", scholar: "学者追踪", multi: "多来源专题" };
  const frequencyNames = { daily: "每日", weekly: "每周", monthly: "每月" };

  function notice(text, error = false) {
    const el = $("notice");
    el.textContent = text;
    el.className = "notice show" + (error ? " error" : "");
  }
  function clearNotice() {
    $("notice").className = "notice";
    $("notice").textContent = "";
  }
  function changed() {
    dirty = true;
    $("dirty").textContent = "● 有未保存的修改";
    $("dirty").className = "unsaved";
    refreshStats();
  }
  function clean() {
    dirty = false;
    $("dirty").textContent = "✓ 所有修改已保存";
    $("dirty").className = "";
    refreshStats();
  }
  function refreshStats() {
    if (!model) return;
    $("count-all").textContent = model.subscriptions.length;
    $("count-enabled").textContent = model.subscriptions.filter(s => s.enabled).length;
    $("repo").textContent = model.repo;
    $("zone").textContent = model.timezone;
  }
  function current() {
    return model?.subscriptions.find(s => s.id === selected);
  }
  function scheduleLabel(sub) {
    if (model?.settings?.delivery_strategy === "dual") {
      const d = model.settings.dual_delivery || {};
      return "全局日报 " + (d.daily_time || "09:15") +
        " · 周报 " + (weekdayNames[d.weekly_weekday] || "周日") +
        " " + (d.weekly_time || "10:15");
    }
    const d = model?.settings?.legacy_schedule_mode === "global" ?
      (model.settings.legacy_global_delivery || {}) : (sub.delivery || {});
    const freq = frequencyNames[d.frequency] || d.frequency;
    const more = d.frequency === "weekly" ? " " +
      ((d.weekdays?.length ? d.weekdays : [d.weekday || "sunday"])
        .map(day => weekdayNames[day] || day).join("、")) :
      d.frequency === "monthly" ? " " + (d.month_day || 1) + " 日" : "";
    return freq + more + " " + (d.time || "09:15");
  }
  function renderList() {
    const list = $("subscription-list");
    list.replaceChildren();
    const ordered = [
      ...model.subscriptions.filter(s => !["scholar", "journal"].includes(s.mode)),
      ...model.subscriptions.filter(s => s.mode === "journal"),
      ...model.subscriptions.filter(s => s.mode === "scholar"),
    ];
    let section = "";
    for (const sub of ordered) {
      const group = sub.mode === "scholar" ? "关注的学者" :
        sub.mode === "journal" ? "关注的期刊" : "研究专题";
      if (group !== section) {
        const heading = document.createElement("div");
        heading.className = "sidebar-group-title";
        heading.textContent = group;
        list.append(heading);
        section = group;
      }
      const b = document.createElement("button");
      b.type = "button";
      b.className = "subscription-item" + (sub.id === selected ? " selected" : "");
      const name = document.createElement("span");
      name.className = "name";
      name.textContent = sub.name || "未命名订阅";
      const meta = document.createElement("span");
      meta.className = "meta";
      const scope = subscriptionScope(sub);
      meta.textContent = (modeNames[sub.mode] || sub.mode) + " · " +
        scope.countText + " · " + scheduleLabel(sub);
      const detail = document.createElement("span");
      detail.className = "target-detail";
      detail.textContent = scope.detail;
      const active = document.createElement("span");
      active.className = "status" + (sub.enabled ? "" : " off");
      active.textContent = sub.enabled ? "运行中" : "已暂停";
      b.append(name, meta);
      if (scope.detail) b.append(detail);
      b.append(active);
      b.addEventListener("click", () => {
        if (selected === sub.id) return;
        selected = sub.id;
        renderEditor();
        renderList();
      });
      list.append(b);
    }
    $("sidebar-delivery-hint").textContent =
      model.settings.delivery_strategy === "dual" ?
      "所有启用订阅统一参加日报和周报；不再逐个设定推送时间。" :
      model.settings.legacy_schedule_mode === "global" ?
      "所有启用订阅共用全局日程；原有各订阅时间仍保留。" :
      "每个订阅可独立设置推送计划；暂停订阅不会删除历史。";
    refreshStats();
  }

  function renderOverlapWarnings() {
    const root = $("subscription-overlaps");
    root.replaceChildren();
    const hits = findSubscriptionOverlaps(model?.subscriptions, selected);
    root.hidden = hits.length === 0;
    if (!hits.length) return;
    const heading = document.createElement("strong");
    heading.textContent = "发现可能重复或交叉的监测对象";
    root.append(heading);
    for (const hit of hits.slice(0, 8)) {
      const entry = document.createElement("div");
      entry.className = "overlap-entry";
      const label = document.createElement("span");
      const kind = hit.kind === "scholar" ? "学者" :
        hit.kind === "journal" ? "期刊" : "相同关键词检索式";
      label.textContent = kind + "「" + hit.label + "」" +
        (hit.kind === "query" ? "" : "（" + hit.key + "）") +
        " 也出现在：";
      entry.append(label);
      for (const other of hit.matches) {
        if (other.ownerId === selected) {
          const local = document.createElement("span");
          local.className = "overlap-other";
          local.textContent = "当前订阅的另一来源" +
            (other.source ? " · " + other.source : "") + "；";
          entry.append(local);
          continue;
        }
        const jump = document.createElement("button");
        jump.type = "button";
        jump.className = "overlap-jump";
        jump.textContent = other.ownerName +
          (other.source ? " / " + other.source : "") +
          (other.active ? "" : "（已暂停）") +
          (other.filtered ? "（按主题过滤）" : "");
        jump.addEventListener("click", () => {
          syncEditor();
          selected = other.ownerId;
          renderEditor();
          renderList();
        });
        entry.append(jump);
      }
      root.append(entry);
    }
    if (hits.length > 8) {
      const excess = document.createElement("p");
      excess.textContent = "另有 " + (hits.length - 8) + " 个重合对象未展开。";
      root.append(excess);
    }
    const hint = document.createElement("p");
    hint.className = "hint";
    hint.textContent = "这是提醒，不会阻止保存：不同订阅可以采用不同规则。" +
      "重复关注可能增加检索请求，但相同论文会按 DOI/OpenAlex 标识去重；" +
      "按主题过滤的来源与完整追踪也可能只有部分重合。";
    root.append(hint);
  }

  function selectedMode() {
    return document.querySelector("input[name=mode]:checked")?.value || "query";
  }
  function toggleConditional() {
    const mode = selectedMode();
    $("query-wrap").hidden = mode === "journal" || mode === "scholar";
    $("journals-wrap").hidden = mode !== "journal" && mode !== "both";
    $("scholars-wrap").hidden = mode !== "scholar";
    $("sources-wrap").hidden = mode !== "multi";
    $("classification-wrap").hidden = !["scholar", "journal"].includes(mode);
    const standalone = mode === "scholar" || mode === "journal";
    $("mode-choices").hidden = standalone;
    $("source-mode-heading").hidden = standalone;
    for (const input of document.querySelectorAll('input[name="mode"]')) {
      input.closest("label").hidden = input.value === "scholar" ||
        input.value === "journal";
    }
    const f = $("frequency").value;
    const dual = $("delivery-strategy").value === "dual";
    const legacyGlobal = $("legacy-schedule-mode").value === "global";
    $("individual-delivery-options").hidden = dual || legacyGlobal;
    $("weekday-wrap").hidden = f !== "weekly";
    $("month-wrap").hidden = f !== "monthly";
    $("dual-delivery-options").hidden = !dual;
    $("review-options").hidden = !$("review-style").checked;
    $("review-ai-warning").hidden = !$("review-style").checked || $("daily-ai-enabled").checked;
    $("citing-window-options").hidden = $("citing-strategy").value !== "recent_window";
    $("legacy-delivery-options").hidden = dual;
    $("legacy-global-controls").hidden = dual || !legacyGlobal;
    const globalFrequency = $("legacy-global-frequency").value;
    $("legacy-global-weekdays").hidden = globalFrequency !== "weekly";
    $("legacy-global-month-wrap").hidden = globalFrequency !== "monthly";
  }
  function makeJournalRow(j, index) {
    const row = document.createElement("div");
    row.className = "journal-entry";
    const name = document.createElement("input");
    name.setAttribute("aria-label", "期刊名称");
    name.placeholder = "期刊名称，例如 Body Image";
    name.maxLength = 160;
    name.value = j.name || "";
    const issn = document.createElement("input");
    issn.setAttribute("aria-label", "期刊 ISSN");
    issn.placeholder = "如 1740-1445";
    issn.maxLength = 9;
    issn.value = j.issn || "";
    const del = document.createElement("button");
    del.type = "button";
    del.className = "button tiny danger";
    del.textContent = "移除";
    name.addEventListener("input", syncEditor);
    issn.addEventListener("input", syncEditor);
    del.addEventListener("click", () => {
      syncEditor();
      const sub = current();
      if (!sub) return;
      sub.journals.splice(index, 1);
      renderJournals();
      changed();
    });
    row.append(name, issn, del);
    return row;
  }
  function renderJournals() {
    const element = $("journals");
    element.replaceChildren();
    const selector = $("preview-issn");
    selector.replaceChildren();
    (current()?.journals || []).forEach((j, i) => {
      element.append(makeJournalRow(j, i));
      if (j.issn && j.name) {
        const option = document.createElement("option");
        option.value = j.issn;
        option.textContent = j.name + " · " + j.issn;
        selector.append(option);
      }
    });
    $("preview-results").replaceChildren();
  }
  function makeScholarRow(person, index) {
    const row = document.createElement("div");
    row.className = "scholar-entry";
    const name = document.createElement("input");
    name.setAttribute("aria-label", "学者姓名");
    name.placeholder = "学者姓名（仅供显示）";
    name.maxLength = 160;
    name.value = person.name || "";
    const authorId = document.createElement("input");
    authorId.setAttribute("aria-label", "OpenAlex Author ID");
    authorId.placeholder = "A5023888391";
    authorId.maxLength = 64;
    authorId.value = person.openalex_id || "";
    const del = document.createElement("button");
    del.type = "button";
    del.className = "button tiny danger";
    del.textContent = "移除";
    name.addEventListener("input", syncEditor);
    authorId.addEventListener("input", syncEditor);
    del.addEventListener("click", () => {
      syncEditor();
      const sub = current();
      if (!sub) return;
      sub.scholars.splice(index, 1);
      renderScholars();
      changed();
    });
    row.append(name, authorId, del);
    return row;
  }
  function renderScholars() {
    const root = $("scholars");
    root.replaceChildren();
    (current()?.scholars || []).forEach((person, index) =>
      root.append(makeScholarRow(person, index)));
  }
  function newSourceId() {
    return "source-" + Date.now().toString(36) + "-" + (sourceSequence++).toString(36);
  }
  function sourceRows(text, field) {
    return text.split(/\r?\n/).map(x => x.trim()).filter(Boolean).map(line => {
      const pos = line.lastIndexOf("|");
      return {name: (pos >= 0 ? line.slice(0, pos) : line).trim(),
              [field]: (pos >= 0 ? line.slice(pos + 1) : "").trim()};
    });
  }
  function renderSources() {
    const root = $("sources");
    root.replaceChildren();
    (current()?.sources || []).forEach((source, index) => {
      const card = document.createElement("article");
      card.className = "source-card";
      card.dataset.index = String(index);
      // Only static markup is inserted here. User input is assigned using
      // .value and never interpolated as HTML.
      card.innerHTML = `
        <div class="source-card-head">
          <label class="field"><span>来源名称</span><input class="source-name" maxlength="100" placeholder="例如 Body Image 全刊"></label>
          <label class="field"><span>来源类型</span><select class="source-kind">
            <option value="query">关键词全库</option>
            <option value="journal">指定期刊</option>
            <option value="scholar">追踪学者</option>
          </select></label>
          <label class="source-enabled"><input type="checkbox" class="source-active"> 启用</label>
          <button type="button" class="button tiny danger source-remove">移除</button>
        </div>
        <label class="field"><span class="source-query-caption">检索式</span>
          <textarea class="source-query" rows="3" maxlength="1500" placeholder='("body image" OR "body appreciation")'></textarea>
        </label>
        <div class="source-journals-wrap">
          <label class="field"><span>期刊（每行「名称 | ISSN」）</span>
            <textarea class="source-journals" rows="3" placeholder="Body Image | 1740-1445"></textarea>
          </label>
        </div>
        <div class="source-scholars-wrap">
          <label class="field"><span>学者（每行「姓名 | OpenAlex Author ID」）</span>
            <textarea class="source-scholars" rows="3" placeholder="Professor Example | A5023888391"></textarea>
          </label>
          <label class="source-check"><input type="checkbox" class="source-citation"> 被引计数增长提醒</label>
          <label class="source-check"><input type="checkbox" class="source-citing"> 具体施引论文提醒</label>
        </div>
        <small class="source-id"></small>
      `;
      card.querySelector(".source-name").value = source.name || "";
      const kind = card.querySelector(".source-kind");
      kind.value = source.type || "query";
      card.querySelector(".source-active").checked = source.enabled !== false;
      card.querySelector(".source-query").value = source.query || "";
      card.querySelector(".source-journals").value = (source.journals || [])
        .map(j => (j.name || "") + " | " + (j.issn || "")).join("\n");
      card.querySelector(".source-scholars").value = (source.scholars || [])
        .map(p => (p.name || "") + " | " + (p.openalex_id || "")).join("\n");
      card.querySelector(".source-citation").checked = source.track_citations !== false;
      card.querySelector(".source-citing").checked = source.track_citing_papers === true;
      card.querySelector(".source-id").textContent = "稳定来源 ID：" + source.id;
      card.querySelector(".source-journals-wrap").hidden = kind.value !== "journal";
      card.querySelector(".source-scholars-wrap").hidden = kind.value !== "scholar";
      const caption = card.querySelector(".source-query-caption");
      caption.textContent = kind.value === "query" ? "关键词检索式（必填）"
        : "可选：只保留符合主题检索式的新论文（留空则不筛选）";
      kind.addEventListener("change", () => {
        syncEditor();
        renderSources();
      });
      card.querySelector(".source-remove").addEventListener("click", () => {
        syncEditor();
        const sub = current();
        if (!sub) return;
        sub.sources.splice(index, 1);
        renderSources();
        changed();
      });
      root.append(card);
    });
  }

  function renderScholarTopicLinks() {
    const root = $("scholar-topic-links");
    root.replaceChildren();
    const scholar = current();
    const choices = model.subscriptions.filter(sub =>
      sub.id !== scholar?.id &&
      ["query", "both", "multi"].includes(sub.mode) && sub.enabled);
    if (!choices.length) {
      const empty = document.createElement("p");
      empty.className = "hint";
      empty.textContent = "暂无已启用的研究专题。可以直接使用下方自定义标签规则。";
      root.append(empty);
      return;
    }
    for (const topic of choices) {
      const label = document.createElement("label");
      label.className = "scholar-topic-choice";
      const input = document.createElement("input");
      input.type = "checkbox";
      input.value = topic.id;
      input.checked = (scholar?.linked_topics || []).includes(topic.id);
      const name = document.createElement("span");
      name.textContent = topic.name;
      label.append(input, name);
      root.append(label);
    }
  }
  function formatTopicRules(rules) {
    return (rules || []).map(item =>
      (item.name || "") + " | " + (item.keywords || []).join(", ")).join("\n");
  }
  function parseTopicRules(value) {
    return value.split(/\r?\n/).map(line => line.trim()).filter(Boolean).map(line => {
      const index = line.indexOf("|");
      return {
        name: (index < 0 ? line : line.slice(0, index)).trim(),
        keywords: (index < 0 ? "" : line.slice(index + 1))
          .split(/[,，]/).map(x => x.trim()).filter(Boolean),
      };
    });
  }
  function renderEditor() {
    const sub = current();
    $("empty").hidden = Boolean(sub);
    $("editor-form").hidden = !sub;
    if (!sub) return;
    $("editor-title").textContent = sub.name;
    $("name").value = sub.name || "";
    $("sub-id").value = sub.id || "";
    $("sub-id").disabled = originalIds.has(sub.id);
    $("enabled").checked = Boolean(sub.enabled);
    document.querySelector('input[name="mode"][value="' + sub.mode + '"]').checked = true;
    $("query").value = sub.query || "";
    $("frequency").value = sub.delivery?.frequency || "weekly";
    const weekdays = sub.delivery?.weekdays?.length
      ? sub.delivery.weekdays : [sub.delivery?.weekday || "sunday"];
    for (const input of $("weekday-wrap").querySelectorAll("input[type=checkbox]")) {
      input.checked = weekdays.includes(input.value);
    }
    $("month-day").value = sub.delivery?.month_day || 1;
    $("time").value = sub.delivery?.time || "09:15";
    $("instructions").value = sub.custom_instructions || "";
    $("track-citations").checked = sub.track_citations !== false;
    $("track-citing-papers").checked = sub.track_citing_papers === true;
    $("scholar-topic-rules").value = formatTopicRules(sub.topic_tags);
    renderScholarTopicLinks();
    $("detail-count").value = model.settings.max_detailed_papers || 8;
    $("max-records").value = model.settings.max_records_per_digest || 60;
    $("brief-chars").value = model.settings.brief_excerpt_chars ?? 200;
    $("scan-interval").value = String(model.settings.scan_interval_hours ??
      (model.settings.scan_once_per_day === false ? 1 : 24));
    $("email-mode").value = model.settings.email_delivery?.mode || "per_subscription";
    $("email-bundle-time").value = model.settings.email_delivery?.time || "09:15";
    $("delivery-strategy").value = model.settings.delivery_strategy || "legacy";
    $("legacy-schedule-mode").value =
      model.settings.legacy_schedule_mode || "per_subscription";
    const globalSchedule = model.settings.legacy_global_delivery || {};
    $("legacy-global-frequency").value = globalSchedule.frequency || "weekly";
    $("legacy-global-time").value = globalSchedule.time || "09:15";
    $("legacy-global-month-day").value = globalSchedule.month_day || 1;
    const globalDays = globalSchedule.weekdays?.length ?
      globalSchedule.weekdays : [globalSchedule.weekday || "sunday"];
    for (const input of $("legacy-global-weekdays").querySelectorAll("input[type=checkbox]")) {
      input.checked = globalDays.includes(input.value);
    }
    const dual = model.settings.dual_delivery || {};
    $("review-style").checked = dual.review_style === true;
    $("review-paper-limit").value = dual.review_daily_max_papers ?? 15;
    $("review-citation-limit").value = dual.citation_growth_max_records ?? 20;
    $("daily-ai-enabled").checked = dual.daily_ai_enabled === true;
    $("editorial-priority").checked = model.settings.editorial_priority?.enabled === true;
    $("editorial-metrics").checked = model.settings.editorial_priority?.openalex_metrics !== false;
    $("citing-strategy").value = model.settings.scholar_citing_strategy || "snapshot";
    $("citing-days").value = model.settings.scholar_citing_lookback_days ?? 90;
    $("citing-targets").value = model.settings.scholar_recent_citing_targets ?? 10;
    $("dual-daily-time").value = dual.daily_time || "09:15";
    $("dual-daily-limit").value = dual.daily_max_records ?? 30;
    $("dual-weekday").value = dual.weekly_weekday || "sunday";
    $("dual-weekly-time").value = dual.weekly_time || "10:15";
    $("dual-weekly-limit").value = dual.weekly_max_detailed_papers ?? 8;
    $("dual-brief-chars").value = dual.brief_excerpt_chars ?? 120;
    toggleConditional();
    renderJournals();
    renderScholars();
    renderSources();
    renderOverlapWarnings();
  }
  function syncEditor() {
    const sub = current();
    if (!sub) return;
    const newId = $("sub-id").value.trim();
    // Prevent collisions while editing; server enforces the same check.
    if (newId && newId !== selected &&
        !model.subscriptions.some(item => item !== sub && item.id === newId)) {
      sub.id = newId;
      selected = newId;
    }
    sub.name = $("name").value;
    sub.enabled = $("enabled").checked;
    const choice = selectedMode();
    if (choice === "multi" && sub.mode !== "multi" && !(sub.sources || []).length) {
      // Legacy subscription migration: keep its ID, history and search
      // semantics. In particular old "both" becomes a journal with filter.
      sub.sources = [{
        id: newSourceId(), enabled: true,
        name: "原有" + (modeNames[sub.mode] || "检索"),
        type: sub.mode === "both" ? "journal" : sub.mode,
        query: sub.query || "",
        journals: (sub.journals || []).map(j => ({...j})),
        scholars: (sub.scholars || []).map(p => ({...p})),
        track_citations: sub.track_citations !== false,
        track_citing_papers: sub.track_citing_papers === true,
      }];
      renderSources();
    }
    sub.mode = choice;
    sub.query = $("query").value;
    const weekdays = Array.from(
      $("weekday-wrap").querySelectorAll("input[type=checkbox]:checked"),
      input => input.value);
    // Never overwrite a subscription's saved dates while its editor is
    // hidden. This is essential to round-trip back from global/dual mode.
    if ($("delivery-strategy").value === "legacy" &&
        $("legacy-schedule-mode").value === "per_subscription") {
      sub.delivery = {
        frequency: $("frequency").value,
        time: $("time").value || "09:15",
        weekday: weekdays[0] || "sunday",
        weekdays,
        month_day: Number($("month-day").value) || 1,
      };
    }
    sub.custom_instructions = $("instructions").value;
    sub.journals = Array.from($("journals").children).map(row => ({
      name: row.children[0].value, issn: row.children[1].value,
    }));
    sub.scholars = Array.from($("scholars").children).map(row => ({
      name: row.children[0].value, openalex_id: row.children[1].value,
    }));
    sub.track_citations = $("track-citations").checked;
    sub.track_citing_papers = $("track-citing-papers").checked;
    if (sub.mode === "scholar" || sub.mode === "journal") {
      sub.linked_topics = Array.from(
        $("scholar-topic-links").querySelectorAll("input[type=checkbox]:checked"),
        box => box.value);
      sub.topic_tags = parseTopicRules($("scholar-topic-rules").value);
    }
    sub.sources = Array.from($("sources").children).map((card, i) => ({
      id: (sub.sources || [])[i]?.id || newSourceId(),
      name: card.querySelector(".source-name").value,
      enabled: card.querySelector(".source-active").checked,
      type: card.querySelector(".source-kind").value,
      query: card.querySelector(".source-query").value,
      journals: sourceRows(card.querySelector(".source-journals").value, "issn"),
      scholars: sourceRows(card.querySelector(".source-scholars").value, "openalex_id"),
      track_citations: card.querySelector(".source-citation").checked,
      track_citing_papers: card.querySelector(".source-citing").checked,
    }));
    model.settings.max_detailed_papers = Number($("detail-count").value);
    model.settings.max_records_per_digest = Number($("max-records").value);
    model.settings.brief_excerpt_chars = Number($("brief-chars").value);
    model.settings.scan_interval_hours = Number($("scan-interval").value);
    model.settings.email_delivery = {
      mode: $("email-mode").value,
      time: $("email-bundle-time").value || "09:15",
    };
    model.settings.delivery_strategy = $("delivery-strategy").value;
    model.settings.legacy_schedule_mode = $("legacy-schedule-mode").value;
    const checkedGlobalDays = Array.from(
      $("legacy-global-weekdays").querySelectorAll("input[type=checkbox]:checked"),
      input => input.value);
    model.settings.legacy_global_delivery = {
      frequency: $("legacy-global-frequency").value,
      time: $("legacy-global-time").value || "09:15",
      weekday: checkedGlobalDays[0] || "sunday",
      weekdays: checkedGlobalDays,
      month_day: Number($("legacy-global-month-day").value) || 1,
    };
    model.settings.editorial_priority = {
      enabled: $("editorial-priority").checked,
      openalex_metrics: $("editorial-metrics").checked,
    };
    model.settings.scholar_citing_strategy = $("citing-strategy").value;
    model.settings.scholar_citing_lookback_days = Number($("citing-days").value);
    model.settings.scholar_recent_citing_targets = Number($("citing-targets").value);
    model.settings.dual_delivery = {
      ...(model.settings.dual_delivery || {}),
      review_style: $("review-style").checked,
      review_daily_max_papers: Number($("review-paper-limit").value),
      citation_growth_max_records: Number($("review-citation-limit").value),
      daily_ai_enabled: $("daily-ai-enabled").checked,
      daily_time: $("dual-daily-time").value || "09:15",
      daily_max_records: Number($("dual-daily-limit").value),
      weekly_weekday: $("dual-weekday").value,
      weekly_time: $("dual-weekly-time").value || "10:15",
      weekly_max_detailed_papers: Number($("dual-weekly-limit").value),
      weekly_lookback_days: model.settings.dual_delivery?.weekly_lookback_days ?? 7,
      brief_excerpt_chars: Number($("dual-brief-chars").value),
    };
    toggleConditional();
    $("editor-title").textContent = sub.name || "未命名订阅";
    changed();
    renderList();
    renderOverlapWarnings();
  }
  function createSubscription(mode = "multi") {
    if (!["scholar", "journal"].includes(mode)) mode = "multi";
    const suffix = Date.now().toString(36) + "-" + (sourceSequence++);
    const id = "new-" + suffix;
    const sub = {
      id, name: mode === "scholar" ? "新关注学者" :
        mode === "journal" ? "新关注期刊" : "新研究专题",
      enabled: false,
      mode, query: "",
      journals: mode === "journal" ? [{name: "", issn: ""}] : [],
      scholars: mode === "scholar" ? [{name: "", openalex_id: ""}] : [],
      linked_topics: [], topic_tags: [], sources: [],
      track_citations: true, track_citing_papers: false,
      delivery: { frequency: "weekly", weekday: "sunday", time: "09:15" },
      custom_instructions: "优先介绍研究设计与主要发现，明确证据局限。",
    };
    model.subscriptions.push(sub);
    selected = id;
    renderList();
    renderEditor();
    changed();
    $("name").focus();
  }
  async function request(url, options = {}) {
    const resp = await fetch(url, { credentials: "same-origin", cache: "no-store", ...options });
    let data;
    try { data = await resp.json(); } catch { data = { error: "服务器未返回 JSON" }; }
    if (!resp.ok) {
      const error = new Error(data.error || "请求失败");
      error.status = resp.status;
      throw error;
    }
    return data;
  }
  async function previewJournal() {
    const sub = current();
    if (!sub || !sub.journals?.length) {
      notice("请先填写至少一本期刊的名称和有效 ISSN。", true);
      return;
    }
    const chosen = $("preview-issn").value || sub.journals[0].issn;
    const days = Number($("preview-days").value) || 7;
    const output = $("preview-results");
    const button = $("preview-journal");
    output.replaceChildren();
    button.disabled = true;
    const progress = document.createElement("p");
    progress.textContent = "正在区分近期新发表、待核实 DOI 与旧论文索引更新……";
    output.append(progress);
    function note(text, className = "preview-note") {
      const p = document.createElement("p");
      p.className = className;
      p.textContent = text;
      output.append(p);
    }
    function addPaper(item) {
      const paper = document.createElement("div");
      paper.className = "preview-item";
      const title = document.createElement("strong");
      title.textContent = item.title;
      paper.append(title);
      const detail = document.createElement("small");
      detail.textContent = item.dateBasis + "：" + (item.date || "未知") +
        (item.doi ? " · DOI: " + item.doi : "");
      paper.append(detail);
      const recordedDate = item.publishedOnline || item.publishedIssue;
      if (recordedDate && recordedDate !== item.date) {
        const issue = document.createElement("small");
        issue.textContent = "Crossref 记录的发表日期：" + recordedDate +
          "（可能仅是期次月份，并不能证明首次上线日期）";
        paper.append(issue);
      }
      const authors = (item.authors || []).map(a => a.name).filter(Boolean);
      if (authors.length) {
        const a = document.createElement("small");
        a.textContent = "作者：" + authors.join("、");
        paper.append(a);
      }
      const institutions = [...new Set((item.affiliations || []).filter(Boolean))];
      if (institutions.length) {
        const a = document.createElement("small");
        a.textContent = "作者机构：" + institutions.join("；");
        paper.append(a);
      }
      if (item.abstract) {
        const disclosure = document.createElement("details");
        disclosure.className = "preview-abstract";
        const label = document.createElement("summary");
        label.textContent = "展开英文摘要（" + (item.abstractSource || "公开书目来源") + "）";
        const text = document.createElement("p");
        text.textContent = item.abstract;
        disclosure.append(label, text);
        paper.append(disclosure);
      } else {
        const empty = document.createElement("small");
        empty.textContent = "英文摘要：公开数据源暂未提供";
        paper.append(empty);
      }
      const source = document.createElement("small");
      source.textContent = "核验来源：" + (item.sources || []).join("、");
      paper.append(source);
      if (item.doi) {
        const link = document.createElement("a");
        link.href = "https://doi.org/" + encodeURIComponent(item.doi);
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.textContent = "查看 DOI";
        paper.append(link);
      }
      if (item.pubmedUrl) {
        const pubmed = document.createElement("a");
        pubmed.href = item.pubmedUrl;
        pubmed.target = "_blank";
        pubmed.rel = "noopener noreferrer";
        pubmed.textContent = "查看 PubMed 核验";
        paper.append(pubmed);
      }
      output.append(paper);
    }
    try {
      const data = await request("/api/journal-preview", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Digest-CSRF": csrf },
        body: JSON.stringify({ issn: chosen, days }),
      });
      output.replaceChildren();
      note("ISSN " + data.issn +
        (data.issnAliases?.length > 1 ? "（含 " +
          data.issnAliases.slice(1).join("、") + "）" : "") +
        " · " + data.window.from + " 至 " + data.window.through);

      const metrics = document.createElement("div");
      metrics.className = "preview-metrics";
      for (const [label, key] of [
        ["Crossref 发表日期匹配", "published"],
        ["Crossref 新登记 DOI", "created"],
        ["Crossref 索引更新（含旧文）", "indexed"],
        ["Europe PMC 首次发表", "europePmc"],
        ["PubMed DOI 核验命中", "pubmed"],
      ]) {
        const metric = document.createElement("div");
        metric.className = "preview-metric";
        const heading = document.createElement("span");
        heading.textContent = label;
        const number = document.createElement("strong");
        number.textContent = Number.isInteger(data.counts?.[key]) ?
          String(data.counts[key]) : "—";
        metric.append(heading, number);
        metrics.append(metric);
      }
      output.append(metrics);
      note("从有限数据库样本中筛出 " + data.matchedInSample +
        " 条近期发表记录；" + data.reviewCount +
        " 条新 DOI 仍待核实发表日期；" +
        data.historicalExcluded + " 条历史记录／索引更新已排除。");

      const heading = document.createElement("h4");
      heading.className = "preview-section-title";
      heading.textContent = "近期发表论文样本";
      output.append(heading);
      if (!data.items?.length) {
        note("当前有限样本中没有核实到近期发表论文；不代表整本期刊确实没有新论文。");
      }
      for (const item of data.items || []) addPaper(item);

      if (data.reviewItems?.length) {
        const reviewHeading = document.createElement("h4");
        reviewHeading.className = "preview-section-title";
        reviewHeading.textContent = "近期登记 DOI（发表时间待核实，不计入新论文）";
        output.append(reviewHeading);
        note("这些 DOI 最近登记，但发表月份可能是未来的期次日期。需要出版社或其他数据源确认首次在线日期。");
        for (const item of data.reviewItems) addPaper(item);
      }
      if (data.warnings?.length) {
        note("部分来源未能正常响应：" + data.warnings.join("；") +
          "。当前结果可能缺少相应记录。", "preview-warning");
      }
      note(data.disclaimer, "hint");
    } catch (error) {
      output.replaceChildren();
      note("试检失败：" + error.message, "preview-warning");
    } finally {
      button.disabled = false;
    }
  }
  function showBacklog(info) {
    const root = $("backlog-subscriptions");
    root.replaceChildren();
    const paragraph = $("backlog-explanation");
    if (!info?.available || !Number.isInteger(info.total_unique_pending)) {
      paragraph.textContent = "还没有可读取的扫描统计；请在 GitHub Actions 中先运行一次 scan。";
      return;
    }
    const total = info.total_unique_pending;
    const cap = Math.max(1, Number(model?.settings?.max_records_per_digest) || 60);
    const rounds = Math.ceil(total / cap);
    paragraph.textContent = total + " 条唯一待推送记录；按每封最多 " + cap +
      " 条计算，理论上至少需要 " + rounds + " 批完整容量的邮件。" +
      " 实际批数与各订阅的到期日期、新增量有关。";
    const counts = info.per_subscription_pending || {};
    const ages = info.per_subscription_oldest_days || {};
    const enabled = (model?.subscriptions || []).filter(s => s.enabled)
      .sort((a, b) => (counts[b.id] || 0) - (counts[a.id] || 0));
    if (!enabled.length) {
      const empty = document.createElement("p");
      empty.className = "hint";
      empty.textContent = "目前没有已启用的订阅。";
      root.append(empty);
      return;
    }
    const largest = Math.max(1, ...enabled.map(sub => counts[sub.id] || 0));
    for (const sub of enabled) {
      const entry = document.createElement("div");
      entry.className = "backlog-feed";
      const title = document.createElement("span");
      title.className = "backlog-feed-name";
      title.textContent = sub.name;
      const value = document.createElement("strong");
      const count = counts[sub.id];
      value.textContent = Number.isInteger(count) ? count + " 条" : "待更新";
      const meter = document.createElement("div");
      meter.className = "backlog-meter";
      const fill = document.createElement("div");
      fill.className = "backlog-meter-fill";
      fill.style.width = Number.isInteger(count) ?
        (Math.max(0, count) / largest * 100).toFixed(2) + "%" : "0%";
      meter.append(fill);
      const desc = document.createElement("small");
      const age = ages[sub.id];
      desc.textContent = Number.isInteger(age) ?
        "最久已等待 " + age + " 天" : "等待时间待更新";
      entry.append(title, value, meter, desc);
      root.append(entry);
    }
  }
  async function loadDashboardStatus() {
    try {
      const info = await request("/api/status");
      showBacklog(info);
      $("pending-total").textContent = info.available &&
        Number.isInteger(info.total_unique_pending) ?
        String(info.total_unique_pending) : "—";
      $("pending-oldest").textContent = info.available &&
        Number.isInteger(info.oldest_pending_days) ?
        info.oldest_pending_days + " 天" : "—";
      $("api-requests").textContent = info.available &&
        Number.isInteger(info.api_requests_last_scan) ?
        String(info.api_requests_last_scan) : "—";
      const dual = info.dual_delivery || {};
      const formatDualDate = value => value ?
        new Date(value).toLocaleString("zh-CN", {
          year:"numeric",month:"2-digit",day:"2-digit",
          hour:"2-digit",minute:"2-digit"
        }) : "尚无";
      $("dual-last-delivery").textContent =
        "日报上次完成：" + formatDualDate(dual.last_daily_at) +
        "；周报上次完成：" + formatDualDate(dual.last_weekly_at) +
        "。只有 SMTP 成功后才会写入。";
      const oa = info.openalex || {};
      const keyNames = {
        verified: "已配置并验证", missing: "未配置", invalid: "Key 无效／未激活",
        limited: "已配置但限流", unavailable: "未能验证",
      };
      $("oa-key-status").textContent = info.available ?
        (keyNames[oa.key_status] || "未能验证") : "—";
      const remaining = oa.daily_remaining_usd;
      const budget = oa.daily_budget_usd;
      $("oa-budget").textContent = Number.isFinite(remaining) &&
        Number.isFinite(budget) ?
        "$" + remaining.toFixed(3) + " / $" + budget.toFixed(2) : "待验证";
      $("oa-scan-status").textContent = info.last_scan_status === "complete" ?
        "已完成" : info.last_scan_status === "deferred" ?
        "限流／额度原因暂缓" : "—";
      $("last-scan").textContent = info.available && info.last_scan_at ?
        new Date(info.last_scan_at).toLocaleString("zh-CN", {
          year: "numeric", month: "2-digit", day: "2-digit",
          hour: "2-digit", minute: "2-digit",
        }) : "—";
    } catch {
      showBacklog(null);
      // The optional read-only snapshot must never break subscription editing.
      $("pending-total").textContent = "—";
      $("pending-oldest").textContent = "—";
      $("last-scan").textContent = "—";
      $("api-requests").textContent = "—";
      $("oa-key-status").textContent = "—";
      $("oa-budget").textContent = "—";
      $("oa-scan-status").textContent = "—";
      $("dual-last-delivery").textContent = "双层投递历史尚未获取。";
    }
  }
  async function reload() {
    if (dirty && !window.confirm("尚有未保存的修改。确定舍弃并重新读取 GitHub 配置吗？")) return;
    clearNotice();
    try {
      model = await request("/api/config");
      originalIds = new Set(model.subscriptions.map(x => x.id));
      if (!model.subscriptions.some(s => s.id === selected)) {
        selected = model.subscriptions[0]?.id || "";
      }
      renderList();
      renderEditor();
      clean();
      await loadDashboardStatus();
    } catch (err) {
      notice("无法获取订阅配置：" + err.message, true);
    }
  }
  async function save() {
    $("save").disabled = true;
    clearNotice();
    try {
      const result = await request("/api/config", {
        method: "PUT",
        headers: { "Content-Type": "application/json", "X-Digest-CSRF": csrf },
        body: JSON.stringify({
          sha: model.sha,
          subscriptions: model.subscriptions,
          settings: {
             max_detailed_papers: model.settings.max_detailed_papers,
             max_records_per_digest: model.settings.max_records_per_digest,
             brief_excerpt_chars: model.settings.brief_excerpt_chars,
             scan_interval_hours: model.settings.scan_interval_hours,
             email_delivery: model.settings.email_delivery,
             delivery_strategy: model.settings.delivery_strategy,
             legacy_schedule_mode: model.settings.legacy_schedule_mode,
             legacy_global_delivery: model.settings.legacy_global_delivery,
             dual_delivery: model.settings.dual_delivery,
              editorial_priority: model.settings.editorial_priority,
              scholar_citing_strategy: model.settings.scholar_citing_strategy,
              scholar_citing_lookback_days: model.settings.scholar_citing_lookback_days,
              scholar_recent_citing_targets: model.settings.scholar_recent_citing_targets,
           },
        }),
      });
      model.sha = result.sha;
      clean();
      notice("已安全提交到 GitHub。提交号：" + (result.commit || "").slice(0, 9) +
        "。下一次云端任务会读取新订阅设置。");
      originalIds = new Set(model.subscriptions.map(x => x.id));
      renderEditor();
    } catch (err) {
      if (err.status === 409) {
        notice("保存冲突：GitHub 的订阅文件已被另一处更新。请复制必要修改，再点“重新读取”。系统不会覆盖最新文件。", true);
      } else {
        notice("尚未保存：" + err.message, true);
      }
    } finally { $("save").disabled = false; }
  }
  async function start() {
    try {
      const me = await request("/api/me");
      csrf = me.csrf;
      $("identity").textContent = "GitHub · " + me.login;
      $("logout").hidden = false;
      $("console").hidden = false;
      await reload();
    } catch (err) {
      $("identity").textContent = "未登录";
      $("console").hidden = true;
      $("welcome").hidden = false;
      if (err.status !== 401) notice("控制台尚未准备就绪：" + err.message, true);
    }
  }

  $("editor-form").addEventListener("input", syncEditor);
  $("editor-form").addEventListener("change", syncEditor);
  $("editor-form").addEventListener("submit", e => e.preventDefault());
  $("add").addEventListener("click", () => createSubscription("multi"));
  $("add-scholar-sub").addEventListener("click", () => createSubscription("scholar"));
  $("add-journal-sub").addEventListener("click", () => createSubscription("journal"));
  $("preview-journal").addEventListener("click", previewJournal);
  $("journals").addEventListener("focusout", () => {
    const chosen = $("preview-issn").value;
    const selector = $("preview-issn");
    selector.replaceChildren();
    for (const journal of current()?.journals || []) {
      if (!journal.issn || !journal.name) continue;
      const option = document.createElement("option");
      option.value = journal.issn;
      option.textContent = journal.name + " · " + journal.issn;
      selector.append(option);
    }
    if ([...selector.options].some(o => o.value === chosen)) selector.value = chosen;
  });
  $("add-source").addEventListener("click", () => {
    const sub = current();
    if (!sub) return;
    syncEditor();
    sub.sources = sub.sources || [];
    sub.sources.push({
      id: newSourceId(), name: "", enabled: true, type: "query",
      query: "", journals: [], scholars: [],
      track_citations: true, track_citing_papers: false,
    });
    renderSources();
    changed();
    $("sources").lastElementChild?.querySelector(".source-name")?.focus();
  });
  $("add-scholar").addEventListener("click", () => {
    const sub = current();
    if (!sub) return;
    syncEditor();
    sub.scholars = sub.scholars || [];
    sub.scholars.push({ name: "", openalex_id: "" });
    renderScholars();
    changed();
    $("scholars").lastElementChild?.firstElementChild.focus();
  });
  $("add-journal").addEventListener("click", () => {
    const sub = current();
    if (!sub) return;
    syncEditor();
    sub.journals.push({ name: "", issn: "" });
    renderJournals();
    changed();
    $("journals").lastElementChild?.firstElementChild.focus();
  });
  $("remove").addEventListener("click", () => {
    const sub = current();
    if (!sub || !window.confirm("确定删除订阅「" + sub.name + "」？这不会删除旧报告，但以后不会为它发送新邮件。")) return;
    model.subscriptions = model.subscriptions.filter(s => s.id !== selected);
    selected = model.subscriptions[0]?.id || "";
    renderList();
    renderEditor();
    changed();
  });
  $("save").addEventListener("click", save);
  $("reload").addEventListener("click", reload);
  $("logout").addEventListener("click", async () => {
    await fetch("/auth/logout", { method: "POST", credentials: "same-origin" });
    window.location.reload();
  });
  window.addEventListener("beforeunload", e => {
    if (dirty) { e.preventDefault(); e.returnValue = ""; }
  });
  start();
})();
