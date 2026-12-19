"""Verified, cancellable downloads of identified public FLAC items, without transcoding."""
from pathlib import Path
import ssl, shutil, subprocess, providers
from functools import lru_cache
from urllib.request import HTTPSHandler

@lru_cache(maxsize=1)
def tls():
    ctx=ssl.create_default_context()
    try:
        import certifi
        ctx.load_verify_locations(certifi.where())
    except ImportError:pass
    return ctx

import ctypes, hashlib, os, re, threading, tempfile, time, uuid
from urllib.request import build_opener, HTTPRedirectHandler, Request
from urllib.parse import quote, urlsplit
from urllib.error import HTTPError, URLError

MAX_BYTES=1024**3
class Invalid(Exception): pass
class Cancelled(Exception): pass

def downloads_folder():
    path=ctypes.c_wchar_p()
    guid=(ctypes.c_byte*16).from_buffer_copy(uuid.UUID('374DE290-123F-4565-9164-39C4925E467B').bytes_le)
    try:
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(guid),0,None,ctypes.byref(path))==0:
            return Path(path.value)/'OtoSearch'
    finally:
        if path:ctypes.windll.ole32.CoTaskMemFree(path)
    return Path.home()/'Downloads'/'OtoSearch'

def source_url(f):
    if f.get('source')=='Web':
        from web_files import valid_url
        url=f.get('locator','')
        if (valid_url(url) and valid_url(f.get('url','')) and
                f.get('token')==hashlib.sha256((url+f.get('signature','')).encode()).hexdigest()):
            return url
        raise Invalid('Tautan web berubah. Cari ulang lagu ini.')
    if f.get('source') in providers.CDN:
        url=f.get('locator','')
        if providers.permitted(f['source'],url):return url
        raise Invalid('Alamat trek tidak cocok dengan sumber.')
    name=f.get('file','')
    ident=f.get('item','')
    if (f.get('source')!='Internet Archive' or not re.fullmatch(r'[A-Za-z0-9_][\w.-]{1,139}',ident,re.ASCII)
        or not name.lower().endswith('.flac') or '\\' in name
        or any(seg in ('','.','..') for seg in name.split('/'))):
        raise Invalid('Berkas ini tidak dapat diunduh langsung. Buka halaman sumber.')
    return 'https://archive.org/download/'+ident+'/'+quote(name,safe='/')

class ArchiveRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        u=urlsplit(newurl)
        if (u.scheme!='https' or u.port not in (443,None) or u.username or u.password or
            not (u.hostname=='archive.org' or (u.hostname or '').endswith('.archive.org'))):
            raise Invalid('Sumber mengarahkan ke luar Internet Archive. Buka halaman sumber.')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

class SourceRedirect(HTTPRedirectHandler):
    def __init__(self,source):
        self.source=source
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not providers.permitted(self.source,newurl):
            raise Invalid('Tujuan unduhan berada di luar katalog. Cek halaman sumber.')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def public_opener(source):
    return build_opener(HTTPSHandler(context=tls()),SourceRedirect(source))

def probe(source,url):
    if not providers.permitted(source,url):return None
    req=Request(url,headers={'Range':'bytes=0-41','Accept-Encoding':'identity','User-Agent':'OtoSearch/1.4 (Windows game music finder)'})
    with public_opener(source).open(req,timeout=14) as r:
        if r.status not in (200,206):return None
        if r.status==206:
            match=re.fullmatch(r'bytes 0-41/(\d+)',r.headers.get('Content-Range',''))
            if not match:return None
            size=int(match[1])
        else:size=int(r.headers.get('Content-Length','0'))
        if not 42<size<=MAX_BYTES:return None
        b=r.read(42)
    try:params=streaminfo(b,0)
    except Invalid:return None
    return dict(params,bytes=size,signature=hashlib.sha256(b).hexdigest())

def inspect_flac(path,expected):
    with path.open('rb') as h:return streaminfo(h.read(42),expected)

def streaminfo(b,expected):
    if len(b)!=42 or b[:4]!=b'fLaC' or b[4]&127 or int.from_bytes(b[5:8],'big')!=34:
        raise Invalid('Respons bukan berkas FLAC yang valid.')
    n=int.from_bytes(b[18:26],'big')
    rate=n>>44
    depth=((n>>36)&31)+1
    samples=n&((1<<36)-1)
    channels=((n>>41)&7)+1
    if rate<1000 or depth<4 or samples==0 or (expected and abs(samples/rate-expected)>3):
        raise Invalid('Durasi atau header FLAC berbeda dari katalog.')
    return dict(rate=rate,bits=depth,seconds=round(samples/rate),channels=channels)

def filename(a):
    s=re.sub(r'[\x00-\x1f<>:"/\\|?*\u202a-\u202e\u2066-\u2069]','_',a['artist']+' - '+a['title'])[:112].strip(' .')
    if not s or re.match(r'(?i)^(?:con|prn|aux|nul|com\d|lpt\d)(?:\.|$)',s):s='OtoSearch '+s
    return s

