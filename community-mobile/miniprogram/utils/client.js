/** 小程序与 App 共用的账号、草稿、分享和写入请求。不依赖 wx。 */

function createSession() {
  return { token: null, user: null, generation: 0, drafts: {} };
}

function loginSession(session, body, server) {
  const user = body && body.user;
  if (!user || !user.forumUserId || !body.token) return session;
  if (session.token && session.server && !server) return session;
  if (session.token && ((server && session.server !== server) ||
      (session.user && session.user.forumUserId !== user.forumUserId))) {
    session = expireSession(session, session.server || null);
  }
  const same = session.user && session.user.forumUserId === user.forumUserId &&
    (server ? session.server === server : !session.server);
  const suspended = Array.isArray(session.suspendedDrafts) ? session.suspendedDrafts : [];
  const recover = server && suspended.find((item) =>
    item && item.owner === user.forumUserId && item.server === server);
  const remaining = recover ? suspended.filter((item) => item !== recover) : suspended;
  const next = {
    token: body.token,
    user: {
      forumUserId: user.forumUserId,
      handle: user.handle,
      nickname: user.nickname,
      emailVerified: Boolean(user.emailVerified),
      roles: user.roles || []
    },
    generation: session.generation + 1,
    drafts: same ? session.drafts : recover ? recover.drafts : {}
  };
  if (server) next.server = server;
  if (remaining.length) next.suspendedDrafts = remaining;
  return next;
}

function logoutSession(session) {
  const next = { token: null, user: null, generation: session.generation + 1, drafts: {} };
  if (Array.isArray(session.suspendedDrafts) && session.suspendedDrafts.length) {
    next.suspendedDrafts = session.suspendedDrafts;
  }
  return next;
}

function expireSession(session, server) {
  const cleared = logoutSession(session);
  const drafts = Object.create(null);
  for (const key of Object.keys(session.drafts || {})) {
    const draft = session.drafts[key];
    if (draft !== null && draft !== undefined &&
        (typeof draft !== "object" || Object.keys(draft).length > 0)) drafts[key] = draft;
  }
  if (session.user && session.user.forumUserId && Object.keys(drafts).length) {
    server = server || null;
    const existing = cleared.suspendedDrafts || [];
    cleared.suspendedDrafts = existing.filter((item) =>
      item.owner !== session.user.forumUserId || item.server !== server);
    cleared.suspendedDrafts.push({ owner: session.user.forumUserId, server, drafts });
  }
  return cleared;
}

function rememberDraft(session, key, draft) {
  if (!session.user) return session;
  return { ...session, drafts: { ...session.drafts, [key]: draft } };
}

function readDraft(session, key) {
  return session.drafts[key];
}

function isCurrent(requestGeneration, session) {
  return requestGeneration === session.generation;
}

function shareCard(entity) {
  if (!entity || entity.kind === "reputation" || entity.kind === "draft" || entity.kind === "appeal") return null;
  if (entity.kind === "discussion") {
    const topicId = Number(entity.topicId);
    const postNumber = Number(entity.postNumber);
    if (!Number.isSafeInteger(topicId) || topicId < 1 || !Number.isSafeInteger(postNumber) || postNumber < 1) return null;
    return { path: `/pages/discussion/detail?topicId=${topicId}&postNumber=${postNumber}` };
  }
  if (entity.kind === "problem" && /^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$/.test(entity.problemUid || "")) {
    return { path: `/pages/problems/detail?uid=${entity.problemUid}` };
  }
  if (entity.kind === "news" && /^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$/.test(entity.slug || "")) {
    return { path: `/pages/news/detail?slug=${entity.slug}` };
  }
  return null;
}

function publicUserView(profile) {
  return {
    handle: profile.handle,
    nickname: profile.nickname,
    bio: profile.bio || "",
    researchAreas: profile.researchAreas || [],
    campusBadge: Boolean(profile.campusBadge),
    publicTrustLevel: profile.publicTrustLevel,
    contributions: profile.contributions || []
  };
}

