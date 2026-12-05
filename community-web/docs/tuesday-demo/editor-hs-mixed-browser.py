"""Real Chrome acceptance against HS-B's fresh loopback test server.

DOM selection setup and simulated composition events are explicitly recorded.
Controls use ordinary Playwright clicks; no force, DOM click or keyboard fallback.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import traceback
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import sync_playwright, expect

BASE = os.environ['HS_BASE']
OUT = Path(os.environ['HS_OUT'])
RUN = os.environ['HS_RUN']
TEX = b'% HS synthetic attachment, no research data\nx^2+y^2=z^2\n'


def selected(textarea, start, end=None):
    textarea.focus()
    textarea.evaluate('(el, pos) => el.setSelectionRange(pos[0], pos[1])', [start, start if end is None else end])


def run_case(browser, width):
    context = browser.new_context(viewport={'width': width, 'height': 844}, locale='zh-CN', accept_downloads=True)
    context.add_cookies([{'name': 'session', 'value': os.environ['HS_TOKEN'], 'url': BASE, 'httpOnly': True, 'sameSite': 'Lax'}])
    blocked = []
    def isolate(route):
        if not route.request.url.startswith(BASE + '/'):
            blocked.append(route.request.url)
            route.abort()
        else:
            route.continue_()
    context.route('**/*', isolate)
    page = context.new_page()
    page.set_default_timeout(6000)
    errors, checks, failures, shots = [], [], [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    case = {'width': width, 'height': 844, 'checks': checks, 'failures': failures,
            'page_errors': errors, 'screenshots': shots,
            'composition_method': 'untrusted DOM CompositionEvent/InputEvent simulation; no actual OS IME',
            'selection_method': 'DOM setSelectionRange; editor controls use normal mouse click'}

    def check(name, action):
        try:
            evidence = action()
            checks.append({'name': name, 'passed': True, 'evidence': evidence})
            return evidence
        except Exception as error:
            message = f'{type(error).__name__}: {error}'
            failures.append({'name': name, 'error': message, 'trace': traceback.format_exc()[-3000:], 'url': page.url})
            checks.append({'name': name, 'passed': False, 'error': message})
            return None

    def shot(label):
        path = OUT / f'editor-hs-mixed-{RUN}-{width}-{label}.png'
        page.screenshot(path=str(path), full_page=True)
        shots.append(str(path))

    try:
        response = page.goto(BASE + '/communities/hs-synthetic/compose', wait_until='load')
        assert response.status == 200, response.status
        case['loaded_stylesheets'] = page.locator('link[rel=stylesheet]').evaluate_all('(els) => els.map(el => ({href:el.getAttribute("href"), loaded:!!el.sheet}))')
        text = page.locator('textarea[name=sourceMarkdown]')
        title = page.locator('input[name=title]')
        title.fill(f'HS合成混排浏览器验收-{width}-{RUN}')
        page.locator('select[name=topicKind]').select_option('proof_attempt')
        def editor_layout():
            dims = page.evaluate('({client:document.documentElement.clientWidth,scroll:document.documentElement.scrollWidth})')
            assert dims['scroll'] <= dims['client'], dims
            area = text.bounding_box()
            assert area and area['width'] > 100 and area['height'] >= 160, area
            assert area['x'] >= 0 and area['x'] + area['width'] <= width, area
            css_loaded = any('/editor-workspace.css' in style['href'] and style['loaded']
                             for style in case['loaded_stylesheets'])
            assert css_loaded, 'Workspace stylesheet missing or not loaded'
            return {'dimensions': dims, 'textarea': area, 'workspace_css_loaded': css_loaded}
        check('editor_layout_and_loaded_workspace_css', editor_layout)
        initial = '中文推导：重点结论，前后文保留。\n\n光标位置：末尾。\n\n合成输入：'
        text.fill(initial)

        def formatting():
            start = text.input_value().index('重点结论')
            selected(text, start, start + 4)
            page.get_by_role('button', name='粗体', exact=True).click()
            expected = initial.replace('重点结论', '**重点结论**')
            assert text.input_value() == expected, text.input_value()
            return {'selected': '重点结论', 'result': text.input_value()}
        check('selection_bold_preserves_surrounding_chinese', formatting)
        bold = text.input_value()

        def undo_redo():
            page.get_by_role('button', name='撤销', exact=True).click()
            assert text.input_value() == initial, text.input_value()
            page.get_by_role('button', name='重做', exact=True).click()
            assert text.input_value() == bold, text.input_value()
            return 'Native editor toolbar undo and redo return exact source strings'
        check('native_toolbar_undo_redo', undo_redo)
        if text.input_value() != bold:
            text.fill(bold)

        def formula():
            current = text.input_value()
            cursor = current.index('末尾')
            selected(text, cursor)
            page.get_by_text('公式', exact=True).click()
            page.locator('[data-math-template=inline]').click()
            page.keyboard.insert_text('x^2+y^2=z^2')
            expected = current[:cursor] + r'\(x^2+y^2=z^2\)' + current[cursor:]
            assert text.input_value() == expected, text.input_value()
            return {'inserted_at': cursor, 'source': r'\(x^2+y^2=z^2\)'}
        check('formula_template_at_middle_cursor', formula)

        def emoji():
            current = text.input_value()
            cursor = current.index('末尾')
            selected(text, cursor)
            page.locator('[data-emoji-menu] > summary').click()
            button = page.locator('[data-emoji-grid] button').first
            button.wait_for(state='visible')
            label = button.get_attribute('aria-label')
            button.click()
            value = text.input_value()
            inserted = value[cursor:len(value) - len(current) + cursor]
            assert re.fullmatch(r':emoji\[[a-z0-9-]+\]:', inserted), value
            assert value == current[:cursor] + inserted + current[cursor:]
            return {'label': label, 'markup': inserted, 'cursor': cursor}
        check('emoji_picker_at_middle_cursor', emoji)

        def composition():
            selected(text, len(text.input_value()))
            before = text.input_value()
            events = text.evaluate('''el => {
              const log = [];
              for (const name of ['compositionstart','compositionupdate','compositionend','input']) {
                el.addEventListener(name, e => log.push({type:e.type, isTrusted:e.isTrusted, isComposing:!!e.isComposing}), {once:true});
              }
              el.dispatchEvent(new CompositionEvent('compositionstart', {bubbles:true,data:''}));
              el.dispatchEvent(new CompositionEvent('compositionupdate', {bubbles:true,data:'合成中文输入'}));
              el.setRangeText('合成中文输入', el.selectionStart, el.selectionEnd, 'end');
              el.dispatchEvent(new InputEvent('input', {bubbles:true,data:'合成中文输入',inputType:'insertCompositionText',isComposing:true}));
              el.dispatchEvent(new CompositionEvent('compositionend', {bubbles:true,data:'合成中文输入'}));
              el.dispatchEvent(new InputEvent('input', {bubbles:true,data:'合成中文输入',inputType:'insertText',isComposing:false}));
              return log;
            }''')
            assert text.input_value() == before + '合成中文输入'
            assert all(event['isTrusted'] is False for event in events)
            return {'events': events, 'actual_ime': False}
        check('simulated_composition_preserves_mixed_source', composition)

        def upload():
            # First fail the real browser upload transport; retry sends actual bytes to the server.
            pattern = '**/api/v1/me/file-drafts/*?name=*'
            def fail_upload(route):
                route.fulfill(status=503, content_type='application/json', body='{"error":{"message":"HS合成上传失败"}}')
            page.route(pattern, fail_upload)
            page.locator('[data-file-input]').set_input_files({'name': 'hs-synthetic-proof.tex', 'mimeType': 'text/plain', 'buffer': TEX})
            expect(page.locator('[data-file-status]')).to_contain_text('可重试')
            assert text.input_value().endswith('合成中文输入')
            page.unroute(pattern, fail_upload)
            with page.expect_response(lambda r: '/api/v1/me/file-drafts/' in r.url and r.request.method == 'POST') as posted:
                page.locator('[data-file-list]').get_by_role('button', name='重试', exact=True).click()
            assert posted.value.status == 200, posted.value.text()
            expect(page.locator('[data-file-status]')).to_contain_text('附件已上传')
            saved = json.loads(page.locator('[data-file-ids]').input_value())
            assert len(saved) == 1 and saved[0]['name'] == 'hs-synthetic-proof.tex'
            attachment = saved[0]['id']
            payload = context.request.get(BASE + '/api/v1/me/file-drafts/' + attachment + '/content')
            assert payload.status == 200 and payload.body() == TEX
            assert context.request.get(BASE + '/api/v1/attachments/' + attachment + '/content').status == 404
            current = text.input_value()
            cursor = current.index('末尾')
            selected(text, cursor)
            page.locator('[data-file-list]').get_by_role('button', name='插入正文', exact=True).click()
            markup = f'[hs-synthetic-proof.tex](/api/v1/attachments/{attachment}/content)'
            assert text.input_value() == current[:cursor] + markup + current[cursor:]
            case['attachment'] = attachment
            return {'id': attachment, 'bytes': len(TEX), 'sha256': hashlib.sha256(TEX).hexdigest(),
                    'upload_failure_retry': True, 'private_staged_download_matches': True,
                    'public_before_submit': 404, 'inserted_at_cursor': cursor}
        check('real_staged_attachment_failure_retry_and_cursor_insertion', upload)
        source = text.input_value()
        attachment_state = page.locator('[data-file-ids]').input_value()
        wanted_title = title.input_value()

        def preview_failure():
            pattern = '**/api/v1/content/preview'
            def fail_preview(route):
                route.fulfill(status=503, content_type='application/json', body='{}')
            page.route(pattern, fail_preview)
            page.locator('[data-preview-toggle]').click()
            expect(page.locator('[data-preview-status]')).to_contain_text('暂时无法预览')
            assert text.is_visible() and text.input_value() == source
            page.unroute(pattern, fail_preview)
            return 'Injected HTTP 503; source and staged attachment remain in editor'
        check('preview_failure_preserves_editor', preview_failure)

        def preview():
            page.locator('[data-preview-toggle]').click()
            output = page.locator('[data-preview-output]')
            expect(output).to_be_visible()
            expect(output.locator('strong')).to_have_text('重点结论')
            output.locator('.katex').first.wait_for()
            assert output.locator('.formula-error').count() == 0
            image = output.locator('img[src^="/static/emoji/"]')
            image.wait_for()
            assert image.evaluate('(el) => el.complete && el.naturalWidth > 0')
            assert image.get_attribute('alt')
            link = output.get_by_role('link', name='hs-synthetic-proof.tex', exact=True)
            assert '/api/v1/me/file-drafts/' in link.get_attribute('href')
            with page.expect_download() as captured:
                link.click()
            assert Path(captured.value.path()).read_bytes() == TEX
            assert text.is_hidden()
            assert text.input_value() == source
            dims = page.evaluate('({client:document.documentElement.clientWidth,scroll:document.documentElement.scrollWidth})')
            assert dims['scroll'] <= dims['client'], dims
            shot('preview')
            page.locator('[data-preview-toggle]').click()
            expect(text).to_be_visible()
            assert text.input_value() == source
            return {'chinese_bold_formula_emoji_attachment_same_preview': True, 'download_matches': True, 'dimensions': dims}
        check('whole_document_preview_and_return', preview)

        def reload():
            page.reload(wait_until='load')
            expect(text).to_have_value(source)
            assert title.input_value() == wanted_title
            assert page.locator('select[name=topicKind]').input_value() == 'proof_attempt'
            assert json.loads(page.locator('[data-file-ids]').input_value()) == json.loads(attachment_state)
            expect(page.locator('[data-file-list]')).to_contain_text('hs-synthetic-proof.tex')
            assert context.request.get(BASE + '/api/v1/me/file-drafts/' + case['attachment'] + '/content').body() == TEX
            shot('reloaded')
            return {'exact_source_title_type_and_attachment_restored': True,
                    'status': page.locator('[data-draft-status]').inner_text()}
        check('draft_reload_exact_mixed_content', reload)

        def submission_recovery():
            pattern = '**/communities/hs-synthetic/compose'
            def fail_post(route):
                if route.request.method == 'POST':
                    route.fulfill(status=503, content_type='text/html; charset=utf-8',
                                  body='<meta charset="utf-8"><h1>HS合成提交失败</h1><p>仅模拟失败，未送达服务端。</p>')
                else:
                    route.continue_()
            page.route(pattern, fail_post)
            page.get_by_role('button', name='提交主题', exact=True).click()
            expect(page.locator('h1')).to_have_text('HS合成提交失败')
            page.unroute(pattern, fail_post)
            page.goto(BASE + '/communities/hs-synthetic/compose', wait_until='load')
            restore = page.locator('[data-draft-restore]')
            expect(restore).to_be_visible()
            restore.click()
            expect(text).to_have_value(source)
            assert title.input_value() == wanted_title
            assert page.locator('[data-file-ids]').input_value() == attachment_state
            shot('recovered')
            return {'failed_post_did_not_reach_server': True, 'unconfirmed_draft_restored_exactly': True}
        check('failed_submission_then_unconfirmed_draft_restore', submission_recovery)

        def publish():
            with page.expect_request(lambda req: req.method == 'POST' and urlsplit(req.url).path == '/communities/hs-synthetic/compose') as sent:
                page.get_by_role('button', name='提交主题', exact=True).click()
            submitted_source = parse_qs(sent.value.post_data, keep_blank_values=True)['sourceMarkdown'][0]
            assert submitted_source.replace('\r\n', '\n') == source, {'submitted': submitted_source, 'editor': source}
            page.wait_for_url('**/account/posts?*')
            row = page.locator('li').filter(has_text=wanted_title)
            row.get_by_role('link', name='查看', exact=True).click()
            page.wait_for_url('**/discussions/*')
            topic = int(urlsplit(page.url).path.rstrip('/').split('/')[-1])
            case['topic_id'] = topic
            opening = page.locator('#post-1')
            expect(opening).to_contain_text('合成中文输入')
            expect(opening.locator('strong')).to_have_text('重点结论')
            opening.locator('.katex').first.wait_for()
            image = opening.locator('img[src^="/static/emoji/"]')
            image.scroll_into_view_if_needed()
            expect(image).to_have_js_property('complete', True)
            assert image.evaluate('(el) => el.naturalWidth > 0'), 'Published emoji failed to load'
            attachment = case['attachment']
            assert context.request.get(BASE + f'/api/v1/attachments/{attachment}/content').body() == TEX
            api = context.request.get(BASE + f'/api/v1/discussions/{topic}')
            assert api.status == 200
            assert api.json()['posts'][0]['sourceMarkdown'] == submitted_source, {'published': api.json()['posts'][0]['sourceMarkdown'], 'submitted': submitted_source}
            dims = page.evaluate('({client:document.documentElement.clientWidth,scroll:document.documentElement.scrollWidth})')
            assert dims['scroll'] <= dims['client'], dims
            shot('published')
            case['topic_id'] = topic
            return {'topic_id': topic, 'exact_submitted_source': True,
                    'editor_source_equal_after_html_form_crlf_normalization': True,
                    'submitted_crlf_count': submitted_source.count('\r\n'),
                    'attachment_bytes_match': True, 'dimensions': dims}
        check('publish_same_mixed_post_and_download', publish)

        def reply_flow(quoted):
            topic = case['topic_id']
            page.goto(BASE + f'/discussions/{topic}', wait_until='load')
            if quoted:
                page.locator('#post-1').get_by_role('link', name='引用此楼', exact=True).click()
                expect(page.locator('h1')).to_have_text('引用第 1 楼')
                origin = page.get_by_role('link', name='查看原楼', exact=True)
                assert origin.get_attribute('href').endswith(f'/discussions/{topic}?postNumber=1#post-1')
                assert page.locator('textarea[name=excerpt]').input_value()
            else:
                page.get_by_role('link', name='回复讨论', exact=True).click()
                expect(page.locator('h1')).to_have_text('回复讨论')
            reply = page.locator('textarea[name=sourceMarkdown]')
            label = '引用' if quoted else '普通'
            reply_source = f'HS合成{label}回复：交换律 ' + r'\(a+b=b+a\) :emoji[compass-cat-wave]:'
            reply.fill(reply_source)
            pos = reply_source.index(label)
            selected(reply, pos, pos + len(label))
            page.get_by_role('button', name='粗体', exact=True).click()
            reply_source = reply_source.replace(label, '**' + label + '**', 1)
            assert reply.input_value() == reply_source, 'Reply format click did not apply'
            page.locator('[data-preview-toggle]').click()
            output = page.locator('[data-preview-output]')
            expect(output).to_be_visible()
            output.locator('.katex').first.wait_for()
            page.locator('[data-preview-toggle]').click()
            expect(reply).to_be_visible()
            assert reply.input_value() == reply_source
            button_name = '发表引用' if quoted else '发表回复'
            page.get_by_role('button', name=button_name, exact=True).click()
            page.wait_for_url(re.compile(r'/discussions/' + str(topic) + r'\?postNumber=\d+#post-\d+$'))
            floor = int(urlsplit(page.url).fragment.removeprefix('post-'))
            opening = page.locator(f'#post-{floor}')
            expect(opening.locator('strong')).to_have_text(label)
            opening.locator('.katex').first.wait_for()
            api = context.request.get(BASE + f'/api/v1/discussions/{topic}')
            post = next(post for post in api.json()['posts'] if post['postNumber'] == floor)
            assert post['sourceMarkdown'] == reply_source
            dims = page.evaluate('({client:document.documentElement.clientWidth,scroll:document.documentElement.scrollWidth})')
            assert dims['scroll'] <= dims['client'], dims
            shot('quoted-reply' if quoted else 'ordinary-reply')
            if quoted:
                back = opening.get_by_role('link', name=f'引用讨论 {topic} 第 1 楼', exact=True)
                back.click()
                page.wait_for_url(f'**/discussions/{topic}?postNumber=1#post-1')
                assert page.locator('#post-1').is_visible()
                shot('original-backlink')
            return {'topic_id': topic, 'post_number': floor, 'ordinary_click_submission': True,
                    'exact_mixed_source_published': True, 'quote_to_original': quoted, 'dimensions': dims}
        check('ordinary_reply_format_preview_and_real_submit_click', lambda: reply_flow(False))
        check('quoted_reply_real_submit_click_and_original_backlink', lambda: reply_flow(True))
        def browser_clean():
            assert not errors, errors
            assert not blocked, blocked
            return {'page_errors': errors, 'external_requests': blocked}
        check('no_browser_errors_or_external_requests', browser_clean)
    except Exception as error:
        failures.append({'name': 'case_setup_or_unhandled', 'error': f'{type(error).__name__}: {error}', 'trace': traceback.format_exc()[-2500:]})
    finally:
        if failures:
            try:
                shot('failure')
            except Exception:
                pass
        case['passed'] = not failures
        context.close()
    return case


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ['HS_CHROME'], headless=True)
        result = {'browser': 'Chrome via Python Playwright', 'version': browser.version,
                  'cases': [run_case(browser, width) for width in (1100, 390)]}
        browser.close()
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
