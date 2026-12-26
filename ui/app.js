'use strict';
const $=id=>document.getElementById(id), svg=(tag,attrs={},txt)=>{const el=document.createElementNS('http://www.w3.org/2000/svg',tag);for (const [k,v] of Object.entries(attrs))el.setAttribute(k,v); if(txt!==undefined)el.textContent=txt;return el};
const api=async (path,params)=>{const r=await fetch('/api/'+path+(params?'?'+new URLSearchParams(params):''));const o=await r.json(); if(!r.ok)throw Error(o.error||'读写失败');return o};
const timeText=t=>{const n=Math.floor(Math.max(0,t)*10);return String(Math.floor(n/600)).padStart(2,'0')+':'+String(Math.floor(n/10)%60).padStart(2,'0')+'.'+n%10};
const midiName=n=>['C','C♯','D','D♯','E','F','F♯','G','G♯','A','A♯','B'][n%12]+(Math.floor(n/12)-1);
const logMsg=s=>$('playing-status').textContent=s;
let playlist=[], score=null, tracks=[], starts=[], total=0, playing=false, videoIndependent=false, videoPlayPending=false, previousSource='synth', interval=null, selected=0, original=null, originalURL=null, source='synth', userOffset=0, generation=0, intent=0, prevRow=-1, rows=[], cover=null, heldScoreTime=null;
const sourceMedia=()=>source==='original'?original:null;
const gain=()=>sourceMedia()?[sourceMedia()]:tracks;
const offset=()=>source==='original'?userOffset:0;
const mixer=createInstrumentMixer({getScore:()=>score,getTracks:()=>tracks,getSource:()=>source,onUpdate:()=>paintBars()});
const allMedia=()=>[...tracks,...[original].filter(Boolean)];
const now=()=>heldScoreTime??Math.min(total,Math.max(0,(gain()[0]?.currentTime||0)-offset()));
const isVideo=()=>original?.tagName==='VIDEO';
const timing=(i,tick)=>starts[i]+tick*60/(960*score.measures[i].bpm);
const locate=t=>{let i=0;while(i<starts.length-2&&starts[i+1]<=t)i++;return i};
function direct(t){
 heldScoreTime=null;
 for(const a of gain()){
   const target=t+offset(),duration=a.duration;
   const v=Math.min(Number.isFinite(duration)?duration:Infinity,Math.max(0,target));
   if(source!=='synth'&&target!==v)heldScoreTime=t;
   a.currentTime=v;
 }
 syncVideo(t,true);refreshVideoClock();
}
function coverage(){
 if(source==='synth')return [0,total];
 return [Math.max(0,-offset()),Math.min(total,(sourceMedia()?.duration??NaN)-offset())];
}
function refreshVideoClock(){
 if(!isVideo()||!Number.isFinite(original.duration)||original.duration<=0)return;
 const slider=$('video-position');
 if(!slider.matches(':active'))slider.value=String(original.currentTime);
 $('video-clock').textContent=timeText(original.currentTime)+' / '+timeText(original.duration);
}
function syncVideo(t,force=false){
 if(!isVideo()||source==='original'||videoIndependent||!Number.isFinite(original.duration))return;
 const video=original,target=t+userOffset, inside=target>=0&&target<video.duration;
 const cue=Math.max(0,Math.min(video.duration,target));
 if(force||(!video.seeking&&Math.abs(video.currentTime-cue)>.16))video.currentTime=cue;
 if(!playing||!inside){if(!video.paused)video.pause();return}
 if(video.paused&&!videoPlayPending){
   videoPlayPending=true;
   video.play().catch(()=>{}).finally(()=>{videoPlayPending=false});
 }
}
function stop(){intent++;playing=false;for(const a of allMedia())a.pause();$('play').textContent='播放';$('play').setAttribute('aria-pressed','false')}
function align(){
 const rate=Number($('speed').value);
 for(const a of allMedia()){a.playbackRate=rate;a.preservesPitch=true}
 if(original)original.muted=source!=='original';
 mixer.apply();
}
async function start(){
 if(!score)return;
 let t=now();
 const [from,to]=coverage();
 const left=interval?Math.max(from,starts[interval[0]]):from;
 const right=interval?Math.min(to,starts[interval[1]]):to;
 if(!Number.isFinite(right)||right-left<.02){logMsg('这段谱面和本地原声没有重合，请调整偏移或切回合成试听。');return}
 if(t<left||t>=right-.015)t=left;
 const token=++intent;
 direct(t);align();
 const batch=[...gain()];
 try{await Promise.all(batch.map(a=>a.play()));if(token!==intent)return;playing=true;syncVideo(t,true);$('play').textContent='暂停';$('play').setAttribute('aria-pressed','true')}
 catch(ex){if(token!==intent)return;stop();logMsg('播放失败：'+ex.message)}
}
function toggle(){playing||gain().some(a=>!a.paused)?stop():start()}
function seek(t){if(!score)return;const [from,to]=coverage();if(playing&&(t<from||t>=to))stop();direct(Math.max(0,Math.min(total,t)));drawCursor(false)}
function selectBar(i){selected=i;if(interval)setLoop(true,false);paintBars();seek(starts[i]);}
function setLoop(active,jump=true){
 const first=Math.max(0,Math.min(selected,starts.length-2)),count=Number($('loop-length').value);
 interval=active?[first,Math.min(starts.length-1,first+count)]:null;
 $('loop').setAttribute('aria-pressed',String(active));
 $('loop').textContent=interval?'循环 '+(interval[0]+1)+'–'+interval[1]+' 小节':count===2?'循环两小节':'循环 '+count+' 小节';
 if(active&&jump)seek(starts[interval[0]]);paintBars();
}
const div=(tag,label,cl)=>{const x=document.createElement(tag);if(label)x.textContent=label;if(cl)x.className=cl;return x};
function listing(){const f=$('search').value.trim().toLowerCase();const box=$('songs');box.replaceChildren();for(const s of playlist){if(![s.title,s.artist,s.id].join(' ').toLowerCase().includes(f))continue;const b=div('button',s.title,'song');b.type='button';b.setAttribute('aria-current',String(score?.id===s.id));b.append(div('small',s.artist+' · r'+s.revision));b.onclick=()=>openSong(s.id);box.append(b)}if(!box.children.length)box.append(div('small','没有匹配的曲目'))}
async function sync(){
 $('refresh').disabled=true;try{const d=await api('sync');playlist=d.songs;listing();$('sync-status').textContent=d.message}
 catch(ex){$('sync-status').textContent='同步失败：'+ex.message}
 finally{$('refresh').disabled=false}
}
async function openSong(id){
 const token=++generation;
 const status=$('open-status');status.textContent='正在打开曲谱…';
 try{
   if(preparing.has(id))await preparing.get(id);
   if(pending.has(id))await pending.get(id).catch(()=>{});
   const d=await api('open',{id});if(token!==generation)return;
   const next=d.score;const incoming=next.tracks.map(t=>new Audio('/api/audio?'+new URLSearchParams({key:d.key,track:t.id})));
   stop();heldScoreTime=null;score=next;tracks=incoming;source='synth';userOffset=(score.sourceOffsetMs||0)/1000;$('offset').value=String(userOffset);$('offset').disabled=true;interval=null;$('loop-length').value='2';videoIndependent=false;previousSource='synth';selected=0;prevRow=-1;
   if(original)original.pause();original?.remove();original=null;if(originalURL)URL.revokeObjectURL(originalURL);originalURL=null;$('original').value='';$('original').disabled=false;
   $('calibration').open=false;
   $('deck').scrollTop=0;document.querySelector('.tray').scrollTop=0;
   updateSources();updateVideoPanel();
   starts=[0];for(const b of score.measures)starts.push(starts.at(-1)+b.numerator*3840/b.denominator*60/(960*b.bpm));
   total=starts.at(-1); $('position').max=String(total); $('play').disabled=false; $('player').hidden=false;
   $('title').textContent=score.title; $('meta').textContent='r'+score.revision+' · '+score.measures.length+' 小节';
   $('preset').hidden=score.tracks.length<2;
   mixer.build();
   const labels={arranged:'另配',inferred:'推定',transcribed:'听写'};
   $('annotations').replaceChildren(...(score.annotations||[]).map(x=>div('li',labels[x.kind]+' · '+x.firstBar+'–'+x.lastBar+' 小节：'+x.text)));
   $('insights').hidden=!$('annotations').children.length;
   render();setLoop(false);align();listing();drawCursor(false);
   cancelAnimationFrame(resizing);window.scrollTo(0,0);
   if(matchMedia('(max-width:1120px)').matches)showLibrary(false);
   foldDeck(matchMedia('(max-width:860px)').matches);
   logMsg(d.message||'');
   if(d.media)attach(d.media);
   status.textContent='';
 }catch(ex){if(token===generation)status.textContent='打不开曲谱：'+ex.message}
}
function text(svgEl,x,y,label,cls){const el=svg('text',{x,y,class:cls},label);svgEl.append(el);return el}
function line(root,x1,y1,x2,y2,cls){const l=svg('line',{x1,y1,x2,y2,class:cls});root.append(l);return l}
// Keys mirror the v1 validator. An absent mark is deliberately not inferred.
const techniques={
 'dead':['×','闷音 / 死音','轻触弦消除音高，拨出短促的打击声'],
 'palm-mute':['P.M.','掌根制音','右手掌缘轻压琴桥附近的弦，保留音高'],
 'let-ring':['let ring','自然延响','让已拨的弦继续振动，不要提前制音'],
 tie:['延','延音线','同弦同品，弧线终点不重新拨弦'],
 slide:['sl.','滑音','按弦手指沿同一根弦滑至目标品位'],
 'hammer-on':['H','击弦','左手击向更高品位，右手不重复拨弦'],
 'pull-off':['P','勾弦','左手勾离琴弦，带出较低品位的音'],
 vibrato:['~~~','揉弦','反复轻微改变弦的张力，让音高波动'],
 harmonic:['N.H.','自然泛音','轻触泛音节点，拨响后松开触弦手指'],
 'artificial-harmonic':['A.H.','人工泛音','按住品位，在对应节点触弦并拨响'],
 bend:['↑full','推弦','向上推高音高；½ 为半音，full 为全音'],
 release:['↓full','回弦','将已推高的音回落指定幅度'],
 tap:['T','点弦','用拨弦手的手指敲击指板发音'],
 staccato:['•','断奏','发音后迅速止弦，让相邻音分离'],
 accent:['>','重音','比周围的音更有力地拨响'],
 tremolo:['///','震音','在该音时值内快速反复拨弦'],
 ghost:['g','弱音 / 幽灵音','轻奏括号内的音，区别于不重拨的延音落点']
};
for(const [symbol,name,tip] of Object.values(techniques)){
 const key=div('span',null,'tech-key');key.title=tip;
 key.append(div('strong',symbol),div('span',name));
 $('technique-legend').append(key);
}
const bendAmounts=['','½','full','1½','2','2½','3'];
const tabSpacing=16, barInset=26, barTail=12;
function describeEvent(e){
 const tips=[], marks=new Map();
 for(const n of e.notes){
   const keys=n.technique?[n.technique]:[];
   keys.push(...(n.articulations||[]));
   const names=[];
   for(const k of keys){
     let [symbol,name]=techniques[k];
     if(k==='bend'||k==='release'){
       const amount=n.bendSemitones??2;
       symbol=symbol[0]+bendAmounts[amount];name+=' '+amount+' 个半音';
     }
     if(k!=='dead')marks.set(k+symbol,{k,symbol});
     names.push(name);
   }
   if(n.to)names.push('至第 '+n.to.bar+' 小节 '+n.to.fret+' 品');
   if(!n.attack)names.push('不重新拨弦');
   tips.push(n.string+' 弦'+(keys.includes('dead')?'':' '+n.fret+' 品')+(names.length?' · '+names.join('、'):''));
 }
 return {tip:tips.join('；')||'休止',marks:[...marks.values()]};
}
function drawLink(g,n,from,to,y){
 if(to<=from)return;
 let link;
 if(n.technique==='slide'){
   const dy=n.fret<n.to.fret?4:-4;
   link=line(g,from,y+dy,to,y-dy,'tech-link slide');
 }else{
   const mid=(from+to)/2, lift=Math.min(13,(to-from)*.55);
   link=svg('path',{d:'M '+from+' '+(y-2)+' Q '+mid+' '+(y-2-lift)+' '+to+' '+(y-2),class:'tech-link '+n.technique});
   g.append(link);
 }
 link.setAttribute('data-technique',n.technique);
 link.setAttribute('fill','none');link.setAttribute('stroke','#91cabc');
 link.append(svg('title',{},techniques[n.technique][1]+' · '+n.string+' 弦 '+n.fret+' → '+n.to.fret+' 品'));
}
function makeRow(first,tabTracks){
 const count=Math.min(2,score.measures.length-first), pad=first===0?93:tabTracks.length>1?38:10;
 let width=(1000-pad-20)/count;
 // Shared columns for every part. Give fast ornaments enough room without
 // stretching an entire row to the scale of its shortest note.
 const grids=[];
 for(let j=0;j<count;j++){
   const i=first+j, m=score.measures[i], end=m.numerator*3840/m.denominator;
   const ticks=new Set([0,end]);
   for(const track of tabTracks)for(const e of track.events)if(e.bar===i+1)ticks.add(e.tick);
   const points=[...ticks].sort((a,b)=>a-b);
   width=Math.max(width,barInset+barTail+34*(points.length-1));
   grids.push(points);
 }
 const W=pad+width*count+20;
 function xAt(i,tick){
   const j=i-first, pts=grids[j], last=pts.length-1;
   let k=0;
   while(k<last-1&&pts[k+1]<tick)k++;
   const col=k+(tick-pts[k])/(pts[k+1]-pts[k]);
   const room=width-barInset-barTail;
   const step=Math.min(36,room/last);
   return pad+j*width+barInset+step*col+(room-step*last)*tick/pts[last];
 }
 let H=33;
 for(const track of tabTracks){
   const ends=[];
   track.columns=track.events.map(e=>{
     const x=xAt(e.bar-1,e.tick),{marks:allMarks,tip}=describeEvent(e);
     // Ties already have a curved link and a parenthesized destination.
     const marks=allMarks.filter(mark=>mark.k!=='tie');
     // Independent lanes prevent long labels, e.g. let ring, covering
     // neighbouring labels. Identical chord marks share a single glyph.
     for(const mark of marks){
       const half=mark.symbol.length*3.6+4;
       let lane=0;while(ends[lane]>x-half)lane++;
       mark.lane=lane;ends[lane]=x+half;
     }
     return {e,x,marks,tip};
   });
   track.start=H;
   track.top=H+10+ends.length*15;
   H=track.top+5*tabSpacing+45;
 }
 const el=div('div',null,'row'), root=svg('svg',{viewBox:'0 0 '+W+' '+H,role:'group','aria-label':'第 '+(first+1)+' 至 '+(first+count)+' 小节'});el.append(root);
 if(W>1000)root.style.minWidth=Math.ceil(W*.9)+'px';
 const bars=[], notesTriggers=[];
 for(let j=0;j<count;j++){
   const i=first+j,m=score.measures[i],x=pad+j*width;
   const bg=svg('rect',{x,y:27,width,height:H-30}); root.append(bg);
   bg.style.cursor='pointer';bg.addEventListener('click',()=>selectBar(i));bars.push({i,bg});
   line(root,x,33,x,H-5,'staff');
   const previous=score.measures[i-1];
   const labels=['#'+(i+1)];
   if(!previous||m.numerator!==previous.numerator||m.denominator!==previous.denominator){
     labels.push(m.numerator+'/'+m.denominator);
   }
   if(!previous||previous.bpm!==m.bpm)labels.push('\u2669 '+m.bpm);
   if(m.section)labels.push(m.section);
   text(root,x+8,19,labels.join('   '),'signature');
   const btn=svg('rect',{x,y:0,width,height:33,class:'column',tabindex:'0',role:'button','aria-label':'跳到第 '+(i+1)+' 小节'});
   btn.addEventListener('click',()=>selectBar(i));btn.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();selectBar(i)}});root.append(btn);
 }
 line(root,pad+width*count,33,pad+width*count,H-5,'staff');
 // The playhead must not obscure a fret or a dead-note cross when paused.
 const cursor=line(root,pad,27,pad,H-5,'cursor');cursor.setAttribute('visibility','hidden');
 tabTracks.forEach(({t,top,start,columns,incoming},index)=>{
   const g=svg('g',{'data-track':t.id});root.append(g);
   const fullName=t.name+(t.capo?' C'+t.capo:'');
   const multi=tabTracks.length>1;
   const trackLabel=(multi?String(index+1)+' · ':'')+fullName;
   g.append(svg('title',{},trackLabel));
   if(first===0){
     const shortName=trackLabel.length>10?trackLabel.slice(0,9)+'…':trackLabel;
     text(g,5,top-14,shortName,'track-name');
   }else if(multi){
     text(g,9,top+tabSpacing*2.5+4,String(index+1),'track-name');
   }
   for(let s=0;s<6;s++){
     const y=top+s*tabSpacing;
     line(g,pad,y,pad+width*count,y,'staff');
     if(first===0)text(g,39,y+3,midiName(t.tuning[s]),'hint');
   }
   const buckets=new Map(), links=svg('g');g.append(links);
   const stringY=n=>top+(n.string-1)*tabSpacing;
   const endpoint=n=>xAt(n.to.bar-1,n.to.tick)-(n.to.fret>=10?17:13);
   for(const n of incoming)drawLink(links,n,pad+2,endpoint(n),stringY(n));
   for(const {e,x,marks,tip} of columns){
     const i=e.bar-1,y=top+5*tabSpacing+12,stemX=x+4;
     if(e.notes.length){
       for(const {k,symbol,lane} of marks){
         const mark=text(g,x,top-15-lane*15,symbol,'marker tech-symbol');
         mark.setAttribute('data-technique',k);mark.setAttribute('text-anchor','middle');
         mark.setAttribute('aria-label',techniques[k][1]+' · '+tip);
       }
       for(const v of e.notes){
         const ny=stringY(v),dead=v.articulations?.includes('dead'),ghost=v.articulations?.includes('ghost');
         const label=dead?'×':!v.attack||ghost?'('+v.fret+')':String(v.fret);
         const f=text(g,x,ny+5,label,'fret'+(v.attack?'':' noattack')+(dead?' dead':'')+(ghost?' ghost':''));
         f.setAttribute('text-anchor','middle');
         if(dead)f.setAttribute('data-technique','dead');
         if(v.to){
           const end=v.to.bar<=first+count?endpoint(v):W-20;
           drawLink(links,v,x+label.length*4+3,end,ny);
         }
       }
       if(e.value>1)line(g,stemX,y,stemX,y+22,'stem');
       if(e.value<=2)g.append(svg('ellipse',{cx:stemX-3,cy:y+3,rx:4.3,ry:2.6,class:'symbol'}));
       const flags=Math.max(0,Math.log2(e.value)-2);
       if(flags){const k=i+'/'+(e.beam||'solo'+e.tick);if(!buckets.has(k))buckets.set(k,[]);buckets.get(k).push({x:stemX,y:y+22,flags})}
     }else{
       if(e.value<=2){const ry=e.value===1?y+5:y+8;g.append(svg('path',{d:'M'+(x-6)+' '+ry+' h12 v4 h-12 z',class:'symbol'}));}
       else if(e.value===4)g.append(svg('path',{d:'M'+(x-2)+' '+(y+1)+' l5 6 l-5 4 l5 5 c-7 -1 -5 5 -1 4',class:'symbol'}));
       else {
         const flags=Math.log2(e.value)-2;
         for(let f=0;f<flags;f++){
           const yy=y+4+f*4;g.append(svg('path',{d:'M'+(x-5)+' '+yy+' q3 5 8 0 l-5 '+(13-f*2),class:'symbol'}));
         }
       }
     }
     for(let d=0;d<e.dots;d++)g.append(svg('circle',{cx:x+11+d*5,cy:y+8,r:1.5,fill:'#cad4cf'}));
     notesTriggers.push({i,x,top,start,e,tip});
   }
   for(const group of buckets.values()){
     for(let i=0;i<group.length;i++){
       const a=group[i],b=group[i+1],p=group[i-1];
       if(b)line(g,a.x,a.y,b.x,b.y,'beam');else if(!p)line(g,a.x,a.y,a.x+8,a.y-6,'beam');
       for(let z=2;z<=a.flags;z++){
         if(b?.flags>=z)line(g,a.x,a.y-(z-1)*5,b.x,b.y-(z-1)*5,'beam');
         else if(!(p?.flags>=z))line(g,a.x,a.y-(z-1)*5,a.x+(b?8:-8),a.y-(z-1)*5,'beam');
       }
     }
   }
 });
 for(const n of notesTriggers){
   const hit=svg('rect',{x:n.x-18,y:n.start,width:36,height:n.top-n.start+5*tabSpacing+39,class:'column',role:'button','aria-label':'定位第 '+(n.i+1)+' 小节的音符：'+n.tip});
   hit.append(svg('title',{},n.tip));
   hit.addEventListener('click',()=>{
     selected=n.i;
     if(interval)setLoop(true,false);
     else paintBars();
     seek(timing(n.i,n.e.tick));
   });
   root.append(hit);
 }
 return {el,root,cursor,bars,first,count,xAt};
}
function render(){
 const box=$('notation');box.replaceChildren();
 const groups=Array.from({length:Math.ceil(score.measures.length/2)},()=>[]);
 for(const t of score.tracks){
   if(t.notation==='audio')continue;
   const byRow=groups.map(group=>{const row={t,events:[],incoming:[]};group.push(row);return row});
   for(const e of t.events){
     const row=Math.floor((e.bar-1)/2);
     byRow[row].events.push(e);
     for(const n of e.notes)if(n.to){
       const dest=Math.floor((n.to.bar-1)/2);
       if(row!==dest)byRow[dest].incoming.push(n);
     }
   }
 }
 rows=groups.map((tracks,i)=>makeRow(i*2,tracks));
 box.append(...rows.map(r=>r.el));paintBars();
}
function paintBars(){
 for(const r of rows){
   for(const b of r.bars)b.bg.setAttribute('class',interval&&b.i>=interval[0]&&b.i<interval[1]?'loopzone':b.i===selected?'selected-bar':'');
   for(const g of r.root.querySelectorAll('[data-track]'))g.classList.toggle('muted',source==='synth'&&!mixer.isOn(g.dataset.track));
 }
}
function drawCursor(scroll){
 if(!score)return;
 const t=now(), i=locate(t), ri=Math.floor(i/2), r=rows[ri];
 if(prevRow>=0&&prevRow!==ri)rows[prevRow]?.cursor.setAttribute('visibility','hidden');
 if(r){
   const frac=Math.max(0,Math.min(1,(t-starts[i])/(starts[i+1]-starts[i])));
   const m=score.measures[i],x=r.xAt(i,frac*m.numerator*3840/m.denominator);
   r.cursor.setAttribute('x1',x);r.cursor.setAttribute('x2',x);r.cursor.setAttribute('visibility','visible');
   if(r.el.scrollWidth>r.el.clientWidth){
     const actual=x*r.root.clientWidth/r.root.viewBox.baseVal.width;
     const left=actual-r.el.scrollLeft;
     if(left<20||left>r.el.clientWidth-30)r.el.scrollLeft=Math.max(0,actual-r.el.clientWidth*.3);
   }
   if(scroll&&ri!==prevRow){
     const bounds=r.el.getBoundingClientRect();
     if(bounds.top<0||bounds.bottom>window.innerHeight){
       const behavior=window.matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth';
       r.el.scrollIntoView({block:'start',behavior});
     }
   }
   prevRow=ri;
 }
 if(!$('position').matches(':active'))$('position').value=String(t);
 $('current-bar').textContent='第 '+(i+1)+' / '+score.measures.length+' 小节';
 $('clock').textContent=timeText(t)+' / '+timeText(total);
}
function frame(){
 if(score&&playing){
   const a=gain()[0],t=now();
   const [from,to]=coverage(), end=interval?Math.min(starts[interval[1]],to):to;
   if(interval&&(a.ended||t>=end-.012)){
     const left=Math.max(starts[interval[0]],from);
     if(end-left<.02){stop();logMsg('当前循环小节超出视频或原声范围。')}
     else if(a.ended){direct(left);start()}else direct(left);
   }else if(a.ended||t>=end-.009){stop();direct(Math.min(t,total))}
   else if(source==='synth'){for(const b of tracks.slice(1)){if(Math.abs(a.currentTime-b.currentTime)>.05)b.currentTime=a.currentTime;}}
   syncVideo(now());refreshVideoClock();drawCursor(true);
 }
 requestAnimationFrame(frame);
}
function updateSources(){
 const ready=original&&Number.isFinite(original.duration)&&original.duration>0;
 $('calibration').hidden=!ready;
 $('video-controls').hidden=!isVideo();
 $('compare').disabled=!ready;
 $('attach-label').textContent=original?'更换原声':'视频 / 音频';
 $('compare').textContent=source==='original'?'切到合成':'使用原声';
 $('compare').setAttribute('aria-pressed',String(source==='original'));
}
function updateVideoPanel(){
 const visible=isVideo(),ready=visible&&Number.isFinite(original.duration)&&original.duration>0;
 $('media-preview').hidden=!visible;

 $('video-mode').textContent=videoIndependent?'校准中 · 独立预览':source==='original'?'已同步 · 视频原声':'已同步 · 视频静音';
 $('video-help').textContent=videoIndependent
   ?'点谱面定位一拍，再拖视频找到同一拍，然后确认对齐。'
   :'点小节或音符跳到视频对应位置；拖视频进度也会移动谱面。';
 $('video-position').disabled=!ready;
 if(ready)$('video-position').max=String(original.duration);
 for(const id of ['video-earlier','video-later','video-reset','video-align'])$(id).disabled=!ready;
 $('video-align').textContent=videoIndependent?'确认对齐':'校准视频对齐';
 refreshVideoClock();
}
function setSource(next){
 if(next===source||!score)return;
 const t=now(),active=playing;
 if(next!=='synth'){
   const media=original,shift=userOffset;
   if(!media||!Number.isFinite(media.duration)||media.duration<=0){logMsg('这个声音来源还没准备好。');updateSources();return}
   if(!(Math.max(0,-shift)<Math.min(total,media.duration-shift))){
     logMsg('这个文件与谱面没有重合，请先调整偏移。');updateSources();return;
   }
 }
 stop();source=next;direct(t);align();updateSources();updateVideoPanel();mixer.refresh();paintBars();
 drawCursor(false);if(active)start();
}
// Serialize local writes per song, including a calibration made during import.
const pending=new Map(), preparing=new Map();
function writeLocal(id,action,params,body){
 const job=(pending.get(id)||Promise.resolve()).catch(()=>{}).then(async()=>{
   const response=await fetch('/api/'+action+'?'+new URLSearchParams({id,...params}),{
     method:'POST',headers:{'Content-Type':'application/octet-stream'},body
   });
   const data=await response.json();
   if(!response.ok)throw Error(data.error||'写入失败');
   return data;
 });
 pending.set(id,job);
 const done=()=>{if(pending.get(id)===job)pending.delete(id)};
 job.then(done,done);
 return job;
}
window.addEventListener('beforeunload',e=>{
 if(pending.size||preparing.size){e.preventDefault();e.returnValue=''}
});
$('original').onchange=e=>{
 const file=e.target.files[0];if(!file||!score)return;
 e.target.value='';
 const video=file.type.startsWith('video/')||/\.(mp4|m4v|webm|mov|mkv)$/i.test(file.name);
 if(file.size>8*1024**3){logMsg('原声文件不能超过 8 GiB。');return}
 // Check that the replacement decodes before switching off the old video.
 const id=score.id, token=generation, probe=document.createElement(video?'video':'audio');
 const url=URL.createObjectURL(file);
 const ready=new Promise(resolve=>{
   probe.onloadedmetadata=()=>resolve(Number.isFinite(probe.duration)&&probe.duration>0);
   probe.onerror=()=>resolve(false);
   probe.preload='metadata';probe.src=url;
 });
 preparing.set(id,ready);
 ready.then(ok=>{
   probe.removeAttribute('src');probe.load();
   if(preparing.get(id)!==ready){URL.revokeObjectURL(url);return}
   preparing.delete(id);
   if(!ok){
     URL.revokeObjectURL(url);
     if(score.id===id)logMsg('无法读取，原有文件已保留。推荐 MP4 或 WebM。');
     return;
   }
   const job=writeLocal(id,'media',{ext:file.name.split('.').pop().toLowerCase()},file);
   if(score.id===id&&generation===token)attach({url,kind:video?'video':'audio'},file);
   else URL.revokeObjectURL(url);
   job.then(()=>{if(originalURL===url)logMsg('已保存，下次打开自动载入。')},
     err=>{if(originalURL===url)logMsg('仅本次播放，保存失败：'+err.message)});
 });
};
function attach(saved,file){
 const video=saved.kind==='video';
 if(source==='original')setSource('synth');
 original?.pause();original?.remove();if(originalURL)URL.revokeObjectURL(originalURL);
 originalURL=file?saved.url:null;
 userOffset=saved.offset??(score.sourceOffsetMs||0)/1000;
 $('offset').value=String(userOffset);
 const media=document.createElement(video?'video':'audio');original=media;media.preload='metadata';media.playsInline=true;
 videoIndependent=false;
 $('media-screen').replaceChildren(media);$('offset').disabled=true;
 updateSources();updateVideoPanel();
 logMsg(file?'正在保存到本机曲目文件夹…':'正在读取原声…');
 media.addEventListener('loadedmetadata',()=>{
   if(original!==media)return;
   $('offset').disabled=false;updateSources();
   if(video)setSource('original');
   updateVideoPanel();
   if(!file)logMsg('');
 },{once:true});
 for(const event of ['seeked','timeupdate','loadeddata'])media.addEventListener(event,()=>{
   if(original!==media)return;
   refreshVideoClock();if(source==='original'&&!playing)drawCursor(false);
 });
 media.addEventListener('error',()=>{
   if(original!==media)return;
   if(source==='original')setSource('synth');
   logMsg(video?'无法播放这个视频。建议换 MP4（H.264/AAC）或 WebM；合成试听不受影响。':'无法读取本地原声；重新选择文件即可，合成试听不受影响。');
   $('offset').disabled=true;original=null;media.remove();
   URL.revokeObjectURL(originalURL);originalURL=null;updateSources();updateVideoPanel();
 });
 media.src=saved.url;
};
function applyOffset(v){
 const t=now();
 if(!Number.isFinite(v)||Math.abs(v)>3600){$('offset').value=String(userOffset);return false}
 const media=original;
 if(media)writeLocal(score.id,'offset',{seconds:v.toFixed(3)}).catch(err=>{
   if(original===media)logMsg('校准未保存：'+err.message);
 });
 userOffset=Math.round(v*1000)/1000;$('offset').value=String(userOffset);
 if(source==='original'){
   const [from,to]=coverage();if(t<from||t>=to){stop();logMsg('当前谱点在原声范围外；点其他小节或调整偏移。')}
   direct(t);drawCursor(false);
 }else syncVideo(t,true);
 return true;
}
$('compare').onclick=()=>{videoIndependent=false;setSource(source==='original'?'synth':'original')};
$('offset').onchange=e=>applyOffset(Number(e.target.value));
$('video-position').oninput=e=>{
 if(!isVideo())return;
 const t=Number(e.target.value);
 if(videoIndependent)original.currentTime=t;
 else seek(Math.min(total,Math.max(0,t-userOffset)));
 refreshVideoClock();
};
$('video-earlier').onclick=()=>applyOffset(userOffset-.1);
$('video-later').onclick=()=>applyOffset(userOffset+.1);
$('video-reset').onclick=()=>applyOffset((score.sourceOffsetMs||0)/1000);
$('video-align').onclick=()=>{
 if(!isVideo())return;
 if(!videoIndependent){
   previousSource=source;stop();videoIndependent=true;
   if(source==='original')setSource('synth');
   updateVideoPanel();return;
 }
 const target=original.currentTime-now();
 if(!applyOffset(target))return;
 videoIndependent=false;
 if(previousSource!==source)setSource(previousSource);
 syncVideo(now(),true);updateVideoPanel();logMsg('已对齐这个谱点。');
};
$('play').onclick=toggle;$('speed').onchange=align;
$('loop').onclick=()=>setLoop(!interval);$('loop-length').onchange=()=>setLoop(Boolean(interval));$('position').oninput=e=>seek(Number(e.target.value));
$('import-file').onchange=async e=>{
 const f=e.target.files[0];if(!f)return;
 try{
  if(f.size>64*1024*1024)throw Error('练习包大小超限');
  const r=await fetch('/api/import',{method:'POST',headers:{'Content-Type':'application/octet-stream'},body:f});
  const x=await r.json();if(!r.ok)throw Error(x.error);
  playlist=x.songs;$('search').value='';listing();await openSong(x.id);
 }catch(ex){$('sync-status').textContent='导入失败，未替换原曲库：'+ex.message}
 finally{e.target.value=''}
};
$('search').oninput=listing;$('refresh').onclick=sync;
window.addEventListener('keydown',e=>{
 if(!score||/^(INPUT|SELECT|TEXTAREA|BUTTON|SUMMARY)$/.test(e.target.tagName)||e.target.isContentEditable||e.repeat||e.altKey||e.ctrlKey||e.metaKey)return;
 if(e.code==='Space'){e.preventDefault();toggle()}
 if(['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key)){
   e.preventDefault();const i=Math.floor(locate(now())/2)*2+(e.key==='ArrowLeft'||e.key==='ArrowUp'?-2:2);
   selectBar(Math.max(0,Math.min(Math.floor((score.measures.length-1)/2)*2,i)));
 }
});
// Keep the visible line in place while the score grows or shrinks.
let resizing=0;
function preserveRow(){
 cancelAnimationFrame(resizing);
 if(!rows.length||scrollY<50)return;
 const row=rows.find(r=>r.el.getBoundingClientRect().bottom>innerHeight*.3);
 if(!row)return;
 const bounds=row.el.getBoundingClientRect(),ratio=(innerHeight*.3-bounds.top)/bounds.height;
 const end=performance.now()+250;
 function adjust(){
   if(!row.el.isConnected)return;
   const box=row.el.getBoundingClientRect();
   scrollBy(0,box.top+ratio*box.height-innerHeight*.3);
   if(performance.now()<end)resizing=requestAnimationFrame(adjust);
 }
 resizing=requestAnimationFrame(adjust);
}
function showLibrary(open){
 preserveRow();
 document.body.classList.toggle('closed',!open);
 $('library').inert=!open;
 const btn=$('library-toggle');
 btn.setAttribute('aria-expanded',String(open));
 btn.title=open?'收起曲库':'展开曲库';
 btn.setAttribute('aria-label',btn.title);
}
function foldDeck(fold){
 preserveRow();
 $('deck').classList.toggle('folded',fold);
 const btn=$('fold');
 btn.textContent=fold?'展开':'收起';
 btn.title=btn.textContent+'控制面板';
 btn.setAttribute('aria-label',btn.title);
 btn.setAttribute('aria-expanded',String(!fold));
}
$('fold').onclick=()=>foldDeck(!$('deck').classList.contains('folded'));
$('library-toggle').onclick=()=>showLibrary(document.body.classList.contains('closed'));
const narrow=matchMedia('(max-width:860px)');
narrow.addEventListener('change',()=>foldDeck(narrow.matches));
matchMedia('(max-width:1120px)').addEventListener('change',e=>showLibrary(!e.matches||!score));
requestAnimationFrame(frame);
(async()=>{try{const d=await api('list');playlist=d.songs;listing();$('sync-status').textContent=d.mode==='demo'?'内置原创示例 · 正在同步':'本机曲库 · 正在同步';await sync()}catch(ex){$('sync-status').textContent=ex.message}})();
