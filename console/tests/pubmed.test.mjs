import test from "node:test";
import assert from "node:assert/strict";
import { parsePubmedXml, lookupPubmed } from "../src/pubmed.mjs";

const records = [
  ["10.1016/j.bodyim.2026.102224", "43057148", "2026", "11", "19", "Yuko", "Yamamiya"],
  ["10.1016/j.bodyim.2026.102220", "43044386", "2026", "11", "17", "Zhiqi", "Yi"],
  ["10.1016/j.bodyim.2026.102221", "43038738", "2026", "11", "16", "Jasmine", "Fardouly"],
];
function article(doi, pmid, year, month, day, first, last) {
  return '<PubmedArticle><MedlineCitation><PMID>' + pmid +
    '</PMID><Article><Abstract><AbstractText>Original public abstract &amp; results</AbstractText></Abstract>' +
    '<AuthorList><Author><ForeName>' + first + '</ForeName><LastName>' + last +
    '</LastName><AffiliationInfo><Affiliation>University of Psychology</Affiliation></AffiliationInfo>' +
    '</Author></AuthorList><ArticleDate DateType="Electronic"><Year>' + year +
    '</Year><Month>' + month + '</Month><Day>' + day + '</Day></ArticleDate>' +
    '</Article></MedlineCitation><PubmedData><ArticleIdList><ArticleId IdType="doi">' + doi +
    '</ArticleId></ArticleIdList></PubmedData></PubmedArticle>';
}
const xml = '<PubmedArticleSet>' + records.map(r => article(...r)).join("") +
  article("10.1016/j.bodyim.2023.04.007", "30000000", "2023", "09", "01", "Old", "Paper") +
  '</PubmedArticleSet>';

test("PubMed EFetch parser confirms three Body Image dates with author, institution and abstract", () => {
  const found = parsePubmedXml(xml);
  assert.equal(found.size, 4);
  for (const [doi, pmid, y, m, d, first, last] of records) {
    const paper = found.get(doi);
    assert.equal(paper.firstPublication, y + "-" + m + "-" + d);
    assert.equal(paper.authors[0].name, first + " " + last);
    assert.deepEqual(paper.affiliations, ["University of Psychology"]);
    assert.equal(paper.abstract, "Original public abstract & results");
    assert.equal(paper.pubmedUrl, "https://pubmed.ncbi.nlm.nih.gov/" + pmid + "/");
  }
  assert.equal(found.get("10.1016/j.bodyim.2023.04.007").firstPublication, "2023-09-01");
});

test("PubMed DOI lookup accepts only exact requested DOIs", async () => {
  const pauses = [];
  const result = await lookupPubmed([records[0][0], records[1][0]],
    async url => {
      assert.match(url, /esearch.fcgi/);
      return { esearchresult: { idlist: ["43057148", "43044386", "30000000"] } };
    },
    async url => { assert.match(url, /efetch.fcgi/); return xml; },
    async millis => pauses.push(millis));
  assert.deepEqual([...result.found.keys()].sort(), [records[0][0], records[1][0]].sort());
  assert.deepEqual(pauses, [360]);
  assert.equal(result.checked, 2);
});
