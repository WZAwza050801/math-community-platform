import sqlite3
import pytest

from scripts import research_raw_math_pilot_l188 as pilot
from scripts.research_raw_math_pilot_l188 import add_delimiters, filter_proposal
from site_app.problem_editorial_store import digest
from site_app.research_aux_math_l188 import renderer_sha256


def test_only_adds_math_delimiters_around_verbatim_source():
    source=r'Consider \alpha+\beta and $x$. Is \gamma>0?'
    candidate,expressions=add_delimiters(source,{'math':[r'\alpha+\beta',r'\gamma>0']})
    assert candidate==r'Consider $\alpha+\beta$ and $x$. Is $\gamma>0$?'
    assert expressions==[r'\alpha+\beta',r'\gamma>0']


@pytest.mark.parametrize('source,proposal',[
    (r'Take $\alpha$.',{'math':[r'\alpha']}),
    (r'Take \alpha and \alpha.',{'math':[r'\alpha']}),
    (r'Take x\alpha.',{'math':[r'\alpha']}),
    (r'Take \alpha.',{'math':[r'\beta']}),
    (r'Take \alpha.',{'math':[r'\alpha'],'extra':'new'}),
    (r'Take \alpha.',{'math':[r'\alpha',r'\alpha']}),
])
def test_rejects_non_source_ambiguous_or_unsafe_expressions(source,proposal):
    with pytest.raises(ValueError):add_delimiters(source,proposal)


def test_unique_context_locates_a_repeated_expression():
    source=r'First \alpha is positive; second \alpha is negative.'
    candidate,_=add_delimiters(source,{'math':[{'text':r'\alpha','context':r'second \alpha is'}]})
    assert candidate==r'First \alpha is positive; second $\alpha$ is negative.'


def test_valid_suggestions_survive_an_ambiguous_neighbor():
    source=r'First \alpha then \beta and \alpha again.'
    proposal={'math':[r'\alpha',r'\beta']}
    accepted,rejected=filter_proposal(source,proposal)
    assert accepted=={'math':[r'\beta']} and rejected==1


@pytest.mark.parametrize('expression', [
    r'\rho: X -> X \otimes H',
    r'\alpha is positive',
    r'k\equiv 1 mod 4',
    r'λ_π-isotypical component of RΠ^r_{G,!}\bar Q_l',
])
def test_english_or_plain_ascii_operators_are_not_converted_to_math(expression):
    with pytest.raises(ValueError):
        add_delimiters('Start '+expression+'.',{'math':[expression]})


def test_ascii_mode_requires_math_structure_and_rejects_set_braces():
    source='Let x_1=2 and set {x_2:x_2>0}.'
    candidate,_=add_delimiters(source,{'math':['x_1=2']},allow_ascii=True)
    assert candidate=='Let $x_1=2$ and set {x_2:x_2>0}.'
    with pytest.raises(ValueError):add_delimiters(source,{'math':['x_1=2']})
    with pytest.raises(ValueError):add_delimiters(source,{'math':['{x_2:x_2>0}']},allow_ascii=True)
    for expression in ('d_Phi(A)>0','pi=pi_1(M)','div u = 0',r'X \ Y=Z'):
        with pytest.raises(ValueError):add_delimiters('Start '+expression+'.',{'math':[expression]},allow_ascii=True)


def test_uncertain_requests_require_explicit_retry_and_track_missing_usage(tmp_path,monkeypatch):
    site,editorial,job=(tmp_path/n for n in ('site.db','draft.db','job.db'))
    source=r'Let \alpha be positive.'
    with sqlite3.connect(site) as db:
        db.execute('CREATE TABLE research_cards(id TEXT,statement TEXT,canonical_uid TEXT)')
        db.execute('INSERT INTO research_cards VALUES(?,?,NULL)',('card',source))
    with sqlite3.connect(editorial) as db:
        db.execute('CREATE TABLE card_editorial_history(card_id TEXT)')
    with sqlite3.connect(job) as db:
        db.executescript('''CREATE TABLE tasks(uid TEXT PRIMARY KEY,source_hash TEXT,state TEXT,attempts INTEGER,input_tokens INTEGER,
            output_tokens INTEGER,unknown_usage INTEGER,elapsed_ms INTEGER,proposal TEXT,candidate_hash TEXT,error TEXT);
            CREATE TABLE manifest(model TEXT,renderer_sha256 TEXT); CREATE TABLE prompt_manifest(version TEXT);''')
        db.execute('INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?,?)',('card',digest(source),'inflight',1,0,0,0,0,'','',''))
        db.execute('INSERT INTO manifest VALUES(?,?)',(pilot.MODEL,renderer_sha256()))
        db.execute('INSERT INTO prompt_manifest VALUES(?)',(pilot.PROMPT_VERSION,))
    monkeypatch.setenv('DEEPSEEK_API_KEY','test-key')
    calls=[]
    def fake(uid,text,key,prompt):
        calls.append(uid)
        return {'state':'no_change','usage':{'prompt_tokens':10,'completion_tokens':2},'unknown_usage':False,
                'elapsed_ms':1,'proposal':'{}','candidate_hash':digest(text),'error':''}
    monkeypatch.setattr(pilot,'_request',fake)
    untouched=pilot.run(site,editorial,job,1)
    assert untouched['inflight_unaccounted']==1 and calls==[]
    retried=pilot.run(site,editorial,job,1,retry_uncertain=True)
    assert calls==['card'] and retried['usage'][:4]==(2,10,2,1)
