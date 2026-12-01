import json
import sqlite3

import pytest

from scripts import research_damaged_source_reformat_l188 as worker
from scripts import research_raw_math_pilot_l188 as raw_pilot
from scripts import research_format_pilot_l188 as format_pilot
from scripts import research_card_excerpt_pilot_l188 as excerpt_pilot
from site_app.problem_editorial_store import MARKER, digest
from test_research_damaged_source_reformat_l188 import batch


@pytest.fixture
def followup(batch,tmp_path):
    site,editorial,job,_,_=batch
    source='Consider x^2 and y_1 near the origin. Then the condition is fixed.'
    draft=MARKER+'\n## Machine topic\n\nConsider $x^2$ and y_1 near the origin.\n\nThen the condition is fixed.'
    provenance=json.dumps({'kind':'l188_source_exact_partial_paragraphs_v1','title_origin':'source'})
    with sqlite3.connect(site) as db:db.execute('UPDATE problems SET statement=?',(source,))
    with sqlite3.connect(editorial) as db:
        db.execute('UPDATE editorial SET source_hash=?,draft_source_hash=?,markdown=?,provenance=?',(digest(source),digest(source),draft,provenance))
        db.execute('UPDATE editorial_history SET source_hash=?,markdown=?,provenance=?',(digest(source),draft,provenance))
        db.execute('UPDATE editorial_machine_review SET source_hash=?',(digest(source),))
    with sqlite3.connect(tmp_path/'r') as db:db.execute('CREATE TABLE research_reviews(uid TEXT)')
    return site,editorial,job,source,draft


def test_followup_retains_existing_math_paragraphs_origin_and_replay(followup,tmp_path,monkeypatch):
    site,editorial,job,source,draft=followup
    with worker.profile_mode('source-followup'):
        assert worker.create(site,editorial,job,reviews=tmp_path/'r')['prepared']==1
        proposal={'math':[{'text':'y_1','context':'and y_1 near the origin.'}]}
        revised,_=worker.build_candidate(draft,proposal)
        with sqlite3.connect(job) as db:
            db.execute("UPDATE tasks SET state='ready',breaks_json=?,candidate_sha256=?,attempts=1",(json.dumps(proposal),digest(revised)))
        report=worker.preview(site,editorial,[job],reviews=tmp_path/'r')
        assert len(report['items'])==1 and report['items'][0]['expressions']==1
        monkeypatch.setattr(worker,'backup',lambda *args:None)
        assert worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b')['applied']==1
        with sqlite3.connect(tmp_path/'r') as db:db.execute("INSERT INTO research_reviews VALUES('p1')")
        assert worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b2')['already_applied']==1
    with sqlite3.connect(editorial) as db:
        markdown,provenance,revision=db.execute('SELECT markdown,provenance,revision FROM editorial').fetchone()
        assert markdown==revised and '$x^2$' in markdown and '$y_1$' in markdown and '\n\nThen' in markdown
        assert json.loads(provenance)['kind']=='l188_source_exact_partial_paragraphs_v1'
        assert json.loads(provenance)['title_origin']=='source' and revision==2
        assert db.execute('SELECT markdown FROM editorial_history WHERE revision=1').fetchone()[0]==draft
        assert 'Check original.' in db.execute('SELECT notes FROM editorial_machine_review WHERE revision=2').fetchone()[0]


def test_followup_rejects_changed_source_manual_history_and_human_review(followup,tmp_path):
    site,editorial,job,_,_=followup
    with worker.profile_mode('source-followup'):
        with sqlite3.connect(tmp_path/'r') as db:db.execute("INSERT INTO research_reviews VALUES('p1')")
        assert worker.create(site,editorial,job,reviews=tmp_path/'r')['prepared']==0
        with sqlite3.connect(tmp_path/'r') as db:db.execute('DELETE FROM research_reviews')
        with sqlite3.connect(editorial) as db:db.execute("UPDATE editorial SET markdown=markdown||' altered'")
        assert worker.create(site,editorial,tmp_path/'changed.db',reviews=tmp_path/'r')['prepared']==0


