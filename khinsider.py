"""KHInsider track selection. Isolated WebView2 with no application JavaScript bridge."""
import json,re,time,unicodedata
from pathlib import Path
from urllib.parse import urlsplit,unquote,quote
import providers
from theme import dark_caption
from downloads import Invalid,Cancelled,probe

BASE='https://downloads.khinsider.com'
ALBUM=BASE+'/game-soundtracks/album/'
SAKURA=ALBUM+'sakura-no-uta-vocal-cd-2015'
EINSTEIN=ALBUM+'einstein-yori-ai-wo-komete-complete-vocal-collection-2020'
FEATURED={(SAKURA,'1','櫻ノ詩'):'01. 櫻ノ詩.mp3',(EINSTEIN,'2','願い星'):'02. 願い星.mp3'}

def allowed_page(url):
    if not isinstance(url,str) or len(url)>2600:return False
    try:
        u=urlsplit(url)
        return (u.scheme=='https' and u.netloc=='downloads.khinsider.com'
                and (u.path in ('/','/search','/search/','/game-soundtracks') or u.path.startswith('/game-soundtracks/'))
                and '\\' not in unquote(u.path) and '..' not in unquote(u.path).split('/'))
    except ValueError:return False

def track_page(track):
    album=track.get('archive','')
    if track.get('ai_verified'):
        page=track.get('flac',{}).get('url','')
        return page if valid_track(album,page) else ''
    key=(album,str(track.get('track','')),track.get('title',''))
    if key in FEATURED:return album+'/'+quote(quote(FEATURED[key],safe=''),safe='')
    return album if allowed_page(album) else ''

def filename_data(url):
    name=unquote(urlsplit(url).path.rsplit('/',1)[1])[:-5]
    m=re.match(r'^\s*(\d{1,3})[.\s_-]+\s*(.+)$',name)
    return (int(m[1]),m[2]) if m else (0,name)

def correct_track(a,url):
    if not providers.permitted('KHInsider',url):return False
    if a.get('ai_verified'):
        page=track_page(a)
        return bool(page and page_name(page)==unquote(urlsplit(url).path.rsplit('/',1)[1])[:-5])
    number,title=filename_data(url)
    return str(number)==str(a.get('track','')) and unicodedata.normalize('NFKC',title).strip()==unicodedata.normalize('NFKC',a.get('title','')).strip()

_VISIBLE_LINKS="""Array.from(document.links)
.filter(a => a.getClientRects().length && /download\\s+flac/i.test(a.innerText))
.map(a => a.href).slice(0,4)"""

def valid_album(url):
    return allowed_page(url) and bool(re.fullmatch(re.escape(ALBUM)+r'[a-zA-Z0-9_.~-]+',url))

def page_name(page):
    return unquote(unquote(page.rsplit('/',1)[1]))[:-4]

def valid_track(album,page):
    return (valid_album(album) and allowed_page(page) and page.rpartition('/')[0]==album
            and not urlsplit(page).query and not urlsplit(page).fragment and page.endswith('.mp3') and not any(c in page_name(page) for c in '/\\\r\n\x00%?#'))

# Read only the links visible in the public search table or track list.
_CATALOGUE=r"""(() => {
 const rows=new Map();
 for(const a of document.links){
  if(!a.href.includes('/game-soundtracks/album/') || !a.getClientRects().length || !a.closest('tr'))continue;
  const name=a.innerText.trim();
  if(name && !rows.has(a.href))rows.set(a.href,[name.slice(0,240),a.href,a.closest('tr').innerText.slice(0,440)]);
  if(rows.size>=600)break;
 }
 return {rows:[...rows.values()],ok:!!rows.size || !!document.querySelector('input[name=search]'),
         flac:/Total Filesize:[^\n]*FLAC/i.test(document.body.innerText)};
})()"""

