const demo = require("../fixtures/demo.js");

function floorRoute(topicId, postNumber) {
  return `/pages/discussion/detail?topicId=${topicId}&postNumber=${postNumber}`;
}

function canApplyPage(request, current) {
  return request.accountGeneration === current.accountGeneration
    && request.queryEpoch === current.queryEpoch
    && request.cursor === current.nextCursor
    && !current.reachedEnd;
}

function mergeById(existing, incoming) {
  const result = new Map(existing.map((row) => [row.id, row]));
  for (const row of incoming) result.set(row.id, row);
  return Array.from(result.values());
}

function topTopicIds() {
  return demo.topTopicIds.slice();
}

function findFloor(topicId, postNumber) {
  if (Number(topicId) !== demo.floor.topicId) return null;
  const posts = demo.discussion102.posts;
  return posts.find((post) => post.postNumber === Number(postNumber)) || null;
}

module.exports = { demo, floorRoute, canApplyPage, mergeById, topTopicIds, findFloor };
