"""Public lossless music providers and Japanese song metadata."""
from html import unescape
from urllib.parse import urlsplit, unquote, quote, urlencode
from urllib.error import HTTPError
import hashlib, re, time, threading

MUSIC='Musicubicle'
GAME='OpenGameArt'
COMPOSER='Tanner Helland'
MUSIC_PAGE='https://www.musicubicle.com/contents/free-music-by-syakegon'
REPO='https://github.com/tannerhelland/free-music'
GAME_PAGE='https://opengameart.org'
CDN={'KHInsider':('vgmtreasurechest.com',('/soundtracks/',)),MUSIC:('media.musicubicle.com',('/etc/','/images/')),
     GAME:('opengameart.org',('/sites/default/files/',)),
     COMPOSER:('raw.githubusercontent.com',('/tannerhelland/free-music/master/flac/',))}
DB={'VocaDB':'https://vocadb.net','TouhouDB':'https://touhoudb.com'}
_cache={}
_lock=threading.Lock()

def permitted(source,url):
    if source not in CDN or not isinstance(url,str):return False
    host,starts=CDN[source]
    u=urlsplit(url)
    decoded=unquote(u.path)
    if source=='KHInsider':
        if not re.fullmatch(r'(?:[a-z0-9-]+\.)?(?:vgmtreasurechest|vgmsite)\.com',u.netloc):return False
        host=u.netloc
    return (u.scheme=='https' and u.netloc==host and not u.query and not u.fragment
        and not any(c in decoded for c in ['\\','\x00','\r','\n','%'])
        and decoded.startswith(starts) and all(x not in ('','.','..') for x in decoded[1:].split('/'))
        and decoded.lower().endswith('.flac'))

def catalogue(fetch,url,raw):
    # Keep repeated searches light while still loading releases from the source.
    with _lock:
        if url in _cache and time.monotonic()-_cache[url][0]<1800:return _cache[url][1]
    data=fetch(url,raw=raw,timeout=7)
    if data:
        with _lock:_cache[url]=(time.monotonic(),data)
    return data

def metadata(fetch,key,m,label):
    root=DB[label]
    vid=m.get('video')
    fields='Names,Albums,WebLinks'
    exact=False
    rows=[]
    if vid:
        try:
            info=fetch(root+'/api/songs/byPv?'+urlencode(dict(pvService='Youtube',pvId=vid,fields=fields),safe=','),timeout=5)
            if info and info.get('id'):
                rows=[info]
                exact=True
        except HTTPError as e:
            if e.code not in (400,404): raise
    if not rows and len(key(m['title']))>=2 and (not vid or re.search(r'(?i)[ぁ-ヿ一-龯]|touhou|bad apple|vocaloid|miku|hatsune|gumi|zun|senbonzakura',m['source']+' '+m['artist'])):
        query=urlencode(dict(query=m['title'],fields=fields,sort='RatingScore',maxResults=10),safe=',')
        rows=fetch(root+'/api/songs?'+query,timeout=5).get('items',[])
    out=[]
    for s in rows:
        if not isinstance(s.get('id'),int):continue
        names={x['language']:x['value'] for x in s.get('names',[]) if x.get('value')}
        title=names.get('Japanese') or s.get('defaultName') or s.get('name')
        artist=s.get('artistString') or ''
        if not title or not artist:continue
        nameset={key(title)}|{key(x.get('value')) for x in s.get('names',[])}
        if not exact and key(m['title']) not in nameset:continue
        alias=names.get('Romaji') or names.get('English') or ''
        if key(alias)==key(title):alias=''
        albums=s.get('albums',[])
        album=next((x.get('name') for x in albums if x.get('name')), '')
        version={'Cover':'Cover','Remix':'Remix','Instrumental':'Instrumental','MusicPV':'Video musik','Original':'Versi asli'}.get(s.get('songType'),'Rekaman')
        out.append(dict(title=title,alias=alias,artist=artist,album=album,year=(s.get('publishDate') or '')[:4],
            seconds=int(s.get('lengthSeconds') or 0),track='',provider=label,url=root+'/S/'+str(s['id']),
            video_match=exact,name_match=True,edition=version,artist_hint=artist.split(' feat.')[0]))
        if len(out)>=3:break
    return out

