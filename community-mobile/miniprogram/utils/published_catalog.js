const { discussionView } = require('./read_model');
const { loadSession } = require('./net');

const ID = /^[A-Za-z0-9][A-Za-z0-9._-]{0,79}$/;
const HASH = /^[a-f0-9]{64}$/;
function positive(value) { return Number.isSafeInteger(value) && value > 0; }
function text(value, max) { return typeof value === 'string' && value.length <= max; }
function identity() {
  try {
    const session = loadSession();
    if (!session || typeof session !== 'object') return null;
    const token = session.token || null;
    const owner = session.user && session.user.forumUserId || null;
    if ((token && (typeof token !== 'string' || typeof owner !== 'string')) || (!token && owner)) return null;
    return { token, owner, generation: session.generation || 0 };
  } catch (_) { return null; }
}
function sameIdentity(a, b) {
  return Boolean(a && b && a.token === b.token && a.owner === b.owner && a.generation === b.generation);
}
function associationPage(body, page) {
  if (!body || !Array.isArray(body.items) || body.items.length > 10 ||
      !(body.nextPage === null || (Number.isSafeInteger(body.nextPage) && body.nextPage === page + 1 && body.nextPage <= 10000))) return null;
  const seen = new Set();
  for (const item of body.items) {
    if (!item || typeof item.problemId !== 'string' || !ID.test(item.problemId) ||
        !text(item.title,1000) || seen.has(item.problemId)) return null;
    seen.add(item.problemId);
  }
  return { items: body.items.map(({problemId,title})=>({problemId,title})), nextPage: body.nextPage };
}
function blocks(source) {
  return discussionView({posts:[{sourceMarkdown:source}]}).posts[0].contentBlocks;
}
function containsFormula(source, latex) {
  const pattern = /```[\s\S]*?```|`[^`\n]*`|\$\$([\s\S]*?)\$\$|\\\(([\s\S]*?)\\\)/g;
  let match;
  while ((match = pattern.exec(source)) !== null) {
    const formula = match[1] === undefined ? match[2] : match[1];
    if (formula !== undefined && formula.trim() === latex.trim()) return true;
  }
  return false;
}
function safeSource(value) {
  return typeof value === 'string' && value.length <= 2048 &&
    /^https?:\/\/[A-Za-z0-9.-]+(?::[0-9]{1,5})?(?:[/?#][^\s<>\\]*)?$/i.test(value) &&
    !/%(?:0[0-9a-f]|1[0-9a-f]|7f|5c)/i.test(value);
}
function snapshot(body, uid) {
  const identityData=body && body.identity;
  const statements=body && body.statements;
  const original=statements && statements.original;
  const normalized=statements && statements.normalized;
  const summary=statements && statements.reader_summary;
  const provenance=body && body.provenance;
  const status=body && body.open_status;
  if (!body || body.problem_id !== uid || !ID.test(uid) || !positive(body.reviewed_version) ||
      !identityData || !text(identityData.title,1000) || !original || !normalized || !summary ||
      !text(original.text,50000) || !text(original.latex,50000) || !text(normalized.text,50000) ||
      !text(normalized.latex,50000) || !text(summary.one_sentence,5000) || !provenance ||
      !text(provenance.original_work,2000) || !text(provenance.exact_citation,5000) ||
      !Array.isArray(provenance.source_urls) || provenance.source_urls.length > 100 ||
      !status || !text(status.status,500) || !text(status.confidence_level,500) ||
      !text(status.last_checked_at,500) || typeof status.human_verified !== 'boolean' ||
      !Array.isArray(status.evidence) || status.evidence.length > 200 ||
      !Array.isArray(body.discussions) || body.discussions.length > 100 ||
      typeof body.projectionHash !== 'string' || !HASH.test(body.projectionHash)) return null;
  const discussions=[]; const seen=new Set();
  for (const item of body.discussions) {
    if (!item || !positive(item.topicId) || !text(item.title,1000) || seen.has(item.topicId)) return null;
    seen.add(item.topicId);discussions.push({topicId:item.topicId,title:item.title});
  }
  const evidence=[];
  for (const entry of status.evidence) {
    if (!entry || !['supporting_evidence','contradicting_evidence'].includes(entry.kind) ||
        !text(entry.description,10000) || !text(entry.source_location,2000) ||
        !text(entry.verification_status,500)) return null;
    evidence.push({kind:entry.kind,description:entry.description,sourceLocation:entry.source_location,
      verificationStatus:entry.verification_status,url:safeSource(entry.url)?entry.url:''});
  }
  const textValue=normalized.text || original.text || ((normalized.latex || original.latex) ? `$$${normalized.latex || original.latex}$$` : '');
  const latex=normalized.latex || original.latex;
  const separateLatex=Boolean(latex && !containsFormula(textValue,latex));
  const supplementaryLatex=separateLatex ? blocks(`$$${latex}$$`) : [];
  const statementCopy=separateLatex ? `${textValue}\n\n$$${latex}$$` : textValue;
  const statusLabels={confirmed_open:'标记为已确认开放',likely_open:'可能仍开放',status_uncertain:'状态待核对',
    partially_resolved:'部分解决',resolved:'已解决',withdrawn_or_malformed:'已撤回或记录异常'};
  return {uid,title:identityData.title,version:body.reviewed_version,summary:summary.one_sentence,
    statement:textValue,statementCopy,statementBlocks:blocks(textValue),supplementaryLatex,original:original.text,originalBlocks:blocks(original.text),
    latex,status:statusLabels[status.status] || status.status || '状态未提供',
    partial:status.status==='partially_resolved',humanVerified:status.human_verified,lastChecked:status.last_checked_at,
    confidence:status.confidence_level,originalWork:provenance.original_work,citation:provenance.exact_citation,
    sources:provenance.source_urls.filter(safeSource),evidence,discussions};
}
module.exports={ID,positive,identity,sameIdentity,associationPage,snapshot};
