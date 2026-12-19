"""Regressions for live downloads and exact, age-limited reuse."""
import tempfile,threading,time,unittest
from pathlib import Path
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
import main,engine,ai_music,sources

def track(name):
    return dict(title='Track',artist='Artist',url='https://example.org/'+name,track='1',score=90,
        flac=dict(ready=True,source='Web',token=name,signature='a'*64))

def result(name='one'):
    q,m=engine.fields('Artist','Track')
    return dict(q=q,m=m,ts=int(time.time()),results=[track(name)],revision=4,links={},errors=[])

class Live(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app=main.App(Path(tmp.name),Path(tmp.name))

    def test_download_during_lookup(self):
        launch,delivered,finish=[threading.Event() for _ in range(3)]
        first=result()
        first['results'][0].pop('flac')
        def staged(q,meta,preload,preview):
            preview(first)
            launch.wait(3)
            preview(result('ready'))
            delivered.set()
            finish.wait(4)
            return result('ready')
        with patch('main.search',side_effect=staged),patch('main.ai_music.research',side_effect=lambda d,*args:d),ThreadPoolExecutor(1) as pool:
            d=self.app.find('Track','Artist')
            ticket=d['ticket']
            job=pool.submit(self.app.complete_search,ticket)
            try:
                launch.set()
                self.assertTrue(delivered.wait(3))
                live=self.app.search_update(ticket,0)
                self.assertEqual(live['best'],1)
                self.assertFalse(job.done())
                self.assertIsNone(self.app.search_update(ticket,live['version']))
                with patch.object(self.app._downloads,'start',return_value={'state':'busy'}) as start:
                    self.assertEqual(self.app.download(d['q'],1,'ready')['state'],'busy')
                    self.assertEqual(start.call_args.args[0]['flac']['token'],'ready')
                    self.assertIn('error',self.app.download(d['q'],1,'other'))
                self.assertFalse(job.done())
                self.app.library('toggle',d['q'],1)
            finally:finish.set()
            final=job.result(5)
            self.assertEqual(final['selection'],1)
            self.assertEqual(len(final['results']),2)
            self.assertTrue(self.app.library()[0]['saved'])

    def test_discard_old_hits(self):
        old=self.app._begin()
        self.app._publish(result(),old)
        current=self.app._begin()
        self.app._publish(result(),current)
        self.app._offer(old,[track('wrong')])
        self.assertIsNone(self.app.search_update(current,0))
        self.app.cancel_search(current)
        self.app._offer(current,[track('late')])
        self.assertEqual(len(self.app.library()[0]['results']),1)

    def test_exact_cache_key_and_ttl(self):
        d=result()
        self.app._library.put(d)
        cached=self.app._recent(d['q'],d['m'])
        self.assertEqual(cached['results'][0]['recent_at'],d['ts'])
        self.assertIsNone(self.app._recent(d['q'],dict(d['m'],artist='Other')))
        self.assertIsNone(self.app._recent('Another query',d['m']))
        cached['results'][0]['recent_at']=int(time.time())-86401
        self.app._library.put(cached)
        self.assertIsNone(self.app._recent(d['q'],d['m']))

    def test_unverified_never_reused(self):
        d=result()
        d['results'][0]['flac'].pop('signature')
        self.app._library.put(d)
        self.assertIsNone(self.app._recent(d['q'],d['m']))

    def test_new_verification_replaces_recent(self):
        d=result()
        cached=dict(track('one'),recent_at=1234)
        ai_music.merge_results(d,[cached])
        self.assertEqual(len(d['results']),1)
        self.assertNotIn('recent_at',d['results'][0])

    def test_ia_does_not_wait_for_slowest_item(self):
        release=threading.Event()
        early=[]
        def fetch(*args,**kw):return {'response':{'docs':[{'identifier':'slow'},{'identifier':'fast'}]}}
        def file(fetch,key,m,ident):
            if ident=='slow':release.wait(2)
            return [ident]
        def notify(batch):
            early.extend(batch)
            if batch==['fast']:release.set()
        with patch('sources.archive_files',side_effect=file):
            rows=sources.archive_search(fetch,engine.key,result()['m'],notify=notify)
            self.assertEqual(early,['fast','slow'])
            self.assertEqual(rows,['slow','fast'])
