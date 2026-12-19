"""Check concurrent dispatch, stable ranking and separate artist and song fields."""
import unittest,threading,tempfile
from pathlib import Path
from unittest.mock import patch
import engine,ai_music,web_search,main

class SearchFields(unittest.TestCase):
    def test_exact_artist_suggestions(self):
        self.assertEqual(engine.artist_tracks(engine.parse('Hana'),[])[0]['title'],'櫻ノ詩')
        track=dict(artist='Kevin MacLeod',title='Monkeys Spinning Monkeys',seconds=125,provider='iTunes')
        titles=engine.artist_tracks(engine.parse('Kevin MacLeod'),[track,track])
        self.assertEqual(titles,[dict(artist=track['artist'],title=track['title'],seconds=125)])
        self.assertFalse(engine.artist_tracks(engine.parse('Kevin'),[track]))
        self.assertFalse(engine.artist_tracks(engine.fields('Another','Kevin MacLeod')[1],[track]))
        self.assertFalse(engine.artist_tracks(dict(engine.parse('Kevin MacLeod'),video='id'),[track]))
    def test_boundary(self):
        q,m=engine.fields(' A - B ',' Song - Reprise ')
        self.assertEqual(q,'A - B - Song - Reprise')
        self.assertEqual((m['artist'],m['title']),('A - B','Song - Reprise'))
    def test_optional_artist(self):
        _,m=engine.fields('','CLANNAD OP - Mag Mell')
        self.assertEqual((m['artist'],m['title'],m['game']),('','Mag Mell','CLANNAD'))
        with self.assertRaises(ValueError):engine.fields('Hana',' ')
    def test_credit(self):
        _,m=engine.fields('Hana','Sakura no Uta')
        first=engine.rank(m,list(engine.bundled(m)))[0]
        self.assertEqual((first['artist'],first['title'],first['seconds']),('Hana','櫻ノ詩',237))
        _,other=engine.fields('KANA-BOON','Sakura no Uta')
        self.assertFalse(list(engine.bundled(other)))
    def test_japanese(self):
        _,m=engine.fields('Luna','願い星')
        first=engine.rank(m,list(engine.bundled(m)))[0]
        self.assertEqual(first['seconds'],313)
    def test_early_result(self):
        # A slow metadata provider may not block the first reliable download.
        released=threading.Event()
        def search(q,meta,preload,preview):
            row=dict(title=meta['title'],artist=meta['artist'],url='https://example.org/1',track='1')
            d=dict(q=q,m=meta,errors=[],ts=1,results=[row])
            preview(d)
            if not released.wait(3):raise TimeoutError
            return dict(d,ts=2,results=[row,dict(row,url='https://example.org/2',track='2',score=90,flac=dict(ready=True))])
        with tempfile.TemporaryDirectory() as tmp,patch('main.search',side_effect=search),patch('main.ai_music.research',side_effect=lambda d,*_:d):
            a=main.App(Path(tmp),Path(tmp))
            first=a.find('Song','Artist')
            self.assertEqual(first['m']['artist'],'Artist')
            self.assertEqual(len(first['results']),1)
            released.set()
            final=a.complete_search(first['ticket'])
            self.assertEqual(final['best'],1)
            self.assertEqual(len(a.library()[0]['results']),2)

class Concurrency(unittest.TestCase):
    def setUp(self):
        self.stop=threading.Event()
        self.m=engine.parse('CLANNAD OP - Mag Mell')
        self.d=dict(m=self.m,results=[])
    def test_engines_overlap(self):
        barrier=threading.Barrier(2,timeout=3)
        def page(profile,stop,q):
            barrier.wait()
            n=next(iter(q))
            return {n:[['Mag Mell','https://music.example.org/view','']]}
        with patch('web_search.browser',side_effect=page):
            songs,errors=web_search.search(None,self.stop,self.m,['Mag Mell'],[],[])
            self.assertEqual(errors,[])
            self.assertEqual(len(songs),1)
    def test_first_engine_checks_flac_before_second_finishes(self):
        arrived=threading.Event()
        track=dict(title='Mag Mell',flac=dict(signature='ok'))
        def page(profile,stop,q):
            n=next(iter(q))
            if n=='Yahoo! JAPAN' and not arrived.wait(3):return {}
            return {n:[['Mag Mell.flac','https://music.example.org/mag-mell.flac','']]}
        pre=ai_music.Discovery(None,self.stop)
        pre.on_match=lambda t:arrived.set()
        try:
            with patch('web_search.browser',side_effect=page),patch('web_files.inspect',return_value=track) as inspect,patch('ai_music.order',side_effect=lambda rows,*_:rows):
                result,errors,tracks=pre.scan_web(self.m,['Mag Mell'],[],[]).result(6)
                self.assertEqual(errors,[])
                self.assertEqual(result['checked'],1)
                self.assertEqual(tracks,[track])
                inspect.assert_called_once()
        finally:pre.close()
    def test_discovery_overlap_and_reuse(self):
        barrier=threading.Barrier(4,timeout=3)
        def get(value):
            barrier.wait()
            return value
        with patch('ai_music.load_model'),patch('web_search.search',side_effect=lambda *_:get(([],[]))) as web,patch('ai_music.archive_candidates',side_effect=lambda *_:get([])) as ia,patch('ai_music.inspect_page',side_effect=lambda *_:get({'rows':[]})) as kh:
            pre=ai_music.Discovery(None,self.stop)
            try:
                pre.start(self.d)
                d=ai_music.research(self.d,None,self.stop,lambda *_:None,'all',pre)
                self.assertFalse(d['ai']['errors'])
                self.assertEqual((web.call_count,ia.call_count,kh.call_count),(1,1,2))
            finally:pre.close()
    def test_parallel_verification(self):
        barrier=threading.Barrier(2,timeout=3)
        def web(*args):
            barrier.wait()
            return dict(pages=[]),[],[]
        def cat(*args):
            barrier.wait()
            return [],[],[],[]
        with patch('ai_music.web_lookup',side_effect=web),patch('ai_music.catalogue',side_effect=cat):
            d=ai_music.research(self.d,None,self.stop,lambda *_:None,'all')
            self.assertFalse(d['ai']['errors'])