def make(source,title,artist,album,page,url,license_url,probe,**kwargs):
    if not permitted(source,url):return []
    info=probe(source,url)
    if not info:return []
    if kwargs.get('size') and int(kwargs['size'])!=info['bytes']:return []
    f=dict(source=source,url=page,license=license_url,ready=True,
           locator=url,token=hashlib.sha256((url+str(info['bytes'])+info['signature']).encode()).hexdigest(),
           size=f"{info['bytes']/1048576:.2f}",file=unquote(url.rsplit('/',1)[-1]),**info)
    if source==COMPOSER:
        blob=kwargs.get('blob','')
        if not re.fullmatch('[a-f0-9]{40}',blob):return []
        f['blob']=blob
    return [dict(title=title,artist=artist,album=album,url=page,track='',year='',provider=source,seconds=info['seconds'],flac=f,
        creator_match=True,edition=kwargs.get('edition','Musik game'))]

def japanese(fetch,key,m,probe):
    if key(m['artist']) not in ('','しゃけごん','syakegon','shakegon','musicubicle'):return []
    page=catalogue(fetch,MUSIC_PAGE,True)
    for part in re.split(r'(?i)<h[34]\b[^>]*>',page)[1:]:
        title=unescape(part.split('</h')[0]).strip()
        if key(title)!=key(m['title']):continue
        link=re.search(r'href="(https://media\.musicubicle\.com/[^"]+\.flac)"',part,re.I)
        if link:
            url=quote(unquote(unescape(link[1])),safe=':/-_.')
            return make(MUSIC,title,'しゃけごん','フリー音楽素材 · flap around',MUSIC_PAGE,url,
                'https://creativecommons.org/licenses/by-nd/4.0/',probe,edition='BGM Jepang')
    return []

def tanner(fetch,key,m,probe):
    if key(m['artist']) not in ('','tannerhelland'):return []
    items=catalogue(fetch,'https://api.github.com/repos/tannerhelland/free-music/contents/flac',False)
    matches=[]
    for item in items:
        title=item['name'].rsplit('.',1)[0]
        base=re.split(r'\s+(?:\(|- )',title)[0]
        if key(m['title']) not in (key(title),key(base)):continue
        edition='Aransemen piano' if 'piano' in title.lower() else 'Remix' if 'remix' in title.lower() else 'Musik game'
        matches+=make(COMPOSER,title,COMPOSER,'Free Music for Games and Film',REPO,item.get('download_url'),
             'https://creativecommons.org/licenses/by/4.0/',probe,blob=item.get('sha'),size=item.get('size'),edition=edition)
    return matches

def gameart(fetch,key,m,probe):
    title=m['title']
    if len(key(title))<3:return []
    query=urlencode({'keys':title,'field_art_type_tid[]':'12'})
    page=fetch(GAME_PAGE+'/art-search-advanced?'+query,raw=True,timeout=6)
    matches=[]
    for path,name in re.findall(r'art-preview-title"><a href="(/content/[\w-]+)">([^<]+)</a>',page):
        name=unescape(name).strip()
        if key(name)==key(title):matches.append((path,name))
    out=[]
    for path,name in matches[:2]:
        url=GAME_PAGE+path
        page=fetch(url,raw=True,timeout=6)
        artist=re.search(r'field-name-author-submitter.*?href="/users/[^"]+">([^<]+)',page,re.S)
        if not artist:continue
        credit=unescape(artist[1]).strip()
        author=re.search(r'field-name-field-copyright-notice.{0,500}?\bby\s+([^<.\n]{2,60})\.',page,re.S)
        if author:author=unescape(author[1]).strip()
        if m['artist'] and key(m['artist']) not in (key(credit),key(author)):continue
        license_link=re.search(r"""href=['"](https://creativecommons\.org/(?:licenses|publicdomain)/[a-z0-9./-]+)['"]""",page)
        section=page.partition('field-name-field-art-files')[2].split('field field-name-')[0]
        files=re.findall(r'href="(https://opengameart\.org/sites/default/files/[^"]+\.flac)"',section,re.I)
        for f in files[:8]:
            if len(files)>1 and key(unquote(f.rsplit('/',1)[-1])[:-5])!=key(name):continue
            out+=make(GAME,name,author or credit,'OpenGameArt · Music',url,unescape(f),
                license_link[1] if license_link else url,probe)
            if out:return out
    return out

