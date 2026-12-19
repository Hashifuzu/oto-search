"""Local native shell. Audio never leaves this PC. Optional lookup sends a fingerprint."""
from copy import deepcopy
import base64, os, subprocess as sp, shutil, json, sys, time, ctypes
from pathlib import Path
import webview, khinsider, threading, ai_music, quick_pages, downloads
from concurrent.futures import Future, wait
from downloads import Downloads, Cancelled
from theme import dark_caption
from engine import ROOT, HOME, Library, search, fetch, urlencode, parse, yt_id, fields
EXTS=('mp3','m4a','ogg','flac','wav','aac','opus','mp4','webm')
def run(cmd):
    p=sp.run(cmd,stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.PIPE,timeout=55,creationflags=sp.CREATE_NO_WINDOW)
    if p.returncode: raise ValueError('Audio tidak bisa dibaca. Gunakan FFmpeg dengan dukungan Chromaprint dan file audio yang valid.')
    return p.stdout
def fingerprint(path,fmt='raw'):
    if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
        raise ValueError('Fitur audio memerlukan FFmpeg dan FFprobe di PATH Windows.')
    p=['-v','error','-protocol_whitelist','file','-format_whitelist','mp3,mov,flac,ogg,wav,aac,matroska,webm,mov,mp4,m4a,3gp,3g2,mj2,matroska,webm']
    fp=run(['ffmpeg',*p,'-i',path,'-map','0:a:0','-t','120' if fmt=='base64' else '480','-ac','1','-ar','11025','-f','chromaprint','-fp_format',fmt,'pipe:1'])
    if len(fp)<120: raise ValueError('Pilih cuplikan musik minimal 15 detik.')
    return fp
