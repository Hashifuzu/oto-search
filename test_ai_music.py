import unittest,threading
from unittest.mock import patch
import ai_music as ai,engine,khinsider as kh,downloads

class LocalAI(unittest.TestCase):
    def setUp(self):
        self.album=kh.ALBUM+'example-vocal-cd'
        self.page=self.album+'/02.%2520The%2520Song.mp3'
        self.source='https://abc.vgmtreasurechest.com/soundtracks/example/02.%20The%20Song.flac'
        self.data=dict(flac=True,rows=[['The Song',self.page,'2. The Song 3:12']])
        self.stop=threading.Event()
        self.m=engine.parse('Example OP - The Song',duration=192)
        self.a=dict(url=self.album,name='Example Vocal CD')
    def test_neural(self):
        scores=ai.similarities('Sakura no Uta Vocal CD',['Sakura no Uta Vocal CD','Table Tennis'],self.stop)
        self.assertGreater(scores[0],scores[1])
    def test_stop(self):
        self.stop.set()
        with self.assertRaises(downloads.Cancelled):ai.research(dict(m=self.m,results=[]),None,self.stop,lambda *_:None)
    def test_dynamic_track(self):
        t=ai.candidates_for_track(self.data,self.album,['The Song'])[0]
        self.assertEqual(kh.track_page(t),self.page)
        self.assertTrue(kh.correct_track(t,self.source))
        self.assertFalse(kh.correct_track(t,self.source.replace('02.','04.')))
        self.assertFalse(kh.correct_track(t,self.source.replace('abc.vgmtreasurechest.com','example.org')))
        for bad in ('https://example.org/foo.mp3',self.album+'/../test.mp3',self.album+'/%252e%252e%252ffoo.mp3',self.album+'/foo.mp3?q=file.mp3'):
            self.assertFalse(kh.valid_track(self.album,bad))
    def test_no_short(self):
        self.data['rows'][0][0]='The Song (Short Ver.)'
        self.assertEqual(ai.candidates_for_track(self.data,self.album,['The Song']),[])
    def inspect(self):
        def read(url,t=None):
            return (self.source,self.page) if t else self.data
        return ai.inspect_album(self.a,read,['The Song'],['Example'],[],self.m,self.stop)
    @patch('downloads.probe')
    def test_verified(self,probe):
        probe.return_value=dict(seconds=192,bytes=23456789,rate=44100,bits=16,signature='ok')
        self.assertEqual(self.inspect()['flac']['signature'],'ok')
        probe.return_value['seconds']=65
        self.assertIsNone(self.inspect())
        probe.return_value=None
        self.assertIsNone(self.inspect())
    @patch('downloads.probe')
    def test_ambiguous(self,probe):
        self.data['rows'].append(['The Song',self.page.replace('02.','03.'),'3. The Song 3:12'])
        self.assertIsNone(self.inspect())
        probe.assert_not_called()
    def test_duration(self):
        self.assertFalse(ai.duration_ok(93,self.m))
        self.assertTrue(ai.duration_ok(316,dict(duration=93)))

    @patch('ai_music.similarities',return_value=[.89,.82])
    def test_translated(self,score):
        self.data['rows'].append(['Second Track',self.page.replace('02.','03.'),'3. Second Track 2:50'])
        picks=ai.translated(self.data,self.album,['主題歌'],self.m,self.stop)
        self.assertEqual(picks[0]['alias'],'主題歌')
        self.data['rows'][1][2]='3. Second Track 3:12'
        self.assertFalse(ai.translated(self.data,self.album,['主題歌'],self.m,self.stop))
        self.assertFalse(ai.translated(self.data,self.album,['主題歌'],dict(duration=0),self.stop))
    def test_short_game_name(self):
        self.assertTrue(ai.mentions('AIR Original Soundtrack','AIR'))
        self.assertFalse(ai.mentions('Fairy','AIR'))
    @patch('ai_music.archive_candidates',return_value=[])
    @patch('khinsider.select',return_value={'rows':[]})
    def test_empty(self,select,archive):
        d=ai.research(dict(m=self.m,results=[]),None,self.stop,lambda *_:None)
        self.assertEqual(d['ai']['found'],0)
        self.assertFalse(d['results'])
    @patch('ai_music.archive_candidates',return_value=[])
    @patch('khinsider.select',side_effect=downloads.Invalid('blocked'))
    def test_manual_check(self,select,archive):
        d=ai.research(dict(m=self.m,results=[]),None,self.stop,lambda *_:None)
        self.assertIn('KHInsider',d['ai']['errors'])
        self.assertFalse(d['results'])
