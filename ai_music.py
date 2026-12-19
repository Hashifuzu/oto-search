"""On-device multilingual retrieval. Only supported catalogues provide URLs."""
import re, hashlib, threading
from functools import lru_cache
from urllib.parse import quote,urlencode
import concurrent.futures as futures
import khinsider as kh, downloads, engine, sources
from engine import key,ROOT
from downloads import Invalid,Cancelled

MODEL_FILES={'model_quantized.onnx':'f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193',
             'tokenizer.json':'0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39'}

@lru_cache(maxsize=1)
def model():
    from tokenizers import Tokenizer
    import onnxruntime as ort
    folder=ROOT/'model'
    for filename,expected in MODEL_FILES.items():
        with (folder/filename).open('rb') as fp:
            if hashlib.file_digest(fp,'sha256').hexdigest()!=expected:
                raise Invalid('Model AI rusak. Gunakan kembali paket OtoSearch lengkap.')
    tokenizer=Tokenizer.from_file(str(folder/'tokenizer.json'))
    tokenizer.enable_truncation(max_length=96)
    tokenizer.enable_padding(pad_id=1,pad_token='<pad>')
    opt=ort.SessionOptions()
    opt.intra_op_num_threads=3
    opt.inter_op_num_threads=1
    session=ort.InferenceSession(str(folder/'model_quantized.onnx'),opt,providers=['CPUExecutionProvider'])
    return tokenizer,session

def check(stop):
    if stop.is_set():raise Cancelled

_model_lock=threading.Lock()

def load_model():
    # The lru_cache alone can initialize the large model twice on concurrent misses.
    with _model_lock:return model()

def similarities(query,texts,stop):
    import numpy as np
    tok,session=load_model()
    inputs=['query: '+query]+['passage: '+s for s in texts]
    vectors=[]
    for i in range(0,len(inputs),16):
        check(stop)
        batch=tok.encode_batch(inputs[i:i+16])
        ids=np.asarray([s.ids for s in batch],np.int64)
        mask=np.asarray([s.attention_mask for s in batch],np.int64)
        out=session.run(None,dict(input_ids=ids,attention_mask=mask,token_type_ids=np.zeros_like(ids)))[0]
        pooled=(out*mask[:,:,None]).sum(1)/mask.sum(1,keepdims=True)
        vectors.extend(pooled/np.maximum(np.linalg.norm(pooled,axis=1,keepdims=True),1e-9))
    return np.asarray(vectors[1:])@vectors[0]

def unique(seq):
    return list(dict.fromkeys(x.strip() for x in seq if x and key(x)))

def context(d):
    m=d['m']
    songs=unique([m['title'],m.get('alias')])
    games=unique([m.get('game_en'),m.get('game')])
    albums=unique([m.get('album_hint')])
    for r in d['results'][:6]:
        if r.get('video_match') or key(r['title']) in map(key,songs):
            if m['artist'] and engine.match(m['artist'],r['artist'])<.75 and not r.get('video_match'):continue
            songs=unique(songs+[r['title'],r.get('alias')])
            albums=unique(albums+[r.get('album')])
            games=unique(games+[r.get('game_en')])
    return songs,games,albums[:4]

def archive_candidates(songs,games,albums,m):
    terms=unique([sources.clean(x) for x in songs[:2]+games[:1]+albums[:2]])
    expressions=[f'(title:"{term}" OR description:"{term}")' for term in terms if len(term)>2]
    if not expressions:return []
    q='mediatype:audio AND format:"Flac" AND ('+' OR '.join(expressions)+')'
    artist=sources.clean(m['artist'])
    if artist:q+=f' AND (creator:"{artist}" OR description:"{artist}" OR title:"{artist}")'
    args=urlencode({'q':q,'fl[]':'identifier,title,creator','output':'json','rows':32})
    docs=engine.fetch('https://archive.org/advancedsearch.php?'+args,timeout=7)['response']['docs']
    return [dict(name=str(x['title'])[:160],url='https://archive.org/details/'+x['identifier'],
                 extra=str(x.get('creator',''))[:100],source='Internet Archive')
            for x in docs if x.get('title') and re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]{1,139}',x.get('identifier',''))]

def mentions(name,hint):
    if len(key(hint))<2:return False
    if hint.isascii() and len(key(hint))<=4:
        return bool(re.search(r'(?<![a-z0-9])'+re.escape(hint)+r'(?![a-z0-9])',name,re.I))
    return key(hint) in key(name)

