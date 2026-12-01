/** 把网站公开 JSON 收成小程序页面状态。不依赖 wx。 */
const { renderFormula, renderInlineText } = require('./math_render');
const { problemMathBlocks } = require('./problem_math');
const { contentLink } = require('./content_links');
const { publicAttachments } = require('./attachments');

function homeView(payload, message, forced) {
  if (forced === "loading") {
    return { news: [], topics: [], newsState: "loading", topicsState: "loading", message: "" };
  }
  if (!payload) {
    return {
      news: [],
      topics: [],
      newsState: "error",
      topicsState: "error",
      message: message || "新闻和热帖暂时不能读取。"
    };
  }
  const news = payload.news || [];
  const topics = payload.topTopics || [];
  const topicsDown = payload.topicsState === "unavailable";
  return {
    news,
    topics: topicsDown ? [] : topics,
    newsState: news.length ? "ok" : "empty",
    topicsState: topicsDown ? "error" : topics.length ? "ok" : "empty",
    message: topicsDown ? "热帖暂时不能核对。" : ""
  };
}

function topicKindLabel(kind) {
  if (kind === null || kind === undefined) return "";
  if (kind === "discussion") return "普通讨论";
  if (kind === "proof_attempt") return "证明尝试";
  if (kind === "new_question") return "新问题";
  return "类型未识别";
}

