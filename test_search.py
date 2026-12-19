"""Combined search, cancellation and selection while new results arrive."""
import tempfile,threading,unittest
from pathlib import Path
from unittest.mock import patch
import ai_music,engine,main

def track(name,score=50,ready=False):
    t=dict(title=name,artist='Artist',url='https://example.org/'+name,track='1',score=score)
    if ready:t['flac']=dict(ready=True,source='Web',token='ok')
    return t

def data(q,meta=None,preload=None,preview=None):
    return dict(q=q,ts=1,m=engine.parse(q),results=[track(q)],errors=[])

def complete(d,profile,stop,report,mode):
    d['ai']=dict(mode=mode,web=dict(pages=[]))
    d['results'].insert(0,track('full',90,True))
    return d

class SearchTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app=main.App(Path(tmp.name),Path(tmp.name))
        mock=patch('main.search',side_effect=data)
        mock.start()
        self.addCleanup(mock.stop)

    @patch('main.ai_music.research',side_effect=complete)
    def test_all_in_one(self,lookup):
        first=self.app.find('Song')
        final=self.app.complete_search(first['ticket'])
        self.assertEqual(final['ai']['mode'],'all')
        self.assertEqual(final['best'],1)
        self.assertEqual(final['results'][0]['title'],'Song')
        self.assertEqual(self.app.library()[0]['selection'],1)
        self.assertIsNone(self.app.complete_search(first['ticket']))
        lookup.assert_called_once()

    @patch('main.ai_music.research',side_effect=complete)
    def test_bookmark_while_searching(self,_):
        first=self.app.find('Song')
        self.app.library('toggle','Song',0)
        self.app.complete_search(first['ticket'])
        item=self.app.library()[0]
        self.assertTrue(item['saved'])
        self.assertEqual(item['selection'],0)
        self.assertEqual(len(item['results']),2)

    def test_cancel_before_scan(self):
        first=self.app.find('Song')
        self.app.cancel_search(first['ticket'])
        self.assertIsNone(self.app.complete_search(first['ticket']))
        self.assertEqual(len(self.app.library()[0]['results']),1)

    def test_superseded_same_title(self):
        arrived,proceed=threading.Event(),threading.Event()
        def delayed(*args):
            arrived.set()
            proceed.wait(3)
            return complete(*args)
        first=self.app.find('Song')
        with patch('main.ai_music.research',side_effect=delayed):
            w=threading.Thread(target=self.app.complete_search,args=(first['ticket'],))
            w.start()
            self.assertTrue(arrived.wait(3))
            second=self.app.find('Song')
            proceed.set()
            w.join(5)
            self.assertFalse(w.is_alive())
            self.assertNotEqual(first['ticket'],second['ticket'])
            self.assertNotIn('ai',self.app.library()[0])
            self.app.cancel_search(first['ticket'])
            self.assertEqual(self.app.complete_search(second['ticket'])['best'],1)

    def test_preserve_first_download(self):
        first=track('first',60,True)
        d=dict(results=[track('other',95,True),first])
        ai_music.merge_results(d,[first])
        self.assertEqual(d['best'],0)
        self.assertEqual(d['results'][0]['title'],'first')

    def test_new_match_no_initial_results(self):
        d=dict(results=[track('full',90,True)])
        ai_music.merge_results(d,[])
        self.assertEqual(d['best'],0)
        self.assertEqual(len(d['results']),1)

    def test_upgrade_same_song(self):
        d=dict(results=[track('same',85,True)])
        ai_music.merge_results(d,[track('same')])
        self.assertEqual(len(d['results']),1)
        self.assertTrue(d['results'][0]['flac']['ready'])

