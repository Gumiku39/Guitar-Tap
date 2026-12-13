import copy, io, json, hashlib, os, subprocess, sys, tempfile, threading, urllib.request, unittest, zipfile
from pathlib import Path
P=Path(__file__).resolve().parents[1];sys.path.insert(0,str(P))
from guitartap import Library, ROOT, verify_index, verify_pack
class Remote:
    def __init__(self):
        self.ref='1'*40;self.net=True;self.fail=False;self.index_bad=False;self.calls=[]
        self.b='bridge'; self.revision=1;self.pulse=False;self.special=None
        self.demo=json.loads((ROOT/'library/index.json').read_bytes())
    def before(self,k,v):
        p=f'library/songs/{k}/{v}.guitartap'
        b=(ROOT/p).read_bytes();entry=next(x for x in self.demo['songs'] if x['id']==k).copy()
        entry.update(revision=v,path=p,bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
        return entry
    def advance(self):
        self.ref='2'*40;self.revision=2;self.pulse=True
    def __call__(self,url,limit):
        self.calls.append(url)
        if not self.net:raise OSError('测试断网')
        if url.endswith('/commits/main'): return json.dumps({'sha':self.ref}).encode()
        assert '/'+self.ref+'/' in url
        if url.endswith('/index.json'):
            if self.index_bad:return b'{"schemaVersion":9,"songs":[]}'
            songs=[self.before('bridge',self.revision)]
            if self.pulse:songs.append(self.before('pulse',1))
            if self.special:songs[0].update(bytes=len(self.special),sha256=hashlib.sha256(self.special).hexdigest())
            return json.dumps({'schemaVersion':1,'songs':songs}).encode()
        if self.fail:raise OSError('测试下载中断')
        if self.special:return self.special
        return (ROOT/('library/songs/'+url.split('/library/songs/')[1])).read_bytes()
class Check(unittest.TestCase):
    def test_revision_restart_offline_and_recovery(self):
        with tempfile.TemporaryDirectory() as d:
            remote=Remote();lib=Library(d,remote)
            self.assertEqual(['bridge'],[x['id'] for x in lib.sync()['songs']]); self.assertEqual(1,lib.open('bridge')['score']['revision'])
            remote.advance()
            self.assertEqual(['bridge','pulse'],[x['id'] for x in lib.sync()['songs']])
            remote.fail=True
            old=lib.open('bridge');self.assertEqual(1,old['score']['revision']);self.assertIn('缓存',old['message'])
            with self.assertRaisesRegex(ValueError,'未缓存'):lib.open('pulse')
            remote.fail=False
            self.assertEqual(2,lib.open('bridge')['score']['revision']);self.assertEqual(1,lib.open('pulse')['score']['revision'])
            self.assertTrue((Path(d)/'songs/bridge/1.guitartap').exists())
            remote.net=False
            reboot=Library(d,remote)
            self.assertEqual('cache',reboot.sync()['mode'])
            self.assertEqual(2,reboot.open('bridge')['score']['revision']);self.assertEqual(1,reboot.open('pulse')['score']['revision'])
            remote.net=True;remote.index_bad=True
            self.assertEqual('cache',reboot.sync()['mode']); self.assertEqual(2,len(reboot.state['index']['songs']))
    def test_untrusted_file_and_version(self):
        a=(P/'library/songs/bridge/2.guitartap').read_bytes()
        with self.assertRaisesRegex(ValueError,'不是'):verify_pack(b'practice in plain text')
        with zipfile.ZipFile(io.BytesIO(a)) as source:
            content={i:source.read(i) for i in source.namelist()}
        m=json.loads(content['score.json']);m['schemaVersion']=999
        content['score.json']=json.dumps(m).encode()
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w') as z:
            for n,v in content.items():z.writestr(n,v)
        with self.assertRaisesRegex(ValueError,'不支持'):verify_pack(b.getvalue())
        remote=Remote()
        with tempfile.TemporaryDirectory() as d:
            lib=Library(d,remote);lib.sync(); remote.special=b'<!doctype html>not a score';lib.sync()
            with self.assertRaisesRegex(ValueError,'不是'):lib.open('bridge')
            remote.special=b.getvalue();lib.sync()
            with self.assertRaisesRegex(ValueError,'不支持'):lib.open('bridge')
            remote.special=None;lib.sync()
            good=lib.open('bridge')
            self.assertTrue(lib.audio(good['key'],'lead').startswith(b'RIFF'))
            remote.advance();lib.sync()
            remote.special=b'not correct'
            fallback=lib.open('bridge')
            self.assertIn('SHA-256',fallback['message'])
            self.assertEqual(1,fallback['score']['revision'])
if __name__=='__main__':unittest.main(verbosity=2)
