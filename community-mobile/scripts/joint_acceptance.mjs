#!/usr/bin/env node
/** Run Mini Program and Flutter API clients against one isolated synthetic site. */
import assert from "node:assert/strict";
import { execFileSync, spawn, spawnSync } from "node:child_process";
import { createRequire } from "node:module";
import { readFileSync, rmSync } from "node:fs";
import net from "node:net";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const { callApi, createSession, loginSession, proofBody } = require("../miniprogram/utils/client.js");
const { discussionView, problemView } = require("../miniprogram/utils/read_model.js");
const here = path.dirname(fileURLToPath(import.meta.url));
const mobileRoot = path.resolve(here, "..");
const projectRoot = path.resolve(mobileRoot, "..");
const webRoot = path.join(projectRoot, "community-web");
const appRoot = path.join(mobileRoot, "app");
const demo = JSON.parse(readFileSync(path.join(mobileRoot, "contracts/v1/demo.json"), "utf8"));
const miniTitle = "小程序跨端验收证明";
const appTitle = "Flutter 跨端验收证明";
const database = path.join(os.tmpdir(), `community-joint-${process.pid}-${Date.now()}.sqlite`);
let server;
let serverLog = "";

async function freePort() {
  const socket = net.createServer();
  await new Promise((resolve, reject) => {
    socket.once("error", reject);
    socket.listen(0, "127.0.0.1", resolve);
  });
  const { port } = socket.address();
  await new Promise((resolve, reject) => socket.close((error) => error ? reject(error) : resolve()));
  return port;
}

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function waitForServer(origin) {
  for (let attempt = 0; attempt < 80; attempt += 1) {
    if (server.exitCode !== null) throw new Error("uvicorn exited before health check passed");
    try {
      const response = await fetch(`${origin}/health/live`);
      if (response.ok && (await response.json()).status === "live") return;
    } catch {
      // The isolated site is still starting.
    }
    await wait(250);
  }
  throw new Error(`isolated site did not start\n${serverLog.slice(-3000)}`);
}

async function request(origin, session, requestData) {
  const result = await callApi(fetch, origin, {
    ...requestData,
    token: session?.token,
  });
  assert.equal(result.ok, true, `${requestData.method || "GET"} ${requestData.path}: ${JSON.stringify(result.body)}`);
  return result.body;
}

async function getPage(origin, pathName, cookie) {
  const response = await fetch(`${origin}${pathName}`, {
    headers: cookie ? { Cookie: cookie } : {},
  });
  assert.equal(response.status, 200, `GET ${pathName} -> ${response.status}`);
  return response.text();
}

async function loginWebsite(origin, email = "lin.an@campus.example") {
  const response = await fetch(`${origin}/login`, {
    method: "POST",
    headers: { "content-type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      email,
      password: "fixture-password",
      next: "/account",
    }),
    redirect: "manual",
  });
  assert.equal(response.status, 303);
  const cookie = response.headers.get("set-cookie")?.split(";", 1)[0];
  assert.ok(cookie?.startsWith("session="), "website login did not set its session cookie");
  return cookie;
}

async function loginMini(origin) {
  const body = await request(origin, null, {
    method: "POST",
    path: "/api/v1/auth/login",
    json: { email: "lin.an@campus.example", password: "fixture-password" },
  });
  const session = loginSession(createSession(), body);
  assert.equal(session.user.forumUserId, "user-a");
  return session;
}

async function stopServer() {
  if (server?.pid && server.exitCode === null) {
    if (process.platform === "win32") {
      try {
        execFileSync("taskkill", ["/PID", String(server.pid), "/T", "/F"], { stdio: "ignore" });
      } catch {
        server.kill();
      }
    } else {
      server.kill("SIGTERM");
    }
    await Promise.race([
      new Promise((resolve) => server.once("exit", resolve)),
      wait(2000),
    ]);
  }
  for (const suffix of ["", "-wal", "-shm"]) {
    const file = `${database}${suffix}`;
    for (let attempt = 0; attempt < 12; attempt += 1) {
      try {
        rmSync(file, { force: true });
        break;
      } catch {
        await wait(100);
      }
    }
  }
}

