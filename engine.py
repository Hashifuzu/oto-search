"""OtoSearch: metadata retrieval, ranking and local history."""
from contextlib import closing
import concurrent.futures as futures
import sources, providers, downloads
import json, re, time, threading, unicodedata, sqlite3, os
from pathlib import Path
from difflib import SequenceMatcher
from urllib.parse import urlsplit, parse_qs, urlencode, quote
from urllib.request import urlopen, Request

ROOT = Path(__file__).resolve().parent
HOME = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "OtoSearch"
MB = 'https://musicbrainz.org/'
CD = json.loads((ROOT/'album.json').read_text('utf8'))
SAKURA=json.loads((ROOT/'sakura.json').read_text('utf8'))
lock = threading.Lock()
last_mb = 0.
def fetch(url, raw=False, timeout=9, data=None):
    global last_mb
    if url.startswith(MB):
        with lock:
            time.sleep(max(0, last_mb + 1.15 - time.monotonic()))
            last_mb = time.monotonic()
    req = Request(url, data=data, headers={'User-Agent':'OtoSearch/1.3 (Windows desktop music finder)', 'Accept-Language':'en-US,en;q=0.8'})
    with urlopen(req, timeout=timeout,context=downloads.tls()) as r:
        s = r.read(5000000).decode('utf-8', 'replace')
    return s if raw else json.loads(s)

def nf(s):
    return unicodedata.normalize('NFKC', str(s or '')).strip()
def key(s):
    return re.sub(r'[\W_]+','',nf(s).casefold())
def match(a,b):
    a,b=key(a),key(b)
    if not a or not b: return 0.
    if a==b: return 1.
    if min(len(a),len(b))>3 and (a in b or b in a): return .83
    return SequenceMatcher(None, a[:160], b[:160]).ratio()
def yt_id(q):
    if not re.match(r'(?i)^(?:https?://|(?:(?:www|music|m)\.)?(?:youtube\.com|youtu\.be)/)',q): return ''
    u=urlsplit(q if '://' in q else 'https://'+q)
    vid=''
    if u.hostname in ('youtu.be','www.youtu.be'): vid=u.path.strip('/').split('/')[0]
    if u.hostname in ('youtube.com','www.youtube.com','music.youtube.com','m.youtube.com','www.youtube-nocookie.com'):
        parts=u.path.strip('/').split('/')
        if parts[0]=='watch': vid=parse_qs(u.query).get('v',[''])[0]
        elif len(parts)>1 and parts[0] in ('shorts','embed','live','v'): vid=parts[1]
    if re.fullmatch(r'[\w-]{11}',vid,re.ASCII): return vid
    raise ValueError('Pakai tautan video YouTube, atau ketik penyanyi dan judul lagu.')
def youtube(vid):
    url='https://www.youtube.com/watch?v='+vid
    try:
        page=fetch(url,True,8)
        m=re.search(r'ytInitialPlayerResponse\s*=\s*',page)
        d=json.JSONDecoder().raw_decode(page[m.end():])[0]['videoDetails']
        return d['title'],d.get('shortDescription','')[:3500],d.get('author',''),int(d.get('lengthSeconds') or 0)
    except Exception:
        try:
            d=fetch('https://www.youtube.com/oembed?url='+url+'&format=json',timeout=6)
            return d['title'],'',d.get('author_name',''),0
        except Exception:
            raise ValueError('Video tidak terbaca. Cek koneksi atau izin video, lalu coba ketik judul lagunya.')
def grab(pattern,s):
    m=re.search(pattern,s,re.I|re.M)
    return m[1].strip() if m else ''
