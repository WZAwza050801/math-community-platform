const MAX_ATTACHMENT_BYTES = 20 * 1024 * 1024;
const IMAGE_TYPES = new Set(['image/png', 'image/jpeg', 'image/webp', 'image/gif']);
const DOCUMENT_TYPES = new Map([
  ['application/pdf', 'pdf'],
  ['application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'docx']
]);
const OTHER_TYPES = new Set(['text/plain', 'application/zip']);

function attachmentMode(mediaType) {
  if (IMAGE_TYPES.has(mediaType)) return 'image';
  if (DOCUMENT_TYPES.has(mediaType)) return DOCUMENT_TYPES.get(mediaType);
  return null;
}

function publicAttachments(value) {
  if (!Array.isArray(value)) return [];
  const seen = new Set();
  return value.filter((item) => {
    if (!item || typeof item !== 'object' || typeof item.id !== 'string' ||
        !/^[A-Za-z0-9_-]{1,80}$/.test(item.id) || seen.has(item.id) ||
        typeof item.name !== 'string' || !item.name.trim() || item.name.length > 200 ||
        !(attachmentMode(item.mediaType) || OTHER_TYPES.has(item.mediaType)) ||
        !Number.isSafeInteger(item.size) || item.size < 1 || item.size > MAX_ATTACHMENT_BYTES ||
        item.contentPath !== `/api/v1/attachments/${item.id}/content`) return false;
    seen.add(item.id);
    return true;
  });
}

module.exports = { publicAttachments, attachmentMode };
