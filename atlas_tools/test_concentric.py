"""End-to-end authoring checks on a temporary copy of the registered atlas."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET

from atlas_tools.__main__ import TARGET
from atlas_tools.compact import bind, plan, reserve, validate
from atlas_tools.registry import load_registry
from scripts.geo10.overview import go, origin, verify_projection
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
