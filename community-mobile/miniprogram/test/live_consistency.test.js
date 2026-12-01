const test = require("node:test");
const assert = require("node:assert/strict");
const demo = require("../fixtures/demo.json");

const base = process.env.COMMUNITY_ORIGIN || "http://127.0.0.1:8000";

test("live home, floor and problem match the shared fixture", { skip: !process.env.COMMUNITY_LIVE }, async () => {
  const home = await (await fetch(`${base}/api/v1/home`)).json();
  assert.deepEqual(home.topTopics.map((item) => item.id), demo.topTopicIds);
  const floor = await (await fetch(`${base}/api/v1/discussions/102?postNumber=3`)).json();
  assert.equal(floor.targetPostNumber, demo.floor.postNumber);
  assert.equal(floor.targetState, "visible");
  const problem = await (await fetch(`${base}/api/v1/problems/Q-A`)).json();
  assert.equal(problem.problemUid, demo.problemQA.problemUid);
  assert.equal(problem.overallStatus, demo.problemQA.overallStatus);
  const source = await (await fetch(`${base}/api/v1/sources/source-01`)).json();
  assert.equal(source.problemUid, problem.problemUid);
  assert.equal(source.id, demo.floor.sourceId);
  const login = await (await fetch(`${base}/api/v1/auth/login`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ email: "lin.an@campus.example", password: "fixture-password" })
  })).json();
  assert.equal(login.user.forumUserId, "user-a");
  assert.equal(login.user.handle, "lin-an");
});
