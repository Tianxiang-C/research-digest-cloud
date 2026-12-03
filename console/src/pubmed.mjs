/** PubMed E-utilities: DOI-exact, bounded bibliographic enrichment.
 * Uses ESearch + EFetch, never a scraped publisher page. Only explicit
 * electronic/ahead-of-print dates are evidence of first publication.
 */
function plain(xml) {
  return String(xml || "").replace(/<[^>]*>/g, " ")
    .replace(/&#(?:x([0-9a-f]+)|([0-9]+));/gi, (_, hex, dec) => {
      const n = parseInt(hex || dec, hex ? 16 : 10);
      return n > 0 && n <= 0x10ffff && !(n >= 0xd800 && n <= 0xdfff) ?
        String.fromCodePoint(n) : "";
    })
    .replace(/&(?:amp|lt|gt|quot|apos);/g, entity =>
      ({ "&amp;": "&", "&lt;": "<", "&gt;": ">", "&quot;": '"', "&apos;": "'" })[entity])
    .replace(/\s+/g, " ").trim();
}
function segment(source, tag) {
  const match = new RegExp("<" + tag + "\\b[^>]*>([\\s\\S]*?)<\\/" + tag + ">", "i").exec(source);
  return match ? match[1] : "";
}
function field(source, tag) { return plain(segment(source, tag)); }
function isoDate(source) {
  const y = field(source, "Year"), m = field(source, "Month"), d = field(source, "Day");
  if (!/^\d{4}$/.test(y) || !/^\d{1,2}$/.test(m) || !/^\d{1,2}$/.test(d)) return "";
  const date = [y, m.padStart(2, "0"), d.padStart(2, "0")].join("-");
  const millis = Date.parse(date + "T00:00:00Z");
  return Number.isFinite(millis) && new Date(millis).toISOString().slice(0, 10) === date ? date : "";
}
function onlineDate(article) {
  for (const match of article.matchAll(/<ArticleDate\b([^>]*)>([\s\S]*?)<\/ArticleDate>/gi)) {
    if (/DateType\s*=\s*["']Electronic["']/i.test(match[1])) {
      const found = isoDate(match[2]);
      if (found) return found;
    }
  }
  for (const status of ["aheadofprint", "epublish"]) {
    for (const match of article.matchAll(/<PubMedPubDate\b([^>]*)>([\s\S]*?)<\/PubMedPubDate>/gi)) {
      if (new RegExp('PubStatus\\s*=\\s*["\\x27]' + status + '["\\x27]', "i").test(match[1])) {
        const found = isoDate(match[2]);
        if (found) return found;
      }
    }
  }
  return "";
}
export function parsePubmedXml(xml) {
  const result = new Map();
  for (const match of String(xml || "").matchAll(/<PubmedArticle\b[^>]*>([\s\S]*?)<\/PubmedArticle>/gi)) {
    const article = match[1], ids = segment(article, "ArticleIdList");
    let doi = "";
    for (const id of ids.matchAll(/<ArticleId\b([^>]*)>([\s\S]*?)<\/ArticleId>/gi)) {
      if (/\bIdType\s*=\s*["']doi["']/i.test(id[1])) {
        doi = plain(id[2]).toLowerCase().replace(/^https?:\/\/(?:dx\.)?doi\.org\//, "");
        break;
      }
    }
    if (!/^10\.\d{4,9}\/\S+$/i.test(doi)) continue;
    const authors = [], affiliations = [];
    for (const author of segment(segment(article, "MedlineCitation"), "AuthorList")
      .matchAll(/<Author\b[^>]*>([\s\S]*?)<\/Author>/gi)) {
      const name = [field(author[1], "ForeName"), field(author[1], "LastName")]
        .filter(Boolean).join(" ") || field(author[1], "CollectiveName");
      if (!name) continue;
      const institutions = [...author[1].matchAll(/<Affiliation\b[^>]*>([\s\S]*?)<\/Affiliation>/gi)]
        .map(x => plain(x[1])).filter(Boolean);
      for (const inst of institutions) if (!affiliations.includes(inst)) affiliations.push(inst);
      authors.push({ name, affiliations: institutions });
    }
    const abstract = segment(segment(article, "Article"), "Abstract");
    const paragraphs = [...abstract.matchAll(/<AbstractText\b([^>]*)>([\s\S]*?)<\/AbstractText>/gi)]
      .map(x => plain(x[2])).filter(Boolean);
    const pmid = field(segment(article, "MedlineCitation"), "PMID");
    result.set(doi, {
      doi, firstPublication: onlineDate(article), authors, affiliations,
      abstract: paragraphs.join(" ").slice(0, 8000),
      abstractSource: paragraphs.length ? "PubMed" : "",
      pmid: /^\d+$/.test(pmid) ? pmid : "",
      pubmedUrl: /^\d+$/.test(pmid) ? "https://pubmed.ncbi.nlm.nih.gov/" + pmid + "/" : "",
    });
  }
  return result;
}
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
/** At most 24 DOIs per preview; grouped to keep request sizes small. */
export async function lookupPubmed(dois, getJson, getText, pause = delay) {
  const wanted = [...new Set(dois.map(x => String(x || "").toLowerCase()))]
    .filter(x => /^10\.\d{4,9}\/\S+$/.test(x)).slice(0, 24);
  const found = new Map(), errors = [];
  for (let i = 0; i < wanted.length; i += 12) {
    const batch = wanted.slice(i, i + 12);
    const search = new URLSearchParams({
      db: "pubmed", term: batch.map(x => '"' + x.replace(/"/g, "") + '"[DOI]').join(" OR "),
      retmode: "json", retmax: "50", tool: "PersonalResearchDigest",
    });
    try {
      const result = await getJson("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?" + search);
      const ids = (result?.esearchresult?.idlist || []).filter(x => /^\d+$/.test(String(x))).slice(0, 50);
      if (!ids.length) continue;
      await pause(360);
      const params = new URLSearchParams({ db: "pubmed", id: ids.join(","),
        retmode: "xml", tool: "PersonalResearchDigest" });
      const xml = await getText("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?" + params);
      for (const [doi, paper] of parsePubmedXml(xml)) {
        if (batch.includes(doi)) found.set(doi, paper);
      }
    } catch (err) {
      errors.push(String(err?.message || "PubMed 请求失败").slice(0, 100));
    }
    if (i + 12 < wanted.length) await pause(360);
  }
  return { found, errors, checked: wanted.length };
}