function discussionView(payload, message) {
  if (!payload) {
    return {
      title: "",
      topicKindLabel: "",
      posts: [],
      targetState: "error",
      targetPostNumber: null,
      problemUid: "",
      problemUids: [],
      message: message || "这个讨论暂时不能读取。",
      longFormula: false
    };
  }
  const mathBudget = { remaining: 300000 };
  const posts = (payload.posts || []).map((post) => {
    const source = String(post.sourceMarkdown || "");
    return {
      ...post,
      correctionCount: Number.isSafeInteger(post.correctionCount) && post.correctionCount > 0 ? post.correctionCount : 0,
      quoteRef: publicQuote(post.quoteRef),
      attachments: publicAttachments(post.attachments),
      excerpt: source.slice(0, 40),
      longFormula: /pmatrix|\\begin\{/.test(source),
      contentBlocks: contentBlocks(source, mathBudget, post.blocks)
    };
  });
  const problemUids = Array.isArray(payload.problemUids)
    ? payload.problemUids.filter((uid) => typeof uid === "string" && /^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$/.test(uid))
    : [];
  return {
    title: payload.topic && payload.topic.title ? payload.topic.title : "",
    topicKindLabel: topicKindLabel(payload.topic && payload.topic.topicKind),
    posts,
    targetState: payload.targetState || "visible",
    targetPostNumber: payload.targetPostNumber,
    problemUid: problemUids[0] || "",
    problemUids,
    message: payload.targetState === "missing" ? "没有这一楼。" : payload.targetState === "withdrawn" ? "这一楼已经撤下。" : "",
    longFormula: posts.some((post) => post.longFormula)
  };
}

function publicQuote(quote) {
  if (!quote || typeof quote !== 'object') return null;
  if (quote.state !== 'visible' || !Number.isSafeInteger(quote.topicId) || quote.topicId < 1 ||
      !Number.isSafeInteger(quote.postNumber) || quote.postNumber < 1) return { state: 'withdrawn' };
  return { state: 'visible', topicId: quote.topicId, postNumber: quote.postNumber,
    ...(quote.sourceChanged === true ? { sourceChanged: true } : {}),
    ...(quote.sourceUnverified === true ? { sourceUnverified: true } : {}),
    excerpt: quote.sourceChanged !== true && quote.sourceUnverified !== true && typeof quote.excerpt === 'string' ? quote.excerpt : '' };
}

function structuredBlocks(source, blocks, mathBudget) {
  if (!Array.isArray(blocks) || (!blocks.length && source.trim())) return null;
  const valid = blocks.every((block) => block && (
    (['formula', 'code'].includes(block.type) && typeof block.text === 'string') ||
    (block.type === 'paragraph' && Array.isArray(block.inlines) && block.inlines.every((item) =>
      item && ['text', 'code', 'link', 'formula'].includes(item.type) && typeof item.text === 'string'))
  ));
  if (!valid) return null;
  return blocks.map((block) => {
    if (block.type === 'formula') return { type: 'formula', text: block.text, nodes: renderFormula(block.text, true, mathBudget) };
    if (block.type === 'code') return { type: 'code', text: block.text, nodes: null };
    const nodes = [];
    const links = [];
    let text = '';
    let hasFormula = false;
    for (const item of block.inlines) {
      if (item.type === 'formula') {
        const original = `\\(${item.text}\\)`;
        text += original;
        const formula = renderFormula(item.text, false, mathBudget);
        if (formula) { nodes.push(...formula); hasFormula = true; }
        else nodes.push({ type: 'text', text: original });
      } else {
        const link = item.type === 'link' ? contentLink(item.href) : null;
        if (link) links.push({ title: item.text, href: item.href, actionLabel: link.kind === 'copy' ? '复制链接：' : '打开：' });
        let sameUrl = item.text === item.href;
        if (item.type === 'link' && typeof item.href === 'string' && !sameUrl) {
          try { sameUrl = item.text === decodeURI(item.href); } catch (_) { /* Keep malformed targets visible. */ }
        }
        const value = item.type === 'link' && typeof item.href === 'string' && item.href && !sameUrl
          ? `${item.text} (${item.href})` : item.text;
        text += value;
        nodes.push(item.type === 'code'
          ? { name: 'span', attrs: { style: 'font-family:monospace' }, children: [{ type: 'text', text: value }] }
          : { type: 'text', text: value });
      }
    }
    return { type: 'text', text, nodes: hasFormula ? nodes : null, links };
  });
}

function contentBlocks(source, mathBudget, serverBlocks) {
  const structured = structuredBlocks(source, serverBlocks, mathBudget);
  if (structured) return structured;
  const text = String(source);
  const blocks = [];
  const pattern = /```[\s\S]*?```|`(?:(?!\n\s*\n)[^`])+`|\$\$[\s\S]*?\$\$/g;
  let cursor = 0;
  let match;
  while ((match = pattern.exec(text)) !== null) {
    const token = match[0];
    if (token.startsWith("`") && !token.startsWith("```")) continue;
    if (match.index > cursor) blocks.push({ type: "text", text: text.slice(cursor, match.index) });
    blocks.push(token.startsWith("$$")
      ? { type: "formula", text: token.slice(2, -2) }
      : { type: "code", text: token.slice(3, -3) });
    cursor = match.index + token.length;
  }
  if (cursor < text.length) blocks.push({ type: "text", text: text.slice(cursor) });
  return blocks.map((block) => ({
    ...block,
    nodes: block.type === 'formula' ? renderFormula(block.text, true, mathBudget)
      : block.type === 'text' ? renderInlineText(block.text, mathBudget) : null
  }));
}

function sourceView(payload, message) {
  if (!payload) {
    return { source: null, state: "error", message: message || "这个来源暂时不能读取。" };
  }
  return { source: payload, state: "ok", message: "" };
}

function problemView(payload, message, origin) {
  if (!payload) {
    return { item: null, message: message || "没有这个公开问题。", sourceId: "", floorTopic: null, floorPost: null, returningToOrigin: false, otherDiscussions: [] };
  }
  const source = (payload.sources || [])[0] || null;
  const discussions = Array.isArray(payload.discussions) ? payload.discussions.filter((item) => item &&
    Number.isSafeInteger(item.topicId) && item.topicId > 0 &&
    Number.isSafeInteger(item.postNumber) && item.postNumber > 0) : [];
  const returningToOrigin = Boolean(origin && Number.isSafeInteger(origin.topicId) && origin.topicId > 0 &&
    Number.isSafeInteger(origin.postNumber) && origin.postNumber > 0 &&
    discussions.some((item) => item.topicId === origin.topicId));
  const floor = returningToOrigin ? origin : discussions[0] || null;
  const otherDiscussions = discussions.filter((item) => !floor || item.topicId !== floor.topicId || item.postNumber !== floor.postNumber)
    .map((item) => ({ topicId: item.topicId, postNumber: item.postNumber, key: `${item.topicId}-${item.postNumber}` }));
  const events = Array.isArray(payload.events) ? payload.events : [];
  const superseded = Object.create(null);
  for (const event of events) {
    if (event.supersedesId) {
      if (!superseded[event.supersedesId]) superseded[event.supersedesId] = [];
      superseded[event.supersedesId].push(event.id);
    }
  }
  const labels = {
    type: { author_claim: "作者主张", formal_verification: "形式化核验", independent_review: "独立评审", paper_acceptance: "论文接收", overall_verification: "总体核验", retraction: "撤回" },
    scope: { overall: "原题总体", special_case: "特例" },
    verification: { submitted: "已提交，待核验", accepted: "已接纳" },
    precision: { year: "年份", month: "月份", day: "日期" }
  };
  const label = (provided, mapping, value, fallback) =>
    typeof provided === "string" && provided ? provided
      : typeof mapping[value] === "string" ? mapping[value] : fallback;
  const shownEvents = events.map((event) => {
    const href = typeof event.sourceHref === "string" ? event.sourceHref : "";
    const source = /^\/sources\/([A-Za-z0-9_-]+)$/.exec(href);
    const floor = /^\/discussions\/(\d+)#post-(\d+)$/.exec(href);
    let sourceTarget = "";
    if (source) sourceTarget = `/pages/source/index?id=${encodeURIComponent(source[1])}`;
    else if (floor && Number.isSafeInteger(Number(floor[1])) && Number(floor[1]) > 0 && Number.isSafeInteger(Number(floor[2])) && Number(floor[2]) > 0) {
      sourceTarget = `/pages/discussion/detail?topicId=${Number(floor[1])}&postNumber=${Number(floor[2])}`;
    }
    const supersededBy = Array.isArray(event.supersededByIds) ? event.supersededByIds : (superseded[event.id] || []);
    const basis = Array.isArray(event.basisEventIds) ? event.basisEventIds.filter((id) => typeof id === "string" && id) : [];
    let basisText = "";
    if (event.basisState === "valid" && basis.length) basisText = `总体核验依据：${basis.join("、")}`;
    else if (event.basisState === "unavailable" || (event.basisState === "valid" && !basis.length)) basisText = "总体核验依据目前不可用或已失效。";
    else if (event.basisState === "not_recorded") basisText = "此总体核验记录未关联可追溯的依据。";
    return {
      ...event,
      typeLabel: label(event.typeLabel, labels.type, event.type, `其他事件（${event.type || "未注明"}）`),
      scopeLabel: label(event.scopeLabel, labels.scope, event.scope, `其他范围（${event.scope || "未注明"}）`),
      verificationStatusLabel: label(event.verificationStatusLabel, labels.verification, event.verificationStatus, `状态未识别（${event.verificationStatus || "未注明"}）`),
      datePrecisionLabel: label(event.datePrecisionLabel, labels.precision, event.datePrecision, "精度未注明"),
      sourceTarget,
      basisText,
      sourceVersionText: ({changed: '来源楼层版本已变化，原核验需要重新确认。',
        unverified: '来源楼层版本未记录，原核验需要重新确认。',
        unavailable: '来源楼层目前无法核对，原核验需要重新确认。'})[event.sourceVersionState] || '',
      supersededByText: supersededBy.join("、")
    };
  });
  return {
    item: { ...payload, events: shownEvents, statementBlocks: problemMathBlocks(payload.statement), titleBlocks: problemMathBlocks(payload.title) },
    message: "",
    sourceId: source ? source.id : "",
    floorTopic: floor ? floor.topicId : null,
    floorPost: floor ? floor.postNumber : null,
    returningToOrigin,
    otherDiscussions
  };
}

function searchView(payload, query, message) {
  const text = String(query || "").trim();
  if (message) return { items: [], query: text, nextCursor: null, state: "error", message };
  if (!text) return { items: [], query: "", nextCursor: null, state: "empty", message: "请输入要查找的内容。" };
  const items = payload && payload.items ? payload.items : [];
  const nextCursor = payload && typeof payload.nextCursor === "string" ? payload.nextCursor : null;
  return { items, query: text, nextCursor, state: items.length ? "ok" : "empty",
    message: items.length ? "" : nextCursor ? "本页没有公开结果，可继续加载。" : "没有找到公开内容。" };
}

function newsDetailView(item, message) {
  if (!item) {
    return { missing: true, item: null, problemUid: "", floorTopic: null, floorPost: null, message: message || "这篇内容已经撤下或不存在。" };
  }
  const discussion = item.discussion || null;
  return {
    missing: false,
    item,
    problemUid: (item.problemUids && item.problemUids[0]) || "",
    floorTopic: discussion ? discussion.topicId : null,
    floorPost: discussion ? discussion.postNumber : null,
    message: ""
  };
}

function previewBlocks(source, blocks) {
  return structuredBlocks(source, blocks, { remaining: 300000 });
}

module.exports = { homeView, discussionView, problemView, searchView, newsDetailView, sourceView, previewBlocks, topicKindLabel };
