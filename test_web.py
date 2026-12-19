from pathlib import Path
from unittest.mock import patch
import base64,io,threading,tempfile,unittest
import web_files as wf,web_search as ws,ai_music,downloads,engine

class Response(io.BytesIO):
    status=200
    headers={}
    def open(self,*args,**kwargs):return self

class WebTests(unittest.TestCase):
    def setUp(self):
        self.page='https://music.example.org/album'
        self.file='https://static.example.org/Rei%20-%20A%20new%20song.flac'
        self.item=dict(name='Island Vocal Album by Rei',source='music.example.org',url=self.page,extra='A new song',via='Yahoo! JAPAN')
        self.m=engine.parse('Rei - A new song',duration=180)
        self.data=b'fLaC\x80\x00\x00\x22'+b'\0'*10+((44100<<44)+(1<<41)+(15<<36)+180*44100).to_bytes(8,'big')+b'\0'*80
        self.info=wf.audio_info(ResponseWithLength(self.data))
        self.stop=threading.Event()
    def track(self,info=None):
        return wf.match_file(self.item,self.file,'Download FLAC','',info or self.info,self.m,['A new song'],['Island'])
    def test_public_hosts(self):
        self.assertTrue(wf.valid_url(self.file))
        for url in ['https://127.0.0.1/x.flac','https://[::1]/f','http://test.org','https://u:p@abc.org/file',
                    'https://abc.org:5555/file','https://abc.org\\@example.org/','https://intranet.local/a',
                    'https://abc.org/p.exe','https://abc.org/p.zip','https://abc.org/file?token=secret']:
            self.assertFalse(wf.valid_url(url),url)
    @patch('socket.create_connection')
    @patch('socket.getaddrinfo')
    def test_local_resolutions(self,lookup,connect):
        for ip in ['127.0.0.1','169.254.169.254','192.168.0.1','224.0.0.1','0.0.0.0','100.64.0.1']:
            lookup.return_value=[(None,None,None,None,(ip,443))]
            with self.assertRaises(downloads.Invalid):wf.connect_public('music.example.org',4)
        connect.assert_not_called()
        lookup.return_value=[(None,None,None,None,('1.1.1.1',443))]
        wf.connect_public('music.example.org',4)
        connect.assert_called_once_with(('1.1.1.1',443),4)
    def test_search_link(self):
        encoded=base64.urlsafe_b64encode(self.page.encode()).decode().rstrip('=')
        self.assertEqual(ws.destination('https://www.bing.com/ck/a?u=a1'+encoded),self.page)
        self.assertEqual(ws.destination('https://www.bing.com/ck/a?u=a1/////'),'')
        self.assertEqual(ws.destination('javascript:alert(1)'),'')
        self.assertEqual(ws.destination('https://downloads.khinsider.com/game-soundtracks/album/test'),'')
    def test_queries(self):
        q=ws.queries(self.m,['A new song','新曲'],['Island','島'],[])
        self.assertIn('新曲',q['Yahoo! JAPAN'])
        self.assertIn('A new song',q['Bing'])
        self.assertNotIn('youtube.com',str(q))
    def test_parse_static(self):
        parser=wf.Links()
        parser.feed('<title>Test</title><script>evil()</script><a href="file.flac"><span>Download FLAC</span></a><audio src="/another.flac"></audio>')
        self.assertEqual(parser.title,'Test')
        self.assertEqual(parser.links,[['file.flac','Download FLAC'],['/another.flac','']])
    def test_vorbis(self):
        entries=[b'TITLE=A new song',b'ARTIST=Rei',b'ALBUM=Island']
        block=b'\0'*4+len(entries).to_bytes(4,'little')+b''.join(len(b).to_bytes(4,'little')+b for b in entries)
        payload=b'fLaC\x84'+len(block).to_bytes(3,'big')+block
        self.assertEqual(wf.tags(payload)['TITLE'],'A new song')
        self.assertEqual(wf.tags(payload[:-4]),{})
    def test_invalid_response(self):
        with self.assertRaises(downloads.Invalid):
            wf.audio_info(ResponseWithLength(b'<html>'*40))
        self.assertFalse(self.track(dict(self.info,seconds=30)))
        self.assertFalse(self.track(dict(self.info,tags={'TITLE':'Another song'})))
        self.assertFalse(self.track(dict(self.info,tags={'ARTIST':'Somebody else'})))
        self.file=self.file.replace('.flac','%20short%20ver.flac')
        self.assertFalse(self.track())
    def test_transfer(self):
        t=self.track()
        self.assertTrue(t['flac']['ready'])
        with tempfile.TemporaryDirectory() as root,patch('downloads.shutil.which',return_value=None):
            d=downloads.transfer(t,Path(root),self.stop,lambda *_:None,Response(self.data))
            self.assertEqual(Path(d['path']).read_bytes(),self.data)
            with self.assertRaises(downloads.Invalid):
                downloads.transfer(t,Path(root),self.stop,lambda *_:None,Response(self.data[:10]+b'X'+self.data[11:]))
        t['flac']['locator']='https://somewhere.example.org/another.flac'
        with self.assertRaises(downloads.Invalid):downloads.source_url(t['flac'])
    def test_cancel(self):
        self.stop.set()
        with self.assertRaises(downloads.Cancelled):wf.read(self.page,self.stop)
    def test_page_scan(self):
        fake=dict(title='Island',links={self.file:'Download FLAC'})
        with patch('web_files.read',side_effect=[fake,self.info]):
            t=wf.inspect(self.item,self.stop,self.m,['A new song'],['Island'])
            self.assertEqual(t['flac']['locator'],self.file)
    @patch('ai_music.order',side_effect=lambda rows,*_:rows)
    def test_web_only_and_history(self,rank):
        d=dict(m=self.m,results=[])
        with patch('web_search.search',side_effect=lambda *_:([dict(self.item)],['Bing'])),patch('web_files.inspect',return_value=self.track()),patch('ai_music.catalogue') as cat:
            for _ in range(2):
                d=ai_music.research(d,None,self.stop,lambda *_:None,'web')
                self.assertEqual(d['ai']['web']['found'],1)
                self.assertEqual(len(d['results']),1)
                self.assertIn('Bing',d['ai']['errors'])
            cat.assert_not_called()
    def test_fallback(self):
        with patch('web_search.search',side_effect=OSError),patch('ai_music.catalogue',return_value=([],[],[],[self.track()])):
            d=ai_music.research(dict(m=self.m,results=[]),None,self.stop,lambda *_:None,'all')
            self.assertEqual(len(d['results']),1)
            self.assertIn('Pencarian web',d['ai']['errors'])

class ResponseWithLength(Response):
    def __init__(self,data):
        super().__init__(data)
        self.headers={'Content-Length':str(len(data))}

