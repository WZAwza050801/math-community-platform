import pytest

from scripts.research_card_excerpt_pilot_l188 import candidate
from site_app.problem_editorial_store import MARKER


def test_title_is_literal_unique_source_excerpt_and_body_is_unchanged():
    source='The source studies regularity of smooth solutions. Is $x>0$?'
    title,markdown=candidate(source,{'title_excerpt':'regularity of smooth solutions'})
    assert title=='regularity of smooth solutions'
    assert markdown==MARKER+'\n## '+title+'\n\n'+source


@pytest.mark.parametrize('source,title',[
    ('A repeated literal repeated literal is present.','repeated literal'),
    ('A sentence about smooth solutions.','fabricated research statement'),
    ('A sentence about smooth solutions.','mooth solutions'),
    (r'Consider $long mathematical expression$ here.', 'long mathematical expression'),
    ('A sentence about x_1 and related algebra.', 'x_1 and related algebra'),
])
def test_unsafe_or_invented_titles_are_rejected(source,title):
    with pytest.raises(ValueError):candidate(source,{'title_excerpt':title})


def test_empty_title_abstains_without_creating_a_draft():
    assert candidate('Some source text.',{'title_excerpt':''})==('','')