def strip_labels(t):
    # Brackets can indicate either the song title or just a version tag.
    tag=r'(?i)(?:full(?:\s*(?:ver(?:s(?:ion)?)?\.?|size|length|song|audio|hd))?|(?:official\s*)?(?:audio|mv|lyric[s]?|music video|video|pv)|(?:tv|game|short)\s*(?:ver\.?|version|size)|flac|lossless|hd|hq|4k|高音質|フル(?:サイズ|バージョン)?|完整版|歌詞|字幕|(?:op|ed)\s*\d*)'
    def label(m):
        return ' ' if re.fullmatch(tag,m[1].strip(' .-')) else m[0]
    t=re.sub(r'[「『【(\[〈《]([^」』】)\]〉》]+)[」』】)\]〉》]',label,t)
    return re.sub(r'(?i)(?:\s+|\s*[-|/]\s*)full\s*(?:ver(?:s(?:ion)?)?\.?|size|length|song|audio)\s*$','',t).strip()

def parse(title,desc='',channel='',duration=0):
    t=strip_labels(nf(title))
    d=nf(desc)
    artist=grab(r'^(?:vocal(?:s|ist)?|singer|artist|歌(?:唱|手)?|ボーカル|唄)\s*[:/\-]\s*([^\n|/]{1,80})',d)
    song=grab(r'^(?:song|track|曲名|タイトル)\s*[:/]\s*(.{1,100})',d)
    composer=grab(r'^(?:music|compos(?:er|ed by)|作曲(?:・編曲)?)\s*[:/]\s*(.{1,70})',d)
    alias=grab(r'^["“]([A-Za-z0-9 .\x27-]+)["”]',d)
    game_en=grab(r'^([A-Za-z0-9 ,:!\x27.\-]+?)\s+(?:ED|OP|Ending|Opening)\b',d)
    game_en=re.sub(r'(?i)^from\s+','',game_en).strip(' -')
    game_en=re.split(r'\s+[-–—]',game_en,1)[0].strip()
    t=re.sub(r'(?i)[(【\[][^\])】]*(?:official|lyrics?|MV\b|music video|video|visuali[sz]er|audio|HD\b|4K|full|short ver|字幕|歌詞|高音質)[^\])】]*[\])】]', ' ', t)
    t=re.sub(r'(?i)\s*[|｜].*$|\s+(?:official (?:music )?video|lyrics|full ver(?:sion)?|MV)$','',t).strip()
    jp=grab('「([^」]+)」',t)
    t=re.sub('「\\s*([^」]+?)\\s*」',r'「\1」',t)
    game=grab('『([^』]+)』',t)
    if jp:
        sides=t.split('「'+jp+'」',1)
        for side in sides:
            if re.search(r'(?i)(?:\b(?:ED|OP)\d*\b|主題歌|エンディング|オープニング|Ending|Opening)',side):
                game=game or re.sub(r'(?i)(?:\b(?:ED|OP)\d*\b|主題歌|エンディング|オープニング|Ending|Opening).*','',side).strip(' -/『』')
            elif not artist and side.strip(' /-') and len(side)<45: artist=side.strip(' /-')
        song=jp
    album=grab(r'^(?:album|アルバム)\s*[:/]\s*([^\n]{1,120})',d)
    if 'Provided to YouTube by' in d:
        auto=re.search(r'^([^\n]+?)\s+·\s+([^·\n]+)(?:·[^\n]+)?\n+(.*)$',d,re.M)
        if auto:
            song=song or auto[1].strip()
            artist=artist or auto[2].strip()
            album=album or auto[3].strip()
        if not song and channel.endswith(' - Topic'):song=t
    if not song:
        # Keep the title and game separate in e.g. "Game ED - Song by Singer".
        cut=re.match(r'(?i)^(.+?)\s+(?:op|ed|opening|ending)(?:\s*\d+)?(?:\s+theme)?\s*[-:–—]\s*(.+)$',t)
        if cut: game,t=cut.groups()
        suffix=re.search(r'(?i)\s*[\[(]([^\])]+?)\s+(?:op|ed|opening|ending)(?:\s*\d+)?[\])]$',t)
        if suffix: game,t=suffix[1],t[:suffix.start()]
        by=re.match(r'(?i)^(.+?)\s+by\s+(.+)$',t)
        if by and not artist: t,artist=by.groups()
        t=re.sub(r'^[【\[].*?[】\]]\s*','',t)
        pieces=re.split(r'\s+[-–—−/~]\s+',t,maxsplit=1)
        if len(pieces)==2:
            a,b=map(str.strip,pieces)
            if artist and match(b,artist)>.9: song=a
            else: artist=artist or a; song=b
        else: song=t
    if not artist and channel.endswith(' - Topic'): artist=channel[:-8]
    if not artist and channel and re.search(r'(?i)official website|from the .*album|provided to youtube',d):
        artist=re.sub(r'(?i)(?:VEVO| - Official| Official Channel)$','',channel).strip()
    if artist and key(song).startswith(key(artist)) and len(song)>len(artist)+2:
        song=re.sub(r'(?i)^'+re.escape(artist)+r'\s*[-–—:/]\s*','',song)
    if re.fullmatch(r'(?i)(?:full|official|audio|music video|opening|ending|OP|ED)',song):
        alt=grab(r'^(?:title|song|track|曲名)\s*[:/]\s*([^\n]+)',d)
        if alt:song=alt
    return dict(title=song.strip('「」" -')[:130] or title[:130],artist=artist[:90],game=game[:130],
        album_hint=album,alias=alias,game_en=game_en,composer=composer,source=title[:220],duration=duration,channel=channel)
