const test = require("node:test");
const assert = require("node:assert/strict");
const { demo, floorRoute, canApplyPage, mergeById, topTopicIds, findFloor } = require("../utils/logic");

test("T01 floor route and problem stay on the shared ids", () => {
  assert.equal(floorRoute(102, 3), "/pages/discussion/detail?topicId=102&postNumber=3");
  assert.equal(demo.routes.wechat, "pages/discussion/detail?topicId=102&postNumber=3");
  assert.equal(demo.floor.problemUid, "Q-A");
  assert.equal(findFloor(102, 3).postNumber, 3);
  assert.equal(demo.problemQA.overallStatus, "pending_verification");
  assert.equal(demo.problemQA.events[0].occurredOn, "2024");
});

test("top ten order matches the website fixture", () => {
  assert.deepEqual(topTopicIds(), [102, 101, 103, 104, 105, 106, 107, 108, 109, 110]);
});

test("stale page and duplicate ids are discarded", () => {
  const current = { accountGeneration: 1, queryEpoch: 2, nextCursor: null, reachedEnd: false };
  assert.equal(canApplyPage({ accountGeneration: 1, queryEpoch: 1, cursor: null }, current), false);
  assert.equal(canApplyPage({ accountGeneration: 0, queryEpoch: 2, cursor: null }, current), false);
  assert.equal(canApplyPage({ accountGeneration: 1, queryEpoch: 2, cursor: null }, { ...current, reachedEnd: true }), false);
  assert.equal(canApplyPage({ accountGeneration: 1, queryEpoch: 2, cursor: null }, current), true);
  assert.deepEqual(mergeById([{ id: 101 }, { id: 102, title: "旧" }], [{ id: 102, title: "新" }, { id: 103 }]), [
    { id: 101 },
    { id: 102, title: "新" },
    { id: 103 }
  ]);
});

test("private sentinels are absent", () => {
  const text = JSON.stringify(demo);
  assert.equal(text.includes("PRIVATE-FIXTURE-ONLY"), false);
  assert.equal(text.includes("HIDDEN-TITLE-113"), false);
});
