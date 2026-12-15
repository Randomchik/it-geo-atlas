"""Check edit locality and simulate growth using temporary v2 work folders."""
from collections import Counter
from pathlib import Path
import json
import shutil
import tempfile
import xml.etree.ElementTree as ET

from build import OUT, LEVELS, cell, read_topics, overview, build
from atlas_tools.compact import plan, reserve, bind, validate


def nodes(path):
    root=ET.parse(path).find("diagram[@id='minion-atlas']/mxGraphModel/root")
    result={}
    parents={node.get('id'): cell(node).get('parent') for node in root}
    for node in root:
        uid=node.get('id')
        owner=uid
        while parents.get(owner) and parents[owner]!='0':
            owner=parents[owner]
        node.tail=None
        result[uid]=(owner,ET.tostring(node))
    return result


def change(before,after):
    missing=set(before)-set(after)
    changed=[uid for uid in after if uid in before and after[uid]!=before[uid]]
    added=after.keys()-before.keys()
    return dict(removed=sorted(missing),edited=sorted(changed),added=sorted(added),
                layers=dict(Counter(after[k][0] for k in [*added,*changed])))


def growth(source,domain,recipe):
    history=[]
    with tempfile.TemporaryDirectory(dir='atlas-work',prefix='pilot-') as tmp:
        folder=Path(tmp)
        for file in ['draft.drawio','geography.json']:
            shutil.copyfile(source/file,folder/file)
        for i in range(1,7):
            xml=folder/'draft.drawio'
            geo=folder/'geography.json'
            proposal=plan(xml.read_bytes(),json.loads(geo.read_bytes()),domain,recipe['source'],1840,1040)
            entry=reserve(folder,proposal,'Пример '+str(i))
            tree=ET.parse(xml)
            diagram=tree.find("diagram[@id='minion-atlas']/mxGraphModel/root")
            uid='probe-'+str(i)
            probe=ET.SubElement(diagram,'mxCell',id=uid,vertex='1',parent='layer-'+str(recipe['source']),value='Тест')
            ET.SubElement(probe,'mxGeometry',{'as':'geometry','x':str(proposal['x']+80),
                          'y':str(proposal['y']+150),'width':'220','height':'70'})
            tree.write(xml,encoding='utf-8',xml_declaration=True)
            bind(folder,entry['address'],[uid])
            reg=json.loads(geo.read_bytes())
            validate(xml.read_bytes(),reg)
            items={e.get('id'):e for e in diagram}
            rows=read_topics(items,reg,recipe['source'],recipe['domains'])
            step=dict(address=entry['address'],count=sum(t['domain']==domain for t in rows))
            history.append(step)
            _,entries=overview(recipe,{t['address']:t for t in rows})
            groups=[key for _,key,*rest in entries if key.startswith('group:')]
            if groups:
                assert groups==['group:'+domain]
                step['group']=groups[0]
                if domain=='runtime':
                    build('growth',folder.name)
                break
        assert 'group' in history[-1]
    return history


if __name__=='__main__':
    dirs=[Path('atlas-work')/key for key in ('geo07-base','geo07-author')]
    source=change(*(nodes(d/'draft.drawio') for d in dirs))
    pilot=change(*(nodes(OUT/f'{key}.drawio') for key in ('base','atlas')))
    assert not source['removed'] and not pilot['removed']
    assert set(source['layers']) <= {'layer-3','base'}
    assert set(pilot['layers'])=={'layer-1','layer-2'}
    assert all(uid.startswith(('regions-1','entry-1-')) for uid in pilot['edited'])
    assert (OUT/'base-3.svg').read_bytes()==(OUT/'atlas-3.svg').read_bytes()
    results={'v2':source,'prototype':pilot,'growth':{}}
    for recipe in LEVELS:
        for domain in recipe['domains']:
            key=f"{domain}.{recipe['source']}"
            results['growth'][key]=growth(dirs[1],domain,recipe)
            print(key,results['growth'][key])
    (OUT/'audit.json').write_text(json.dumps(results,indent=2,ensure_ascii=False))
    print('source',source['layers'],'output',pilot['layers'])