def variant(s):
    labels=[(r'\b(?:inst\.?|instrumental|karaoke|off vocal)\b|カラオケ','Instrumental'),
      (r'\b(?:tv|game|short|movie|radio)\s*(?:edit|ver|size|mix|version)?\b|ショート','Versi pendek'),
      (r'\b(?:remix|mix|sped up|slowed|nightcore|rework)\b','Remix'),
      (r'\b(?:cover|tribute)\b|歌ってみた','Cover'),(r'\blive\b|ライブ','Live'),
      (r'\b(?:acoustic|piano)\b','Akustik'),(r'\bmale ver','Male ver.')]
    return next((v for p,v in labels if re.search(p,nf(s),re.I)),'')
def cd_tracks(cd,source):
    for med in cd.get('media',[]):
        for a in med.get('tracks',[]):
            yield dict(title=a['title'],artist=''.join(x['name']+x.get('joinphrase','') for x in a.get('artist-credit',[])),
                album=cd['title'],year=cd.get('date','')[:4],seconds=round((a.get('length') or 0)/1000),
                track=a.get('number',''),url=MB+'release/'+cd['id'],provider=source)
def indexed(m):
    cd=SAKURA
    artist=m['artist']
    if key(artist) in ('はな','ハナ','hanametrowing'):artist='Hana'
    for n,(title,singer,alias,length,size) in enumerate(cd['tracks'],1):
        query=key(m['title'])
        names={key(title),key(alias)}-{''}
        if n in (1,8,9,15):names.update(('櫻ノ詩','サクラノ詩','さくらのうた','sakuranouta','桜ノ詩'))
        free=any(query in (key(singer)+name,name+key(singer)) for name in names)
        if query not in names and not free:continue
        if artist and singer and key(artist)!=key(singer):continue
        if not singer and artist:
            original_track={9:1,10:3,11:4,12:5,13:6,14:7,15:8}[n]
            if key(artist)!=key(cd['tracks'][original_track-1][1]):continue
        yield dict(title=title,artist=singer or 'Instrumental',alias=alias,track=str(n),seconds=length,
            year=cd['year'],album=cd['title'],game_en=cd['games'][0],catalog=cd['catalog'],provider='KHInsider · lokal',
            url=cd['url'],archive=cd['url'],flac=dict(url=cd['pages'].get(str(n),cd['url']),size=size,source='KHInsider',direct=str(n) in cd['pages']),
            indexed=True,alternate=n in (8,9,15),vocal=n<=8)
