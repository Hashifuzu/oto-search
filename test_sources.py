import unittest, json
from unittest.mock import patch
import sources
from engine import parse,rank,bundled,search,key
class SearchTests(unittest.TestCase):
    def test_version_tags(self):
        for marker in ['「 Full Vers. 」','【FULL Ver.】','[Full Version]','(Official Music Video)','(Lyrics)','『フル』','- Full Ver.','《完整版》']:
            m=parse('Artist - New song '+marker)
            self.assertEqual((m['artist'],m['title']),('Artist','New song'),marker)
        self.assertEqual(parse('「  願い星  」ED')['title'],'願い星')
    def test_actual_title(self):
        yt=('Hana - Sakura no Uta 「 Full Vers. 」','From Sakura no Uta -Sakura no Mori no Ue o Mau- OP\nSakura no Uta\nVocal: Hana\nLyrics: SCA-Ji\nComposer: Matsumoto Fuminori','videogames?',239)
        with patch('engine.youtube',return_value=yt),patch('engine.fetch',side_effect=AssertionError):
            d=search('https://www.youtube.com/watch?v=PHhHFN3SlcA')
        self.assertEqual(d['m']['title'],'Sakura no Uta')
        self.assertEqual(d['m']['game_en'],'Sakura no Uta')
        top=d['results'][0]
        self.assertEqual((top['title'],top['track'],top['seconds'],top['version']),('櫻ノ詩','1',237,'Full vocal'))
        self.assertIn('/01.',top['flac']['url'])
        self.assertEqual(top['flac']['size'],'29.75')
        self.assertIn('Instrumental',[a['version'] for a in d['results'][1:]])
    def test_alias(self):
        for t in ('はな - 櫻ノ詩','Hana - Sakura no Uta','Hana - サクラノ詩'):
            m=parse(t)
            self.assertEqual(rank(m,list(bundled(m)))[0]['track'],'1')
        self.assertFalse(list(bundled(parse('Another Artist - Sakura no Uta'))))
    def test_discovery(self):
        m=parse('Somebody - My Song',duration=250)
        info=dict(metadata=dict(creator='Somebody',mediatype='audio',title='Album'),files=[dict(name='My Song.flac',format='Flac',length=250,size=12000000,source='original')])
        def mock(url,**kwargs):
            if '/advancedsearch' in url:return dict(response=dict(docs=[dict(identifier='release-1',title='My Song')]))
            return info
        def rows():return sources.archive_search(mock,key,m)
        self.assertEqual(rows()[0]['flac']['file'],'My Song.flac')
        for k,v in [('artist','Other Artist'),('format','MP3'),('length',123),('private','true'),('source','derivative'),('title','My Song Live')]:
            with patch.dict(info['files'][0],{k:v}):
                self.assertEqual(rows(),[],k)
    def test_shop(self):
        def respond(*args,**kwargs):
            return dict(relations=[dict(type='purchase for download',url=dict(resource='https://music.bandcamp.com/album/a')),dict(type='streaming',url=dict(resource='https://qobuz.com/test')),dict(type='purchase for download',url=dict(resource='https://fakebandcamp.com/album/a'))])
        self.assertEqual(list(sources.shops(respond,'https://musicbrainz.org/release/'+'a'*36)),['Bandcamp'])