def order(candidates,m,songs,games,albums,stop):
    if not candidates:return []
    hints=unique(games+albums)
    query=' · '.join(unique(games+albums[:2]+songs[:2]+[m.get('artist'),m.get('source'),'original soundtrack full vocal']))
    def prior(a):
        name=key(a['name'])
        score=max([engine.match(h,a['name']) for h in hints] or [0])*.065
        if any(mentions(a['name'],h) for h in hints):score+=.06
        if any(name==key(h)+'originalsoundtrack' for h in hints):score+=.085
        if any(key(s) in name for s in songs):score+=.045
        if re.search(r'(?i)\b(vocal|single|original sound\s*track)\b',a['name']):score+=.027
        if re.search(r'(?i)\b(remix|arrange\w*|piano|live|gamerip|karaoke)\b',a['name']+' '+a['extra']):score-=.09
        return score
    pool=sorted(candidates,key=prior,reverse=True)[:80]
    scores=similarities(query,[a['name']+' '+a['extra'] for a in pool],stop)
    return [a for _,a in sorted(zip(scores,pool),key=lambda pair:float(pair[0])+prior(pair[1]),reverse=True)]

def candidates_for_track(data,album,songs):
    choices={}
    for title,page,row in data['rows']:
        if not kh.valid_track(album,page):continue
        if key(engine.strip_labels(title)) not in map(key,songs) and key(title) not in map(key,songs):continue
        if engine.variant(title) and key(title) not in map(key,songs):continue
        # Inspect the audio filename too. Display names can omit version suffixes.
        filename=kh.page_name(page)
        if engine.variant(filename) and not engine.variant(title):continue
        t=re.search(r'\b(\d{1,2}:\d{2})\b',row)
        num=re.match(r'^\s*((?:\d+[-.])?\d{1,3})[. _-]+',filename)
        choices[page]=dict(title=title,track=num[1].lstrip('0') if num else '',seconds=sources.seconds(t[1]) if t else 0,
                           archive=album,ai_verified=True,flac=dict(source='KHInsider',url=page,direct=True))
    return list(choices.values())

def duration_ok(seconds,m):
    length=m.get('duration') or 0
    if length>=180:return abs(seconds-length)<=max(12,length*.06)
    return seconds>=max(20,length-5)

def translated(data,url,songs,m,stop):
    # Never accept a semantic match alone. Require unique timing in the album
    # and a clear lead over other tracks in a different script.
    if m.get('duration',0)<180:return []
    rows=[r for r in data['rows'] if kh.valid_track(url,r[1])][:150]
    if len(rows)<2:return []
    for song in songs[:2]:
        scores=similarities(song,[r[0] for r in rows],stop)
        best=sorted(range(len(rows)),key=lambda i:-scores[i])
        i=best[0]
        if scores[i]<.82 or scores[i]-scores[best[1]]<.01:continue
        title=rows[i][0]
        if title.isascii()==song.isascii() or engine.variant(title):continue
        all_tracks=candidates_for_track(dict(rows=rows),url,[r[0] for r in rows])
        close=[t for t in all_tracks if not engine.variant(t['title']) and abs(t['seconds']-m['duration'])<=3]
        if len(close)==1 and close[0]['title']==title:
            close[0]['alias']=song
            return close
    return []

def inspect_album(a,read,songs,games,albums,m,stop):
    url=a['url']
    data=read(url)
    if not data['flac']:return
    tracks=[t for t in candidates_for_track(data,url,songs) if not t['seconds'] or duration_ok(t['seconds'],m)]
    contextual=any(mentions(a['name'],x) or mentions(url.split('/')[-1],x) for x in games+albums if len(key(x))>=3)
    if not tracks and contextual:tracks=translated(data,url,songs,m,stop)
    if len(tracks)!=1:return
    t=tracks[0]
    close=bool(t['seconds'] and m.get('duration') and abs(t['seconds']-m['duration'])<=5)
    if not (contextual or close):return
    f=t['flac']
    link,page=read(f['url'],t)
    if page!=f['url'] or not kh.correct_track(t,link):return
    check(stop)
    info=downloads.probe('KHInsider',link)
    if not info or not duration_ok(info['seconds'],m):return
    if t['seconds'] and abs(t['seconds']-info['seconds'])>3:return
    f.update(info,size=f"{info['bytes']/1048576:.2f}")
    why=['Kemungkinan terjemahan · cek judul' if t.get('alias') else 'Judul cocok','Header FLAC terbaca']
    if contextual:why.append('Album atau game cocok')
    if close:why.append('Durasi cocok (±5 dtk)')
    t.update(seconds=info['seconds'],provider='KHInsider · AI lokal',url=url,album=a['name'],
             artist='Artis belum dikonfirmasi',version='Versi album',why=why,score=60+20*int(contextual)+12*int(close)-18*bool(t.get('alias')))
    t['links']=engine.links(m,dict(t,artist=m['artist']))
    return t