function proofBody(input) {
  const body = {
    communityId: input.communityId,
    title: input.title,
    sourceMarkdown: input.sourceMarkdown,
    problemUid: input.problemUid || null,
    intentId: input.intentId
  };
  if (input.topicKind) body.topicKind = input.topicKind;
  return body;
}

function questionBody(input) {
  return {
    sourceMarkdown: input.sourceMarkdown,
    quoteRef: {
      topicId: Number(input.topicId),
      postNumber: Number(input.postNumber),
      excerpt: input.excerpt
    },
    intentId: input.intentId
  };
}

function reportBody(input) {
  return {
    topicId: Number(input.topicId),
    postNumber: Number(input.postNumber),
    ruleCode: input.ruleCode,
    note: input.note,
    intentId: input.intentId
  };
}

function newsSubmissionBody(input) {
  return {
    title: input.title,
    summary: input.summary,
    body: input.body,
    sourceName: input.sourceName,
    sourceUrl: input.sourceUrl,
    intentId: input.intentId
  };
}

function appealBody(input) {
  return { decisionId: input.decisionId, reason: input.reason };
}

function closureBody(input) {
  return {
    email: input.email,
    password: input.password,
    confirmation: input.confirmation,
    intentId: input.intentId
  };
}

const closingAccounts = new Set();
const closedAccounts = new Set();
function closureKey(server, owner) { return JSON.stringify([server, String(owner)]); }
function beginAccountClosure(server, owner) {
  const key = closureKey(server, owner);
  if (closingAccounts.has(key)) return false;
  closingAccounts.add(key);
  return true;
}
function endAccountClosure(server, owner, confirmed) {
  const key = closureKey(server, owner);
  if (confirmed) closedAccounts.add(key);
  closingAccounts.delete(key);
}
function accountClosurePending(server, owner) {
  const key = closureKey(server, owner);
  return closingAccounts.has(key) || closedAccounts.has(key);
}

function memberRoutes() {
  return {
    login: "/pages/auth/index",
    register: "/pages/auth/register",
    verify: "/pages/auth/verify",
    proof: "/pages/composer/index?mode=proof&communityId=number-theory",
    news: "/pages/news/submit",
    question(topicId, postNumber) {
      return `/pages/composer/index?mode=question&topicId=${topicId}&postNumber=${postNumber}`;
    },
    report(topicId, postNumber) {
      return `/pages/report/index?topicId=${topicId}&postNumber=${postNumber}`;
    },
    me: "/pages/me/index"
  };
}

async function callApi(fetchImpl, origin, request) {
  const headers = { Accept: "application/json" };
  if (request.json) headers["Content-Type"] = "application/json";
  if (request.token) headers.Authorization = `Bearer ${request.token}`;
  let response;
  try {
    response = await fetchImpl(`${String(origin).replace(/\/$/, "")}${request.path}`, {
      method: request.method || "GET",
      headers,
      body: request.json ? JSON.stringify(request.json) : undefined
    });
  } catch (error) {
    return {
      ok: false,
      status: 0,
      stale: false,
      body: {},
      error: { code: "network", message: "网络不可用，请稍后重试。" }
    };
  }
  let body = {};
  try {
    body = await response.json();
  } catch (error) {
    body = {};
  }
  return {
    ok: response.ok,
    status: response.status,
    stale: false,
    body,
    error: body && body.error ? body.error : null
  };
}

module.exports = {
  createSession,
  loginSession,
  logoutSession,
  expireSession,
  rememberDraft,
  readDraft,
  isCurrent,
  shareCard,
  publicUserView,
  proofBody,
  questionBody,
  reportBody,
  newsSubmissionBody,
  appealBody,
  closureBody,
  beginAccountClosure,
  endAccountClosure,
  accountClosurePending,
  memberRoutes,
  callApi
};