def test_followup_rejects_manual_history_and_late_human_review(followup,tmp_path,monkeypatch):
    site,editorial,job,source,draft=followup
    with worker.profile_mode('source-followup'):
        assert worker.create(site,editorial,job,reviews=tmp_path/'r')['prepared']==1
        proposal={'math':[{'text':'y_1','context':'and y_1 near the origin.'}]}
        revised,_=worker.build_candidate(draft,proposal)
        with sqlite3.connect(job) as db:db.execute("UPDATE tasks SET state='ready',breaks_json=?,candidate_sha256=?,attempts=1",(json.dumps(proposal),digest(revised)))
        report=worker.preview(site,editorial,[job],reviews=tmp_path/'r')
        def add_review(*args):
            with sqlite3.connect(tmp_path/'r') as db:db.execute("INSERT INTO research_reviews VALUES('p1')")
        monkeypatch.setattr(worker,'backup',add_review)
        with pytest.raises(ValueError):worker.apply(report,site,editorial,[job],tmp_path/'m',tmp_path/'r',tmp_path/'b')
        with sqlite3.connect(editorial) as db:
            assert db.execute('SELECT markdown,revision FROM editorial').fetchone()==(draft,1)
            db.execute("INSERT INTO editorial_history VALUES('p1',0,?,'Manual','Manual','draft','{}')",(digest(source),))
        with pytest.raises(ValueError):worker.preview(site,editorial,[job],reviews=tmp_path/'r')


def test_followup_rejects_source_dollar_and_source_mismatch(followup,tmp_path):
    site,editorial,_,source,_=followup
    with worker.profile_mode('source-followup'):
        with sqlite3.connect(site) as db:db.execute('UPDATE problems SET statement=?',(source+' $x$',))
        with sqlite3.connect(editorial) as db:
            db.execute('UPDATE editorial SET source_hash=?,draft_source_hash=?',(digest(source+' $x$'),digest(source+' $x$')))
            db.execute('UPDATE editorial_history SET source_hash=?',(digest(source+' $x$'),))
        assert worker.create(site,editorial,tmp_path/'dollar.db',reviews=tmp_path/'r')['prepared']==0


def test_request_exception_does_not_save_header_or_key(monkeypatch):
    secret='fixture-secret-value'
    def fail(*args,**kwargs):raise ValueError('invalid header '+secret)
    monkeypatch.setattr(raw_pilot.urllib.request,'Request',fail)
    raw=raw_pilot._request('p1','A value x^2.',secret,raw_pilot.ASCII_PROMPT_VERSION)
    item={'source':'A value x^2.','label':'question','source_status':'unknown','markdown':MARKER+'\n## Title\n\nA value x^2.'}
    formatted=format_pilot._request(item,secret)
    excerpt=excerpt_pilot._request('p1','A value x^2.','question','unknown',secret)
    assert raw['error']=='invalid_response' and formatted['error']=='invalid_response' and excerpt['error']=='invalid_response'
    assert all(secret not in json.dumps(x) for x in (raw,formatted,excerpt))


def test_model_runner_strips_transport_newlines(followup,tmp_path,monkeypatch):
    site,editorial,job,_,_=followup
    calls=[]
    def request(item,key):
        calls.append(key)
        return {'state':'no_change','usage':{'prompt_tokens':1,'completion_tokens':1},'unknown_usage':False,
                'elapsed_ms':1,'proposal':'','candidate_hash':'','error':''}
    monkeypatch.setattr(worker,'pilot_request',request)
    monkeypatch.setenv('DEEPSEEK_API_KEY','  fixture-key\r\n')
    with worker.profile_mode('source-followup'):
        assert worker.create(site,editorial,job,reviews=tmp_path/'r')['prepared']==1
        assert worker.run(site,editorial,job,1)['states']=={'no_change':1}
    assert calls==['fixture-key']


def test_followup_does_not_reinterpret_ambiguous_dual_or_sum():
    source='Take y_i*(T v_i) > 0 and Σ_{i=1}^m y_i > 0.'
    draft=MARKER+'\n## Topic\n\n'+source
    proposal={'math':[{'text':'y_i*(T v_i) > 0','context':'Take y_i*(T v_i) > 0 and'},
                      {'text':'Σ_{i=1}^m y_i > 0','context':'and Σ_{i=1}^m y_i > 0.'}]}
    with worker.profile_mode('source-followup'):
        assert worker.source_proposal(source,draft,proposal)=={'math':[]}


def test_followup_skips_digit_suffix_without_explicit_subscript():
    source='The equation f(x12, x23) = x34 holds.'
    draft=MARKER+'\n## Topic\n\n'+source
    proposal={'math':[{'text':'f(x12, x23) = x34','context':'equation f(x12, x23) = x34 holds.'}]}
    with worker.profile_mode('source-followup'):
        assert worker.source_proposal(source,draft,proposal)=={'math':[]}


def test_followup_skips_combining_marks_and_unicode_subscripts():
    source='Use π₁(C) → G_K and g_0 = g_{S³×S³}.'
    draft=MARKER+'\n## Topic\n\n'+source
    proposal={'math':[{'text':'π₁(C) → G_K','context':'Use π₁(C) → G_K and'},
                      {'text':'g_0 = g_{S³×S³}','context':'and g_0 = g_{S³×S³}.'}]}
    with worker.profile_mode('source-followup'):
        assert worker.source_proposal(source,draft,proposal)=={'math':[]}
