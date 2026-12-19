"""Search the public web in an isolated WebView2 profile. No app bridge or logins."""
import base64,json,re,time
import concurrent.futures as futures
from urllib.parse import quote,parse_qs,urlsplit
from downloads import Cancelled
from web_files import valid_url

ENGINES={'Yahoo! JAPAN':'https://search.yahoo.co.jp/search?p=','Bing':'https://www.bing.com/search?q='}
HEADINGS=r"""(() => {
 const out=[];
 for (const h of document.querySelectorAll('h2,h3')){
   const a=h.closest('a')||h.querySelector('a');
   if(!a||!a.href.startsWith('https://')||!a.getClientRects().length||!h.innerText.trim())continue;
   const group=h.closest('li.b_algo,.sw-Card,.sw-CardBase,.Algo')||a.parentElement.parentElement;
   const desc=group?.querySelector('p,.sw-Card__summary,.sw-Card__description,.sw-Card__body')?.innerText||'';
   out.push([h.innerText.trim().slice(0,220),a.href.slice(0,4096),desc.trim().slice(0,340)]);
   if(out.length>=20)break;
 }
 return out;
})()"""

def destination(url):
    try:
        u=urlsplit(url)
        if u.hostname=='www.bing.com' and u.path=='/ck/a':
            target=parse_qs(u.query).get('u',[''])[0]
            if not target.startswith('a1'):return ''
            url=base64.urlsafe_b64decode(target[2:]+'===').decode('utf8')
        if not valid_url(url):return ''
        host=urlsplit(url).hostname
        if any(host==n or host.endswith('.'+n) for n in (
                'bing.com','yahoo.co.jp','microsoft.com','khinsider.com','archive.org',
                'youtube.com','youtu.be','tiktok.com','instagram.com','facebook.com','x.com',
                'vgmtreasurechest.com','vgmsite.com')):return ''
        return url.split('#',1)[0]
    except (ValueError,UnicodeError):return ''

def queries(m,songs,games,albums):
    def parts(*values):
        seen=set()
        for s in values:
            s=re.sub(r'[\x00-\x1f"]',' ',s or '').strip()[:80]
            if s and s.casefold() not in seen:
                seen.add(s.casefold())
                yield s
    jp=lambda t:bool(re.search('[ぁ-ヿ一-龯]',t))
    names=sorted(songs,key=jp,reverse=True)
    game=sorted(games,key=jp,reverse=True)
    artist=m.get('artist','')
    first=next(iter(game),m.get('album_hint',''))
    alt=game[-1] if game else m.get('album_hint','')
    return {'Yahoo! JAPAN':' '.join(parts(names[0],first,artist,'FLAC')),
            'Bing':' '.join(parts(names[-1],alt,artist if not alt or not jp(artist) else '','FLAC download'))}

def browser(profile,stop,queries):
    """Only search hosts may be opened. Website content is never executed in the app."""
    from webview.platforms.edgechromium import WinForms as W,WebView2,CoreWebView2CreationProperties
    from System.Threading import Thread,ThreadStart,ApartmentState
    from System.Drawing import Size
    pages={}
    def run():
        try:
            form=W.Form()
            form.ShowInTaskbar=False
            form.Opacity=0
            form.Size=Size(1150,810)
            view=WebView2()
            props=CoreWebView2CreationProperties()
            props.UserDataFolder=str(profile/'web-search')
            props.set_IsInPrivateModeEnabled(True)
            view.CreationProperties=props
            view.Dock=W.DockStyle.Fill
            form.Controls.Add(view)
            todo=list(queries)
            state=dict(start=time.monotonic(),current=None,task=None,ready=0,nav=None)
            timer=W.Timer()
            timer.Interval=50
            def close():
                timer.Stop()
                form.Close()
            def advance():
                if not todo or stop.is_set():return close()
                name=todo.pop(0)
                state.update(start=time.monotonic(),current=name,task=None,ready=0,nav=None,complete=0)
                view.CoreWebView2.Navigate(ENGINES[name]+quote(queries[name][:225],safe=''))
            def starting(sender,e):
                if not str(e.Uri).startswith(ENGINES[state['current']].split('?')[0]+'?'):
                    e.Cancel=True
                else:state['nav']=e.NavigationId
            def parsed(sender,e):
                if e.NavigationId==state['nav']:state['ready']=time.monotonic()
            def loaded(sender,e):
                if e.NavigationId==state['nav']:
                    state['complete']=time.monotonic()
                    if not e.IsSuccess:state['ready']=-1
                    elif not state['ready']:state['ready']=state['complete']
            def block(sender,e):e.Handled=True
            def download(sender,e):e.Cancel=True;e.Handled=True
            def ready(sender,e):
                if not e.IsSuccess:return close()
                core=view.CoreWebView2
                core.Settings.AreHostObjectsAllowed=False
                core.Settings.IsWebMessageEnabled=False
                core.Settings.AreDefaultScriptDialogsEnabled=False
                core.Settings.AreDevToolsEnabled=False
                core.NavigationStarting+=starting
                core.DOMContentLoaded+=parsed
                core.NavigationCompleted+=loaded
                core.NewWindowRequested+=block
                core.DownloadStarting+=download
                advance()
            def tick(sender,e):
                try:
                    if stop.is_set():return close()
                    now=time.monotonic()
                    if now-state['start']>12 or state['ready']==-1:
                        if not state['current']:return close()
                        return advance()
                    if not state['ready'] or now<state['ready']:return
                    task=state['task']
                    if task is None:
                        state['task']=view.CoreWebView2.ExecuteScriptAsync(HEADINGS)
                    elif task.IsCompleted:
                        if not task.IsFaulted and not task.IsCanceled:
                            rows=json.loads(task.Result) or []
                            # Dynamic results can arrive after the initial DOM.
                            if len(rows)<3 and (not state['complete'] or now-state['complete']<.55):
                                state.update(task=None,ready=now+.1)
                                return
                            pages[state['current']]=rows
                        advance()
                except Exception:close()
            view.CoreWebView2InitializationCompleted+=ready
            timer.Tick+=tick
            view.EnsureCoreWebView2Async(None)
            timer.Start()
            try:W.Application.Run(form)
            finally:
                timer.Dispose()
                view.Dispose()
                form.Dispose()
        except Exception:pass
    thread=Thread(ThreadStart(run))
    thread.SetApartmentState(ApartmentState.STA)
    thread.Start()
    thread.Join()
    if stop.is_set():raise Cancelled
    return pages

def sites_from(pages):
    sites={}
    for name,rows in pages.items():
        for title,raw,snippet in rows:
            url=destination(raw)
            if not url:continue
            host=urlsplit(url).hostname
            sites.setdefault(url,dict(name=title,extra=snippet,source=host,url=url,via=name))
    return list(sites.values())

def search(profile,stop,m,songs,games,albums,on_batch=None):
    q=queries(m,songs,games,albums)
    pages={}
    # Dispatch strong leads immediately but keep final tie-breaking deterministic.
    with futures.ThreadPoolExecutor(2) as pool:
        jobs=[pool.submit(browser,profile,stop,{name:term}) for name,term in q.items()]
        for job in futures.as_completed(jobs):
            try:batch=job.result()
            except Cancelled:raise
            except Exception:continue
            if stop.is_set():raise Cancelled
            pages.update(batch)
            if on_batch:on_batch(sites_from(batch))
    return sites_from({n:pages.get(n,[]) for n in q}),[n for n in q if not pages.get(n)]
