import pytest
import json
import sqlite3

from scripts import research_format_pilot_l188 as pilot
from scripts.research_format_pilot_l188 import build_candidate
from site_app.problem_editorial_store import MARKER, digest


def test_model_only_places_breaks_without_changing_source_or_formula():
    original = MARKER+'\n## Example\n\nLet $x>0$. Does $x^2>0$ hold? The source asks this question.'
    result = build_candidate(original, {'break_before':['Does $x^2>0$ hold?', 'The source asks this question.']})
    assert result == MARKER+'\n## Example\n\nLet $x>0$.\n\nDoes $x^2>0$ hold?\n\nThe source asks this question.'
    assert result.replace('\n\nDoes',' Does').replace('\n\nThe source',' The source') == original


@pytest.mark.parametrize('proposal', [
    {'break_before':['x>0$. Does']},
    {'break_before':['Let $x>0$']},
    {'break_before':['not in the source']},
    {'break_before':['Does $x^2>0$ hold?', 'Does $x^2>0$ hold?']},
    {'break_before':['The source asks this question.', 'Does $x^2>0$ hold?']},
    {'break_before':['Does $x^2>0$ hold?'], 'invented_claim':'x'},
])
def test_invalid_or_ambiguous_boundaries_are_rejected(proposal):
    original = MARKER+'\n## Example\n\nLet $x>0$. Does $x^2>0$ hold? The source asks this question.'
    with pytest.raises(ValueError):
        build_candidate(original, proposal)


def test_display_math_and_existing_headings_are_preserved():
    original = MARKER+'\n## Title\n\nFirst part. Consider\n\n$$x+1=2.$$\n\n### Result\n\nGiven $x=1$. Next sentence.'
    result = build_candidate(original, {'break_before':['Next sentence.']})
    assert '$$x+1=2.$$' in result and '### Result' in result and '$x=1$' in result
    assert result.endswith('Given $x=1$.\n\nNext sentence.')


def test_ambiguous_dollar_or_code_is_not_reformatted():
    for body in (r'Price $500 and $x$. Next sentence.', r'Text `$x$`. Next sentence.', r'Broken $ \lim x $. Next sentence.'):
        with pytest.raises(ValueError):
            build_candidate(MARKER+'\n## Title\n\n'+body, {'break_before':['Next sentence.']})


def test_job_resumes_without_repeating_paid_requests(tmp_path, monkeypatch):
    site, editorial, sample, job = (tmp_path / n for n in ('site.db','draft.db','sample.json','job.db'))
    source = 'Let x be positive. Is x squared positive?'
    markdown = MARKER+'\n## Title\n\n'+source
    with sqlite3.connect(site) as db:
        db.executescript('CREATE TABLE problems(problem_uid TEXT, statement TEXT); CREATE TABLE research_meta(uid TEXT, rep_label TEXT, rep_paper_status TEXT);')
        db.execute('INSERT INTO problems VALUES (?,?)', ('p1',source))
        db.execute('INSERT INTO research_meta VALUES (?,?,?)', ('p1','problem','unknown'))
    with sqlite3.connect(editorial) as db:
        db.execute('CREATE TABLE editorial(uid TEXT,source_hash TEXT,draft_source_hash TEXT,title TEXT,markdown TEXT,revision INTEGER,status TEXT,in_source INTEGER)')
        db.execute('INSERT INTO editorial VALUES (?,?,?,?,?,?,?,?)', ('p1',digest(source),digest(source),'Title',markdown,1,'pending_review',1))
    sample.write_text(json.dumps([{'kind':'canonical','uid':'p1'}]), encoding='utf-8')
    pilot.create_job(site,editorial,sample,job)
    monkeypatch.setenv('DEEPSEEK_API_KEY','test-key')
    calls=[]
    def fake_request(item,key):
        calls.append(item['uid'])
        return {'state':'no_change','usage':{'prompt_tokens':100,'completion_tokens':10},'unknown_usage':False,
                'elapsed_ms':1,'breaks_json':'{}','candidate_sha256':digest(item['markdown']),'error':''}
    monkeypatch.setattr(pilot,'_request',fake_request)
    first=pilot.run_job(site,editorial,job,1,False,False)
    second=pilot.run_job(site,editorial,job,1,False,False)
    assert calls==['p1'] and first==second
    assert first['input_tokens']==100 and first['output_tokens']==10 and first['attempts']==1
    with sqlite3.connect(job) as db:
        db.execute("UPDATE tasks SET state='inflight',attempts=1,unknown_usage=0")
    assert pilot.run_job(site,editorial,job,1,False,False)['inflight_unaccounted']==1
    retried=pilot.run_job(site,editorial,job,1,False,True)
    assert retried['unknown_usage']==1 and retried['attempts']==2 and calls==['p1','p1']
