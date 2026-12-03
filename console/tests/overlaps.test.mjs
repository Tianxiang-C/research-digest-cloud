import test from "node:test";
import assert from "node:assert/strict";
import { monitoredTargets, subscriptionScope, findSubscriptionOverlaps,
  normalAuthorId } from "../public/overlaps.mjs";

const sub = (id, mode, more = {}) => ({
  id, name:id, enabled:true, mode, ...more,
});

test("one scholar subscription can hold multiple scholars without false overlap", () => {
  const grouped = sub("people", "scholar", {scholars: [
    {name:"Jinbo",openalex_id:"A5065195263"},
    {name:"Jake Linardon",openalex_id:"A5006302480"},
  ]});
  const scope = subscriptionScope(grouped);
  assert.equal(scope.countText, "2 位学者");
  assert.match(scope.detail, /Jinbo、Jake Linardon/);
  assert.deepEqual(findSubscriptionOverlaps([grouped], grouped.id), []);
});

test("same author ID in separate and multi-source subscriptions is warned, even with URL format", () => {
  const grouped = sub("people", "scholar", {scholars: [
    {name:"Jinbo",openalex_id:"A5065195263"},
  ]});
  const individual = sub("solo", "scholar", {scholars: [
    {name:"Jinbo",openalex_id:"https://openalex.org/A5065195263/"},
  ]});
  const multi = sub("methods", "multi", {sources: [{
    id:"scholars",name:"Method authors",enabled:true,type:"scholar",
    scholars:[{name:"Jinbo",openalex_id:"a5065195263"}],
  }]});
  const overlaps = findSubscriptionOverlaps([grouped, individual, multi], "people");
  assert.equal(overlaps.length, 1);
  assert.equal(overlaps[0].kind, "scholar");
  assert.equal(overlaps[0].matches.length, 2);
  assert.deepEqual(overlaps[0].matches.map(x => x.ownerId), ["solo", "methods"]);
  assert.equal(normalAuthorId("https://openalex.org/A5065195263/"), "A5065195263");
});

test("identical ISSN gives advisory overlap; journal keyword filtering is not silently merged", () => {
  const full = sub("full", "journal", {journals: [
    {name:"Body Image",issn:"1740-1445"},
  ]});
  const filtered = sub("filtered", "both", {
    journals:[{name:"Body Image",issn:"1740-1445"}],
    query:"body image",
  });
  const overlap = findSubscriptionOverlaps([full, filtered], "full");
  assert.equal(overlap.length, 1);
  assert.equal(overlap[0].matches[0].filtered, true);
  assert.equal(subscriptionScope(full).countText, "1 本期刊");
});

test("same full-universe query detected, distinct Boolean query not treated as equivalent", () => {
  const a = sub("a", "query", {query:'"body image"  AND "eating disorder"'});
  const b = sub("b", "multi", {sources: [
    {id:"q",type:"query",name:"Research query",enabled:true,
      query:'"BODY IMAGE" AND   "EATING DISORDER"'},
  ]});
  const c = sub("c", "query", {query:'"body image" OR "eating disorder"'});
  const d = sub("d", "both", {query:'"body image"  AND "eating disorder"',
    journals:[{name:"Body Image",issn:"1740-1445"}]});
  const overlaps = findSubscriptionOverlaps([a,b,c,d],"a");
  assert.equal(overlaps.length, 1);
  assert.deepEqual(overlaps[0].matches.map(x => x.ownerId), ["b"]);
});

test("within one multi-source subscription duplicate targets are warned and disabled sources remain labeled", () => {
  const multi = sub("merged", "multi", {sources: [
    {id:"one",name:"Journal 1",type:"journal",enabled:true,
      journals:[{name:"Body Image",issn:"1740-1445"}]},
    {id:"two",name:"Journal 2",type:"journal",enabled:false,
      journals:[{name:"Body Image",issn:"1740-1445"}]},
  ]});
  assert.equal(subscriptionScope(multi).countText,"1/2 个来源");
  assert.equal(monitoredTargets(multi)[1].active,false);
  const overlaps = findSubscriptionOverlaps([multi], "merged");
  assert.equal(overlaps.length,1);
  assert.equal(overlaps[0].matches[0].ownerId,"merged");
});

test("irrelevant hidden fields never create false overlaps", () => {
  const a = sub("a", "query", {
    query:"body image", scholars:[{name:"A",openalex_id:"A5023888391"}],
  });
  const b = sub("b", "scholar", {
    scholars:[{name:"A",openalex_id:"A5023888391"}],
  });
  assert.deepEqual(findSubscriptionOverlaps([a,b],"a"), []);
});
