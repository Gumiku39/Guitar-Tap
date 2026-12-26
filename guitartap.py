"""Local GuitarTap player: no dependencies, no accounts, binds only to loopback."""
import argparse, hashlib, io, json, mimetypes, os, re, subprocess, tempfile, threading, urllib.request, webbrowser, zipfile, wave, zlib, lzma
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from contextlib import suppress
from uuid import uuid4

ROOT=Path(__file__).resolve().parent
REPO='Gumiku39/Guitar-Tap'
MAX=64*1024*1024
MAX_TRACKS=8
ID=re.compile(r'[a-z0-9][a-z0-9-]{0,63}\Z')
SHA=re.compile(r'[a-f0-9]{64}\Z')
REF=re.compile(r'[a-f0-9]{40}\Z')
DURATIONS={str(d)+str(dots): 3840//d*(2**(dots+1)-1)//(2**dots) for d in (1,2,4,8,16,32,64) for dots in range(3)}
LABELS={'transcribed','inferred','arranged'}
LINKS=('slide','tie','hammer-on','pull-off')
ARTICULATIONS=('dead','palm-mute','let-ring','vibrato','harmonic','artificial-harmonic',
               'bend','release','tap','staccato','accent','tremolo','ghost')
def need(ok,msg):
    if not ok: raise ValueError(msg)
def integer(n,lo,hi):
    return type(n) is int and lo<=n<=hi
def string(s,n=180):
    return isinstance(s,str) and bool(s.strip()) and len(s)<=n
def ident(s):
    return isinstance(s,str) and bool(ID.fullmatch(s))
def jdata(b):
    return json.loads(b.decode('utf-8'))
def verify_index(x):
    need(isinstance(x,dict) and integer(x.get('schemaVersion'),1,1), '不支持的曲库索引版本')
    songs=x.get('songs')
    need(isinstance(songs,list) and len(songs)<=5000,'曲库列表无效')
    ids=set()
    for s in songs:
        need(isinstance(s,dict),'曲库条目无效')
        k,v=s.get('id'),s.get('revision')
        need(ident(k) and k not in ids and integer(v,1,999999),'曲目 ID 或修订号无效')
        ids.add(k)
        need(string(s.get('title')) and string(s.get('artist')),'曲名或艺人无效')
        need(s.get('path')==f'library/songs/{k}/{v}.guitartap','练习包路径无效')
        need(integer(s.get('bytes'),1,MAX) and isinstance(s.get('sha256'),str) and SHA.fullmatch(s['sha256']),'练习包校验信息无效')
    return x
def verify_score(m):
    need(isinstance(m,dict) and integer(m.get('schemaVersion'),1,1),'不支持的练习包版本')
    need(ident(m.get('id')) and integer(m.get('revision'),1,999999) and string(m.get('title')) and string(m.get('artist')),'曲目资料无效')
    need(m.get('ppq')==960 and integer(m.get('sourceOffsetMs',0),-3600000,3600000),'时间基准无效')
    bars=m.get('measures')
    need(isinstance(bars,list) and 1<=len(bars)<=512,'小节数量无效')
    lengths=[]; starts=[]; seconds=0
    for i,b in enumerate(bars):
        need(isinstance(b,dict) and b.get('number')==i+1 and integer(b.get('numerator'),1,16) and b.get('denominator') in (1,2,4,8,16,32) and integer(b.get('bpm'),20,400),'小节号、拍号或速度无效')
        need('section' not in b or string(b['section'],60),'段落无效')
        ticks=b['numerator']*3840//b['denominator']
        starts.append(seconds)
        seconds+=ticks*60/(960*b['bpm'])
        lengths.append(ticks)
    need(seconds<=1800,'曲目长于 30 分钟')
    tracks=m.get('tracks'); track_ids=set()
    need(isinstance(tracks,list) and 1<=len(tracks)<=MAX_TRACKS,'最多支持八轨')
    for t in tracks:
        need(isinstance(t,dict) and ident(t.get('id')) and t['id'] not in track_ids and string(t.get('name')),'声部无效或重复')
        track_ids.add(t['id'])
        kind=t.get('notation','tab')
        need(kind in ('tab','audio'),'不支持的声部类型')
        need(t.get('audio')==f"audio/{t['id']}.wav",'试听路径无效')
        if kind=='audio':
            need(all(k not in t for k in ('tuning','capo','events')),'纯伴奏轨不应包含谱面字段')
            continue
        need(isinstance(t.get('tuning'),list) and len(t['tuning'])==6 and all(integer(x,20,95) for x in t['tuning']) and integer(t.get('capo'),0,24),'调弦或变调夹无效')
        ev=t.get('events')
        need(isinstance(ev,list) and 1<=len(ev)<=24000,'音符数据无效')
        offsets=[0]*len(bars); link=[]
        for e in ev:
            need(isinstance(e,dict) and integer(e.get('bar'),1,len(bars)),'音符小节号无效')
            i=e['bar']-1; at=e.get('tick'); dur=e.get('duration'); kind=e.get('value'); dots=e.get('dots',0)
            need(integer(kind,1,64) and integer(dots,0,2) and integer(dur,1,lengths[i]) and DURATIONS.get(str(kind)+str(dots))==dur and integer(at,0,lengths[i]-1) and at==offsets[i] and at+dur<=lengths[i],'音符时值超出、重叠或未用休止填齐')
            offsets[i]+=dur
            ns=e.get('notes'); used=set()
            need(isinstance(ns,list) and len(ns)<=6,'音符列无效')
            need('beam' not in e or (kind>=8 and string(e['beam'],24)),'符杠组无效')
            for n in ns:
                need(isinstance(n,dict) and integer(n.get('string'),1,6) and n['string'] not in used and integer(n.get('fret'),0,36) and type(n.get('attack')) is bool,'弦号、品位或拨弦状态无效')
                used.add(n['string'])
                techniques=n.get('articulations',[])
                need(isinstance(techniques,list) and len(techniques)<=len(ARTICULATIONS)
                     and all(a in ARTICULATIONS for a in techniques)
                     and len(set(techniques))==len(techniques),'演奏标记须为不重复的已知技巧列表')
                if 'bendSemitones' in n:
                    need(('bend' in techniques or 'release' in techniques)
                         and integer(n['bendSemitones'],1,6),'推弦或回弦幅度须为 1–6 个半音')
                technique=n.get('technique')
                need('technique' not in n or technique in LINKS,'未识别的演奏技巧')
                # v1 slide/tie labels may lack an endpoint; never infer one.
                if technique in ('hammer-on','pull-off'):
                    need('to' in n,'击弦或勾弦须指定落点')
                if 'to' in n:
                    to=n['to']
                    need(technique in LINKS and isinstance(to,dict)
                         and integer(to.get('bar'),e['bar'],len(bars))
                         and integer(to.get('tick'),0,lengths[to['bar']-1]-1)
                         and integer(to.get('fret'),0,36)
                         and (to['bar'],to['tick'])>(e['bar'],at),'技巧落点无效')
                    need(technique!='tie' or to['fret']==n['fret'],'延音须同弦同品')
                    if technique in ('hammer-on','pull-off'):
                        need(to.get('string',n['string'])==n['string'],'击弦或勾弦须在同弦上')
                        need(to['fret']>n['fret'] if technique=='hammer-on' else to['fret']<n['fret'],
                             '击弦须升品，勾弦须降品')
                    link.append((to['bar'],to['tick'],n['string'],to['fret']))
        need(offsets==lengths,'每轨每小节必须以音符或休止填满')
        notes={(e['bar'],e['tick'],n['string'],n['fret']):n for e in ev for n in e['notes']}
        need(all(k in notes and not notes[k]['attack'] for k in link),'连线须指向同弦指定品位且不重新拨弦的落点')
    need(any(t.get('notation','tab')=='tab' for t in tracks),'至少需要一轨六线谱')
    tags=m.get('annotations',[])
    need(isinstance(tags,list) and len(tags)<=512,'段落注释无效')
    for n in tags:
        need(isinstance(n,dict) and integer(n.get('firstBar'),1,len(bars)) and integer(n.get('lastBar'),n['firstBar'],len(bars)) and n.get('kind') in LABELS and string(n.get('text'),600),'段落注释无效')
    return seconds
def verify_pack(b,s=None):
    if s:
        need(len(b)==s['bytes'] and hashlib.sha256(b).hexdigest()==s['sha256'],'练习包大小或 SHA-256 不符')
    need(0<len(b)<=MAX and b.startswith(b'PK\x03\x04'),'不是 .guitartap 数据包')
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        infos=z.infolist()
        need(2<=len(infos)<=MAX_TRACKS+1 and sum(i.file_size for i in infos)<=MAX and len({i.filename for i in infos})==len(infos),'练习包数量或解压体积无效')
        need(all(i.filename=='score.json' or re.fullmatch(r'audio/[a-z0-9][a-z0-9-]{0,63}\.wav',i.filename) for i in infos),'包内含不允许的资源路径或文件')
        need(z.getinfo('score.json').file_size<=4*1024*1024,'谱面数据过大')
        m=jdata(z.read('score.json')); duration=verify_score(m)
        need(not s or all(s[k]==m[k] for k in ('id','revision','title','artist')),'包与索引曲目不一致')
        need(set(z.namelist())==({'score.json'}|{t['audio'] for t in m['tracks']}),'试听资源缺失或多余')
        for t in m['tracks']:
            with wave.open(io.BytesIO(z.read(t['audio']))) as w:
                need(w.getnchannels() in (1,2) and w.getsampwidth()==2 and 8000<=w.getframerate()<=48000 and abs(w.getnframes()/w.getframerate()-duration)<0.08,'试听必须是与谱同起止的 16-bit PCM WAV')
                need(len(w.readframes(w.getnframes()))==w.getnframes()*w.getnchannels()*2,'试听数据不完整')
    return m

def atomic(path,b):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f:f.write(b)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def download(url,limit):
    req=urllib.request.Request(url,headers={'User-Agent':'GuitarTap/1.0','Accept':'*/*'})
    with urllib.request.urlopen(req,timeout=10) as f:
        b=f.read(limit+1); need(len(b)<=limit,'下载大小超限'); return b

def main_revision(advertisement):
    """Read the public Git HTTPS ref advertisement, not the GitHub REST API."""
    prefix=b'001e# service=git-upload-pack\n0000'
    need(advertisement.startswith(prefix),'Git 曲库仓库响应无效')
    offset=len(prefix)
    ref=None
    while offset+4<=len(advertisement):
        size=advertisement[offset:offset+4]
        need(re.fullmatch(rb'[0-9a-fA-F]{4}',size),'Git 曲库仓库响应无效')
        size=int(size,16)
        if size==0:
            need(offset+4==len(advertisement) and ref is not None,'曲库 main 分支不可用')
            return ref
        end=offset+size
        need(size>=4 and end<=len(advertisement),'Git 曲库仓库响应不完整')
        match=re.fullmatch(rb'([a-f0-9]{40}) refs/heads/main\n',advertisement[offset+4:end])
        if match:
            need(ref is None,'Git 曲库仓库响应无效')
            ref=match[1].decode('ascii')
        offset=end
    raise ValueError('Git 曲库仓库响应不完整')

MAX_MEDIA = 8 * 1024**3
VIDEO_TYPES = {'mp4':'video/mp4', 'webm':'video/webm', 'm4v':'video/mp4',
               'mov':'video/quicktime', 'mkv':'video/x-matroska'}
MEDIA_TYPES = {**VIDEO_TYPES, 'mp3':'audio/mpeg', 'm4a':'audio/mp4', 'aac':'audio/aac',
               'ogg':'audio/ogg', 'opus':'audio/ogg', 'wav':'audio/wav', 'flac':'audio/flac',
               'oga':'audio/ogg', 'weba':'audio/webm'}

def byte_range(header, size):
    if not header:
        return 0, size
    match = re.fullmatch(r'bytes=([0-9]{0,20})-([0-9]{0,20})', header)
    if not match or not any(match.groups()):
        return None
    start = int(match[1]) if match[1] else max(0, size - int(match[2]))
    stop = min(size, int(match[2]) + 1) if match[1] and match[2] else size
    if start < stop:
        return start, stop

class Library:
    def __init__(self,path, read=download, folder=ROOT):
        self.path=Path(path);self.read=read;self.lock=threading.RLock(); self.sync_lock=threading.Lock(); self.active={}
        self.demo=verify_index(jdata((ROOT/'library/index.json').read_bytes()))
        self.bundled={(s['id'],s['revision'],s['sha256']):s['path'] for s in self.demo['songs']}
        self.state={'ref':None,'index':self.demo}
        self.local={'schemaVersion':1,'songs':[]}
        self.folder=Path(folder);self.folder_entries={};self.folder_ignored=0
        try:
            self.local=verify_index(jdata((self.path/'local.json').read_bytes()))
        except (OSError,ValueError,KeyError,TypeError):pass
        try:
            d=jdata((self.path/'index.json').read_bytes())
            if REF.fullmatch(d.get('ref') or ''):
                verify_index(d['index']);self.state=d
        except (OSError,ValueError,KeyError,TypeError):pass
        self.scan_folder()
    def read_folder_pack(self,path):
        need(not path.is_symlink() and path.is_file(),'同目录谱包不是普通文件')
        with path.open('rb') as stream:
            b=stream.read(MAX+1)
        need(len(b)<=MAX,'同目录谱包过大')
        return b
    def scan_folder(self):
        candidates={};ignored=0
        try:
            files=sorted((p for p in self.folder.iterdir() if p.suffix.lower()=='.guitartap'),
                         key=lambda p:(p.name.casefold(),p.name))
        except OSError:
            files=[]
        for path in files[:128]:
            try:
                b=self.read_folder_pack(path);m=verify_pack(b)
                k,v=m['id'],m['revision']
                entry={field:m[field] for field in ('id','revision','title','artist')}
                entry.update(path=f'library/songs/{k}/{v}.guitartap',bytes=len(b),
                             sha256=hashlib.sha256(b).hexdigest())
                previous=candidates.get(k)
                if previous and previous[0]['revision']==v and previous[0]['sha256']!=entry['sha256']:
                    ignored+=1
                if previous is None or previous[0]['revision']<v:
                    candidates[k]=(entry,path)
            except (OSError,ValueError,KeyError,TypeError,RuntimeError,zipfile.BadZipFile,wave.Error,EOFError,zlib.error,lzma.LZMAError):
                ignored+=1
        with self.lock:
            self.folder_entries=candidates;self.folder_ignored=ignored+max(0,len(files)-128)
    def folder_note(self):
        note=f'；同目录读取 {len(self.folder_entries)} 首' if self.folder_entries else ''
        if self.folder_ignored:note+=f'；跳过 {self.folder_ignored} 个同目录文件'
        return note
    def songs(self):
        with self.lock:
            merged={s['id']:s for s in self.state['index']['songs']}
            for s,_ in self.folder_entries.values():
                if s['id'] not in merged or s['revision']>=merged[s['id']]['revision']:
                    merged[s['id']]=s
            for s in self.local['songs']:
                if s['id'] not in merged or s['revision']>=merged[s['id']]['revision']:
                    merged[s['id']]=s
            return list(merged.values())
    def song_folder(self, k):
        need(ident(k), '曲目 ID 无效')
        songs = self.path / 'songs'
        disk = songs / k
        # Also reject Windows junctions and reserved device names.
        need(not re.fullmatch('con|prn|aux|nul|com[0-9]|lpt[0-9]', k) and not disk.is_symlink() and
             disk.resolve().parent == songs.resolve() and songs.resolve().parent == self.path.resolve(),
             '曲目目录无效')
        return disk

    def media_info(self, k):
        disk = self.song_folder(k)
        meta = disk / 'media.json'
        if not meta.is_file() or meta.is_symlink():
            return None
        try:
            info = jdata(meta.read_bytes())
            ext = info['ext']
            token = info['token']
            if ext not in MEDIA_TYPES or not re.fullmatch('[a-f0-9]{32}', token):
                return None
            path = disk / f'source-{token}.{ext}'
            if path.is_symlink() or not path.is_file() or not integer(info['size'],1,MAX_MEDIA) or path.stat().st_size != info['size']:
                return None
            offset = info.get('offset')
            if offset is not None and (type(offset) not in (float,int) or not -3600 <= offset <= 3600):
                return None
            return info
        except (OSError, ValueError, TypeError, KeyError):
            return None

    def media_description(self, k):
        with self.lock:
            info = self.media_info(k)
            if info:
                return dict(url=f"/api/media?id={k}&v={info['token']}",
                            kind='video' if info['ext'] in VIDEO_TYPES else 'audio',
                            offset=info.get('offset'))

    def save_media(self, k, ext, stream, size):
        disk = self.song_folder(k)
        need(ext in MEDIA_TYPES, '请选择支持的视频或音频格式')
        need(0 < size <= MAX_MEDIA, '原声文件须大于零且不超过 8 GiB')
        need(any(s['id'] == k for s in self.songs()), '找不到该曲目')
        disk.mkdir(parents=True, exist_ok=True)
        token = uuid4().hex
        path = disk / f'source-{token}.{ext}'
        # Publish the pointer only after the entire upload has reached disk.
        # A second selection can replace a video while the first one is playing.
        published = False
        out = path.open('xb')
        try:
            with out:
                left = size
                while left:
                    chunk = stream.read(min(left, 1024*1024))
                    need(chunk, '原声文件传输中断')
                    out.write(chunk)
                    left -= len(chunk)
                out.flush()
                os.fsync(out.fileno())
            with self.lock:
                # A video association must survive moving the loose package.
                # Promote only the verified sidecar, never a conflicting revision.
                if k in self.folder_entries:
                    entry = self.folder_entries[k][0]
                    if entry in self.songs() and entry not in self.local['songs']:
                        cached = disk / (str(entry['revision']) + '.guitartap')
                        data = cached.read_bytes()
                        need(hashlib.sha256(data).hexdigest() == entry['sha256'], '曲谱缓存不匹配，请重新导入曲谱')
                        self.import_local(data)
                old = self.media_info(k)
                info = dict(token=token, ext=ext, size=size, offset=None)
                atomic(disk/'media.json', json.dumps(info).encode())
                published = True
                if old:
                    with suppress(OSError):
                        (disk / f"source-{old['token']}.{old['ext']}").unlink()
                return self.media_description(k)
        finally:
            if not published:
                path.unlink(missing_ok=True)

    def save_offset(self, k, seconds):
        need(-3600 <= seconds <= 3600, '偏移须在一小时以内')
        with self.lock:
            info = self.media_info(k)
            need(info, '曲目尚未保存原声')
            info['offset'] = round(seconds, 3)
            atomic(self.song_folder(k)/'media.json', json.dumps(info).encode())
            return self.media_description(k)

    def open_media(self, k, version):
        with self.lock:
            info = self.media_info(k)
            need(info and (not version or version == info['token']), '原声文件已移走或更换')
            path = self.song_folder(k) / f"source-{info['token']}.{info['ext']}"
            return path.open('rb'), MEDIA_TYPES[info['ext']]

    def import_local(self,b):
        with self.lock:
            m=verify_pack(b)
            k,v=m['id'],m['revision']
            old=next((s for s in self.songs() if s['id']==k),None)
            digest=hashlib.sha256(b).hexdigest()
            need(not old or v>old['revision'] or (v==old['revision'] and old['sha256']==digest),'同名曲目已有这个或更高修订，更新请增加修订号')
            disk=self.song_folder(k)
            target=disk/(str(v)+'.guitartap')
            need(not target.exists() or hashlib.sha256(target.read_bytes()).hexdigest()==digest,'本机已有不同内容的同一修订')
            entry={field:m[field] for field in ('id','revision','title','artist')}
            entry.update(path=f'library/songs/{k}/{v}.guitartap',bytes=len(b),sha256=digest)
            ix=verify_index(dict(schemaVersion=1,songs=[s for s in self.local['songs'] if s['id']!=k]+[entry]))
            atomic(target,b)
            atomic(target.with_suffix('.verified.json'),json.dumps(entry,ensure_ascii=False).encode())
            atomic(self.path/'local.json',json.dumps(ix,ensure_ascii=False).encode())
            self.local=ix
            return {'id':k,'songs':self.songs()}
    def sync(self):
        with self.sync_lock:
            self.scan_folder()
            try:
                ref=main_revision(self.read(f'https://github.com/{REPO}.git/info/refs?service=git-upload-pack',1024*1024))
                ix=verify_index(jdata(self.read(f'https://raw.githubusercontent.com/{REPO}/{ref}/library/index.json',2*1024*1024)))
                next_state={'ref':ref,'index':ix}
                with self.lock:
                    atomic(self.path/'index.json',json.dumps(next_state,ensure_ascii=False).encode())
                    self.state=next_state
                    return {'songs':self.songs(),'mode':'online','message':'曲库已同步'+self.folder_note()}
            except Exception as ex:
                with self.lock:
                    return {'songs':self.songs(),'mode':'cache' if self.state['ref'] else 'demo','message':'同步失败，已保留原曲库：'+str(ex)+self.folder_note()}
    def open(self,k):
        need(ident(k),'曲目 ID 无效')
        with self.lock:
            st=self.state
            s=next((x for x in self.songs() if x['id']==k),None)
            need(s is not None,'找不到该曲目')
            disk=self.song_folder(k)
            rev=s['revision']; name=disk/(str(rev)+'.guitartap'); warning=''
            bundled=self.bundled.get((k,rev,s['sha256']))
            folder=self.folder_entries.get(k)
            sidecar=folder[1] if folder and folder[0]==s else None
            try:
                if sidecar and sidecar.is_file():
                    b=self.read_folder_pack(sidecar);m=verify_pack(b,s)
                elif bundled:
                    b=(ROOT/bundled).read_bytes();m=verify_pack(b,s)
                elif name.exists():
                    b=name.read_bytes();m=verify_pack(b,s)
                elif sidecar and s not in st['index']['songs']:
                    raise ValueError('同目录文件已移走，请点「刷新」')
                elif not st['ref']:
                    b=(ROOT/s['path']).read_bytes();m=verify_pack(b,s)
                else:
                    b=self.read(f'https://raw.githubusercontent.com/{REPO}/{st["ref"]}/{s["path"]}',s['bytes'])
                    m=verify_pack(b,s); atomic(name,b)
            except Exception as ex:
                candidates=sorted((p for p in disk.glob('*.guitartap') if p.stem.isdecimal()),key=lambda p:int(p.stem),reverse=True)
                for p in candidates:
                    if p==name:continue
                    try:
                        b=p.read_bytes()
                        meta=jdata(p.with_suffix('.verified.json').read_bytes())
                        m=verify_pack(b,meta); need(m['id']==k and m['revision']==int(p.stem),'缓存曲目无效')
                    except Exception:continue
                    warning=f'新版打开失败，已用缓存修订 r{m["revision"]}：{ex}';break
                else: raise ValueError(f'曲目未缓存或包无效：{ex}') from ex
            if not warning:
                try:
                    if bundled or sidecar:
                        need(not name.exists() or hashlib.sha256(name.read_bytes()).hexdigest()==s['sha256'],
                             '本机已有不同内容的同一修订，已保留原文件')
                        if not name.exists():
                            atomic(name,b)
                    atomic(name.with_suffix('.verified.json'),json.dumps(s,ensure_ascii=False).encode())
                except (OSError,ValueError) as ex:
                    warning=f'可继续播放，缓存保存失败：{ex}'
            key=f"{k}/{m['revision']}/{hashlib.sha256(b).hexdigest()[:16]}"
            self.active={**dict(list(self.active.items())[-1:]),key:b}
            return {'score':m,'key':key,'message':warning,'media':self.media_description(k)}
    def audio(self,key,track):
        with self.lock:
            need(key in self.active and ident(track),'试听不存在')
            with zipfile.ZipFile(io.BytesIO(self.active[key])) as z:return z.read(f'audio/{track}.wav')

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def send_body(self,data,kind,code=200,ranges=False):
        size = len(data) if isinstance(data,bytes) else os.fstat(data.fileno()).st_size
        rng = self.headers.get('Range') if ranges else None
        span = byte_range(rng, size)
        if span is None:
            self.send_response(416)
            self.send_header('Content-Range',f'bytes */{size}')
            self.end_headers()
            return
        start,stop = span
        self.send_response(206 if rng else code)
        self.send_header('Content-Type',kind)
        self.send_header('Content-Length',str(stop-start))
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'self'; media-src 'self' blob:; style-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'")
        if ranges:self.send_header('Accept-Ranges','bytes')
        if rng:self.send_header('Content-Range',f'bytes {start}-{stop-1}/{size}')
        self.end_headers()
        if isinstance(data,bytes):
            self.wfile.write(data[start:stop])
            return
        data.seek(start)
        left = stop-start
        while left:
            chunk = data.read(min(left, 256*1024))
            if not chunk:break
            self.wfile.write(chunk)
            left -= len(chunk)
    def send_json(self,obj,status=200):
        self.send_body(json.dumps(obj,ensure_ascii=False).encode(),'application/json; charset=utf-8',status)
    def origin(self):
        addr=self.server.server_address
        return f'{addr[0]}:{addr[1]}'
    def do_POST(self):
        try:
            origin=self.origin()
            need(self.headers.get('Host')==origin and self.headers.get('Origin')=='http://'+origin,'不是本机播放窗口发起的请求')
            u=urlsplit(self.path)
            q=parse_qs(u.query)
            song=q.get('id',[''])[0]
            if u.path=='/api/offset':
                return self.send_json(self.server.library.save_offset(song,float(q.get('seconds',[''])[0])))
            need(self.headers.get('Content-Type')=='application/octet-stream','不支持该导入方式')
            if u.path=='/api/media':
                size=int(self.headers.get('Content-Length',0))
                return self.send_json(self.server.library.save_media(song,q.get('ext',[''])[0].lower(),self.rfile,size))
            need(u.path=='/api/import','不支持该导入方式')
            size=int(self.headers.get('Content-Length',0)); need(0<size<=MAX,'练习包大小超限')
            return self.send_json(self.server.library.import_local(self.rfile.read(size)))
        except (ConnectionError,BrokenPipeError):pass
        except Exception as ex:self.send_json({'error':str(ex)},400)
    def do_GET(self):
        try:
            addr=self.server.server_address
            need(self.headers.get('Host')==f'{addr[0]}:{addr[1]}','请求来源无效')
            need(self.headers.get('Sec-Fetch-Site') not in ('cross-site','same-site'),'跨站请求已拒绝')
            u=urlsplit(self.path); q=parse_qs(u.query);l=self.server.library
            if u.path=='/api/list': return self.send_json({'songs':l.songs(),'mode':'cache' if l.state['ref'] else 'demo'})
            if u.path=='/api/sync': return self.send_json(l.sync())
            if u.path=='/api/open': return self.send_json(l.open(q.get('id',[''])[0]))
            if u.path=='/api/media':
                stream,kind = l.open_media(q.get('id',[''])[0], q.get('v',[''])[0])
                with stream:
                    return self.send_body(stream,kind,ranges=True)
            if u.path=='/api/audio': return self.send_body(l.audio(q.get('key',[''])[0],q.get('track',[''])[0]),'audio/wav',ranges=True)
            files={'/':'index.html','/app.js':'app.js','/mixer.js':'mixer.js','/style.css':'style.css'}
            if u.path in files:
                p=ROOT/'ui'/files[u.path]; return self.send_body(p.read_bytes(),mimetypes.guess_type(p.name)[0]+'; charset=utf-8')
            return self.send_json({'error':'不存在'},404)
        except (ConnectionError, BrokenPipeError): pass
        except Exception as ex:self.send_json({'error':str(ex)},400)

def launch(url):
    if os.name=='nt':
        dirs=[os.environ.get(x,'') for x in ('ProgramFiles(x86)','ProgramFiles','LOCALAPPDATA')]
        for d in dirs:
            if not d:continue
            for n in ('Microsoft/Edge/Application/msedge.exe','Google/Chrome/Application/chrome.exe'):
                p=Path(d)/n
                if p.exists():
                    subprocess.Popen([str(p),f'--app={url}']);return
    webbrowser.open(url)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=0);p.add_argument('--no-browser',action='store_true');p.add_argument('--cache',type=Path,default=Path(os.environ.get('LOCALAPPDATA',Path.home()))/'GuitarTap');args=p.parse_args()
    server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler);server.library=Library(args.cache)
    url=f'http://127.0.0.1:{server.server_port}/';print(url,flush=True)
    if not args.no_browser:launch(url)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