def bundled(m):
    yield from indexed(m)
    for a in cd_tracks(CD,'MusicBrainz · lokal'):
        a['game_en']='Einstein Yori Ai wo Komete'
        if key(m['title']) in [key(a['title']),key('Negai Boshi') if a['title']=='願い星' else ''] or key(m['game']) and key(m['game']) in key(a['album']):
            if a['title']=='願い星':
                a['alias']='Negai Boshi'
                a['stream']='https://www.youtube.com/watch?v=i1nZhqPa0Xs'
                a['bili']='https://www.bilibili.com/video/BV1x3411t787/?p=2'
            a['archive']='https://downloads.khinsider.com/game-soundtracks/album/einstein-yori-ai-wo-komete-complete-vocal-collection-2020'
            a['flac']=dict(url=a['archive'],size='26.47' if a['title']=='願い星' else '',source='KHInsider')
            yield a
def brain(m):
    title=re.sub(r'[^\w\s]',' ',m['title']).strip()
    if not title: return []
    query='recording:"'+title+'"'
    if m['artist'] and not m['game']: query+=' AND artist:"'+re.sub(r'[^\w\s]',' ',m['artist'])+'"'
    try:
        result=fetch(MB+'ws/2/recording?query='+quote(query)+'&fmt=json&limit=50',timeout=7)
    except Exception:
        # If the index is busy, try a narrower query after backing off.
        time.sleep(1.5)
        if m['game']: query+=' AND release:"'+m['game'].replace('"','')+'"'
        result=fetch(MB+'ws/2/recording?query='+quote(query)+'&fmt=json&limit=25',timeout=6)
    out=[]
    for a in result['recordings']:
        if a.get('video'):continue
        for cd in a.get('releases',[])[:6]:
            media=(cd.get('media') or [{}])[0]
            track=(media.get('track') or [{}])[0]
            out.append(dict(title=track.get('title') or a['title'],artist=''.join(x['name']+x.get('joinphrase','') for x in a.get('artist-credit',[])),
                album=cd['title'],year=cd.get('date','')[:4],seconds=round((a.get('length') or track.get('length') or 0)/1000),
                track=track.get('number',''),url=MB+'release/'+cd['id'],provider='MusicBrainz',
                extra=a.get('disambiguation',''),types=str(cd.get('release-group',{}).get('secondary-types',[]))))
    return out
def store(m,country):
    params=dict(country=country,media='music',entity='song',limit=20,term=(m['title']+' '+m['artist']).strip())
    data=fetch('https://itunes.apple.com/search?'+urlencode(params))
    return [dict(title=a['trackName'],artist=a['artistName'],album=a.get('collectionName',''),year=a.get('releaseDate','')[:4],
         seconds=round(a.get('trackTimeMillis',0)/1000),track=a.get('trackNumber',''),url=a['trackViewUrl'],provider='iTunes',
         preview=a.get('previewUrl',''),cover=a.get('artworkUrl100','').replace('100x100bb','400x400bb')) for a in data['results'] if a.get('trackViewUrl') and a.get('trackName')]
