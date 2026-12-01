#!/usr/bin/env node
/** 对照网站公开接口与 contracts 夹具：同一热帖序、102#3、Q-A、搜索「数论」。 */
import { readFileSync } from "node:fs";
import { resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const origin = process.env.COMMUNITY_ORIGIN || "http://127.0.0.1:8000";
const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const demo = JSON.parse(readFileSync(resolve(root, "contracts/v1/demo.json"), "utf8"));

async function get(path) {
  const res = await fetch(`${origin}${path}`);
  if (!res.ok) throw new Error(`${path} -> ${res.status}`);
  return res.json();
}

const home = await get("/api/v1/home");
const liveIds = (home.topTopics || []).map((item) => item.id);
const fixtureIds = demo.topTopicIds;
if (JSON.stringify(liveIds.slice(0, 10)) !== JSON.stringify(fixtureIds)) {
  console.error("top topics diverge", { liveIds, fixtureIds });
  process.exit(1);
}

const floor = await get("/api/v1/discussions/102?postNumber=3");
const third = (floor.posts || []).find((post) => post.postNumber === 3);
if (!third || !String(third.sourceMarkdown || "").includes("仍需紧性假设")) {
  console.error("floor 102#3 missing expected text");
  process.exit(1);
}

const problem = await get("/api/v1/problems/Q-A");
if (problem.problemUid !== "Q-A" || problem.overallStatus !== "pending_verification") {
  console.error("problem Q-A mismatch", problem.problemUid, problem.overallStatus);
  process.exit(1);
}

const source = await get("/api/v1/sources/source-01");
if (source.id !== demo.floor.sourceId || source.problemUid !== problem.problemUid) {
  console.error("source/problem ids diverge", { source, problemUid: problem.problemUid });
  process.exit(1);
}

const search = await get("/api/v1/search?q=" + encodeURIComponent("数论"));
if (!search.items?.[0] || search.items[0].id !== "Q-A") {
  console.error("search 数论 first hit is not Q-A", search.items?.[0]);
  process.exit(1);
}

console.log(
  JSON.stringify(
    {
      origin,
      topTopicIds: liveIds,
      floor: { topicId: 102, postNumber: 3, likeCount: third.likeCount ?? 0 },
      problem: { uid: "Q-A", status: problem.overallStatus },
      source: { id: source.id, problemUid: source.problemUid },
      searchFirst: search.items[0].id,
      ok: true
    },
    null,
    2
  )
);