def transfer(a,folder,cancel,progress,opener=None):
    f=a['flac']
    url=source_url(f)
    size=int(f.get('bytes',0))
    if not 42<size<=MAX_BYTES: raise Invalid('Ukuran file tidak didukung. Buka halaman sumber.')
    external=f['source'] in providers.CDN or f['source']=='Web'
    if external and not re.fullmatch('[a-f0-9]{64}',f.get('signature','')):raise Invalid('Perbarui pencarian dulu.')
    if not external and not re.fullmatch('[a-f0-9]{40}',f.get('sha1','')):raise Invalid('Checksum tidak tersedia. Ulangi pencarian.')
    if f['source']=='Web' and not opener:
        from web_files import PublicOpener
        opener=PublicOpener()
    opener=opener or (public_opener(f['source']) if external else build_opener(ArchiveRedirect()))
    folder.mkdir(parents=True,exist_ok=True)
    if cancel.is_set():raise Cancelled
    name=filename(a)
    request=Request(url,headers={'User-Agent':'OtoSearch/1.4 (Windows desktop music finder)','Accept-Encoding':'identity'})
    sha=hashlib.sha1()
    if f['source']==providers.COMPOSER:sha.update(('blob '+str(size)+chr(0)).encode())
    path=None
    try:
        progress('Menghubungi sumber',0,size)
        with opener.open(request,timeout=22) as response:
            if response.status!=200:raise Invalid('Sumber tidak mengirim file lengkap.')
            length=response.headers.get('Content-Length')
            if length and int(length)!=size:raise Invalid('Ukuran berubah. Silakan cari ulang.')
            if 'text/' in response.headers.get('Content-Type',''):raise Invalid('Unduhan tidak tersedia. Cek halaman sumber.')
            with tempfile.NamedTemporaryFile(dir=folder,prefix='.oto-',suffix='.part',delete=False) as out:
                path=Path(out.name)
                count=0
                while True:
                    if cancel.is_set():raise Cancelled
                    chunk=response.read(128*1024)
                    if not chunk:break
                    if count==0 and not chunk.startswith(b'fLaC'):raise Invalid('Sumber tidak mengirim audio FLAC.')
                    count+=len(chunk)
                    if count>size:raise Invalid('Ukuran file melampaui ukuran dari katalog.')
                    sha.update(chunk)
                    out.write(chunk)
                    progress('Mengunduh',count,size)
                out.flush()
                os.fsync(out.fileno())
        progress('Memeriksa FLAC',count,size)
        if count!=size:raise Invalid('File tidak lengkap. Coba lagi.')
        if not external and sha.hexdigest()!=f['sha1']:raise Invalid('Checksum berbeda. Coba lagi.')
        if external:
            with path.open('rb') as h:
                if hashlib.sha256(h.read(42)).hexdigest()!=f['signature']:raise Invalid('Header berubah. Cari ulang.')
            if f['source']==providers.COMPOSER and sha.hexdigest()!=f.get('blob'):raise Invalid('Checksum Git berbeda.')
            if shutil.which('ffmpeg'):
                cmd=['ffmpeg','-v','error','-xerror','-protocol_whitelist','file','-f','flac','-i',str(path),'-f','null','-']
                check=subprocess.run(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=60,creationflags=subprocess.CREATE_NO_WINDOW)
                if check.returncode:raise Invalid('Audio FLAC gagal dibaca sampai akhir.')
        result=inspect_flac(path,a['seconds'])
        if cancel.is_set():raise Cancelled
        for i in range(1000):
            target=folder/(name+(' ('+str(i)+')' if i else '')+'.flac')
            if target.exists(): continue
            try:
                # Windows rename refuses to overwrite an existing file.
                path.rename(target)
                return dict(result,path=str(target),name=target.name,size=size)
            except FileExistsError:continue
        raise Invalid('Terlalu banyak file dengan nama yang sama.')
    finally:
        if path:path.unlink(missing_ok=True)

class Downloads:
    def __init__(self,folder=None):
        self.root=folder or downloads_folder()
        self.lock=threading.Lock()
        self.cancel=threading.Event()
        self.status={'state':'idle'}
    def start(self,a,resolver=None):
        with self.lock:
            if self.status['state']=='busy':return {'error':'Tunggu unduhan aktif selesai atau batalkan dulu.'}
            self.cancel.clear()
            self.status=dict(state='busy',title=a['title'],label='Menyiapkan',count=0,total=0)
            threading.Thread(target=self._work,args=(a,resolver),daemon=False).start()
            return dict(self.status)
    def _work(self,a,resolver=None):
        def progress(label,count,total):
            with self.lock:self.status.update(label=label,count=count,total=total)
        try:
            if resolver:
                a=resolver(a,self.cancel,progress)
                with self.lock:self.status['title']=a['title']
            result=transfer(a,self.root,self.cancel,progress)
            end=dict(state='done',**result)
        except Cancelled:end=dict(state='cancelled')
        except Invalid as e:end=dict(state='error',error=str(e))
        except HTTPError as e:end=dict(state='error',error=f'Sumber menolak unduhan (HTTP {e.code}). Cek halaman sumber atau coba lagi nanti.')
        except (URLError,TimeoutError):end=dict(state='error',error='Koneksi ke sumber gagal. Coba lagi.')
        except OSError:end=dict(state='error',error='Unduhan terputus. Periksa koneksi dan ruang folder Downloads.')
        except Exception:end=dict(state='error',error='Unduhan gagal. Coba cari ulang atau buka halaman sumber.')
        with self.lock:self.status=end
    def get(self):
        with self.lock:return dict(self.status)

