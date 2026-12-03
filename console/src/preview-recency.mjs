/** Publication classification for samples; never confuse reindexing with publication. */
export function dateBounds(value) {
  const text = String(value || "");
  if (!/^\d{4}(?:-\d{2})?(?:-\d{2})?$/.test(text)) return null;
  const [year, month, day] = text.split("-").map(Number);
  if (year < 1000 || year > 9999) return null;
  if (month === undefined) return [year + "-01-01", year + "-12-31"];
  if (month < 1 || month > 12) return null;
  const base = year + "-" + String(month).padStart(2, "0");
  const last = new Date(Date.UTC(year, month, 0)).getUTCDate();
  if (!day) return [base + "-01", base + "-" + String(last).padStart(2, "0")];
  if (day < 1 || day > last) return null;
  return [text, text];
}
function overlaps(dateValue, from, through) {
  const interval = dateBounds(dateValue);
  return Boolean(interval && interval[0] <= through && interval[1] >= from);
}
function definitelyOld(value, from) {
  const interval = dateBounds(value);
  return Boolean(interval && interval[1] < from);
}
function exactRecent(value, from, through) {
  return String(value || "").length === 10 && overlaps(value, from, through);
}
/** Return new / review / historical. Review is NOT verified newly published. */
export function classifyPreviewRecord(paper, from, through) {
  const first = String(paper.firstPublication || "");
  const online = String(paper.publishedOnline || "");
  const issue = String(paper.publishedIssue || "");
  const created = String(paper.created || "");
  if (exactRecent(first, from, through)) {
    return { category: "new", date: first, basis: "Europe PMC 首次发表日期" };
  }
  if (definitelyOld(first, from)) {
    return { category: "historical", date: first, basis: "历史论文的数据库更新" };
  }
  if (exactRecent(online, from, through)) {
    return { category: "new", date: online, basis: "Crossref 在线发表日期" };
  }
  if (definitelyOld(online, from)) {
    return { category: "historical", date: online, basis: "历史在线发表论文" };
  }
  if (!online && exactRecent(issue, from, through)) {
    return { category: "new", date: issue, basis: "Crossref 出版日期（首次在线日期未核实）" };
  }
  if (!online && definitelyOld(issue, from)) {
    return { category: "historical", date: issue, basis: "历史出版论文" };
  }
  if (exactRecent(created, from, through) && (
    !online || overlaps(online, from, through) ||
    (dateBounds(online) && dateBounds(online)[0] > through)
  )) {
    return { category: "review", date: created, basis: "新登记 DOI；首次在线发表日期未核实" };
  }
  if (issue && overlaps(issue, from, through) && issue.length < 10) {
    return { category: "review", date: issue, basis: "出版日期只有月份或年份" };
  }
  return { category: "historical", date: online || issue || first || "",
    basis: "仅索引更新或未核实的新发表日期" };
}
