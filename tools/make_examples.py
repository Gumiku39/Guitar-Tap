"""Generate the original bundled exercises; bundled audio is synthesized, never a recording."""
import array, importlib.util, io, json, math, sys, wave, zipfile, hashlib
from pathlib import Path
P=Path(__file__).resolve().parents[1];sys.path.insert(0,str(P))
from guitartap import verify_pack, verify_index, DURATIONS
from tools.make_technique_demo import make as make_technique_demo
tuning=[64,59,55,50,45,40]
def bpm_time(b,t):return t*60/(b['bpm']*960)
def build(id,title,revision,two):
    bars=[{'number':i+1,'numerator':6 if i<2 else 4,'denominator':8 if i<2 else 4,'bpm':75 if i<2 else 90,**({'section':('引子' if i==0 else '变拍练习')} if i in (0,2) else {})} for i in range(4)]
    score=dict(schemaVersion=1,ppq=960,id=id,title=title,artist='GuitarTap 原创示例',revision=revision,sourceOffsetMs=0,measures=bars,tracks=[],annotations=[dict(firstBar=1,lastBar=4,kind='arranged',text='原创练习，所有声部为合成试听。'+('第 1 到 2 小节练跨小节滑音。' if two else '第 3 小节换拍。'))])
    for part in range(2 if two else 1):
        tid=['lead','low'][part]; track=dict(id=tid,name=['高音吉他','低音吉他'][part],tuning=tuning,capo=0,audio=f'audio/{tid}.wav',events=[]);score['tracks'].append(track)
        def note(f,s=None,**kw):return dict(string=(2 if not part else 5) if s is None else s,fret=f,attack=True)|kw
        for b,slots in enumerate((
            [(8,1,0),(8,0,3),(16,0,5),(8,0,None),(8,0,3),(8,0,5)],
            [(8,0,7),(8,0,5),(8,0,3),(8,0,2),(8,0,3),(8,0,None)],
            [(4,0,3),(4,0,0),(4,0,5),(4,0,7)],
            [(4,0,7),(4,0,5),(2,0,3)]),start=1):
            at=0
            for j,(value,dots,fret) in enumerate(slots):
                if part and b==1 and j<3: fret=None
                if not two and fret is not None: fret=(fret+3)%10
                notes=[] if fret is None else [note(fret+((revision-1) if b>=3 and j==0 and not part else 0))]
                if part and b==3 and j==0:notes.append(note(2,4))
                if two and not part and (b,j)==(1,5):notes=[note(5,technique='slide',to=dict(bar=2,tick=0,fret=7))]
                if two and not part and (b,j)==(2,0):notes=[note(7,attack=False)]
                if two and not part and (b,j)==(3,3):notes=[note(7,technique='tie',to=dict(bar=4,tick=0,fret=7))]
                if two and not part and (b,j)==(4,0):notes=[note(7,attack=False)]
                dur=DURATIONS[str(value)+str(dots)]
                track['events'].append(dict(bar=b,tick=at,duration=dur,value=value,dots=dots,notes=notes,**({'beam':f'{b}-{j//3}'} if value>=8 else {})))
                at+=dur
    starts=[0.0]
    for b in bars:starts.append(starts[-1]+bpm_time(b,b['numerator']*(3840//b['denominator'])))
    def time(bar,t):return starts[bar-1]+bpm_time(bars[bar-1],t)
    def render(t):
        sr=22050; data=[0.0]*round(starts[-1]*sr); base={ (e['bar'],e['tick']):e['duration'] for e in t['events'] }
        for e in t['events']:
            for n in e['notes']:
                if not n['attack']:continue
                start=time(e['bar'],e['tick']);end=time(e['bar'],e['tick']+e['duration'])
                to=n.get('to'); arrival=end; dest=n['fret']
                if to:
                    arrival=time(to['bar'],to['tick']);dest=to['fret']
                    end=time(to['bar'],to['tick']+base[to['bar'],to['tick']])
                phase=0
                for i in range(round(start*sr),min(len(data),round(end*sr))):
                    sec=i/sr; pos=min(1,max(0,(sec-max(start,arrival-0.16))/0.16))
                    midi=tuning[n['string']-1]+n['fret']+(dest-n['fret'])*pos
                    phase+=math.tau*440*2**((midi-69)/12)/sr
                    env=min(1,max(0,(sec-start)/.007),max(0,(end-sec)/.035))*math.exp(-1.7*(sec-start))
                    data[i] += (math.sin(phase)+.25*math.sin(phase*2)+.09*math.sin(phase*3))*.19*env
        b=io.BytesIO()
        samples=array.array('h',(round(min(1,max(-1,v))*32767) for v in data))
        if sys.byteorder!='little':samples.byteswap()
        with wave.open(b,'wb') as w:w.setparams((1,2,sr,0,'NONE',''));w.writeframes(samples.tobytes())
        return b.getvalue()
    output=io.BytesIO()
    with zipfile.ZipFile(output,'w',compression=zipfile.ZIP_DEFLATED) as z:
        def put(path,data):
            z.writestr(zipfile.ZipInfo(path,(2026,1,1,0,0,0)),data,compress_type=zipfile.ZIP_DEFLATED)
        put('score.json',json.dumps(score,ensure_ascii=False).encode())
        for t in score['tracks']:put(t['audio'],render(t))
    blob=output.getvalue();p=f'library/songs/{id}/{revision}.guitartap'
    meta=dict(id=id,title=title,artist=score['artist'],revision=revision,path=p,sha256=hashlib.sha256(blob).hexdigest(),bytes=len(blob))
    verify_pack(blob,meta);path=P/p;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(blob);return meta

if __name__=='__main__':
    build('bridge','跨小节练习',1,True)
    songs=[build('bridge','跨小节练习',2,True),build('pulse','单轨节奏练习',1,False)]
    technique_blob=make_technique_demo()
    technique=verify_pack(technique_blob)
    technique_path='library/songs/technique-practice/1.guitartap'
    dest=P/technique_path
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_bytes(technique_blob)
    songs.append({k:technique[k] for k in ('id','title','artist','revision')} |
                 dict(path=technique_path,sha256=hashlib.sha256(technique_blob).hexdigest(),bytes=len(technique_blob)))
    ix=verify_index(dict(schemaVersion=1,songs=songs))
    (P/'library/index.json').write_text(json.dumps(ix,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
