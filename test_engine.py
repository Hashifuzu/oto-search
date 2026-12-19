import unittest, tempfile
from unittest.mock import patch
from engine import *
class Tests(unittest.TestCase):
    def test_links(self):
        for url in ['youtu.be/B2iReisKmTk?si=test','https://music.youtube.com/watch?v=B2iReisKmTk&t=2','https://youtube.com/shorts/B2iReisKmTk','www.youtube.com/embed/B2iReisKmTk']:
            self.assertEqual(yt_id(url),'B2iReisKmTk')
        for url in ['https://youtube.com.evil.test/watch?v=B2iReisKmTk','https://youtu.be/no','https://example.com/']:
            with self.assertRaises(ValueError):yt_id(url)
    def test_title(self):
        m=parse('Game Name ED - Song by Singer')
        self.assertEqual((m['game'],m['title'],m['artist']),('Game Name','Song','Singer'))
        m=parse('Coldplay - Yellow (Official Video)')
        self.assertEqual((m['title'],m['artist']),('Yellow','Coldplay'))
    def test_metadata(self):
        m=parse('「願い星」アインシュタインより愛を込めて ＥＤ','Vocal: Luna',duration=162)
        results=rank(m,list(bundled(m)))
        self.assertEqual(results[0]['seconds'],313)
        self.assertEqual(results[0]['version'],'Full vocal')
        self.assertEqual(results[1]['version'],'Instrumental')
        self.assertNotIn('stream',results[1])
        self.assertTrue(results[0]['score']>results[1]['score'])
    def test_merge(self):
        m=parse('「願い星」アインシュタインより愛を込めて ＥＤ','Vocal: Luna',duration=162)
        local=list(bundled(m))
        online=list(cd_tracks(CD,'MusicBrainz'))
        for ordered in (local+online,online+local):
            a=rank(m,ordered)[0]
            self.assertIn('i1nZhqPa0Xs',a['stream'])
            self.assertIn('khinsider',a['archive'])
    def test_new_songs(self):
        m=parse('Moon - Sun')
        rows=[dict(title='Sun'+suffix,album='Album',artist=a,seconds=150,year='2018') for a,suffix in [('Moon',' (Live)'),('Moon',' (Remix)'),('Another',''),('Moon','')]]
        r=rank(m,rows)
        self.assertEqual(r[0]['title'],'Sun')
        self.assertEqual(len(r),3)
    def test_offline(self):
        with patch('engine.fetch',side_effect=OSError),patch('engine.time.sleep'):
            d=search('Luna - Negai Boshi')
        self.assertEqual(d['results'][0]['title'],'願い星')
    def test_library(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib=Library(Path(tmp))
            d={'q':'Luna','results':[{'title':'Song'},{'title':'Instrumental'}]}
            lib.put(d)
            lib.listing('toggle','Luna',1)
            lib.put(dict(q='Luna',results=[{'title':'Song'}]))
            saved=lib.listing('clear')[0]
            self.assertTrue(saved['saved'])
            self.assertEqual(saved['results'][saved['selection']]['title'],'Instrumental')
            lib.listing('toggle','Luna')
            self.assertEqual(lib.listing('clear'),[])
if __name__=='__main__':unittest.main()