def rank(m,rows):
    out={}
    for a in rows:
        t=max(match(x,y) for x in (m['title'],m.get('alias')) for y in (a['title'],a.get('alias')))
        if variant(a['title']):
            base=re.sub(r'\s*[\[(][^\])]*[\])]\s*$', '',a['title'])
            t=max(t,.94*match(m['title'],base))
        art=match(m['artist'],a['artist'])
        if a.get('indexed'):
            if key(m['artist']) in ('はな','ハナ','hanametrowing') and a['artist']=='Hana':art=1.
            t=.92 if a.get('alternate') else 1.
        g=any(key(x) and key(x) in key(y) for x in (m['game'],m.get('game_en')) for y in (a['album'],a.get('game_en')))
        free=key(m['title']) in (key(a['artist']+a['title']),key(a['title']+a['artist']))
        if free: t=art=1.
        if a.get('video_match'):
            t=1.
        if a.get('creator_match'):
            if m['duration'] and m['duration']>50 and not m['artist'] and abs(m['duration']-a['seconds'])>max(8,m['duration']*.14):continue
            if m['artist']:art=1.
            if key(m['title']) in key(a['title']):t=max(.88,t)
        if a.get('name_match'):t=1.
        if not (a.get('video_match') or a.get('creator_match')) and (t<.64 or (m['artist'] and art<.58 and not g and not a.get('indexed'))): continue
        v=variant(a['title']+' '+a.get('extra','')) or ('Live' if 'Live' in a.get('types','') else '')
        if a.get('edition') in ('Remix','Cover','Aransemen piano') and v!='Versi pendek':v=a['edition']
        if not v and re.search(r'(?i)\b(?:live (?:in|at)|karaoke|tribute to|covers?)\b',a['album']): v='Alternatif'
        longer=bool(m['duration'] and a['seconds']>m['duration']+16)
        complete=bool(re.search('(?i)complete vocal|full ver|full size',a['album']+' '+a['title']))
        complete=complete or bool(a.get('vocal') and not v)
        close=bool(m['duration'] and a['seconds'] and abs(m['duration']-a['seconds'])<=5)
        why=[]
        if a.get('video_match'):why.append('ID YouTube cocok')
        elif t>.97: why.append('Judul cocok')
        if a.get('creator_match'):why.append('Header FLAC terbaca')
        if art>.92: why.append('Artis cocok')
        if g: why.append('Game cocok')
        if close: why.append('Durasi cocok (±5 dtk)')
        if longer: why.append('Lebih panjang dari video')
        if complete: why.append('Rilisan lengkap')
        score=round(48*t+26*art+19*g+4*longer+3*complete+2*bool(a['seconds'])+2*bool(a.get('preview'))-30*bool(v)-8*('Compilation' in a.get('types','')))
        if close:score+=7
        if a.get('flac',{}).get('ready') and not v and t>.97 and art>.9:score+=11
        if a.get('flac') and t>.94 and not v:score+=6
        if a.get('video_match'):score=98 if a['seconds']==m.get('duration') else 96 if close else 92
        if a.get('creator_match') and not v:score+=10
        if not a['seconds']:score-=5
        if m['duration'] and 0<a['seconds']<m['duration']*.66:score-=10
        a.update(score=min(99,max(0,score)),why=why,version=v or a.get('edition') or ('Full vocal' if complete and 'vocal' in a['album'].lower() else 'Versi album'))
        k=key(a['title']),key(a['artist']),v,round(a['seconds']/8),a['provider'] if a.get('flac',{}).get('ready') or a.get('video_match') else ''
        prev=out.get(k)
        if prev and prev.get('flac') and a.get('flac') and bool(prev['flac'].get('ready'))!=bool(a['flac'].get('ready')):
            if a['flac'].get('ready'):out[k]=a
            continue
        if prev and bool(prev.get('flac'))!=bool(a.get('flac')) and abs(prev['score']-a['score'])<=9:
            preferred,other=(prev,a) if prev.get('flac') else (a,prev)
            for field in ('preview','cover'):
                if other.get(field):preferred[field]=other[field]
            out[k]=preferred
            continue
        if prev and prev['url']==a['url'] and str(prev['track'])==str(a['track']):
            if prev['provider']!=a['provider']:
                prev['provider']='MusicBrainz + indeks lokal'
            for field in ('stream','bili','archive','alias','game_en'):
                if a.get(field):prev[field]=a[field]
            continue
        if not prev or a['score']>prev['score']: out[k]=a
    return sorted(out.values(), key=lambda x:(-x['score'],not x.get('flac',{}).get('ready'),not x.get('flac'),x['year'] or '9999'))[:12]
