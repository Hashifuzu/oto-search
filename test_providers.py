import unittest
from unittest.mock import Mock,patch
from engine import parse,key,rank
import providers as p
import downloads

def fake_probe(label,url):
    return dict(seconds=120,bytes=123456,signature='a'*64,rate=44100,bits=16,channels=2)
class Providers(unittest.TestCase):
    def setUp(self):p._cache.clear()
    def tearDown(self):p._cache.clear()
    def test_catalog(self):
        html='<h3>構えよ</h3><a href="https://media.musicubicle.com/images/kamae_yo.flac">flac</a><h4>Next</h4>'
        row=p.japanese(Mock(return_value=html),key,parse('しゃけごん - 構えよ'),fake_probe)[0]
        self.assertEqual(row['artist'],'しゃけごん')
        self.assertTrue(row['flac']['ready'])
        self.assertEqual(downloads.source_url(row['flac']),'https://media.musicubicle.com/images/kamae_yo.flac')
        self.assertFalse(p.japanese(Mock(return_value=html),key,parse('Another - 構えよ'),fake_probe))
    def test_no_header_no_button(self):
        html='<h4>Next</h4><a href="https://media.musicubicle.com/images/next.flac">flac</a>'
        self.assertFalse(p.japanese(Mock(return_value=html),key,parse('Next'),lambda *_:None))
    def test_gameart(self):
        results='<span class="art-preview-title"><a href="/content/sample">Sample</a></span>'
        record='field-name-author-submitter <a href="/users/music">music</a> field-name-field-art-files <a href="https://opengameart.org/sites/default/files/sample.flac">FLAC</a>'
        row=p.gameart(Mock(side_effect=[results,record]),key,parse('Sample'),fake_probe)[0]
        self.assertEqual(row['artist'],'music')
        self.assertEqual(row['provider'],'OpenGameArt')
        self.assertFalse(p.gameart(Mock(side_effect=[results,record]),key,parse('Different - Sample'),fake_probe))
    def test_piano(self):
        record=dict(name='Test - Piano arrangement.flac',download_url='https://raw.githubusercontent.com/tannerhelland/free-music/master/flac/Test%20-%20Piano%20arrangement.flac',size=123456,sha='a'*40)
        m=parse('Tanner Helland - Test')
        rows=p.tanner(Mock(return_value=[record]),key,m,fake_probe)
        self.assertEqual(rank(m,rows)[0]['version'],'Aransemen piano')
    def test_hosts(self):
        for u in ('https://opengameart.org.example/sites/default/files/file.flac','https://opengameart.org/sites/default/files/%2E%2E/o.flac','https://opengameart.org/sites/default/files/o.exe','http://opengameart.org/sites/default/files/o.flac'):
            self.assertFalse(p.permitted(p.GAME,u))
        with self.assertRaises(downloads.Invalid):downloads.source_url(dict(source=p.GAME,locator='https://example.org/file.flac'))
    def test_by_video(self):
        m=dict(parse('Unrelated uploader title',duration=210),video='abcdefghijk')
        song=dict(id=123,name='千本桜',artistString='黒うさP feat. 初音ミク',lengthSeconds=210,names=[dict(language='Romaji',value='Senbonzakura')])
        rows=p.metadata(Mock(return_value=song),key,m,'VocaDB')
        self.assertEqual(rows[0]['alias'],'Senbonzakura')
        self.assertEqual(rank(m,rows)[0]['score'],98)
        self.assertNotIn('flac',rows[0])
        other=dict(rows[0],provider='TouhouDB',seconds=212)
        self.assertEqual(rank(m,[other,rows[0]])[0]['provider'],'VocaDB')