def select(url,profile,cancel,progress,track=None,testing=False,inspect=False):
    if not allowed_page(url):raise Invalid('Gunakan halaman lagu, album, atau pencarian KHInsider.')
    from webview.platforms.edgechromium import WinForms as W,WebView2,CoreWebView2CreationProperties
    from System.Drawing import Color,Size,Font,Icon
    from System.Threading import Thread,ThreadStart,ApartmentState
    result={}
    direct=track and url.endswith('.mp3')
    if not inspect:progress('Membuka halaman trek' if direct else 'Pilih lagu di KHInsider',0,0)
    def run():
        try:
            form=W.Form()
            form.Text='OtoSearch  ·  KHInsider'
            form.Icon=Icon(str(Path(__file__).with_name('oto.ico')))
            form.Size=Size(980,760)
            form.MinimumSize=Size(750,490)
            form.StartPosition=W.FormStartPosition.CenterScreen
            form.BackColor=Color.FromArgb(25,25,25)
            if not inspect:dark_caption(form)
            form.Font=Font('Segoe UI',10.)
            if direct or testing or inspect:
                form.ShowInTaskbar=False
                form.Opacity=0
            viewer=WebView2()
            viewer.DefaultBackgroundColor=form.BackColor
            props=CoreWebView2CreationProperties()
            props.UserDataFolder=str(profile/'khinsider')
            props.set_IsInPrivateModeEnabled(True)
            viewer.CreationProperties=props
            viewer.Dock=W.DockStyle.Fill
            bar=W.Panel()
            bar.Height=62
            bar.Dock=W.DockStyle.Top
            form.Controls.Add(viewer)
            form.Controls.Add(bar)
            def button(text,width,side=W.DockStyle.Left):
                b=W.Button()
                b.FlatStyle=W.FlatStyle.Flat
                b.FlatAppearance.BorderSize=1
                b.FlatAppearance.BorderColor=Color.FromArgb(80,80,80)
                b.Dock=side
                b.Text=text
                b.Width=width
                b.ForeColor=Color.White
                b.BackColor=form.BackColor
                bar.Controls.Add(b)
                return b
            status=W.Label()
            status.Dock=W.DockStyle.Fill
            status.Text='  Memuat KHInsider…'
            status.Padding=W.Padding(12,8,8,0)
            status.ForeColor=Color.White
            bar.Controls.Add(status)
            download=button('Unduh FLAC ↓',142,W.DockStyle.Right)
            download.BackColor=Color.WhiteSmoke
            download.ForeColor=Color.Black
            download.Enabled=False
            reload_btn=button('Muat ulang',95)
            back=button('← Kembali',95)
            state={'auto':bool(direct),'link':'','task':None,'start':time.monotonic(),'closed':False}
            timer=W.Timer()
            timer.Interval=50 if inspect else 200
            def reveal():
                if not testing and not inspect and form.Opacity<1:
                    form.ShowInTaskbar=True
                    form.Opacity=1
                    form.Activate()
                    progress('Pilih lagu di KHInsider',0,0)
            def choose(link):
                if not providers.permitted('KHInsider',link):return
                result['link']=link
                result['page']=str(viewer.CoreWebView2.Source)
            def navigation(sender,e):
                target=str(e.Uri)
                if not allowed_page(target):
                    e.Cancel=True
                    if e.IsUserInitiated and providers.permitted('KHInsider',target):choose(target)
                    return
                state.update(link='',task=None)
                download.Enabled=False
                status.Text='Memuat halaman KHInsider…'
                if e.IsUserInitiated and target!=url:state['auto']=False
            def popup(sender,e):
                e.Handled=True
                link=str(e.Uri)
                if not e.IsUserInitiated:return
                if providers.permitted('KHInsider',link):choose(link)
                elif allowed_page(link):
                    state['auto']=False
                    viewer.CoreWebView2.Navigate(link)
            def dom_ready(sender,e):
                if inspect and allowed_page(str(sender.Source)) and not result:
                    state['early']=True
                    state['task']=sender.ExecuteScriptAsync(_VISIBLE_LINKS if direct else _CATALOGUE)
            def complete(sender,e):
                if result:return
                state['early']=False
                if not e.IsSuccess:
                    if inspect:result['error']='Halaman katalog tidak dapat dimuat.'
                    status.Text='Halaman gagal dimuat. Coba Muat ulang.'
                    reveal()
                    return
                if allowed_page(str(viewer.CoreWebView2.Source)):
                    state['task']=viewer.CoreWebView2.ExecuteScriptAsync(_CATALOGUE if inspect and not direct else _VISIBLE_LINKS)
                    status.Text='Pilih album dan trek. Jika situs meminta verifikasi, selesaikan di sini.'
            def block_download(sender,e):
                e.Cancel=True
                e.Handled=True
            def ready(sender,e):
                if not e.IsSuccess:
                    result['error']='WebView2 gagal dimulai.'
                    return
                core=viewer.CoreWebView2
                core.Settings.AreHostObjectsAllowed=False
                core.Settings.IsWebMessageEnabled=False
                core.Settings.AreDefaultScriptDialogsEnabled=False
                core.Settings.AreDevToolsEnabled=False
                core.Settings.AreDefaultContextMenusEnabled=False
                core.NavigationStarting+=navigation
                if inspect:core.DOMContentLoaded+=dom_ready
                core.NavigationCompleted+=complete
                core.NewWindowRequested+=popup
                core.DownloadStarting+=block_download
                core.Navigate(url)
            def tick(sender,e):
                try:
                    elapsed=time.monotonic()-state['start']
                    if inspect and elapsed>14 and not result:result['error']='Waktu tunggu katalog habis.'
                    if result or cancel.is_set() or (testing and elapsed>32):
                        timer.Stop()
                        form.Close()
                        return
                    if elapsed>3.5:reveal()
                    task=state['task']
                    if task is None or not task.IsCompleted:return
                    state['task']=None
                    if task.IsCanceled or task.IsFaulted:return
                    data=json.loads(task.Result)
                    if state.get('early') and (not data or (not direct and not data.get('rows'))):return
                    if inspect and not direct:
                        if not data or not data.get('ok'):result['error']='Katalog memerlukan verifikasi manual.'
                        else:result['catalogue']=data
                        return
                    links=[x for x in (data or []) if providers.permitted('KHInsider',x)]
                    if inspect and (len(links)!=1 or str(viewer.CoreWebView2.Source)!=url or not correct_track(track,links[0])):
                        result['error']='Tautan FLAC belum terverifikasi.'
                        return
                    if len(links)!=1:
                        reveal()
                        return
                    link=links[0]
                    if state['auto'] and str(viewer.CoreWebView2.Source)==url and correct_track(track,link):
                        choose(link)
                        return
                    state['auto']=False
                    state['link']=link
                    download.Enabled=True
                    status.Text='FLAC tersedia\n'+filename_data(link)[1][:70]
                    reveal()
                except Exception:
                    result['error']='Tidak dapat membaca pilihan trek. Coba buka album lagi.'
            def go_back(sender,e):
                state['auto']=False
                if viewer.CanGoBack:viewer.GoBack()
                elif track and allowed_page(track.get('archive')) and viewer.CoreWebView2 is not None:
                    viewer.CoreWebView2.Navigate(track['archive'])
            def reload_page(sender,e):
                if viewer.CoreWebView2 is not None:viewer.Reload()
            back.Click+=go_back
            reload_btn.Click+=reload_page
            download.Click+=lambda sender,e:choose(state['link'])
            timer.Tick+=tick
            viewer.CoreWebView2InitializationCompleted+=ready
            viewer.EnsureCoreWebView2Async(None)
            timer.Start()
            try:W.Application.Run(form)
            finally:
                timer.Stop()
                timer.Dispose()
                viewer.Dispose()
                form.Dispose()
        except Exception as exc:
            result['error']='Browser KHInsider gagal dimulai. Cek WebView2 dan coba lagi.'
            if testing:result['error']+=' '+str(exc)[:250]
    thread=Thread(ThreadStart(run))
    thread.SetApartmentState(ApartmentState.STA)
    thread.Start()
    thread.Join()
    if result.get('error'):raise Invalid(result['error'])
    if inspect and not cancel.is_set() and 'catalogue' in result:return result['catalogue']
    if cancel.is_set() or not result.get('link'):raise Cancelled
    return result['link'],result['page']

def resolve(request,profile,cancel,progress,testing=False):
    track=request.get('track_data')
    link,page=select(request['page'],profile,cancel,progress,track,testing)
    progress('Memeriksa format KHInsider',0,0)
    info=probe('KHInsider',link)
    if not info:raise Invalid('KHInsider belum menyediakan FLAC yang dapat diperiksa. Buka ulang halaman lagu.')
    if cancel.is_set():raise Cancelled
    same=track and correct_track(track,link) and page==track_page(track)
    if same and track.get('ai_verified') and track['flac'].get('signature')!=info['signature']:
        raise Invalid('Header audio sudah berubah. Cari ulang untuk memeriksa versi terbaru.')
    if same and track.get('seconds') and abs(info['seconds']-track['seconds'])>4:
        raise Invalid('Durasi file berbeda dari lagu pilihan. Periksa versi di album.')
    n,name=filename_data(link)
    title=(track.get('alias')+' ('+track['title']+')' if track.get('alias') else track['title']) if same else name
    artist=track.get('artist') if same else 'KHInsider'
    return dict(artist=artist or 'KHInsider',title=title,seconds=info['seconds'],
                flac=dict(source='KHInsider',locator=link,**info))

