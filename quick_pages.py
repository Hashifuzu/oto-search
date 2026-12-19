"""Keep a single isolated KHInsider reader ready without sending searches at startup."""
import json,threading,time
from queue import Queue
from concurrent.futures import Future,TimeoutError
import khinsider as kh,providers
from downloads import Cancelled,Invalid

class Reader:
    def __init__(self,profile):
        self.profile=profile
        self.queue=Queue()
        self.closed=threading.Event()
        self.ready=threading.Event()
        self.busy=threading.Lock()
        self.worker=None
    def start(self):
        if self.worker or self.closed.is_set():return
        from System.Threading import Thread,ThreadStart,ApartmentState
        self.worker=Thread(ThreadStart(self._run))
        self.worker.SetApartmentState(ApartmentState.STA)
        self.worker.IsBackground=True
        self.worker.Start()
    def close(self):
        self.closed.set()
    def read(self,url,stop,track=None):
        if not kh.allowed_page(url):raise Invalid('Halaman tidak didukung.')
        if not self.ready.is_set() or self.closed.is_set() or not self.busy.acquire(False):return None
        try:
            done=Future()
            self.queue.put((url,track,stop,done))
            end=time.monotonic()+13
            while not self.closed.is_set():
                if stop.is_set():
                    done.cancel()
                    raise Cancelled
                if time.monotonic()>end:
                    done.cancel()
                    return None
                try:return done.result(.1)
                except TimeoutError:continue
            return None
        finally:self.busy.release()
    def _run(self):
        try:self._loop()
        except Exception:pass
        finally:
            self.ready.clear()
            self.closed.set()
    def _loop(self):
        from webview.platforms.edgechromium import WinForms as W,WebView2,CoreWebView2CreationProperties
        from System.Drawing import Size
        form=W.Form()
        form.ShowInTaskbar=False
        form.Opacity=0
        form.Size=Size(980,760)
        view=WebView2()
        props=CoreWebView2CreationProperties()
        props.UserDataFolder=str(self.profile/'khinsider')
        props.set_IsInPrivateModeEnabled(True)
        view.CreationProperties=props
        view.Dock=W.DockStyle.Fill
        form.Controls.Add(view)
        timer=W.Timer()
        timer.Interval=40
        state={'done':None,'task':None}
        def finish(value=None):
            done=state['done']
            state.update(done=None,task=None,nav=None)
            if done is not None and not done.done():done.set_result(value)
        def starting(sender,e):
            if not state['done'] or not kh.allowed_page(str(e.Uri)):
                e.Cancel=True
                return
            state.update(nav=e.NavigationId,task=None)
        def loaded(sender,e):
            if state['done'] and state['nav']==e.NavigationId and str(sender.Source)==state['url']:
                state['task']=sender.ExecuteScriptAsync(kh._VISIBLE_LINKS if state['track'] else kh._CATALOGUE)
        def complete(sender,e):
            if state['done'] and state['nav']==e.NavigationId:
                if not e.IsSuccess or str(sender.Source)!=state['url']:return finish()
                state['final']=True
                loaded(sender,e)
        def block(sender,e):e.Handled=True
        def download(sender,e):e.Cancel=True;e.Handled=True
        def initialized(sender,e):
            if not e.IsSuccess:return form.Close()
            core=view.CoreWebView2
            core.Settings.AreHostObjectsAllowed=False
            core.Settings.IsWebMessageEnabled=False
            core.Settings.AreDefaultScriptDialogsEnabled=False
            core.Settings.AreDevToolsEnabled=False
            if hasattr(core,'IsMuted'):core.IsMuted=True
            core.NavigationStarting+=starting
            core.DOMContentLoaded+=loaded
            core.NavigationCompleted+=complete
            core.NewWindowRequested+=block
            core.DownloadStarting+=download
            self.ready.set()
        def tick(sender,e):
            try:
                if self.closed.is_set():
                    finish()
                    timer.Stop()
                    form.Close()
                    return
                if not self.ready.is_set():return
                if not state['done']:
                    if self.queue.empty():return
                    url,t,stop,done=self.queue.get_nowait()
                    if done.cancelled() or stop.is_set():
                        if not done.done():done.set_result(None)
                        return
                    state.update(url=url,track=t,stop=stop,done=done,nav=None,task=None,final=False)
                    view.CoreWebView2.Navigate(url)
                    return
                if state['stop'].is_set() or state['done'].cancelled():
                    view.CoreWebView2.Stop()
                    return finish()
                task=state['task']
                if task is None or not task.IsCompleted:return
                state['task']=None
                if task.IsFaulted or task.IsCanceled:return finish()
                if str(view.CoreWebView2.Source)!=state['url']:return finish()
                data=json.loads(task.Result)
                if state['track']:
                    links=[link for link in data or [] if providers.permitted('KHInsider',link)]
                    if len(links)==1 and kh.correct_track(state['track'],links[0]):
                        return finish((links[0],state['url']))
                elif data and (data.get('rows') or state['final'] and data.get('ok')):
                    return finish(data)
                if state['final']:finish(False)
            except Exception:finish()
        view.CoreWebView2InitializationCompleted+=initialized
        timer.Tick+=tick
        view.EnsureCoreWebView2Async(None)
        timer.Start()
        try:W.Application.Run(form)
        finally:
            timer.Dispose()
            view.Dispose()
            form.Dispose()
