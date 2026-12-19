import unittest,threading
from unittest.mock import patch
from pathlib import Path
import engine,khinsider as kh,providers,downloads

class KHTests(unittest.TestCase):
    def test_front_pages(self):
        self.assertTrue(kh.allowed_page(kh.SAKURA))
        self.assertTrue(kh.allowed_page(kh.BASE+'/search?search=OST'))
        for bad in ['https://example.com','http://downloads.khinsider.com/','https://downloads.khinsider.com.evil.com/search','https://downloads.khinsider.com@evil.com/search',kh.BASE+'/game-soundtracks/%2E%2E/anything']:
            self.assertFalse(kh.allowed_page(bad))
    def test_release(self):
        for t,n,slug in [('Hana - Sakura no Uta','01','%25E6%25AB%25BB'),('Luna - Negai Boshi','02','%25E9%25A1%2598')]:
            a=next(engine.bundled(engine.parse(t)))
            url=kh.track_page(a)
            self.assertIn(n+'.%2520'+slug,url)
            self.assertTrue(kh.allowed_page(url))
    def test_wrong_variant(self):
        flac='https://jetta.vgmtreasurechest.com/soundtracks/example/id/01.%20%E6%AB%BB%E3%83%8E%E8%A9%A9.flac'
        a=next(engine.bundled(engine.parse('Hana - Sakura no Uta')))
        self.assertTrue(kh.correct_track(a,flac))
        self.assertFalse(kh.correct_track(a,flac.replace('01.','09.')))
        self.assertFalse(kh.correct_track(a,flac.replace('.flac','%20Inst.flac')))
        self.assertFalse(kh.correct_track(a,flac.replace('01.','01.').replace('.flac','.mp3')))
    def test_hosts(self):
        for loc in ['https://example.org/soundtracks/1.flac','https://vgmtreasurechest.com.invalid/soundtracks/1.flac','https://vgmtreasurechest.com/soundtracks/../x.flac','https://vgmtreasurechest.com/soundtracks/x.exe','file:///test.flac','https://vgmtreasurechest.com/other/file.flac']:
            self.assertFalse(providers.permitted('KHInsider',loc))
    def test_length(self):
        a=next(engine.bundled(engine.parse('Luna - Negai Boshi')))
        url=kh.track_page(a)
        req=dict(page=url,track_data=a)
        flac='https://vgmtreasurechest.com/soundtracks/example/hash/02.%20%E9%A1%98%E3%81%84%E6%98%9F.flac'
        with patch('khinsider.select',return_value=(flac,url)),patch('khinsider.probe',return_value={'seconds':312}):
            result=kh.resolve(req,Path.cwd(),threading.Event(),lambda *args:None)
            self.assertEqual(result['title'],'Negai Boshi (願い星)')
            self.assertEqual(result['seconds'],312)
        with patch('khinsider.select',return_value=(flac,url)),patch('khinsider.probe',return_value={'seconds':162}):
            with self.assertRaises(downloads.Invalid):kh.resolve(req,Path.cwd(),threading.Event(),lambda *args:None)
