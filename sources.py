"""Match public catalogue entries. Do not infer a format from a video or an album name."""
from urllib.parse import quote, urlencode, urlsplit
import re
import concurrent.futures as futures

def clean(s):
    return re.sub(r'[^\w\s]', ' ', s).strip()[:95]

def seconds(value):
    try:
        total=0
        for t in str(value).split(':'): total=total*60+float(t)
        return round(total)
    except (ValueError,OverflowError): return 0

def archive_files(fetch, key, m, identifier):
    if not re.fullmatch(r'[a-zA-Z0-9_.-]{2,140}',identifier):return []
    d=fetch('https://archive.org/metadata/'+identifier,timeout=6)
    info=d.get('metadata',{})
    if info.get('noindex') or info.get('access-restricted-item') or d.get('is_dark') or d.get('is_restricted') or info.get('restricted') or info.get('nodownload') or info.get('mediatype')!='audio':return []
    rows=[]
    for item in d.get('files',[]):
        name=item.get('name','')
        if not name.lower().endswith('.flac') or item.get('format','').lower()!='flac':continue
        if item.get('private') or item.get('source')!='original':continue
        artist=item.get('artist') or item.get('creator') or info.get('creator') or ''
        if isinstance(artist,list):artist=', '.join(artist)
        if not artist or (m['artist'] and key(artist)!=key(m['artist'])):continue
        if not m['artist'] and not m['duration']:continue
        filename=re.sub(r'^\s*\d+[ ._-]+','',name.rsplit('/',1)[-1][:-5])
        title=item.get('title') or filename
        requested=key(m['title'])
        if not item.get('title') and key(title).startswith(key(artist)+key(info.get('title',''))):
            title=re.split(r'\s+-\s+(?:\d+[ ._-]+)?',filename)[-1]
        if key(title) not in (requested,key(artist)+requested,requested+key(artist)):continue
        if re.search(r'(?i)\b(?:remix|karaoke|cover|instrumental|live|stems|piano|nightcore|slowed|speed up|sped up)\b',filename+' '+info.get('title','')):continue
        duration=seconds(item.get('length'))
        if duration<20:continue
        video=m['duration']
        if not m['artist'] and abs(duration-video)>4:continue
        if video>=180 and abs(duration-video)>max(15,video*.10):continue
        if video and duration<video*.7:continue
        size=float(item.get('size') or 0)
        if not size:continue
        url='https://archive.org/details/'+identifier
        checksum=item.get('sha1','').lower()
        ready=bool(re.fullmatch('[0-9a-f]{40}',checksum) and size<=1024**3 and m['artist'])
        license_url=info.get('licenseurl','')
        if not isinstance(license_url,str) or not re.match(r'https?://creativecommons\.org/(?:licenses|publicdomain)/',license_url):license_url=''
        license_url=license_url.replace('http://','https://',1)
        rows.append(dict(title=m['title'],artist=artist,seconds=duration,track=str(item.get('track','')),
            album=item.get('album') or info.get('title',''),year=str(info.get('date',''))[:4],
            url=url,provider='Internet Archive',archive=url,flac=dict(source='Internet Archive',size=f'{size/1048576:.2f}',file=name,url=url,item=identifier,bytes=int(size),sha1=checksum,ready=ready,license=license_url)))
    return rows

def archive_search(fetch,key,m,albums=(),seen=None,notify=None):
    """Search by song, then inspect track lists on candidate album pages."""
    title,artist=clean(m['title']),clean(m['artist'])
    if len(title)<2 or (not artist and not m['duration']):return []
    if seen is None:seen=set()
    if albums:
        phrases=list(dict.fromkeys(clean(x) for x in albums if len(clean(x))>=3))[:4]
        if not phrases:return []
        expr=' OR '.join('title:"'+x+'"' for x in phrases)
        if artist:expr='('+expr+') AND (creator:"'+artist+'" OR description:"'+artist+'" OR description:"'+title+'")'
    elif artist:
        expr=f'(creator:"{artist}" AND (title:"{title}" OR description:"{title}")) OR (title:"{title}" AND title:"{artist}")'
    else:
        expr=f'title:"{title}"'
    query=f'mediatype:audio AND format:"Flac" AND ({expr})'
    args={'q':query,'fl[]':'identifier,title','rows':10,'output':'json'}
    docs=fetch('https://archive.org/advancedsearch.php?'+urlencode(args),timeout=8)['response']['docs']
    docs.sort(key=lambda x:(key(title) not in key(x.get('title')),key(artist) not in key(x.get('title'))))
    ids=list(dict.fromkeys(x['identifier'] for x in docs if x.get('identifier') and x['identifier'] not in seen))[:4]
    seen.update(ids)
    rows=[]
    with futures.ThreadPoolExecutor(4) as pool:
        checks=[pool.submit(archive_files,fetch,key,m,i) for i in ids]
        batches={}
        for job in futures.as_completed(checks):
            try:batches[job]=job.result()
            except (ValueError,TypeError,KeyError,AttributeError,OSError):continue
            if notify and batches[job]:notify(batches[job])
        for job in checks:rows.extend(batches.get(job,()))
    return rows

def shops(fetch,release):
    """Only follow MusicBrainz release IDs. Return purchase pages as leads, not confirmed files."""
    if not re.fullmatch(r'https://musicbrainz.org/release/[\da-f-]{36}',release):return {}
    rels=fetch(release.replace('/release/','/ws/2/release/')+'?inc=url-rels&fmt=json',timeout=5).get('relations',[])
    urls={}
    for r in rels:
        if r.get('ended') or r.get('type') not in ('purchase for download','download for free','bandcamp'):continue
        url=r.get('url',{}).get('resource','')
        p=urlsplit(url)
        if p.scheme!='https' or not p.hostname:continue
        for host,label in [('bandcamp.com','Bandcamp'),('qobuz.com','Qobuz'),('ototoy.jp','OTOTOY'),('7digital.com','7digital'),('mora.jp','mora')]:
            if p.hostname==host or p.hostname.endswith('.'+host):urls[label]=url
    return urls