def links(m,a):
    term=' '.join(filter(None,[a['title'],a['artist'],m.get('game')]))
    ost=m.get('game_en') or a.get('game_en') or m['game'] or a.get('album') or term
    return {
      'OTOTOY':'https://ototoy.jp/find/?q='+quote(a['title']+' '+a['artist']),
      'mora':'https://mora.jp/search/top?keyWord='+quote(a['title']),
      'OpenGameArt':'https://opengameart.org/art-search-advanced?keys='+quote(a['title'])+'&field_art_type_tid%5B%5D=12',
      'Qobuz':'https://www.qobuz.com/us-en/search/tracks/'+quote(a['title']+' '+a['artist']),
      'Bandcamp':'https://bandcamp.com/search?item_type=t&q='+quote(a['title']+' '+a['artist']),
      'YouTube':'https://www.youtube.com/results?search_query='+quote(term+' full ver'),
      'Spotify':'https://open.spotify.com/search/'+quote(a['title']+' '+a['artist']),
      'VGMdb':'https://vgmdb.net/search?q='+quote(m['game'] or ost),
      'KHInsider':'https://downloads.khinsider.com/search?search='+quote(ost),
      'Bilibili':'https://search.bilibili.com/all?keyword='+quote(term+' 完整版'),
      'MusicBrainz':MB+'search?type=recording&query='+quote(a['title']+' '+a['artist'])}
def fields(artist,title):
    """Respect the field boundary even if either value contains a hyphen."""
    artist=artist.strip()[:90]
    title=title.strip()[:130]
    if not title:raise ValueError('Masukkan judul lagu.')
    m=parse(title)
    # Preserve explicit soundtrack context such as “CLANNAD OP - Mag Mell”.
    if not m['game'] and '「' not in title:
        m['title']=strip_labels(nf(title)).strip() or title
    m.update(artist=artist,input_artist=artist,input_title=title)
    q=(artist+' - ' if artist else '')+title
    m['source']=q
    return q,m

def artist_tracks(m,rows):
    """An exact artist match suggests titles, never a verified recording."""
    if m.get('artist') or m.get('video') or m.get('game'):return []
    term=key(m['title'])
    if not term:return []
    choices={}
    def add(artist,title,seconds):
        if key(artist)!=term or not key(title) or len(title)>130:return
        choices.setdefault(key(title),dict(artist=artist,title=title,seconds=seconds))
    for title,singer,alias,seconds,size in SAKURA['tracks']:
        add(singer,title,seconds)
    for row in cd_tracks(CD,'MusicBrainz'):
        add(row['artist'],row['title'],row['seconds'])
    for row in rows:
        if row.get('provider') in ('iTunes','MusicBrainz'):
            add(row['artist'],row['title'],row['seconds'])
    return list(choices.values())[:10]