async function main() {
  const port = await freePort();
  const origin = `http://127.0.0.1:${port}`;
  server = spawn(
    "uv",
    ["run", "uvicorn", "site_app.main:app", "--host", "127.0.0.1", "--port", String(port)],
    {
      cwd: webRoot,
      env: {
        ...process.env,
        SITE_ENV: "test",
        DEMO_FIXTURES: "1",
        COMMUNITY_DB: database,
        SESSION_SECRET: "joint-acceptance-test-session",
        PUBLIC_ORIGIN: origin,
      },
      stdio: ["ignore", "pipe", "pipe"],
    },
  );
  server.stdout.on("data", (data) => { serverLog += data.toString(); });
  server.stderr.on("data", (data) => { serverLog += data.toString(); });
  await waitForServer(origin);

  const webCookie = await loginWebsite(origin);
  const webMeResponse = await fetch(`${origin}/api/v1/me`, { headers: { Cookie: webCookie } });
  assert.equal(webMeResponse.status, 200);
  const webMe = await webMeResponse.json();
  assert.equal(webMe.forumUserId, "user-a");
  const webHome = await getPage(origin, "/", null);
  assert.ok(webHome.includes("学院简讯：数论讨论进入第三楼"));
  assert.equal((webHome.match(/class="hot-title"/g) || []).length, 10);
  assert.match(webHome, /class="hot-title" href="\/discussions\/102"/);
  const webFloor = await getPage(origin, "/discussions/102?postNumber=3", null);
  assert.ok(webFloor.includes('id="post-3"'));
  assert.ok(webFloor.includes("仍需紧性假设"));
  const webProblem = await getPage(origin, "/problems/Q-A", null);
  assert.ok(webProblem.includes('href="/sources/source-01?fromProblem=Q-A"'));
  assert.ok(webProblem.includes('href="/discussions/102?postNumber=3#post-3"'));
  const webSource = await getPage(origin, "/sources/source-01", null);
  assert.ok(webSource.includes('href="/problems/Q-A"'));
  assert.ok(webSource.includes('href="/discussions/102?postNumber=3#post-3"'));
  const webFloorFour = await getPage(origin, '/discussions/102?postNumber=4', null);
  assert.ok(webFloorFour.includes('href="/problems/Q-A?topicId=102&amp;postNumber=4"'));
  const webProblemFour = await getPage(origin, '/problems/Q-A?topicId=102&postNumber=4', null);
  assert.ok(webProblemFour.includes('href="/sources/source-02?fromProblem=Q-A&amp;topicId=102&amp;postNumber=4"'));
  const webEvidence = await getPage(origin, '/sources/source-02?fromProblem=Q-A&topicId=102&postNumber=4', null);
  assert.ok(webEvidence.includes('href="/discussions/102?postNumber=4#post-4"'));

  const mini = await loginMini(origin);
  const likedByMini = await request(origin, mini, { method: 'POST', path: '/api/v1/discussions/102/posts/3/like', json: { desired: true } });
  assert.deepEqual(likedByMini, { liked: true, likeCount: 1 });
  const myLiked = await request(origin, mini, { path: '/api/v1/me/discussions/102/likes' });
  assert.deepEqual(myLiked, { topicId: 102, likedPostNumbers: [3] });
  assert.ok((await getPage(origin, '/discussions/102?postNumber=3', webCookie)).includes('你已赞同这一楼'));
  const loginAs = async (email) => loginSession(createSession(), await request(origin, null, {
    method: 'POST', path: '/api/v1/auth/login', json: { email, password: 'fixture-password' },
  }));
  const subject = await loginAs('qiao.bei@outside.example');
  const decider = await loginAs('s1@campus.example');
  const reviewer = await loginAs('s2@campus.example');
  const reported = await request(origin, mini, { method: 'POST', path: '/api/v1/reports',
    json: { topicId: 102, postNumber: 2, ruleCode: 'abuse', note: '联合验收合成举报', intentId: 'joint-adjust-report' } });
  const decision = await request(origin, decider, { method: 'POST', path: '/api/v1/staff/decisions',
    json: { reportId: reported.reportId, action: 'uphold', pointsDelta: -3, reason: '合成原扣分',
      expectedVersion: 1, intentId: 'joint-adjust-decision' } });
  const appeal = await request(origin, subject, { method: 'POST', path: '/api/v1/me/appeals',
    json: { decisionId: decision.decisionId, reason: '联合验收合成申诉' } });
  assert.equal(appeal.duplicate, false);
  const duplicateAppeal = await request(origin, subject, { method: 'POST', path: '/api/v1/me/appeals',
    json: { decisionId: decision.decisionId, reason: '未另行提交的合成理由' } });
  assert.equal(duplicateAppeal.duplicate, true);
  assert.equal(duplicateAppeal.appealId, appeal.appealId);
  await request(origin, reviewer, { method: 'POST', path: `/api/v1/staff/appeals/${appeal.appealId}/decisions`,
    json: { outcome: 'adjust', adjustedPointsDelta: -1, reason: '联合验收合成复核',
      expectedVersion: 1, intentId: 'joint-adjust-review' } });
  const subjectReputation = await request(origin, subject, { path: '/api/v1/me/reputation' });
  const adjustment = subjectReputation.entries.find((entry) => entry.decisionId === decision.decisionId);
  assert.equal(adjustment.effectivePointsDelta, -1);
  assert.equal(adjustment.pointsDelta, -3);
  const subjectCookie = await loginWebsite(origin, 'qiao.bei@outside.example');
  assert.ok((await getPage(origin, '/account/reputation', subjectCookie)).includes('复核后本条分值：-1'));
  const imageResponse = await fetch(`${origin}/api/v1/me/attachment-drafts/joint-image-upload-01`, {
    method: 'POST', headers: { Authorization: `Bearer ${mini.token}`, 'Content-Type': 'image/png' },
    body: readFileSync(path.join(webRoot, 'site_app/demo_attachments/synthetic-plot.png')),
  });
  assert.equal(imageResponse.status, 200);
  const imageId = (await imageResponse.json()).attachmentId;
  const imageReply = await request(origin, mini, { method: 'POST', path: '/api/v1/discussions/102/replies',
    json: { sourceMarkdown: '跨端合成图片回复', intentId: 'joint-image-reply-01', attachmentIds: [imageId] } });
  const imageDiscussion = await request(origin, null, { path: '/api/v1/discussions/102' });
  const imageFloor = discussionView(imageDiscussion).posts.find((post) => post.postNumber === imageReply.postNumber);
  assert.deepEqual(imageFloor.attachments.map((item) => item.id), [imageId]);
  assert.ok((await getPage(origin, '/discussions/102', null)).includes(`/api/v1/attachments/${imageId}/content`));
  const home = await request(origin, null, { path: "/api/v1/home" });
  assert.deepEqual(home.topTopics.slice(0, 10).map((item) => item.id), demo.topTopicIds);
  const floor = await request(origin, null, { path: "/api/v1/discussions/102?postNumber=3" });
  assert.equal(floor.targetPostNumber, 3);
  assert.equal(floor.targetState, "visible");
  const floorThree = floor.posts.find((post) => post.postNumber === 3);
  assert.ok(floorThree.sourceMarkdown.includes("仍需紧性假设"));
  const structuredCode = floorThree.blocks.find((block) => block.type === 'code');
  const structuredMath = floorThree.blocks.find((block) => block.type === 'formula' && block.text.includes('pmatrix'));
  const miniFloor = discussionView(floor).posts.find((post) => post.postNumber === 3);
  const attachmentIds = miniFloor.attachments.map((item) => item.id);
  assert.deepEqual(attachmentIds, ['demo-image-1', 'demo-pdf-1']);
  for (const item of miniFloor.attachments) assert.ok(webFloor.includes(item.contentPath));
  assert.equal(miniFloor.contentBlocks.find((block) => block.type === 'code').text, structuredCode.text);
  assert.ok(miniFloor.contentBlocks.some((block) => block.type === 'formula' && block.text === structuredMath.text && block.nodes));
  assert.ok(webFloor.includes('class="code-block"') && webFloor.includes('pmatrix'));
  const problem = await request(origin, null, { path: "/api/v1/problems/Q-A" });
  assert.equal(problem.problemUid, "Q-A");
  assert.equal(problem.overallStatus, "pending_verification");
  const source = await request(origin, null, { path: "/api/v1/sources/source-01" });
  assert.equal(source.id, demo.floor.sourceId);
  assert.equal(source.problemUid, problem.problemUid);

  const staffLogin = await request(origin, null, {
    method: "POST", path: "/api/v1/auth/login",
    json: { email: "r@campus.example", password: "fixture-password" },
  });
  const staff = loginSession(createSession(), staffLogin);
  const newLink = await request(origin, staff, { method: "POST", path: "/api/v1/staff/problems/Q-A/discussion-links",
    json: { topicId: 101, postNumber: 1 } });
  assert.equal(newLink.created, true);
  const linkedProblem = await request(origin, null, { path: "/api/v1/problems/Q-A" });
  assert.deepEqual(linkedProblem.discussions.map((item) => [item.topicId, item.postNumber]), [[101, 1], [102, 3]]);
  const miniLinked = problemView(linkedProblem);
  assert.equal(miniLinked.floorTopic, 101);
  assert.deepEqual(miniLinked.otherDiscussions.map((item) => [item.topicId, item.postNumber]), [[102, 3]]);
  const webLinked = await getPage(origin, "/problems/Q-A", null);
  assert.ok(webLinked.includes('href="/discussions/101?postNumber=1#post-1"'));
  assert.ok(webLinked.includes('href="/discussions/102?postNumber=3#post-3"'));
  assert.equal(linkedProblem.overallStatus, "pending_verification");
  const withdrawnLink = await request(origin, staff, { method: "POST",
    path: "/api/v1/staff/problems/Q-A/discussion-links/101/actions",
    json: { action: "withdraw", reason: "联合验收合成撤回", expectedVersion: 1, intentId: "joint-link-withdraw" } });
  assert.equal(withdrawnLink.state, "withdrawn");
  const hiddenProblem = await request(origin, null, { path: "/api/v1/problems/Q-A" });
  assert.deepEqual(hiddenProblem.discussions.map((item) => [item.topicId, item.postNumber]), [[102, 3]]);
  assert.equal(problemView(hiddenProblem).floorTopic, 102);
  assert.ok(!(await getPage(origin, "/problems/Q-A", null)).includes('href="/discussions/101?postNumber=1#post-1"'));
  assert.ok(!(await request(origin, null, { path: "/api/v1/discussions/101" })).problemUids.includes("Q-A"));
  const restoredLink = await request(origin, staff, { method: "POST",
    path: "/api/v1/staff/problems/Q-A/discussion-links/101/actions",
    json: { action: "restore", reason: "联合验收合成恢复", expectedVersion: 2, intentId: "joint-link-restore" } });
  assert.equal(restoredLink.state, "visible");
  assert.deepEqual((await request(origin, null, { path: "/api/v1/problems/Q-A" })).discussions
    .map((item) => [item.topicId, item.postNumber]), [[101, 1], [102, 3]]);

  const miniProof = proofBody({
    communityId: "number-theory",
    title: miniTitle,
    sourceMarkdown: "联合验收合成证明：由小程序 API 客户端创建。",
    problemUid: "Q-A",
    topicKind: "proof_attempt",
    intentId: "joint-mini-proof-01",
  });
  const miniStatusBefore = await request(origin, mini, {
    path: "/api/v1/me/submissions/topic/joint-mini-proof-01",
  });
  assert.deepEqual(miniStatusBefore, { found: false });
  const miniPost = await request(origin, mini, {
    method: "POST",
    path: "/api/v1/discussions",
    json: miniProof,
  });
  assert.equal(miniPost.state, "pending");
  assert.equal(miniPost.topicKind, "proof_attempt");
  const miniStatus = await request(origin, mini, {
    path: "/api/v1/me/submissions/topic/joint-mini-proof-01",
  });
  assert.equal(miniStatus.found, true);
  assert.equal(miniStatus.topicId, miniPost.topicId);
  assert.equal(miniStatus.state, "pending");
  assert.equal(miniStatus.topicKind, "proof_attempt");
  const miniRetry = await request(origin, mini, {
    method: "POST",
    path: "/api/v1/discussions",
    json: miniProof,
  });
  assert.equal(miniRetry.topicId, miniPost.topicId);
  const miniTopicId = miniPost.topicId;
  const miniMine = await request(origin, mini, { path: "/api/v1/me/posts" });
  assert.ok(miniMine.topics.some((topic) => topic.topicId === miniTopicId && topic.title === miniTitle && topic.topicKind === "proof_attempt"));

  const flutter = spawnSync(
    process.platform === "win32" ? "flutter.bat" : "flutter",
    ["--no-version-check", "test", "--no-pub", "test/joint_acceptance_test.dart", "--concurrency=1"],
    {
      cwd: appRoot,
      env: {
        ...process.env,
        COMMUNITY_ORIGIN: origin,
        COMMUNITY_MINI_TOPIC_ID: String(miniTopicId),
        COMMUNITY_IMAGE_ID: imageId,
        COMMUNITY_IMAGE_FLOOR: String(imageReply.postNumber),
        COMMUNITY_ADJUSTMENT_DECISION: decision.decisionId,
      },
      encoding: "utf8",
      shell: process.platform === "win32",
      timeout: 120_000,
      maxBuffer: 16 * 1024 * 1024,
    },
  );
  if (flutter.stdout) process.stdout.write(flutter.stdout);
  if (flutter.stderr) process.stderr.write(flutter.stderr);
  if (flutter.error || flutter.status !== 0) {
    throw new Error(`Flutter joint test failed: ${flutter.error || `exit ${flutter.status}`}`);
  }

  const afterUnlike = await request(origin, null, { path: '/api/v1/discussions/102?postNumber=3' });
  assert.equal(afterUnlike.posts.find(post => post.postNumber === 3).likeCount, 0);
  assert.deepEqual((await request(origin, mini, { path: '/api/v1/me/discussions/102/likes' })).likedPostNumbers, []);
  assert.ok((await getPage(origin, '/discussions/102?postNumber=3', webCookie)).includes('你尚未赞同这一楼'));
  assert.ok((await getPage(origin, '/discussions/102?postNumber=3', null)).includes('赞同 0'));

  const miniAgain = await loginMini(origin);
  const flutterImageDiscussion = await request(origin, null, { path: '/api/v1/discussions/102' });
  const flutterImagePost = discussionView(flutterImageDiscussion).posts.find((post) =>
    post.sourceMarkdown === 'Flutter 合成带图引用回复');
  assert.ok(flutterImagePost, 'Mini Program could not read the Flutter image reply');
  assert.equal(flutterImagePost.attachments.length, 1);
  assert.match(flutterImagePost.attachments[0].id, /^img-[0-9a-f]{32}$/);
  assert.ok((await getPage(origin, '/discussions/102', null)).includes(flutterImagePost.attachments[0].contentPath));
  const appMine = await request(origin, miniAgain, { path: "/api/v1/me/posts" });
  const appPost = appMine.topics.find((topic) => topic.title === appTitle);
  assert.ok(appPost, "Mini Program client could not read the proof created by Flutter");
  assert.equal(appPost.topicKind, 'proof_attempt');
  const appStatus = await request(origin, miniAgain, {
    path: "/api/v1/me/submissions/topic/joint-app-proof-01",
  });
  assert.equal(appStatus.found, true);
  assert.equal(appStatus.topicId, appPost.topicId);
  assert.equal(appStatus.state, "pending");
  assert.equal(appStatus.topicKind, 'proof_attempt');
  const webPosts = await getPage(origin, "/account/posts", webCookie);
  assert.ok(webPosts.includes(miniTitle), "website session could not read the Mini Program proof");
  assert.ok(webPosts.includes("证明尝试"), "website session could not read the Mini Program topic kind");
  assert.ok(webPosts.includes(appTitle), "website session could not read the Flutter proof");
  const afterBothWrites = await request(origin, null, { path: "/api/v1/problems/Q-A" });
  assert.equal(afterBothWrites.overallStatus, "pending_verification");

  const commonEvidence = { occurredOn: "2026-11-24", datePrecision: "day", scope: "overall",
    statementRef: "Q-A 原题", sourceHref: "/sources/source-01", verificationStatus: "accepted" };
  const basis = await request(origin, staff, { method: "POST", path: "/api/v1/staff/problems/Q-A/events",
    json: { ...commonEvidence, eventType: "independent_review", sourceTitle: "跨端合成评审", intentId: "joint-evidence-basis" } });
  const conclusion = await request(origin, staff, { method: "POST", path: "/api/v1/staff/problems/Q-A/events",
    json: { ...commonEvidence, eventType: "overall_verification", sourceTitle: "跨端合成决定", affectsOverall: true,
      basisEventIds: [basis.eventId], intentId: "joint-evidence-decision" } });
  const verified = await request(origin, null, { path: "/api/v1/problems/Q-A" });
  assert.equal(verified.overallStatus, "verified");
  const miniVerified = problemView(verified).item.events.find((event) => event.id === conclusion.eventId);
  assert.equal(miniVerified.basisText, `总体核验依据：${basis.eventId}`);
  assert.ok((await getPage(origin, "/problems/Q-A", null)).includes(`href="#event-${basis.eventId}"`));

  const flutterEvidence = spawnSync(
    process.platform === "win32" ? "flutter.bat" : "flutter",
    ["--no-version-check", "test", "--no-pub", "test/evidence_joint_test.dart", "--concurrency=1"],
    { cwd: appRoot, env: { ...process.env, COMMUNITY_ORIGIN: origin, COMMUNITY_BASIS_EVENT_ID: basis.eventId,
      COMMUNITY_DECISION_EVENT_ID: conclusion.eventId }, encoding: "utf8", shell: process.platform === "win32",
      timeout: 120_000, maxBuffer: 16 * 1024 * 1024 },
  );
  if (flutterEvidence.stdout) process.stdout.write(flutterEvidence.stdout);
  if (flutterEvidence.stderr) process.stderr.write(flutterEvidence.stderr);
  if (flutterEvidence.error || flutterEvidence.status !== 0) {
    throw new Error(`Flutter evidence test failed: ${flutterEvidence.error || `exit ${flutterEvidence.status}`}`);
  }
  const afterWithdrawal = await request(origin, null, { path: "/api/v1/problems/Q-A" });
  assert.equal(afterWithdrawal.overallStatus, "pending_verification");
  const miniAfter = problemView(afterWithdrawal).item.events.find((event) => event.id === conclusion.eventId);
  assert.equal(miniAfter.basisText, "总体核验依据目前不可用或已失效。");
  assert.ok((await getPage(origin, "/problems/Q-A", null)).includes("总体核验依据目前不可用或已失效。"));

  console.log(JSON.stringify({
    origin,
    account: { handle: miniAgain.user.handle, communityUid: miniAgain.user.forumUserId },
    websiteAccountUid: webMe.forumUserId,
    websiteHtml: { homeHotCount: 10, floor: "102#3", problem: "Q-A", source: "source-01", readsBothSubmissions: true },
    topTopicIds: home.topTopics.slice(0, 10).map((item) => item.id),
    floor: { topicId: 102, postNumber: floor.targetPostNumber, state: floor.targetState },
    contentBlocks: { codeAndFormulaMatchWebsite: true },
    attachments: { floor: '102#3', ids: attachmentIds, websiteAndMiniMetadataMatch: true },
    uploadedImage: { floor: `102#${imageReply.postNumber}`, id: imageId, websiteAndMiniAndFlutterRead: true },
    flutterImageReply: { floor: `102#${flutterImagePost.postNumber}`, websiteAndMiniRead: true },
    appealAdjustment: { original: adjustment.pointsDelta, effective: adjustment.effectivePointsDelta,
      websiteAndMiniAndFlutterRead: true },
    problem: { uid: problem.problemUid, statusAfterBothWrites: afterBothWrites.overallStatus },
    archiveDiscussionLinks: { ids: ['101#1', '102#3'], withdrawalAndRestoreChecked: true, websiteAndMiniAndFlutterMatch: true },
    evidence: { basisId: basis.eventId, decisionId: conclusion.eventId, before: verified.overallStatus,
      after: afterWithdrawal.overallStatus, sameAcrossClients: true },
    source: { id: source.id, problemUid: source.problemUid },
    miniCreatedTopicId: miniTopicId,
    flutterCreatedTopicId: appPost.topicId,
    submissionStatus: { mini: miniStatus.topicId, flutter: appStatus.topicId },
    sameDatabase: true,
    ok: true,
  }, null, 2));
}

try {
  await main();
} catch (error) {
  console.error(error);
  if (serverLog) console.error(serverLog.slice(-3000));
  process.exitCode = 1;
} finally {
  await stopServer();
}
