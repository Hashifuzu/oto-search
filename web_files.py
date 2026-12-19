"""Fetch static public pages and FLAC metadata without cookies, credentials or scripts."""
import hashlib,http.client,ipaddress,re,socket
from html.parser import HTMLParser
from urllib.parse import quote,unquote,urljoin,urlsplit
import downloads
from downloads import Invalid,Cancelled

SOURCE='Web'
LIMIT=65536

def valid_url(url):
    try:
        if not isinstance(url,str) or len(url)>2048 or re.search(r'[\x00-\x20\\\x7f]',url):return False
        u=urlsplit(url)
        host=u.hostname or ''
        return (u.scheme=='https' and u.netloc.lower()==host and len(host)<254
                and bool(re.fullmatch(r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}',host))
                and not host.endswith(('.local','.lan','.localhost','.home','.internal','.onion','.invalid','.test','.arpa'))
                and not re.search(r'(?i)\.(?:exe|bat|cmd|ps1|msi|dmg|apk|scr|js|lnk|vbs|torrent|rar|zip|7z)$',unquote(u.path))
                and not re.search(r'(?i)(?:token|signature|auth|password|sessionid|api_key|x-amz-credential)=',u.query))
    except ValueError:return False

def connect_public(host,timeout):
    # Resolve once and connect to a checked IPv4 address. HTTPS still verifies the original hostname.
    records=socket.getaddrinfo(host,443,socket.AF_INET,socket.SOCK_STREAM)
    ips=[ipaddress.ip_address(a[4][0]) for a in records]
    if not ips or any(not a.is_global or a.is_multicast or a.is_reserved for a in ips):
        raise Invalid('Alamat situs bukan alamat web publik.')
    return socket.create_connection((str(ips[0]),443),timeout)

class PublicHTTPS(http.client.HTTPSConnection):
    def connect(self):
        raw=connect_public(self.host,self.timeout)
        try:self.sock=self._context.wrap_socket(raw,server_hostname=self.host)
        except Exception:
            raw.close()
            raise

class PublicOpener:
    def open(self,request,timeout=9):
        url=request.full_url
        for _ in range(4):
            if not valid_url(url):raise Invalid('Tautan web tidak didukung.')
            u=urlsplit(url)
            path=quote((u.path or '/')+('?' +u.query if u.query else ''),safe="/:?&%+~!$'()*,-.=;_@")
            connection=PublicHTTPS(u.hostname,timeout=timeout,context=downloads.tls())
            headers={'User-Agent':'OtoSearch/1.6 (music search)','Accept-Encoding':'identity','Connection':'close'}
            if request.has_header('Range'):headers['Range']=request.get_header('Range')
            try:
                connection.request('GET',path,headers=headers)
                response=connection.getresponse()
                if response.status in (301,302,303,307,308):
                    location=response.getheader('Location')
                    response.close()
                    if not location:raise Invalid('Halaman pindah tanpa alamat baru.')
                    url=urljoin(url,location)
                    continue
                if response.status not in (200,206) or response.getheader('Content-Encoding','identity')!='identity':
                    response.close()
                    raise Invalid('Situs tidak menyediakan berkas publik.')
                response.final_url=url
                return response
            finally:
                # HTTPResponse keeps its own socket file alive until the caller closes it.
                connection.close()
        raise Invalid('Terlalu banyak pengalihan alamat.')

def is_flac(url):
    return unquote(urlsplit(url).path).lower().endswith('.flac')

class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links=[]
        self.anchor=None
        self.title=''
        self.heading=False
    def handle_starttag(self,tag,attrs):
        attr=dict(attrs)
        if tag=='title':self.heading=True
        if tag=='a':
            self.anchor=[attr.get('href') or '',(attr.get('download') or attr.get('title') or '')[:160]]
        if tag in ('audio','source') and attr.get('src'):
            self.links.append([attr['src'],attr.get('title') or ''])
    def handle_endtag(self,tag):
        if tag=='title':self.heading=False
        if tag=='a' and self.anchor is not None:
            self.links.append(self.anchor)
            self.anchor=None
    def handle_data(self,data):
        if self.heading:self.title=(self.title+data)[:300]
        if self.anchor:self.anchor[1]=(self.anchor[1]+data)[:300]

def tags(buf):
    # Only the Vorbis comment block is useful here. Skip pictures and large blocks.
    pos=4
    found={}
    while pos+4<=len(buf):
        block=buf[pos]
        size=int.from_bytes(buf[pos+1:pos+4],'big')
        pos+=4
        if pos+size>len(buf):break
        if block&127==4:
            data=buf[pos:pos+size]
            read=lambda i:int.from_bytes(data[i:i+4],'little')
            off=4+read(0)
            count=read(off)
            off+=4
            for _ in range(min(150,count)):
                length=read(off)
                off+=4
                if off+length>len(data):break
                k,_,v=data[off:off+length].decode('utf8','replace').partition('=')
                if k.upper() in ('TITLE','ARTIST','ALBUM','TRACKNUMBER') and v:
                    found.setdefault(k.upper(),v[:180])
                off+=length
            break
        if block&128:break
        pos+=size
    return found

def audio_info(r):
    if r.status==206:
        match=re.fullmatch(r'bytes 0-\d+/(\d+)',r.headers.get('Content-Range',''))
        if not match:return None
        size=int(match[1])
    else:size=int(r.headers.get('Content-Length','0'))
    if not 42<size<=downloads.MAX_BYTES:return None
    buf=r.read(LIMIT)
    info=downloads.streaminfo(buf[:42],0)
    if info['seconds']<15:return None
    return dict(info,signature=hashlib.sha256(buf[:42]).hexdigest(),bytes=size,tags=tags(buf))

def read(url,stop,audio=False):
    if stop.is_set():raise Cancelled
    headers={'Range':'bytes=0-65535'} if audio else {}
    with PublicOpener().open(downloads.Request(url,headers=headers),timeout=6) as r:
        ctype=r.headers.get_content_type()
        if audio or ctype in ('audio/flac','audio/x-flac','application/octet-stream'):
            return audio_info(r)
        if ctype not in ('text/html','application/xhtml+xml','text/plain'):return
        parser=Links()
        encoding=r.headers.get_content_charset() or 'utf8'
        data=r.read(1250000)
        if encoding.lower().replace('_','-') not in ('utf-8','utf8','iso-8859-1','windows-1252','cp932','shift-jis','euc-jp','gb18030','big5'):
            encoding='utf8'
        try:html=data.decode(encoding,'replace')
        except (LookupError,TypeError):html=data.decode('utf8','replace')
        parser.feed(html)
        links={}
        for href,label in parser.links[:2500]:
            if not href or href.startswith('#'):continue
            target=urljoin(r.final_url,href.strip().replace(' ','%20')).split('#')[0]
            if valid_url(target) and (is_flac(target) or re.search(r'(?i)\bFLAC\b',label)):
                if target!=url and target!=r.final_url:links.setdefault(target,label)
        return dict(title=parser.title.strip(),links=links)

def file_name(url):
    return re.sub(r'(?i)\.flac$','',unquote(urlsplit(url).path.split('/')[-1])).replace('_',' ')

def match_file(item,url,label,heading,info,m,songs,hints):
    import engine
    from ai_music import mentions,duration_ok
    if not info or not duration_ok(info['seconds'],m):return
    tags=info['tags']
    name=file_name(url)
    credit=tags.get('ARTIST','')
    artist=m.get('artist','')
    composer=artist and mentions(tags.get('ALBUM',''),artist) and mentions(name,artist)
    if artist and credit and engine.match(artist,credit)<.75 and not composer:return
    field=tags.get('TITLE') or re.sub(r'^\s*(?:\d+[-_.])?\d{1,3}[.\s_-]+','',name)
    text=' '.join([name,label,heading,item['name'],credit,tags.get('ALBUM','')])
    song=next((s for s in songs if engine.key(s)==engine.key(engine.strip_labels(field))
        or (not tags.get('TITLE') and mentions(name+' '+label,s))),None)
    if not song or len(engine.key(song))<2:return
    # Track titles present in the file take priority over text on a compilation page.
    if not tags.get('TITLE') and len(engine.key(song))<=4 and engine.key(field)!=engine.key(song):
        if not (m.get('duration') and abs(info['seconds']-m['duration'])<=4):return
    if any(engine.variant(part) not in ('',engine.variant(song)) for part in (field,name,label)):return
    if re.search(r'(?i)\b(?:preview|demo|sample|teaser|short ver|trailer)\b|試聴',field+' '+name+' '+label):return
    close=bool(m.get('duration') and abs(info['seconds']-m['duration'])<=5)
    contextual=any(mentions(text,h) for h in hints if len(engine.key(h))>=3)
    credited=bool(artist and mentions(text,artist))
    if not (close or contextual or credited):return
    if not tags.get('TITLE') and not close:
        if not (credited or contextual and engine.key(song)==engine.key(field)):return
        # Reject an ambiguous filename on pages offering several unrelated tracks.
        if not mentions(name,song) and not mentions(label,song):return
    reasons=['Judul cocok','Header FLAC terbaca']
    if close:reasons.append('Durasi cocok (±5 dtk)')
    if contextual:reasons.append('Album atau game cocok')
    if credited:reasons.append('Kredit pada album' if composer else 'Nama artis ditemukan')
    f={k:v for k,v in info.items() if k!='tags'}
    token=hashlib.sha256((url+f['signature']).encode()).hexdigest()
    f.update(source=SOURCE,url=item['url'],locator=url,ready=True,token=token,size=f"{f['bytes']/1048576:.2f}")
    t=dict(title=song,artist=credit or (artist if credited else 'Artis belum dikonfirmasi'),
           album=tags.get('ALBUM') or item['name'],track=tags.get('TRACKNUMBER',''),year='',
           seconds=f['seconds'],provider=item['source']+' · AI lokal',flac=f,version='FLAC dari web',
           why=reasons,score=58+16*int(close)+12*int(credited)+10*int(contextual),url=item['url'])
    t['links']=engine.links(m,dict(t,artist=credit or artist))
    return t

def inspect(item,stop,m,songs,hints):
    from ai_music import mentions
    url=item['url']
    page=read(url,stop)
    if not page:return None
    if 'signature' in page:return match_file(item,url,item['name'],'',page,m,songs,hints)
    files=page['links']
    def priority(x):
        title=file_name(x)
        return (any(mentions(title+' '+files[x],s) for s in songs),
                bool(re.search(r'(?i)original file|download flac|ダウンロード|元のファイル',files[x])),
                '/archive/' not in x and '/wiki/' not in x,is_flac(x))
    ranked=sorted(files,key=priority,reverse=True)
    for target in ranked[:2]:
        label=files[target]
        if len(files)>1 and not any(mentions(file_name(target)+' '+label,s) for s in songs):continue
        try:
            info=read(target,stop,True)
            track=match_file(item,target,label,page['title'],info,m,songs,hints)
            if track:return track
        except (Invalid,OSError,http.client.HTTPException,ValueError):continue
    return None