def search(q,meta=None,preload=None,preview=None):
    q=q.strip()[:600]
    if not q: raise ValueError('Masukkan judul atau tautan dulu.')
    vid=yt_id(q) if meta is None else ''
    m=meta or (parse(*youtube(vid)) if vid else parse(q))
    m['video']=vid
    if vid: q='https://youtu.be/'+vid
    rows=list(bundled(m))
    errors=[]
    jp=bool(re.search('[ぁ-ヿ一-龯]',m['title']))
    seen=set()
    # Every video gets a live lossless search, including videos with an older local result.
    checked=[]
    offered=False
    def suggest(batch):
        nonlocal offered
        if offered or not preview:return
        titles=artist_tracks(m,batch)
        if titles:
            preview(dict(q=q,m=dict(m),results=[],artist_tracks=titles,links=links(m,m),
                         errors=[],ts=int(time.time()),revision=4,checked=[],references=[]))
            offered=True
    def offer(batch):
        nonlocal offered
        if not preview or not batch:return
        ranked=rank(m,[dict(x) for x in batch])
        if not ranked:return
        top=ranked[0]
        # Only surface an early match with corroborating metadata.
        direct=[t for t in ranked if t.get("flac",{}).get("ready")]
        if offered and not direct:return
        if not (direct or top.get('video_match') or top.get('indexed') or top.get('stream') or
                top.get('flac',{}).get('ready') or
                (top['score']>=70 and key(m['artist'])==key(top['artist']) and key(m['title'])==key(top['title']))):return
        if direct:ranked=direct+[t for t in ranked if t not in direct]
        for t in ranked:t['links']=links(m,t)
        preview(dict(q=q,m=dict(m),results=ranked,links=links(m,m),errors=[],ts=int(time.time()),
                     revision=4,checked=[],references=[]))
        offered=True
    offer(rows)
    suggest(rows)
    # Build the shared TLS context once instead of loading certificates per worker.
    if preload:downloads.tls()
    with futures.ThreadPoolExecutor(10) as pool:
        jobs={}
        for label in providers.DB:
            jobs[pool.submit(providers.metadata,fetch,key,m,label)]=label
        for lookup,label in [(providers.gameart,providers.GAME),(providers.tanner,providers.COMPOSER),(providers.japanese,providers.MUSIC)]:
            jobs[pool.submit(lookup,fetch,key,m,downloads.probe)]=label
        if not any(a.get('vocal') or a.get('stream') for a in rows) or not m['artist']:
            jobs[pool.submit(brain,m)]='MusicBrainz'
            jobs[pool.submit(store,m,'JP' if jp else 'US')]='iTunes'
            if jp or m['game_en'] or m['game']:jobs[pool.submit(store,m,'US' if jp else 'JP')]='iTunes alternatif'
        jobs[pool.submit(sources.archive_search,fetch,key,m,(),seen,offer)]='Internet Archive'
        if preload:preload(dict(m=dict(m),results=list(rows)))
        batches={}
        for job in futures.as_completed(jobs):
            try:batches[job]=job.result()
            except Exception:errors.append(jobs[job]);continue
            offer(batches[job])
            if jobs[job].startswith('iTunes') or jobs[job]=='MusicBrainz':suggest(batches[job])
        # Keep ties independent of the order in which requests finished.
        for job,name in jobs.items():
            if batches.get(job):
                rows.extend(batches[job])
                checked.append(name)
    results=rank(m,rows)
    # Video IDs can resolve a track even when the uploader supplied no useful credits.
    exact=next((x for x in results if x.get('video_match')),None)
    if exact and not any(a.get('flac',{}).get('ready') for a in results):
        alt=dict(m,title=exact['title'],artist=exact.get('artist_hint') or exact['artist'],alias=exact.get('alias'),album_hint=exact['album'])
        if (key(alt['title']),key(alt['artist']))!=(key(m['title']),key(m['artist'])):
            with futures.ThreadPoolExecutor(2) as more:
                tries={more.submit(store,alt,'JP'):'iTunes JP',more.submit(sources.archive_search,fetch,key,alt,notify=offer):'Internet Archive'}
                for fut,label in tries.items():
                    try:
                        batch=fut.result()
                        if batch:
                            offer(batch)
                            rows.extend(batch)
                            if label not in checked:checked.append(label)
                    except Exception:
                        if label not in errors:errors.append(label)
            m=alt
            results=rank(m,rows)
    if not any(x.get('flac',{}).get('ready') for x in results) and 'Internet Archive' not in errors:
        # The artist may only be present in the returned release metadata.
        probe=dict(m)
        if not probe['artist']:
            artists={x['artist'] for x in results if key(x['title'])==key(m['title']) and x['artist']
                and (not m['duration'] or abs(m['duration']-x['seconds'])<6)}
            if len(artists)==1:probe['artist']=artists.pop()
        albums=[m.get('album_hint',''),m.get('game_en',''),m.get('game','')]+[x.get('album','') for x in results if x['score']>=48]
        albums=[x for x in albums if x and key(x)!=key(m['title'])]
        if probe['artist'] and (albums or not m['artist']):
            try:
                found=sources.archive_search(fetch,key,probe,albums if m['artist'] else (),seen if m['artist'] else None,notify=offer)
                if found:
                    offer(found)
                    rows.extend(found)
                    results=rank(probe,rows)
            except Exception:errors.append('Internet Archive (album)')
    if results and not results[0].get('flac'):
        top=results[0]
        release=next((x['url'] for x in rows if x['url'].startswith(MB+'release/') and key(x['title'])==key(top['title']) and key(x['artist'])==key(top['artist']) and key(x['album'])==key(top['album'])),None)
        if release:
            try: top['shops']=sources.shops(fetch,release)
            except Exception: pass
    for a in results:a['links']=links(m,a)
    # Keep exact video references visible without discarding alternate download sources.
    references=[dict(label=x['provider'],url=x['url'],title=x['title'],alias=x.get('alias','')) for x in rows if x.get('video_match')]
    if exact:
        for a in results:
            if a.get('flac',{}).get('ready') and key(a['title']) in (key(exact['title']),key(exact.get('alias'))) and key(a['artist']) in (key(exact['artist']),key(exact['artist_hint'])) and not variant(a['title']):
                results.remove(a)
                results.insert(0,a)
                break
    return dict(q=q,m=m,results=results,artist_tracks=artist_tracks(m,rows),links=links(m,m),
                errors=errors,ts=int(time.time()),revision=4,checked=checked,references=references)
