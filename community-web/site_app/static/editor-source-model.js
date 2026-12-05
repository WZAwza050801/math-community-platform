(() => {
  'use strict';

  // Source offsets are UTF-16 code units, as in textarea.selectionStart.
  function requireString(value) {
    if (typeof value !== 'string') throw new TypeError('Expected a string');
  }

  function isUtf16Boundary(text, offset) {
    requireString(text);
    if (!Number.isSafeInteger(offset) || offset < 0 || offset > text.length) return false;
    const left = text.charCodeAt(offset - 1);
    const right = text.charCodeAt(offset);
    return !(left >= 0xd800 && left <= 0xdbff && right >= 0xdc00 && right <= 0xdfff);
  }

  function codePointToUtf16(text, index) {
    requireString(text);
    if (!Number.isSafeInteger(index) || index < 0) throw new RangeError('Invalid code point index');
    let offset = 0, count = 0;
    for (const point of text) {
      if (count === index) return offset;
      offset += point.length;
      count++;
    }
    if (count === index) return offset;
    throw new RangeError('Code point index out of range');
  }

  function utf16ToCodePoint(text, offset) {
    if (!isUtf16Boundary(text, offset)) throw new RangeError('Invalid UTF-16 boundary');
    let count = 0;
    for (const point of text.slice(0, offset)) count++;
    return count;
  }

  function validSelection(text, selection) {
    return selection && isUtf16Boundary(text, selection.anchor) && isUtf16Boundary(text, selection.focus);
  }

  function copySelection(selection) {
    return Object.freeze({anchor: selection.anchor, focus: selection.focus});
  }

  // This deliberately recognizes only plain prose. Any possible Markdown,
  // extension, escape, URL or container protects the WHOLE document, including
  // blank lines: tags/fences may span paragraphs. No rendered HTML is consumed.
  function isPlainProse(text) {
    return /^[\p{L}\p{M}\p{N}\p{Extended_Pictographic}\p{Regional_Indicator}\p{Emoji_Modifier} \t\r\n\u200d\ufe0f,.?;'"，。！？；、（）「」『』“”‘’《》【】\u3000：·—–…～〜％＝]*$/u.test(text) &&
      !/(?:^|\n)(?:[ \t]{4}|\t|[ \t]*\d+[.)][ \t])/u.test(text) &&
      !/\r(?!\n)/u.test(text);
  }

  // This is a deliberately small source grammar, not a Markdown serializer.
  // An uncertain scope protects the remaining source; only a closed fence has
  // a separately provable end. Every emitted range is an untouched raw slice.
  function sourceLine(source, start) {
    const lf = source.indexOf('\n', start);
    const end = lf < 0 ? source.length : lf > start && source[lf - 1] === '\r' ? lf - 1 : lf;
    return {start, end, next: lf < 0 ? source.length : lf + 1, raw: source.slice(start, end)};
  }

  function mathEndV1(source, start, limit) {
    if (source.startsWith('$$', start)) {
      const end = source.indexOf('$$', start + 2);
      if (source[start - 1] === '$' || source[start + 2] === '$' || end < 0 || end + 2 > limit ||
          source[end + 2] === '$' || !source.slice(start + 2, end).trim()) return -1;
      return end + 2;
    }
    if (source.startsWith('\\(', start)) {
      const end = source.indexOf('\\)', start + 2);
      if (end <= start + 2 || end + 2 > limit || /`|\$\$/.test(source.slice(start + 2, end))) return -1;
      return end + 2;
    }
    if (source[start] !== '$' || source[start - 1] === '$' ||
        /[\s\u001c-\u001f\u0085$]/.test(source[start + 1] || ' ')) return -1;
    let end = start + 1;
    for (; end < limit; end++) {
      if (/[\r\n`]/.test(source[end])) return -1;
      if (source[end] !== '$') continue;
      let slashes = 0;
      for (let i = end - 1; i > start && source[i] === '\\'; i--) slashes++;
      if (slashes % 2 === 0) break;
    }
    const after = end + 1 < source.length ? String.fromCodePoint(source.codePointAt(end + 1)) : '';
    if (end >= limit || /[\s\u001c-\u001f\u0085]/.test(source[end - 1]) ||
        /[\p{N}$]/u.test(after) || source.slice(start + 1, end).includes('community-placeholder-')) return -1;
    return end + 1;
  }

  function headingV1(line) {
    return /^ {0,3}(#{1,6})(?:[ \t]+|$)/.exec(line);
  }

  function scanInlineV1(source, start, limit, emit) {
    function plain(a, b, marks = []) {
      if (a === b) return true;
      const raw = source.slice(a, b);
      if (!isPlainProse(raw) || /[\r\n]/.test(raw)) return false;
      const leading = /^[ \t]*/.exec(raw)[0].length;
      const trailing = /[ \t]*$/.exec(raw)[0].length;
      const middle = Math.max(a + leading, b - trailing);
      emit(a, a + leading, 'whitespace', marks);
      emit(a + leading, middle, 'text', marks);
      emit(middle, b, 'whitespace', marks);
      return true;
    }
    const pairs = [['**', '**', 'strong'], ['__', '__', 'strong'],
      ['*', '*', 'em'], ['_', '_', 'em'], ['~~', '~~', 'del'], ['[u]', '[/u]', 'u']];
    let cursor = start, run = start;
    while (cursor < limit) {
      if (cursor === start || source[cursor - 1] === '\n') {
        const line = sourceLine(source, cursor).raw;
        if (/^(?: {4}|\t| {0,3}(?:>|[-+*](?:[ \t]|$)|\d+[.)][ \t]))/.test(line)) return {error: true};
      }
      const newline = source[cursor] === '\n' ? 1 : source.startsWith('\r\n', cursor) ? 2 : 0;
      if (newline) {
        if (!plain(run, cursor)) return {error: true};
        const next = cursor + newline;
        const line = sourceLine(source, next).raw;
        if (next === limit || /^[ \t]*$/.test(line) || headingV1(line)) return {end: cursor};
        emit(cursor, next, 'newline');
        cursor = run = next;
        continue;
      }
      if (source[cursor] === '$' || source.startsWith('\\(', cursor)) {
        if (!plain(run, cursor)) return {error: true};
        const end = mathEndV1(source, cursor, limit);
        if (end < 0) return {error: true};
        emit(cursor, end, 'math');
        cursor = run = end;
        continue;
      }
      const pair = pairs.find(([open]) => source.startsWith(open, cursor));
      if (pair) {
        if (!plain(run, cursor)) return {error: true};
        const [open, close, mark] = pair;
        const body = cursor + open.length, end = source.indexOf(close, body);
        const raw = source.slice(body, end < 0 ? body : end);
        // Requiring separate outside boundaries avoids intraword underscore,
        // dual-flanking runs, adjacent marks and nested/crossing delimiter rules.
        const previous = source.charCodeAt(cursor - 1);
        const before = source.slice(cursor - (previous >= 0xdc00 && previous <= 0xdfff ? 2 : 1), cursor);
        const after = end < 0 || end + close.length >= source.length ? '' :
          String.fromCodePoint(source.codePointAt(end + close.length));
        if (end < 0 || end + close.length > limit || !raw || /^\s|\s$/.test(raw) ||
            /[\r\n]/.test(raw) || !isPlainProse(raw) ||
            (open !== '[u]' && ((before && !/[\s\p{P}]/u.test(before)) ||
              (after && !/[\s\p{P}]/u.test(after)))) ||
            /[*_~]/.test(before + after)) return {error: true};
        emit(cursor, body, 'delimiter');
        if (!plain(body, end, [mark])) return {error: true};
        emit(end, end + close.length, 'delimiter');
        cursor = run = end + close.length;
        continue;
      }
      // Plain characters are checked as a whole run. Unknown syntax, escapes,
      // entities and bare URLs cannot acquire a display/source offset mismatch.
      cursor += source.codePointAt(cursor) > 0xffff ? 2 : 1;
    }
    return plain(run, cursor) ? {end: cursor} : {error: true};
  }

  function scanProjectionV1(source) {
    const ranges = [];
    let cursor = 0, blockId = 0;
    function emit(start, end, kind, marks = [], blockKind = 'paragraph', level = null) {
      if (start === end) return;
      ranges.push({start, end, raw: source.slice(start, end), kind, editable: kind === 'text',
        blockId, blockKind, level, marks});
    }
    while (cursor < source.length) {
      const begin = cursor, line = sourceLine(source, cursor), heading = headingV1(line.raw);
      const fence = /^ {0,3}(`{3,}|~{3,})(.*)$/.exec(line.raw);
      blockId++;
      if (/^[ \t]*$/.test(line.raw)) {
        emit(cursor, line.end, 'whitespace', [], 'blank');
        emit(line.end, line.next, 'newline', [], 'blank');
        cursor = line.next;
        continue;
      }
      if (fence) {
        let end = line.next, closed = false;
        if (!(fence[1][0] === '`' && fence[2].includes('`'))) {
          while (end < source.length) {
            const candidate = sourceLine(source, end);
            const closer = /^ {0,3}(`+|~+)[ \t]*$/.exec(candidate.raw);
            end = candidate.next;
            if (closer && closer[1][0] === fence[1][0] && closer[1].length >= fence[1].length) {
              closed = true;
              break;
            }
          }
        }
        emit(cursor, closed ? end : source.length, 'protected', [], 'protected');
        cursor = closed ? end : source.length;
        continue;
      }
      const checkpoint = ranges.length;
      const blockKind = heading ? 'heading' : 'paragraph', level = heading ? heading[1].length : null;
      const add = (a, b, kind, marks) => emit(a, b, kind, marks, blockKind, level);
      let start = cursor, limit = source.length, suffix = line.end;
      if (heading) {
        start += heading[0].length;
        limit = line.end;
        const closing = /(?:^|[ \t]+)#+[ \t]*$/.exec(source.slice(start, limit));
        if (closing) suffix = limit = start + closing.index;
        add(cursor, start, 'delimiter');
      }
      const scanned = scanInlineV1(source, start, limit, add);
      if (scanned.error) {
        ranges.length = checkpoint;
        emit(begin, source.length, 'protected', [], 'protected');
        break;
      }
      cursor = scanned.end;
      if (heading) {
        add(suffix, line.end, 'delimiter');
        cursor = line.end;
      }
      const newline = source.startsWith('\r\n', cursor) ? 2 : source[cursor] === '\n' ? 1 : 0;
      add(cursor, cursor + newline, 'newline');
      cursor += newline;
    }
    return ranges;
  }

  function leafRangesV1(source, version, instanceId) {
    return Object.freeze(scanProjectionV1(source).map((range, index) => Object.freeze({...range,
      id: `${instanceId}:${version}:r${index}`, blockId: `${instanceId}:${version}:b${range.blockId}`,
      marks: Object.freeze([...range.marks])})));
  }

  function validateProjectionV1(source, candidate, patches, version, instanceId) {
    const before = leafRangesV1(source, version, instanceId);
    const leaves = new Map(before.map(range => [range.id, range]));
    const grouped = new Map();
    for (const patch of patches) {
      const leaf = leaves.get(patch.leafId);
      if (!leaf) return 'invalid_leaf';
      if (!leaf.editable || patch.start < leaf.start || patch.end > leaf.end) return 'protected_range';
      if (!grouped.has(leaf.id)) grouped.set(leaf.id, []);
      grouped.get(leaf.id).push(patch);
    }
    const after = leafRangesV1(candidate, version, instanceId);
    if (before.length !== after.length) return 'protected_range';
    let cursor = 0;
    for (let i = 0; i < before.length; i++) {
      const old = before[i], next = after[i];
      const edits = (grouped.get(old.id) || []).sort((a, b) => a.start - b.start);
      let raw = '', end = old.start;
      for (const patch of edits) {
        raw += source.slice(end, patch.start) + patch.text;
        end = patch.end;
      }
      raw += source.slice(end, old.end);
      if (next.start !== cursor || next.end !== cursor + raw.length || next.raw !== raw ||
          next.kind !== old.kind || next.editable !== old.editable || next.blockId !== old.blockId ||
          next.blockKind !== old.blockKind || next.level !== old.level ||
          next.marks.join(',') !== old.marks.join(',')) return 'protected_range';
      cursor += raw.length;
    }
    return null;
  }

  let nextInstanceId = 0;

  function freezePatches(patches) {
    return Object.freeze(patches.map(patch => Object.freeze({...patch})));
  }

  // All coordinates refer to the same pre-transaction source, never to an
  // intermediate result. Adjacent replacements are combined so their inverses
  // cannot become ambiguous insertions at the same offset after deletion.
  function prepare(source, input) {
    if (!Array.isArray(input)) return {error: 'invalid_patches'};
    const patches = [];
    for (const patch of input) {
      if (!patch || typeof patch.expected !== 'string' || typeof patch.text !== 'string') {
        return {error: 'invalid_patch'};
      }
      const {start, end, expected, text} = patch;
      if (!isUtf16Boundary(source, start) || !isUtf16Boundary(source, end) || end < start) {
        return {error: 'invalid_range'};
      }
      if (source.slice(start, end) !== expected) return {error: 'source_conflict'};
      patches.push({start, end, expected, text});
    }
    patches.sort((a, b) => a.start - b.start || a.end - b.end);
    for (let i = 1; i < patches.length; i++) {
      const left = patches[i - 1], right = patches[i];
      if (right.start < left.end || (right.start === left.end &&
          (left.start === left.end || right.start === right.end))) {
        return {error: 'overlapping_patches'};
      }
    }
    const mapping = freezePatches(patches.filter(patch => patch.expected !== patch.text));
    const effective = [];
    for (const patch of mapping) {
      if (patch.expected === patch.text) continue;
      const previous = effective[effective.length - 1];
      if (previous && previous.end === patch.start) {
        previous.end = patch.end;
        previous.expected += patch.expected;
        previous.text += patch.text;
      } else effective.push({...patch});
    }
    const parts = [], inverse = [];
    let cursor = 0, delta = 0;
    for (const patch of effective) {
      parts.push(source.slice(cursor, patch.start), patch.text);
      const start = patch.start + delta;
      inverse.push({start, end: start + patch.text.length, expected: patch.text, text: patch.expected});
      delta += patch.text.length - (patch.end - patch.start);
      cursor = patch.end;
    }
    parts.push(source.slice(cursor));
    const sourceMarkdown = parts.join('');
    if (sourceMarkdown === source) return {
      sourceMarkdown, patches: freezePatches([]), inverse: freezePatches([]), mapping: freezePatches([])
    };
    // Also reject seams that join formerly lone surrogates: the inverse must
    // have valid boundaries in the resulting source, not just in the old one.
    if (inverse.some(patch => !isUtf16Boundary(sourceMarkdown, patch.start) ||
        !isUtf16Boundary(sourceMarkdown, patch.end))) return {error: 'invalid_range'};
    return {sourceMarkdown, patches: freezePatches(effective), inverse: freezePatches(inverse), mapping};
  }

  // Right affinity: insertions at a cursor move it after the inserted text;
  // positions inside a replacement collapse to its end. Direction is retained.
  function mapOffset(offset, patches) {
    let delta = 0;
    for (const patch of patches) {
      if (offset < patch.start) break;
      if (offset <= patch.end) return patch.start + delta + patch.text.length;
      delta += patch.text.length - (patch.end - patch.start);
    }
    return offset + delta;
  }

  // Opt-in capability is captured once; project/transact cannot switch it.
  // Projection patches require a current leafId, even for a no-op descriptor.
  // Empty documents/headings have no insertion leaf in this first capability.
  function create(sourceMarkdown, options = {}) {
    requireString(sourceMarkdown);
    if (!options || typeof options !== 'object') throw new TypeError('Invalid model options');
    const capability = options.capability;
    if (capability !== undefined && capability !== 'source-leaves-v1') throw new RangeError('Unknown capability');
    const instanceId = ++nextInstanceId;
    let state = {sourceMarkdown, version: 0, selection: copySelection({anchor: 0, focus: 0})};
    const past = [], future = [];

    function snapshot() {
      return Object.freeze({...state, undoDepth: past.length, redoDepth: future.length});
    }

    function failure(error) {
      return Object.freeze({ok: false, error, version: state.version});
    }

    function versionMatches(version) {
      return Number.isSafeInteger(version) && version >= 0 && version === state.version;
    }

    function receipt(prepared, changed) {
      return Object.freeze({ok: true, changed, version: state.version,
        patches: prepared.patches, inverse: prepared.inverse, selection: state.selection});
    }

    // Cursor movement is not a body edit and must not clear redo history.
    function setSelection(request) {
      const base = state;
      if (!request || !versionMatches(request.expectedVersion)) return failure('version_conflict');
      const selection = request.selection;
      if (!selection) return failure('invalid_selection');
      const selected = copySelection(selection);
      if (!validSelection(base.sourceMarkdown, selected)) return failure('invalid_selection');
      if (state !== base) return failure('version_conflict');
      const changed = selected.anchor !== base.selection.anchor || selected.focus !== base.selection.focus;
      if (changed) state = {...base, selection: selected};
      return Object.freeze({ok: true, changed, version: state.version, selection: state.selection});
    }

    function project(mode = 'projection') {
      if (mode !== 'source' && mode !== 'projection') throw new RangeError('Unknown mode');
      if (capability === 'source-leaves-v1' && mode === 'projection') {
        return Object.freeze({version: state.version, mode, capability,
          ranges: leafRangesV1(state.sourceMarkdown, state.version, instanceId)});
      }
      const editable = mode === 'source' || isPlainProse(state.sourceMarkdown);
      return Object.freeze({version: state.version, mode, ranges: Object.freeze([
        Object.freeze({start: 0, end: state.sourceMarkdown.length, raw: state.sourceMarkdown,
          kind: mode === 'source' ? 'source' : editable ? 'text' : 'protected', editable})
      ])});
    }

    // origin is mandatory. Default projection edits remain plain prose;
    // source-leaves-v1 edits preserve every range's classification and readonly
    // raw. Source edits bypass projection guards, retaining all source checks.
    // A valid no-op preserves selection, version and both history stacks.
    function transact(transaction) {
      const base = state;
      if (!transaction || !versionMatches(transaction.expectedVersion)) return failure('version_conflict');
      const {origin, patches, selection} = transaction;
      if (origin !== 'source' && origin !== 'projection') return failure('invalid_origin');
      const leafEdit = origin === 'projection' && capability === 'source-leaves-v1';
      // Read caller descriptors once, including identity, before prepare can
      // coalesce adjacent patches. Getters cannot change a later validation.
      const copied = Array.isArray(patches) ? Array.from(patches, patch => patch && ({
        start: patch.start, end: patch.end, expected: patch.expected, text: patch.text,
        ...(leafEdit ? {leafId: patch.leafId} : {})
      })) : patches;
      const prepared = prepare(base.sourceMarkdown, copied);
      if (prepared.error) return failure(prepared.error);
      const selected = copySelection(selection === undefined ? {
        anchor: mapOffset(base.selection.anchor, prepared.mapping),
        focus: mapOffset(base.selection.focus, prepared.mapping)
      } : selection || {});
      if (!validSelection(prepared.sourceMarkdown, selected)) return failure('invalid_selection');
      if (state !== base) return failure('version_conflict');
      if (leafEdit) {
        const error = validateProjectionV1(base.sourceMarkdown, prepared.sourceMarkdown,
          copied, base.version, instanceId);
        if (error) return failure(error);
      }
      if (!prepared.patches.length) return receipt(prepared, false);
      if (origin === 'projection' && !leafEdit && (!isPlainProse(base.sourceMarkdown) ||
          !isPlainProse(prepared.sourceMarkdown))) return failure('protected_range');
      if (base.version === Number.MAX_SAFE_INTEGER) return failure('version_exhausted');
      past.push({patches: prepared.patches, inverse: prepared.inverse,
        beforeSelection: base.selection, afterSelection: selected});
      future.length = 0;
      state = {sourceMarkdown: prepared.sourceMarkdown, version: base.version + 1, selection: selected};
      return receipt(prepared, true);
    }

    function travel(expectedVersion, undoing) {
      if (!versionMatches(expectedVersion)) return failure('version_conflict');
      const from = undoing ? past : future, to = undoing ? future : past;
      if (!from.length) return failure(undoing ? 'nothing_to_undo' : 'nothing_to_redo');
      const entry = from[from.length - 1];
      const prepared = prepare(state.sourceMarkdown, undoing ? entry.inverse : entry.patches);
      if (prepared.error) return failure(prepared.error);
      const selection = undoing ? entry.beforeSelection : entry.afterSelection;
      if (!validSelection(prepared.sourceMarkdown, selection)) return failure('invalid_selection');
      if (state.version === Number.MAX_SAFE_INTEGER) return failure('version_exhausted');
      from.pop();
      to.push(entry);
      state = {sourceMarkdown: prepared.sourceMarkdown, version: state.version + 1, selection};
      return receipt(prepared, true);
    }

    return Object.freeze({snapshot, project, setSelection, transact,
      undo: expectedVersion => travel(expectedVersion, true),
      redo: expectedVersion => travel(expectedVersion, false)});
  }

  const api = Object.freeze({create, isUtf16Boundary, codePointToUtf16, utf16ToCodePoint});
  if (typeof module === 'object' && module.exports) module.exports = api;
  else globalThis.EditorSourceModel = api;
})();
