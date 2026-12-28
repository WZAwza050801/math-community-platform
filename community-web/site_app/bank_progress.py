"""Read-only progress and matching question-bank filters for the pinned expert queue."""
from collections import Counter
from datetime import datetime
from urllib.parse import urlencode

from site_app.campus_audit_reading import KINDS
from site_app.read_api import NEWS_TIMEZONE


ROOT = '/staff/bank-progress'
HISTORY = {'assign':'分配', 'claim':'自主认领', 'submit':'提交复核', 'agree':'复核通过票',
           'return':'退回修订', 'publish':'批准入库'}
METRICS = {'assigned':'已有主审', 'first':'待首次复核', 'second':'待第二人复核',
           **{key:'历史 · '+label for key,label in HISTORY.items()}}
STAGES = [('open','待认领'),('editing','主审修订中'),('first','待首次复核'),('second','待第二人复核'),
          ('returned','退回待修订'),('ready','待发布'),('released','已批准入库')]


def tasks(db, request, who):
    return db.execute("""SELECT t.*,u.handle,r.version,coalesce(r.review,'snapshot') AS release,
              e.title AS published_title,
              (SELECT COUNT(*) FROM expert_votes v WHERE v.uid=t.uid AND v.number=t.draft) AS votes,
              EXISTS(SELECT 1 FROM expert_votes v WHERE v.uid=t.uid AND v.number=t.draft AND v.actor=?) AS voted
              FROM expert_tasks t LEFT JOIN users u ON t.owner=u.forum_user_id
              LEFT JOIN trial_releases r ON r.uid=t.uid
              LEFT JOIN trial_editions e ON e.uid=r.uid AND e.version=r.version WHERE t.snapshot=?""",
              (who,request.app.state.expert_snapshot))


def events(db, snapshot):
    result = {}
    for uid,action,n in db.execute("""SELECT e.uid,e.action,count(*) FROM expert_events e
            JOIN expert_tasks t USING(uid) WHERE t.snapshot=? GROUP BY e.uid,e.action""",(snapshot,)):
        if action in HISTORY:
            result.setdefault(uid,{})[action] = n
    return result


def matches(task, metric, log):
    if metric=='assigned':
        return bool(task['owner'])
    if metric in ('first','second'):
        return task['state']=='review' and task['votes']==(0 if metric=='first' else 1)
    return metric in log.get(task['uid'],{})


def link(kind):
    return ROOT+('?'+urlencode({'kind':kind}) if kind in KINDS else '')


def report(db, request, user, bank):
    index = request.app.state.expert_index
    kind = request.query_params.get('kind','')
    if kind not in KINDS:
        kind = ''
    log = events(db,request.app.state.expert_snapshot)
    revised = request.app.state.campus_library.active(db)
    kinds,counts,releases,grades,issues = (Counter() for _ in range(5))
    operations = Counter()
    people = {}
    latest = ''
    for task in tasks(db,request,user['forum_user_id']):
        uid,state = task['uid'],task['state']
        item = index[uid]
        kinds[item['kind']] += 1
        if kind and kind!=item['kind']:
            continue
        counts['total'] += 1
        counts[state] += 1
        releases[task['release']] += 1
        counts['revised'] += uid in revised
        if state!='released':
            grades[item['grade']] += 1
            issues.update(dict.fromkeys(item['pending'],1))
        for key in METRICS:
            if matches(task,key,log):
                counts[key] += 1
        operations.update(log.get(uid,{}))
        if task['handle'] and task['owner']:
            load = people.setdefault(task['handle'],Counter())
            load['total'] += 1
            load[state] += 1
        latest = max(latest,task['updated'])

    def href(**filters):
        query = urlencode({k:v for k,v in dict(kind=kind,**filters).items() if v})
        return bank+('?'+query if query else '')

    stages = [(key,label,href(metric=key) if key in METRICS else href(state=key)) for key,label in STAGES]
    owners = sorted(people.items(),key=lambda pair:(-pair[1]['total'],pair[0].casefold()))
    return dict(board=True,kind=kind,kind_counts=kinds,size=sum(kinds.values()),counts=counts,
                releases_count=releases,grade_counts=grades,issues=issues.most_common(),pending=sum(issues.values()),
                operations=operations,history_labels=HISTORY,stages=stages,owners=owners,href=href,scope_url=link,
                latest=latest,generated=datetime.now(NEWS_TIMEZONE).strftime('%Y-%m-%d %H:%M'))