class Library:
    def __init__(self,folder=HOME):
        folder.mkdir(parents=True,exist_ok=True)
        self.path=folder/'library.db'
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS items(id TEXT PRIMARY KEY, data TEXT, ts REAL, saved INTEGER)')
    def lookup(self,q):
        with closing(sqlite3.connect(self.path)) as db:
            row=db.execute('SELECT data,saved FROM items WHERE id=?',(q,)).fetchone()
        if row:return dict(json.loads(row[0]),saved=bool(row[1]))
    def put(self,data):
        k=data['q']
        with closing(sqlite3.connect(self.path)) as db, db:
            old=db.execute('SELECT data FROM items WHERE id=? AND saved=1',(k,)).fetchone()
            if old:
                previous=json.loads(old[0])
                if previous['results']:
                    picked=previous['results'][previous.get('selection',0)]
                    current=next((i for i,x in enumerate(data['results']) if x.get('url') and x.get('url')==picked.get('url') and x.get('track')==picked.get('track') and x['title']==picked['title']),None)
                    if current is None:
                        if picked not in data['results']: data['results'].append(picked)
                        current=data['results'].index(picked)
                    data['selection']=current
            db.execute('INSERT INTO items VALUES(?,?,?,0) ON CONFLICT(id) DO UPDATE SET data=excluded.data,ts=excluded.ts',(k,json.dumps(data),time.time()))
            db.execute('DELETE FROM items WHERE saved=0 AND id NOT IN (SELECT id FROM items WHERE saved=0 ORDER BY ts DESC LIMIT 70)')
    def listing(self,action='',q='',selection=0):
        with closing(sqlite3.connect(self.path)) as db, db:
            if action=='toggle':
                row=db.execute('SELECT data FROM items WHERE id=?',(q,)).fetchone()
                if row:
                    d=json.loads(row[0])
                    if isinstance(selection,int) and 0<=selection<len(d['results']):
                        d['selection']=selection
                    db.execute('UPDATE items SET saved=1-saved,data=? WHERE id=?',(json.dumps(d),q))
            if action=='delete': db.execute('DELETE FROM items WHERE id=?',(q,))
            if action=='clear': db.execute('DELETE FROM items WHERE saved=0')
            return [dict(json.loads(d),saved=bool(s)) for d,s in db.execute('SELECT data,saved FROM items ORDER BY ts DESC')]
