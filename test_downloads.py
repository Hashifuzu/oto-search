from pathlib import Path
import unittest, tempfile, io, threading,hashlib
from unittest.mock import patch
import downloads,engine,sources

class Response(io.BytesIO):
    headers={}
    status=200
    def open(self,*a,**kw):return self

class DownloadTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.cancel=threading.Event()
        self.data=b'fLaC\x80\x00\x00\x22'+b'\0'*10+((44100<<44)+(1<<41)+(15<<36)+90*44100).to_bytes(8,'big')+b'\0'*80
        self.f=dict(source='Internet Archive',item='example-music',file='01 hello.flac',bytes=len(self.data),sha1=hashlib.sha1(self.data).hexdigest())
        self.track=dict(artist='Example',title='A new song',seconds=90,flac=self.f)
    def run_file(self,b):
        return downloads.transfer(self.track,self.root,self.cancel,lambda *a: None,Response(b))
    def test_unique(self):
        first=self.run_file(self.data)
        second=self.run_file(self.data)
        self.assertNotEqual(first['path'],second['path'])
        self.assertEqual((first['bits'],first['rate'],first['channels']),(16,44100,2))
    def test_invalid(self):
        for b in [b'<html>',self.data[:-1],self.data+b'!',self.data[:-1]+b'!']:
            with self.assertRaises(downloads.Invalid):self.run_file(b)
            self.assertEqual(list(self.root.iterdir()),[])
    def test_duration(self):
        self.track['seconds']=60
        with self.assertRaises(downloads.Invalid):self.run_file(self.data)
        self.assertEqual(list(self.root.iterdir()),[])
    def test_cancel(self):
        self.cancel.set()
        with self.assertRaises(downloads.Cancelled):self.run_file(self.data)
        self.assertEqual(list(self.root.iterdir()),[])
    def test_malformed_source(self):
        for name in ['bad.mp3','../not-a-song.flac','/bad.flac','bad\\x.flac']:
            with patch.dict(self.f,file=name):
                with self.assertRaises(downloads.Invalid):downloads.source_url(self.f)
    def test_dynamic(self):
        m=engine.parse('A new song','Provided to YouTube by ABC\n\nA new song · Example\n\nNew Album\n\n℗ ABC','Label',90)
        self.assertEqual((m['artist'],m['album_hint']),('Example','New Album'))
        calls=[]
        def fetch(url,**kw):
            calls.append(url)
            if '/advancedsearch' in url:
                return dict(response=dict(docs=[dict(identifier='some-other-release')] if 'New+Album' in url else []))
            if '/metadata/' in url:
                item=dict(name='01 new song.flac',format='Flac',source='original',artist='Example',length=90,title='A new song',size=4560000,sha1='a'*40)
                return dict(metadata=dict(mediatype='audio',title='New Album'),files=[item])
            return dict(recordings=[],results=[])
        with patch('engine.fetch',fetch),patch('engine.bundled',return_value=()):
            result=engine.search('Test query',m)
        self.assertTrue(result['results'][0]['flac']['ready'])
        self.assertTrue(any('New+Album' in u for u in calls))
    def test_unavailable(self):
        def mock(url,**kw):return dict(metadata=dict(mediatype='audio',title='Test',restricted='true'),files=[])
        self.assertEqual(sources.archive_files(mock,engine.key,{},'blocked-id'),[])
