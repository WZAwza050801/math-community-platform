function contentLink(href) {
  if (typeof href !== 'string') return null;
  const entity = /^\/(problems|sources|news)\/([A-Za-z0-9][A-Za-z0-9_-]{0,79})$/.exec(href);
  if (entity) return { kind: { problems: 'problem', sources: 'source', news: 'news' }[entity[1]], id: entity[2] };
  const floor = /^\/discussions\/([1-9]\d{0,15})(?:\?postNumber=([1-9]\d{0,15}))?(?:#post-([1-9]\d{0,15}))?$/.exec(href);
  if (floor) {
    if (floor[2] && floor[3] && floor[2] !== floor[3]) return null;
    const topicId = Number(floor[1]);
    const postNumber = Number(floor[2] || floor[3] || '1');
    return Number.isSafeInteger(topicId) && Number.isSafeInteger(postNumber)
      ? { kind: 'discussion', topicId, postNumber } : null;
  }
  if (/^https:\/\/[a-z0-9.-]+(?::[0-9]{1,5})?(?:[/?#][^\s\\]*)?$/i.test(href)) {
    return { kind: 'copy', href };
  }
  return null;
}

module.exports = { contentLink };