def album_queries(songs,games,albums):
    queries=[(songs[0],'song')]
    if games or albums:queries.append(((games or albums)[0],'album'))
    elif len(songs)>1:queries.append((songs[1],'song'))
    return [kh.BASE+'/search?search='+quote(term[:96],safe='')+'&type='+kind for term,kind in queries]

def inspect_page(profile,stop,url,track=None):
    check(stop)
    return kh.select(url,profile,stop,lambda *_:None,track,inspect=True)

class Discovery:
    """Start requests as soon as the title is known. Only reuse exact query matches."""
    def __init__(self,profile,stop):
        self.profile,self.stop=profile,stop
        self.on_match=None
        self.reader=None
        self.lock=threading.Lock()
        self.jobs={}
        self.pool=futures.ThreadPoolExecutor(6)
        # Scans are independent of the workers waiting on catalogue and ranking jobs.
        self.scans=futures.ThreadPoolExecutor(4)
        self.early={}
        self.files={}
    def submit(self,k,fn,*args):
        check(self.stop)
        with self.lock:
            if k not in self.jobs:self.jobs[k]=self.pool.submit(fn,*args)
            return self.jobs[k]
    def web(self,m,songs,games,albums):
        import web_search
        k=('web',tuple(web_search.queries(m,songs,games,albums).items()))
        def first_match(rows):
            if not self.on_match:return
            for item in rows:
                if not re.search('flac|lossless|ロスレス',item['name']+' '+item['url'],re.I):continue
                if not any(mentions(item['name'],s) for s in songs):continue
                self.early.setdefault(k,{})[item['url']]=item
                self.file(item,m,songs,games,albums)
                break
        return self.submit(k,web_search.search,self.profile,self.stop,m,songs,games,albums,first_match)
    def file(self,item,m,songs,games,albums):
        import web_files
        k=(item['url'],m['artist'],m.get('duration'),tuple(songs),tuple(games),tuple(albums))
        def inspect():
            check(self.stop)
            t=web_files.inspect(item,self.stop,m,songs,games+albums)
            if t:self.emit(t)
            return t
        with self.lock:
            check(self.stop)
            if k not in self.files:self.files[k]=self.scans.submit(inspect)
            return self.files[k]
    def archive(self,m,songs,games,albums):
        k=('ia',m['artist'],tuple(songs[:2]),tuple(games[:1]),tuple(albums[:2]))
        return self.submit(k,archive_candidates,songs,games,albums,m)
    def read(self,url,track=None):
        check(self.stop)
        if self.reader:
            data=self.reader.read(url,self.stop,track)
            if data is False:raise Invalid('Katalog perlu diperiksa manual.')
            if data is not None:return data
        return inspect_page(self.profile,self.stop,url,track)
    def page(self,url):
        return self.submit(('kh',url),self.read,url)
    def scan_web(self,m,songs,games,albums):
        k=('verify',m['title'],m['artist'],m.get('duration'),tuple(songs),tuple(games),tuple(albums))
        return self.submit(k,web_lookup,m,songs,games,albums,self.profile,self.stop,lambda *_:None,self)
    def emit(self,t):
        if t and self.on_match and not self.stop.is_set():self.on_match(t)
    def album(self,a,m,songs,games,albums):
        k=('album',a['url'],tuple(songs),tuple(games),tuple(albums),m['duration'])
        def inspect():
            t=inspect_album(a,self.read,songs,games,albums,m,self.stop)
            self.emit(t)
            return t
        return self.submit(k,inspect)
    def priority_album(self,job,m,songs,games,albums):
        # An exact game/album heading can be checked while the other sites load.
        if self.stop.is_set() or not self.on_match:return
        try:
            choices=[]
            for name,url,row in job.result()['rows']:
                if not kh.valid_album(url):continue
                k=key(name)
                if k in [key(h) for h in albums if len(key(h))>=5] or any(
                    k in (key(g)+'originalsoundtrack',key(g)+'vocalcd',key(g)+'completevocalcollection')
                    for g in games if len(key(g))>=3):
                    choices.append((name,url))
            if len(choices)==1:
                name,url=choices[0]
                self.album(dict(name=name,url=url),m,songs,games,albums)
        except (Cancelled,Invalid,RuntimeError,OSError,ValueError,KeyError):return
    def start(self,d):
        songs,games,albums=context(d)
        if not songs:return
        queries=album_queries(songs,games,albums)
        for url in reversed(queries):
            job=self.page(url)
            if 'type=album' in url:
                job.add_done_callback(lambda done:self.priority_album(done,d['m'],songs,games,albums))
        self.web(d['m'],songs,games,albums)
        if self.on_match:self.scan_web(d['m'],songs,games,albums)
        self.archive(d['m'],songs,games,albums)
        self.submit('model',load_model)
    def close(self):
        self.pool.shutdown(wait=False,cancel_futures=True)
        self.scans.shutdown(wait=False,cancel_futures=True)

