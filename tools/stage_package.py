"""Validate a finished .guitartap and stage it in the local library tree. Never pushes."""
import argparse, hashlib, json, sys
from pathlib import Path
P=Path(__file__).resolve().parents[1];sys.path.insert(0,str(P))
from guitartap import atomic, verify_pack, verify_index
p=argparse.ArgumentParser();p.add_argument('package',type=Path);opt=p.parse_args()
blob=opt.package.read_bytes()
m=verify_pack(blob)
k,v=m['id'],m['revision']
ip=P/'library/index.json'
ix=verify_index(json.loads(ip.read_bytes())) if ip.exists() else dict(schemaVersion=1,songs=[])
prev=next((s for s in ix['songs'] if s['id']==k),None)
relative=f'library/songs/{k}/{v}.guitartap'
target=P/relative
if prev and prev['revision']>=v:
    p.error('修订号必须比当前版本大；不要覆盖历史版本')
if target.exists() and target.read_bytes()!=blob:p.error('该修订号已有不同的包')
entry={field:m[field] for field in ('id','title','artist','revision')}
entry.update(path=relative,bytes=len(blob),sha256=hashlib.sha256(blob).hexdigest())
ix['songs']=[entry if s['id']==k else s for s in ix['songs']] if prev else ix['songs']+[entry]
verify_index(ix);verify_pack(blob,entry)
atomic(target,blob);atomic(ip,(json.dumps(ix,ensure_ascii=False,indent=2)+'\n').encode())
print('已验证并更新本地曲库：',relative,'和 library/index.json。两项请在同一次提交发布。')
