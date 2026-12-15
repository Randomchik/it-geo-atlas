"""End-to-end authoring checks on a temporary copy of the registered atlas."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET

from atlas_tools.__main__ import TARGET
from atlas_tools.compact import bind, plan, reserve, validate
from atlas_tools.registry import load_registry
from scripts.geo10.overview import connections, go, origin, verify_projection
from scripts.geo10.refresh import refresh


class ConcentricAuthoring(unittest.TestCase):
    def setUp(self):
        Path('atlas-work').mkdir(exist_ok=True)
        self.tmp=TemporaryDirectory(dir=Path('atlas-work').resolve())
        self.addCleanup(self.tmp.cleanup)
        self.folder=Path(self.tmp.name)
        self.xml=self.folder/'draft.drawio'
        self.geo=self.folder/'geography.json'
        self.xml.write_bytes(TARGET.read_bytes())
        self.registry=load_registry(Path.cwd(),self.xml.read_bytes())
        self.geo.write_text(json.dumps(self.registry))

    def test_add_topic_and_return_link(self):
        self.assertFalse(refresh(self.folder))
        proposal=plan(self.xml.read_bytes(),self.registry,'network',3,1840,1040)
        old=self.registry['compact']['slots']
        entry=reserve(self.folder,proposal,'Новое чтение')
        addr=entry['address']
        self.assertNotIn(addr,old)
        tree=ET.parse(self.xml)
        page=tree.find("diagram[@id='minion-atlas']/mxGraphModel/root")
        node=ET.SubElement(page,'mxCell',id='probe',parent='layer-3',vertex='1',value='Чтение')
        ET.SubElement(node,'mxGeometry',x=str(proposal['x']+270),y=str(proposal['y']+120),
                      width='180',height='60',**{'as':'geometry'})
        tree.write(self.xml,encoding='utf-8',xml_declaration=True)
        bind(self.folder,addr,['probe'])
        after=json.loads(self.geo.read_bytes())
        self.assertTrue(old.items() <= after['compact']['slots'].items())
        link=('link-probe','probe','network.4/1','Как эти байты попали в буфер сокета?')
        self.assertTrue(refresh(self.folder,link))
        self.assertFalse(refresh(self.folder))
        tree=ET.parse(self.xml)
        pin=tree.find(f".//object[@id='pin-{addr}']/mxCell/mxGeometry")
        x,y=origin(after['compact']['slots'][addr])
        self.assertEqual((x+360,y+150),(float(pin.get('x'))+78,float(pin.get('y'))+78))
        self.assertIsNone(tree.find(f".//object[@id='{go(addr)}']").get('atlasSource'))
        with self.assertRaisesRegex(ValueError,'свободный ID'):
            refresh(self.folder,link)
        tree.find(".//object[@id='link-probe']").set('atlasSource','network-receive-parser')
        with self.assertRaisesRegex(ValueError,'вне кадра'):
            validate(ET.tostring(tree.getroot(),encoding='utf-8'),after)

    def test_stale_overview_requires_refresh(self):
        tree=ET.parse(self.xml)
        title=tree.find(".//object[@id='title-application.3/2']")
        title.set('label','Случайная ручная подпись')
        tree.write(self.xml,encoding='utf-8',xml_declaration=True)
        with self.assertRaisesRegex(ValueError,'refresh'):
            verify_projection(self.xml.read_bytes(),self.registry)
        self.assertTrue(refresh(self.folder))
        verify_projection(self.xml.read_bytes(),self.registry)
        with self.assertRaisesRegex(ValueError,'уже есть переход'):
            refresh(self.folder,('link-repeat','network-receive-parser','network.4/1','Какие байты?'))

    def test_no_split_or_overlapping_frames(self):
        slots=self.registry['compact']['slots']
        before=ET.parse(self.xml)
        for n in range(6):
            layer=before.find(f".//mxCell[@id='map-{n}']")
            self.assertEqual(layer.get('parent'),'0')
            index=next(
                json.loads(o.get('atlasIndex')) for o in before.iter('object') if o.get('atlasIndex')
                and o.find('mxCell').get('parent')==f'map-{n}')
            self.assertIn(index['home'],[t['address'] for t in index['topics']])
            self.assertEqual({i['address'] for t in index['topics'] for i in t['items']},
                             {a for a in slots if f'.{n}/' in a})
            for t in index['topics']:
                for item in t['items']:
                    self.assertEqual(origin(slots[item['address']]),(t['box']['x'],t['box']['y']))
                for u in index['topics']:
                    if u==t: continue
                    self.assertTrue(abs(u['box']['x']-t['box']['x'])>=1840 or abs(u['box']['y']-t['box']['y'])>=1040)

    def test_rebuild_preserves_unrelated_map_prefixed_ids(self):
        tree=ET.parse(self.xml)
        root=tree.find("diagram[@id='minion-atlas']/mxGraphModel/root")
        ET.SubElement(root,'mxCell',id='map-special',parent='base',value='keep me')
        ET.SubElement(root,'mxCell',id='custom-child',parent='map-special',value='keep child')
        tree.write(self.xml,encoding='utf-8',xml_declaration=True)
        refresh(self.folder)
        tree=ET.parse(self.xml)
        self.assertIsNotNone(tree.find(".//mxCell[@id='map-special']"))
        self.assertIsNotNone(tree.find(".//mxCell[@id='custom-child']"))

    def test_duplicate_ids_are_rejected(self):
        tree=ET.parse(self.xml)
        root=tree.find("diagram[@id='minion-atlas']/mxGraphModel/root")
        ET.SubElement(root,'mxCell',id='duplicate',parent='0')
        ET.SubElement(root,'mxCell',id='duplicate',parent='0')
        with self.assertRaisesRegex(ValueError,'Конфликт ID'):
            from scripts.geo10.overview import rebuild
            rebuild(tree,self.registry)

    def test_connections_preserve_distinct_labels(self):
        topics=[dict(address='network.0/1',label='A',items=[dict(address='network.0/1')]),
                dict(address='application.0/1',label='B',items=[dict(address='application.0/1')])]
        nodes={}
        for uid,text in [('flow-a','Первый путь'),('flow-b','Второй путь')]:
            nodes[uid]=ET.Element('object',id=uid,label=text,relationKind='data')
            ET.SubElement(nodes[uid],'mxCell',edge='1',source='a',target='b')
        result=connections(topics,{'addresses':{'a':'network.0/1','b':'application.0/1'}},nodes)
        self.assertEqual({'Первый путь','Второй путь'},{r['label'] for r in result})

    def test_first_domain_slot_follows_165_degree_axis(self):
        registry=json.loads(json.dumps(self.registry))
        registry['domains'].append({'id':'telemetry','axisX':0,'axisY':0})
        for key in list(registry['compact']['slots']):
            if key.startswith('telemetry.'):
                del registry['compact']['slots'][key]
        proposal=plan(self.xml.read_bytes(),registry,'telemetry',0,1840,1040)
        self.assertEqual(165,registry['compact']['directions']['telemetry'])
        self.assertEqual((3,4),(proposal['column'],proposal['row']))

    def test_portal_markers_do_not_overlap(self):
        refresh(self.folder)
        target=reserve(self.folder,plan(self.xml.read_bytes(),self.registry,'network',3,1840,1040),'Target')
        addr=target['address']
        tree=ET.parse(self.xml); root=tree.find("diagram[@id='minion-atlas']/mxGraphModel/root")
        ET.SubElement(root,'mxCell',id='probe-portal',parent='layer-3',vertex='1',value='Probe')
        ET.SubElement(root[-1],'mxGeometry',x=str(target['x']+200),y=str(target['y']+100),width='120',height='60',**{'as':'geometry'})
        tree.write(self.xml,encoding='utf-8',xml_declaration=True)
        bind(self.folder,addr,['probe-portal'])
        refresh(self.folder,('portal-a','probe-portal','network.4/1','Куда ведёт первый переход?'))
        refresh(self.folder,('portal-b','probe-portal','network.5/1','Куда ведёт второй переход?'))
        tree=ET.parse(self.xml)
        a=tree.find(".//object[@id='portal-a']/mxCell/mxGeometry")
        b=tree.find(".//object[@id='portal-b']/mxCell/mxGeometry")
        self.assertTrue(abs(float(a.get('x'))-float(b.get('x')))>=16 or abs(float(a.get('y'))-float(b.get('y')))>=16)

    def test_audit_detects_missing_meaning_and_projection_drift(self):
        from atlas_tools.canon import audit
        data=self.xml.read_bytes()
        results=audit(data,self.registry)
        self.assertGreaterEqual(sum(r['counts'].get('portals',0) for r in results),195)
        self.assertEqual([r['address'] for r in results if r['findings']],[])
        root=ET.fromstring(data)
        arrow=root.find(".//object[@id='memory-oom-exit']")
        self.assertEqual(arrow.get('relationKind'),'cause')
        arrow.set('label','')
        arrow.set('relationKind','related')
        findings=[message for row in audit(ET.tostring(root,encoding="utf-8"),self.registry) for message in row['findings']]
        self.assertEqual(len([s for s in findings if 'memory-oom-exit' in s]),2)

    def test_cross_group_curves_are_in_edge_coordinates(self):
        from scripts.geo10.migrate import midpoint
        from scripts.geo10.overview import cell
        page=ET.parse(self.xml).find('diagram/mxGraphModel/root')
        nodes={o.get('id'):o for o in page}
        for uid in ('orders-db-select-a','orders-db-select-b','orders-db-reply-a','orders-db-reply-b',
                    'machine-execution-dma-request','machine-execution-dma-irq'):
            c=cell(nodes[uid])
            a,b=[midpoint(nodes,c.get(k),c.get('parent')) for k in ('source','target')]
            point=c.find('mxGeometry/Array/mxPoint')
            self.assertIsNotNone(point,uid)
            for axis,x,y in zip(('x','y'),a,b):
                self.assertLess(abs(float(point.get(axis))-(x+y)/2),660,uid)

    def test_portal_with_map_prefix_survives_refresh(self):
        self.assertTrue(refresh(self.folder,('map-cache-new','network-receive-parser','hardware.5/1',
                                             'Сколько потоков видит ОС?')))
        self.assertFalse(refresh(self.folder))
        tree=ET.parse(self.xml)
        self.assertIsNotNone(tree.find(".//object[@id='map-cache-new']"))