def catalogue(d,profile,stop,report,pre=None):
    m=d['m']
    songs,games,albums=context(d)
    if not songs:raise Invalid('Coba ketik judul lagu dulu.')
    def read(url,track=None):return inspect_page(profile,stop,url,track)
    checks,errors,kh_albums=[],[],{}
    with futures.ThreadPoolExecutor(3) as pool:
        ia_job=pre.archive(m,songs,games,albums) if pre else pool.submit(archive_candidates,songs,games,albums,m)
        pages=[pre.page(url) if pre else pool.submit(read,url) for url in album_queries(songs,games,albums)]
        for job in pages:
            try:
                for name,url,row in job.result()['rows']:
                    if kh.valid_album(url):
                        kh_albums[url]=dict(name=name,url=url,extra=' '.join(row.splitlines()[1:])[:100],source='KHInsider')
            except Cancelled:raise
            except Exception:errors.append('KHInsider')
        try:ia=ia_job.result()
        except Cancelled:raise
        except Exception:ia=[];errors.append('Internet Archive')
    check(stop)
    ranked=order(list(kh_albums.values())+ia,m,songs,games,albums,stop)
    def examine(a):
        check(stop)
        if a['source']=='KHInsider':
            t=pre.album(a,m,songs,games,albums).result() if pre else inspect_album(a,read,songs,games,albums,m,stop)
            return [t] if t else []
        rows=sources.archive_files(engine.fetch,key,m,a['url'].split('/')[-1])
        tracks=[t for t in engine.rank(m,rows) if t['flac'].get('ready')]
        for t in tracks:
            t['links']=engine.links(m,t)
            if pre:pre.emit(t)
        return tracks
    # Check independent sources in parallel. Consume each in relevance order.
    groups=[[a for a in ranked if a['source']==src][:limit] for src,limit in [('KHInsider',4),('Internet Archive',3)]]
    def inspect_group(group,width):
        inspected,failures=[],[]
        with futures.ThreadPoolExecutor(width) as pool:
            for offset in range(0,len(group),width):
                check(stop)
                batch=group[offset:offset+width]
                inspected.extend(batch)
                jobs=[pool.submit(examine,a) for a in batch]
                for a,job in zip(batch,jobs):
                    try:
                        tracks=job.result()
                        if tracks:return tracks,inspected,failures
                    except Cancelled:raise
                    except Exception:failures.append(a['source'])
        return [],inspected,failures
    found=[]
    with futures.ThreadPoolExecutor(2) as pool:
        jobs=[pool.submit(inspect_group,g,width) for g,width in zip(groups,(2,3))]
        for job in jobs:
            tracks,visited,problems=job.result()
            checks.extend(visited)
            errors.extend(problems)
            found.extend(tracks)
    check(stop)
    return ranked,checks,errors,found

