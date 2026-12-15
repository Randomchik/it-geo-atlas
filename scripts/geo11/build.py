"""Rebuild the reviewed canon-11 draft from the concentric-10 revision."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import xml.etree.ElementTree as ET
from atlas_tools.__main__ import dump,index
from scripts.geo10.overview import cell,overview_ids,rebuild,go
from scripts.geo11 import cloud,execution,network,host,edges
from scripts.geo11.model import Map,WORK

HERE=Path(__file__).parent
SOURCE='bdee279b73cd12f36166b47e9150e9683143aa891779613ade029b2b76f10234'


def assemble():
    before=(WORK/'before.drawio').read_bytes()
    assert sha256(before).hexdigest()==SOURCE and not (WORK/'applied.json').exists()
    m=Map()
    for module in (network,host,cloud,execution):
        module.edit(m)
    m.edge('queue-placement-instance-b','queue-placement-instance-b2','один сервис, разные хосты','related')
    m.edge('queue-placement-service-a','queue-placement-queue-budget','учёт CPU и RAM','related')
    m.edge('geo11-cloud-allocation','nova-operations-service-measures','поля','related')
    for uid in ('manifest','cloud-configuration-manifest'):
        m.role(uid,'program')
    for uid in ('api','admin-api'):
        m.role(uid,'step')
    m.role('controller','process')
    m.role('scheduler','process')
    m.role('fragmentation','caption')
    m.role('geo11-cloud-admit-request','step')
    m.move('cluster-control-state-v-coordination',1110,541,680,364)
    m.move('cluster-control-observed',780,572,265,89)
    m.move('cluster-control-controller',422,572,275,89)
    m.move('cluster-control-desired',65,572,265,89)
    m.move('cluster-control-stale-info',79,705,950,94)
    m.move('cluster-control-demo-reconcile',386,846,320,58)
    m.move('nova-operations-lifecycle',300,580,1240,280)
    m.move('instance',90,200,205,80)
    m.move('usage-entity',481,200,250,80)
    m.move('stop-before',115,347,255,90)
    m.move('stop-after',481,347,250,90)
    m.move('nova-source',812,153,545,247)
    m.move('lifecycle',105,461,790,72)
    m.move('stop-check',905,456,410,94)
    m.move('nova-operations-run-before',1450,225,280,89)
    m.move('nova-operations-run-after',1450,430,280,89)
    m.label('nova-operations-quota','После STOP проверьте, сколько vCPU остаются выделенными')
    m.move('nova-operations-quota',1125,502,595,85)
    for uid,o in m.nodes.items():
        if uid.startswith('geo11-cloud-') and o.get('label'):
            m.label(uid,o.get('label').replace('\n','<br>'))
    questions=json.loads((HERE/'questions.json').read_bytes())
    assert questions.keys()=={u for u,o in m.nodes.items() if o.get('atlasSource')}
    for uid,q in questions.items():
        assert q.endswith('?')
        m.nodes[uid].set('atlasWhy',q)
    m.move('geo11-cloud-reconcile-delta',757,409,264,102)
    m.move('controller',700,259,275,105)
    m.label('geo11-cloud-reconcile-delta','<b>3 − 2 = 1</b><br>не хватает одной копии')
    m.move('master',1100,278,266,110)
    m.move('reconcile-ops',1440,253,310,130)
    m.move('geo11-cloud-admit-success',1320,488,383,106)
    m.label('geo11-cloud-admit-success','<b>Другой случай</b><br>есть квота и место на хосте')
    m.move('geo11-cloud-queue-distinction',103,624,700,90)
    m.move('geo11-cloud-filter-b',1020,618,689,61)
    m.move('memory-recovered',188,601,585,118)
    edges.edit(m)
    rebuild(m.tree,m.registry)
    result=ET.tostring(m.tree.getroot(),encoding='utf-8',xml_declaration=True)
    old,new=index(before),index(result)
    generated=overview_ids(m.root)
    groups=defaultdict(list)
    for key,value in new.items():
        page,u=key
        if value==old.get(key) or u in generated: continue
        o=m.nodes[u]
        origin=m.address.get(u) or m.address.get(o.get('atlasSource') or cell(o).get('source'))
        if not origin and u.startswith(('go-','section-')):
            origin=next(a for a in m.numbers if go(a)==u.replace('section-','go-'))
        assert origin,u
        groups[m.numbers[origin]].append(u)
    cases=(HERE/'cases.tsv').read_text().splitlines()
    assert len(cases)==len(m.frames)==57
    plan=dict(source='Срез 10 и проверка 57 схем по замечаниям к семи примерам',
              through='Смысл связей, обозначения, переходы и проверка схем L0–L5',
              unavailable=[],inventory=[],mechanisms=[],scenarios=[])
    for i,(t,row) in enumerate(zip(m.frames,cases)):
        ids,q,answer=row.split('\t')
        targets=ids.split()
        addr=t['address']
        assert all(m.numbers[m.address[u]]==i for u in targets),addr
        plan['inventory'].append(dict(fragment=addr,outcome=answer))
        evidence=[dict(fragment=addr,distinction=q,ids=targets,decision='existing',reason='Точки проверки на схеме.')]
        if groups[i]:
            evidence.append(dict(fragment=addr,distinction=answer,ids=sorted(groups[i]),decision='changed',reason='Исправления участников, связей или переходов данного кадра.'))
        plan['mechanisms'].append(dict(question=q,observation=t['label'],path=' → '.join(targets),variation=q,prediction=answer,
                                      alternatives=[],next_questions=[],evidence=evidence))
        plan['scenarios'].append(dict(lod=int(addr.split('.')[1][0]),via=[],entry=go(addr),targets=targets))
    for name,data in [('lesson.json',dump(plan)),('geography.json',dump(m.registry)),('draft.drawio',result)]:
        (WORK/name).write_bytes(data)
    print('frames',len(groups),'links',len(questions),'arrows',Counter(r['kind'] for r in m.registry['paths']))


if __name__=='__main__':
    assemble()