def compare(x,y):
    if len(x)>len(y):x,y=y,x
    # At each alignment count the differing bits in a run of Chromaprint frames.
    size=min(len(x)//4,160)
    best=1.
    for anchor in sorted({0,(len(x)//4-size)//2,len(x)//4-size}):
        a=int.from_bytes(x[4*anchor:4*(anchor+size)],'little')
        if len(set(x[4*anchor:4*(anchor+size)]))<12:continue
        for offset in range(0,len(y)-size*4+1,4):
            dist=(a^int.from_bytes(y[offset:offset+4*size],'little')).bit_count()/(32*size)
            best=min(best,dist)
    if best==1: raise ValueError('Cuplikan terlalu hening untuk dibandingkan.')
    return round((1-best)*100,1)
def identify(path,client,user):
    fp=fingerprint(path,'base64').decode().strip()
    duration=round(float(run(['ffprobe','-v','error','-protocol_whitelist','file','-show_entries','format=duration','-of','csv=p=0',path]).decode().strip()))
    params=dict(client=client.strip(),duration=duration,fingerprint=fp,meta='recordings',format='json')
    if user.strip():params['user']=user.strip()
    info=fetch('https://api.acoustid.org/v2/lookup',data=urlencode(params).encode(),timeout=15)
    if info.get('status')!='ok':raise ValueError('AcoustID menolak pencarian. Cek kunci API.')
    for obj in sorted(info['results'],key=lambda x:-x['score']):
        for r in obj.get('recordings',[]):
            if not r.get('title') or obj['score']<.45:continue
            title=r['title']
            artist=', '.join(a['name'] for a in r.get('artists',[]))
            query=(artist+' - ' if artist else '')+title
            m=parse(query,duration=duration)
            m.update(title=title,artist=artist,acoustid=round(100*obj['score']))
            return search(query,m)
    raise ValueError('Sidik audio belum dikenali AcoustID. Coba rekaman yang lebih panjang.')
class App:
    def __init__(self,profile,test_dir=None):
        self._profile=profile
        self._reader=quick_pages.Reader(profile)
        self._testing=test_dir is not None
        self._library=Library(profile)
        self._downloads=Downloads(test_dir)
        self._search_lock=threading.RLock()
        self._live=None
        self._version=0
        self._serial=0
        self._stop=threading.Event()
        self._pending=None
        self._discovery=None
    def _warm(self):
        try:self._reader.start()
        except Exception:pass
        downloads.tls()
        try:ai_music.load_model()
        except Exception:pass
    def _close_discovery(self):
        if self._discovery:
            self._discovery.close()
            self._discovery=None
    def _begin(self):
        with self._search_lock:
            self._stop.set()
            self._close_discovery()
            self._stop=threading.Event()
            self._live=None
            self._version=0
            self._serial+=1
            self._pending=None
            return self._serial
    def cancel_search(self,ticket=None):
        with self._search_lock:
            if ticket is None or ticket==self._serial:
                self._stop.set()
                self._close_discovery()
                self._pending=None
                self._live=None
    def _publish(self,d,ticket,remaining=None):
        with self._search_lock:
            if ticket!=self._serial or self._stop.is_set():return None
            self._library.put(d)
            self._live=d
            self._pending=(d['q'],remaining)
            return dict(d,ticket=ticket,version=0)
    def search_update(self,ticket,version):
        with self._search_lock:
            if ticket==self._serial and self._live and self._version>version:
                return dict(self._live,version=self._version)
    def _offer(self,ticket,rows):
        # Persist before announcing a match. Published indices stay valid during a transfer.
        useful=[deepcopy(t) for t in rows if ai_music.direct(t)]
        if not useful:return
        with self._search_lock:
            if ticket!=self._serial or self._stop.is_set() or not self._live:return
            old=self._live
            if not any(t not in old['results'] for t in useful):return
            updated=dict(old,results=useful)
            ai_music.merge_results(updated,old['results'])
            if updated['results']==old['results']:return
            self._library.put(updated)
            self._live=updated
            self._version+=1
    def _recent(self,q,meta):
        # Only exact queries can reuse a confirmed source. Never extend its age on a cache hit.
        previous=self._library.lookup(q)
        if not previous or previous.get('revision')!=4:return
        if meta and any(meta.get(k)!=previous['m'].get(k) for k in ('title','artist','game')):return
        rows=previous['results']
        best=previous.get('best',0)
        order=[best]+[i for i in range(len(rows)) if i!=best]
        for index in order:
            if not 0<=index<len(rows):continue
            track=rows[index]
            when=track.get('recent_at',previous['ts'])
            f=track.get('flac',{})
            if (ai_music.direct(track) and (f.get('signature') or f.get('sha1')) and
                    0<=time.time()-when<86400):
                t=dict(track,recent_at=when)
                return dict(q=q,m=previous['m'],results=[t],links=previous['links'],errors=[],
                            ts=int(time.time()),revision=4,checked=[],references=[])
    def complete_search(self,ticket):
        pre=None
        with self._search_lock:
            if ticket!=self._serial or not self._pending:return None
            (q,remaining),stop=self._pending,self._stop
            self._pending=None
            item=deepcopy(self._live)
        try:
            if remaining is not None:
                try:
                    while not wait([remaining],timeout=.15).done:ai_music.check(stop)
                    complete=remaining.result()
                    complete.update(ts=item['ts'],saved=item.get('saved',False))
                    item=complete
                    self._offer(ticket,item['results'])
                except Cancelled:raise
                except Exception:item['errors'].append('Katalog')
            with self._search_lock:
                ai_music.check(stop)
                pre=self._discovery
                self._discovery=None
            if pre:pre.on_match=lambda track:self._offer(ticket,[track])
            args=(item,self._profile,stop,lambda _:None,'all')
            d=ai_music.research(*args,pre=pre) if pre else ai_music.research(*args)
            with self._search_lock:
                if stop.is_set() or ticket!=self._serial or not self._live:return None
                current=self._library.lookup(q)
                if not current or current['ts']!=d['ts']:return None
                d['saved']=current['saved']
                ai_music.merge_results(d,self._live['results'])
                self._library.put(d)
                self._live=None
            return d
        except Cancelled:return None
        except Exception:
            if self._testing:raise
            return dict(error='Sebagian sumber tidak dapat diperiksa.')
        finally:
            if pre:pre.close()
    def download(self,q,index,checksum):
        # JS can only select an entry that this instance discovered and saved.
        row=self._library.lookup(q)
        if row and isinstance(index,int) and 0<=index<len(row['results']):
            track=row['results'][index]
            f=track.get('flac',{})
            if f.get('ready') and checksum and (f.get('token') or f.get('sha1'))==checksum:
                return self._downloads.start(track)
        return {'error':'Hasil sudah berubah. Cari ulang sebelum mengunduh.'}
    def kh(self,mode,q,index=0):
        track=None
        title='KHInsider'
        if mode=='track':
            row=self._library.lookup(q)
            if not row or not isinstance(index,int) or not 0<=index<len(row['results']):
                return {'error':'Hasil berubah. Cari ulang lagu ini.'}
            track=row['results'][index]
            if track.get('flac',{}).get('source')!='KHInsider':
                return {'error':'Sumber lagu ini bukan KHInsider.'}
            url=khinsider.track_page(track)
            title=track['title']
        elif mode=='browse':
            url=q.strip()
        else:return {'error':'Pilih trek atau album KHInsider.'}
        if not khinsider.allowed_page(url):return {'error':'Gunakan tautan album atau lagu dari downloads.khinsider.com.'}
        def resolve(a,cancel,progress):
            return khinsider.resolve(a,self._profile,cancel,progress,self._testing)
        return self._downloads.start(dict(title=title,page=url,track_data=track),resolve)
    def download_status(self):
        return self._downloads.get()
    def cancel_download(self):
        self._downloads.cancel.set()
    def open_downloads(self):
        if self._downloads.root.is_dir():
            os.startfile(str(self._downloads.root))
            return True
        return False
    def library(self,action='',q='',selection=0):
        return self._library.listing(action,q,selection)
    def find(self,q,artist=None):
        ticket=self._begin()
        first,complete=Future(),Future()
        def offer(d):
            with self._search_lock:
                if ticket!=self._serial or self._stop.is_set():raise Cancelled
                if not first.done():first.set_result(self._publish(d,ticket,complete))
                else:self._offer(ticket,d['results'])
        def start_sources(seed):
            def notify(track):
                offer(dict(q=q,m=seed['m'],results=[deepcopy(track)],links=track['links'],
                           errors=[],ts=int(time.time()),revision=4,checked=[],references=[]))
            with self._search_lock:
                if ticket!=self._serial or self._stop.is_set():raise Cancelled
                self._discovery=ai_music.Discovery(self._profile,self._stop)
                self._discovery.reader=self._reader
                self._discovery.on_match=notify
                self._discovery.start(seed)
        try:
            q=q.strip()[:600]
            vid=yt_id(q)
            meta=None
            if vid:q='https://youtu.be/'+vid
            elif artist is not None:q,meta=fields(artist,q)
            def collect():
                try:
                    result=search(q,meta,preload=start_sources,preview=offer)
                    if result['errors'] and not result['results']:
                        prior=self._library.lookup(q)
                        if prior and prior['results']:
                            result['results']=prior['results']
                            result['cached']=True
                    complete.set_result(result)
                    with self._search_lock:
                        if not first.done():first.set_result(self._publish(result,ticket))
                except Exception as exc:
                    if not complete.done():complete.set_exception(exc)
                    with self._search_lock:
                        if not first.done():first.set_exception(exc)
            recent=self._recent(q,meta)
            if recent:offer(recent)
            threading.Thread(target=collect,daemon=True).start()
            return first.result()
        except Cancelled:return None
        except ValueError as e:
            self.cancel_search(ticket)
            for item in self.library():
                if item['q']==q.strip() and item['results']: return dict(item,cached=True)
            return dict(error=str(e))
        except Exception:
            self.cancel_search(ticket)
            if self._testing:raise
            return dict(error='Pencarian gagal. Coba ulangi dengan judul dan nama penyanyi.')
    def audio(self,mode,client='',user=''):
        try:
            files=webview.windows[0].create_file_dialog(webview.FileDialog.OPEN,allow_multiple=mode=='compare',
                file_types=('Musik ('+';'.join('*.'+x for x in EXTS)+')',))
            if not files:return None
            if mode=='compare':
                if len(files)!=2:raise ValueError('Pilih tepat dua file sekaligus dengan Ctrl + klik.')
                return dict(score=compare(*[fingerprint(p) for p in files]),names=[os.path.basename(p) for p in files])
            ticket=self._begin()
            d=identify(files[0],client,user)
            return self._publish(d,ticket)
        except ValueError as e: return dict(error=str(e))
        except Exception: return dict(error='Gagal membaca audio atau menghubungi AcoustID. Cek file, koneksi dan kunci API.')
    def paste(self):
        u=ctypes.windll.user32
        k=ctypes.windll.kernel32
        u.GetClipboardData.restype=ctypes.c_void_p
        k.GlobalLock.argtypes=[ctypes.c_void_p]
        k.GlobalLock.restype=ctypes.c_void_p
        k.GlobalUnlock.argtypes=[ctypes.c_void_p]
        if not u.OpenClipboard(None):return ''
        try:
            h=u.GetClipboardData(13)
            ptr=k.GlobalLock(h) if h else None
            if not ptr:return ''
            try:return ctypes.wstring_at(ptr).strip()[:600]
            finally:k.GlobalUnlock(h)
        finally:u.CloseClipboard()
def smoke(window):
    """Exercise the real WebView bridge in an isolated profile."""
    import traceback
    def until(expr,tries=180):
        for _ in range(tries):
            if window.evaluate_js(expr): return
            time.sleep(.25)
        raise RuntimeError(expr+' timed out')
    timings=[]
    def start_clock():
        window.evaluate_js("""(()=>{
            window.observeButton?.disconnect();
            const start=performance.now();
            window.elapsed=null;
            window.observeButton=new MutationObserver(()=>{
                const btn=document.querySelector('#getFlac:not(:disabled),#getKH:not(:disabled),.readyRow .primary:not(:disabled)');
                if(btn && btn.textContent.includes('Unduh FLAC')){
                    window.elapsed=[Math.round(performance.now()-start),!!document.querySelector('.searchState')];
                    window.observeButton.disconnect()
                }
            });
            window.observeButton.observe(document.getElementById('main'),{childList:true,subtree:true});
        })()""")
    def record(label):
        timings.append(label+' '+str(window.evaluate_js("window.elapsed")))
    log=Path.cwd()/'OtoSearch-check.txt'
    try:
        until("!!document.querySelector('#recent') && document.querySelector('.logo img').naturalWidth===256")
        if not window.evaluate_js("""getComputedStyle(document.body).backgroundColor==='rgb(12, 12, 12)' &&
                getComputedStyle(document.documentElement).colorScheme==='dark' &&
                document.querySelector('#recentTitle').textContent==='Riwayat pencarian' &&
                !!document.querySelector('.historyEmpty') && !document.querySelector('#recent .row') &&
                document.querySelector('#songTitle').required && document.querySelector('#songTitle').offsetWidth>0 &&
                !document.querySelector('#artist').disabled && !document.querySelector('#artist').required &&
                document.querySelector('#artist').offsetWidth>0 && !document.querySelector('#filter')"""):
            raise RuntimeError('Missing dark theme, empty history or search fields')
        if window.evaluate_js("!!document.querySelector('#autoAI,#askAI,#webOnly')"):raise RuntimeError('Unexpected mode controls')
        start_clock()
        window.evaluate_js("let clip1=new DataTransfer();clip1.setData('text/plain','https://www.youtube.com/watch?v=PHhHFN3SlcA');document.querySelector('#songTitle').dispatchEvent(new ClipboardEvent('paste',{clipboardData:clip1,bubbles:true,cancelable:true}));void 0")
        until("!!document.querySelector('.details')")
        record('Sakura YouTube')
        summary=window.evaluate_js("document.getElementById('main').innerText")
        if not all(s in summary for s in ('3:57','櫻ノ詩','Hana','29,75 MB','FLAC','Trek 1')): raise ValueError(summary)
        if not window.evaluate_js("!!document.querySelector('#getKH')"):raise ValueError('KHInsider unavailable')
        if not window.evaluate_js("document.querySelector('#artist').value===cur.m.artist && document.querySelector('#songTitle').value===cur.m.title"):
            raise RuntimeError('Video metadata did not populate both fields')
        window.evaluate_js("document.querySelector('.details button').click()")
        until("document.querySelector('.details button').innerText.includes('Tersimpan')")
        window.evaluate_js("go('saved');document.querySelector('.row').click()")
        until("!!document.querySelector('.details')")
        window.evaluate_js("go('home')")
        until("document.querySelector('#recent .row')?.innerText.includes('櫻ノ詩')")
        window.evaluate_js("document.querySelector('#recent .row').click()")
        until("document.querySelector('.details h2')?.innerText.includes('櫻ノ詩')")
        window.evaluate_js("go('home')")
        start_clock()
        window.evaluate_js("find('https://youtu.be/B2iReisKmTk');void 0")
        until("!!document.querySelector('.details')")
        record('Negai YouTube')
        old=window.evaluate_js("document.getElementById('main').innerText")
        if not all(s in old for s in ('5:13','願い星','Luna','Dengar di YouTube','FLAC','Bilibili')): raise ValueError(old)
        summary+='\n'+old
        def unified(query,artist=""):
            window.evaluate_js("go('home')")
            start_clock()
            window.evaluate_js("document.querySelector('#artist').value="+json.dumps(artist)+";document.querySelector('#songTitle').value="+json.dumps(query)+";document.querySelector('#submit').click();void 0")
            until("!!cur && !pending && !!cur.ai",900)
            record(query)
            detail=window.evaluate_js("document.getElementById('main').innerText")
            if window.evaluate_js("!!document.querySelector('#autoAI,#askAI,#webOnly,.aiBox,.webLinks') || /AI lokal|Hasil web|Cari dengan AI|Cari web saja/i.test(document.body.innerText)"):
                raise RuntimeError(detail)
            if not window.evaluate_js("cur.ai.mode==='all' && !!cur.ai.web"):raise RuntimeError(detail)
            return detail
        if '--test-ai' in sys.argv:
            detail=unified('CLANNAD OP - Mag Mell')
            if not window.evaluate_js("!!cur.results[sel]?.ai_verified && !!document.querySelector('#getKH')"):
                raise RuntimeError(detail)
            summary+='\nPASS merged catalogue\n'+detail
        if '--test-speed' in sys.argv:
            window.evaluate_js("go('home')")
            start_clock()
            window.evaluate_js("find('CLANNAD OP - Mag Mell','');void 0")
            until("!!document.querySelector('#getKH') && !!pending",100)
            record('Mag Mell repeated')
            if not window.evaluate_js("!!cur.results[sel].recent_at"):raise RuntimeError('Cache not used')
            unified('構えよ','しゃけごん')
        if '--test-web' in sys.argv:
            detail=unified('Canon in F minor, B. 129a','Chopin')
            if not window.evaluate_js("!!cur.ai.web.pages.length && !!document.querySelector('#otherSources')"):
                raise RuntimeError(detail)
            summary+='\nPASS merged links\n'+detail
        if '--test-kh' in sys.argv:
            for vid,expected in [('B2iReisKmTk','Negai Boshi'),('PHhHFN3SlcA','Sakura no Uta')]:
                if vid=='PHhHFN3SlcA':
                    window.evaluate_js("go('home');find('https://youtu.be/PHhHFN3SlcA');void 0")
                until("!!document.querySelector('#getKH')")
                window.evaluate_js("document.getElementById('transfer').dataset.state='';document.getElementById('getKH').click()")
                until("['error','cancelled','done'].includes(document.getElementById('transfer').dataset.state)",720)
                outcome=window.evaluate_js("document.getElementById('transfer').innerText")
                if 'Unduhan selesai' not in outcome or expected not in outcome:raise RuntimeError(outcome)
                summary+='\n'+outcome
        if '--test-transfer' in sys.argv:
            window.evaluate_js("""go('home');let clip=new DataTransfer();clip.setData('text/plain','https://www.youtube.com/watch?v=NPdgPZ0u3zQ');document.querySelector('#songTitle').dispatchEvent(new ClipboardEvent('paste',{clipboardData:clip,bubbles:true,cancelable:true}));void 0""")
            until("!!document.querySelector('#getFlac')")
            summary+='\n'+window.evaluate_js("document.getElementById('main').innerText")
            window.evaluate_js("document.getElementById('getFlac').click()")
            until("['error','done'].includes(document.getElementById('transfer').dataset.state)")
            outcome=window.evaluate_js("document.getElementById('transfer').innerText")
            if 'Unduhan selesai' not in outcome:raise RuntimeError(outcome)
            summary+='\n'+outcome
        if '--test-providers' in sys.argv:
            window.evaluate_js("go('home');find('しゃけごん - 構えよ');void 0")
            until("!!document.querySelector('#getFlac')")
            summary+='\n'+window.evaluate_js("document.getElementById('main').innerText")
            window.evaluate_js("document.getElementById('getFlac').click()")
            until("['error','done'].includes(document.getElementById('transfer').dataset.state)")
            outcome=window.evaluate_js("document.getElementById('transfer').innerText")
            if 'Unduhan selesai' not in outcome:raise RuntimeError(outcome)
            summary+='\n'+outcome
            window.evaluate_js("go('home');find('https://youtu.be/shs0rAiwsGQ');void 0")
            until("!!document.querySelector('.details')")
            japanese=window.evaluate_js("document.getElementById('main').innerText")
            if '千本桜' not in japanese or 'VocaDB' not in japanese:raise ValueError(japanese)
            summary+='\n'+japanese
        log.write_text('PASS search/save/reopen\n'+'\n'.join(timings)+'\n'+summary,encoding='utf8')
    except Exception:
        log.write_text(traceback.format_exc()+'\n'+str(window.evaluate_js("document.body.innerText")),encoding='utf8')
    finally: window.destroy()
def main():
    import tempfile
    testing='--self-test' in sys.argv
    webview.settings['ALLOW_FILE_URLS']=False
    webview.settings['ALLOW_DOWNLOADS']=False
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('OtoSearch.Music.1')
    profile=Path(tempfile.mkdtemp(prefix='oto-test-')) if testing else HOME
    app=App(profile,Path.cwd()/'test-downloads' if testing else None)
    logo='data:image/png;base64,'+base64.b64encode((ROOT/'logo.png').read_bytes()).decode('ascii')
    html=(ROOT/'index.html').read_text('utf8').replace('src="logo.png"','src="'+logo+'"')
    win=webview.create_window('OtoSearch 2.3.3',html=html,js_api=app,width=1120,height=775,
         min_size=(780,580),background_color='#0c0c0c',text_select=True,zoomable=True,hidden=testing)
    win.events.before_show+=lambda:dark_caption(win.native)
    win.events.loaded+=app._warm
    win.events.closing+=app._reader.close
    win.events.closing+=app.cancel_download
    win.events.closing+=app.cancel_search
    webview.start(smoke if testing else None,win if testing else None,gui='edgechromium',icon=str(ROOT/'oto.ico'),storage_path=str(profile/'webview'))
if __name__=='__main__':main()