def web_lookup(m,songs,games,albums,profile,stop,report,pre=None):
    import web_search,web_files
    report('Menelusuri web lewat Yahoo! JAPAN dan Bing…')
    items,errors=pre.web(m,songs,games,albums).result() if pre else web_search.search(profile,stop,m,songs,games,albums)
    check(stop)
    report('AI lokal sedang menyaring hasil web…')
    ranked=order(items,m,songs,games,albums,stop)
    # Keep a diverse set of pages and use the file format as a tie breaker.
    def priority(a):
        text=a['name']+' '+a['extra']+' '+a['url']
        exact=any(mentions(a['name'],s) for s in songs)
        hint=any(mentions(a['name'],s) for s in games+albums)
        audio=bool(re.search(r'(?i)flac|lossless|ロスレス',text))
        return 3*int(audio)+2*int(exact)+int(hint)
    # Count speculative checks against the same six-page budget.
    k=('web',tuple(web_search.queries(m,songs,games,albums).items()))
    pages=[dict(x) for x in pre.early.get(k,{}).values()] if pre else []
    for a in sorted(ranked,key=priority,reverse=True):
        if any(x['url']==a['url'] for x in pages):continue
        if sum(x['source']==a['source'] for x in pages)>=2:continue
        if len(pages)>=10:break
        if not any(mentions(a['name']+' '+a['extra']+' '+a['url'],s) for s in songs+games+albums[:1]):continue
        pages.append(a)
    report('Memeriksa tautan FLAC di situs publik…')
    def scan(item):
        try:
            t=pre.file(item,m,songs,games,albums).result() if pre else web_files.inspect(item,stop,m,songs,games+albums)
            return t,'FLAC terverifikasi' if t else 'Cek manual'
        except Cancelled:raise
        except Exception:return None,'Belum bisa diperiksa'
    seen=set()
    found=[]
    with futures.ThreadPoolExecutor(4) as pool:
        jobs=[pool.submit(scan,a) for a in pages[:6]]
        for item,job in zip(pages,jobs):
            check(stop)
            t,item['status']=job.result()
            if t and t['flac']['signature'] not in seen:
                seen.add(t['flac']['signature'])
                found.append(t)
    for item in pages:
        item.pop('extra',None)
        item.setdefault('status','Tautan web')
    return dict(count=len(ranked),checked=len(jobs),found=len(found),pages=pages),errors,found

def research(d,profile,stop,report,mode='catalogue',pre=None):
    check(stop)
    m=d['m']
    songs,games,albums=context(d)
    if not songs:raise Invalid('Masukkan judul lagu dulu.')
    ranked,checks,errors,found=[],[],[],[]
    web=None
    with futures.ThreadPoolExecutor(2) as pool:
        web_job=None
        if mode in ('all','web'):
            web_job=pre.scan_web(m,songs,games,albums) if pre else pool.submit(web_lookup,m,songs,games,albums,profile,stop,report,pre)
        album_job=pool.submit(catalogue,d,profile,stop,report,pre) if mode!='web' else None
        if web_job:
            try:web,errors,found=web_job.result()
            except Cancelled:raise
            except Exception:
                errors.append('Pencarian web')
                web=dict(count=0,checked=0,found=0,pages=[])
        if album_job:
            try:
                ranked,checks,problems,tracks=album_job.result()
                errors.extend(problems)
                found=tracks+found
            except Cancelled:raise
            except Exception:
                if mode=='catalogue':raise
                errors.append('Katalog album')
    check(stop)
    previous=d['results']
    for t in reversed(found):
        # Preserve curated metadata and alternate links when the same track was already listed.
        old=next((x for x in previous if x['url']==t['url'] and str(x['track'])==str(t['track']) and key(x['title'])==key(t['title'])),None)
        if old:
            previous.remove(old)
            if t.get('ai_verified'):
                t.update({k:v for k,v in old.items() if k not in ('flac','ai_verified','provider','why')})
                t['why']=unique(old['why']+t['why'])
        previous.insert(0,t)
    d['ai']=dict(count=len(ranked),checked=len(checks),found=len(found),errors=unique(errors),leads=checks[:5],web=web,mode=mode)
    return d

def direct(t):
    f=t.get('flac',{})
    return f.get('ready') or (f.get('source')=='KHInsider' and
        (t.get('ai_verified') or (t.get('archive'),str(t.get('track')),t['title']) in kh.FEATURED))

def merge_results(d,initial):
    """Keep visible indices stable for save and download while later matches arrive."""
    def identity(t):
        return t.get('url',''),str(t.get('track','')),key(t['title'])
    first=identity(d['results'][0]) if d['results'] else None
    rows=list(initial)
    positions={identity(t):i for i,t in enumerate(rows)}
    for t in d['results']:
        k=identity(t)
        if k not in positions:
            positions[k]=len(rows)
            rows.append(t)
        elif (not direct(rows[positions[k]]) or (t.get('ai_verified') and direct(t))
              or (rows[positions[k]].get('recent_at') and direct(t))):
            rows[positions[k]]=t
    d['results']=rows
    candidates=[i for i,t in enumerate(rows) if direct(t)]
    best=positions.get(first,0)
    if candidates:
        best=0 if direct(rows[0]) else max(candidates,key=lambda i:rows[i].get('score',0))
    d['best']=best
    if not d.get('saved'):d['selection']=best
