import pytest

from site_app.problem_editorial_batch import build_markdown


def test_structure_preserves_original_text_and_rejects_ambiguous_boundaries():
    source = 'Assume n >= 2. Is X finite? It is known when n = 2.'
    proposed = {'title': 'Is X finite?', 'sections': [
        {'before': 'Is X finite?', 'kind': 'question'},
        {'before': 'It is known when n = 2.', 'kind': 'background'},
    ]}
    markdown = build_markdown(source, proposed)
    assert '### Question\n\nIs X finite?' in markdown
    assert '### Background\n\nIt is known when n = 2.' in markdown
    assert 'Assume n >= 2.' in markdown
    with pytest.raises(ValueError):
        build_markdown('Repeat. Repeat.', {'title': 'A title', 'sections': [
            {'before': 'Repeat.', 'kind': 'question'}]})
    with pytest.raises(ValueError):
        build_markdown(source, {'title': 'A title', 'sections': [
            {'before': 'Does not exist', 'kind': 'question'}]})
    with pytest.raises(ValueError):
        build_markdown(source, {'title': 'A title', 'sections': [
            {'before': 'Is X finite?', 'kind': 'invented'}]})


def test_rejects_unstructured_long_source_and_malicious_generated_title():
    with pytest.raises(ValueError):
        build_markdown('x' * 500, {'title': 'A title', 'sections': []})
    with pytest.raises(ValueError):
        build_markdown('The source.', {'title': 'Title\n### injected', 'sections': []})
