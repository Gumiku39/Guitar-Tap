import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from guitartap import Handler, Library, MAX_MEDIA, ROOT


class LocalRequest:
    def __init__(self, data):
        self.input = io.BytesIO(data)
        self.output = io.BytesIO()

    def makefile(self, *args):
        return self.input

    def sendall(self, data):
        self.output.write(data)


class MediaTests(unittest.TestCase):
    def setUp(self):
        target = tempfile.TemporaryDirectory()
        self.addCleanup(target.cleanup)
        self.cache = Path(target.name)
        self.library = Library(self.cache)
        self.folder = self.cache / 'songs' / 'bridge'

    def request(self, method, path, data=b'', headers=None):
        origin = '127.0.0.1:5000'
        fields = {'Host':origin, 'Origin':'http://'+origin, 'Content-Length':str(len(data)),
                  'Content-Type':'application/octet-stream', **(headers or {})}
        lines = [f'{method} {path} HTTP/1.1', *(f'{k}: {v}' for k,v in fields.items()), '', '']
        wire = LocalRequest('\r\n'.join(lines).encode() + data)
        server = SimpleNamespace(server_address=('127.0.0.1',5000),library=self.library)
        Handler(wire, ('127.0.0.1', 5010), server)
        header, body = wire.output.getvalue().split(b'\r\n\r\n',1)
        return int(header.split()[1]), header, body

    def test_reopen_and_seek(self):
        self.assertIsNone(self.library.open('bridge')['media'])
        self.assertEqual((self.folder/'2.guitartap').read_bytes(),
                         (ROOT/'library/songs/bridge/2.guitartap').read_bytes())
        raw = bytes(range(256)) * 5000
        code, _, result = self.request('POST','/api/media?id=bridge&ext=MP4',raw)
        self.assertEqual(code,200)
        video = json.loads(result)
        self.assertEqual(video['kind'],'video')
        self.assertIsNone(video['offset'])
        self.assertEqual(self.request('POST','/api/offset?id=bridge&seconds=-0.175')[0],200)
        self.library = Library(self.cache)
        self.assertEqual(self.library.open('bridge')['media'],dict(video,offset=-0.175))
        self.assertIsNone(self.library.open('pulse')['media'])
        for value,expected in [('bytes=100-109',raw[100:110]),('bytes=1279999-',raw[-1:]),
                               ('bytes=-17',raw[-17:]),('bytes=0-',raw)]:
            code,header,part = self.request('GET',video['url'],headers={'Range':value})
            self.assertEqual(code,206)
            self.assertIn(b'Content-Type: video/mp4',header)
            self.assertIn(b'Content-Range: bytes ',header)
            self.assertEqual(part,expected)
        for value in ('bytes=-0','bytes=99999999-','bytes=10-2','bytes=0-1,2-5'):
            self.assertEqual(self.request('GET',video['url'],headers={'Range':value})[0],416)

    def test_failed_replacement_preserves_original(self):
        video = self.library.save_media('bridge','webm',io.BytesIO(b'old'),3)
        with self.assertRaises(ValueError):
            self.library.save_media('bridge','mp4',io.BytesIO(b'cut'),6)
        self.assertEqual(self.request('GET',video['url'])[2],b'old')
        audio = self.library.save_media('bridge','wav',io.BytesIO(b'new'),3)
        self.assertEqual(audio['kind'],'audio')
        self.assertEqual(self.request('GET',audio['url'])[2],b'new')
        self.assertEqual(self.request('GET',video['url'])[0],400)
        self.assertEqual(len(list(self.folder.glob('source-*'))),1)

    def test_security_and_limits(self):
        for song,ext,size in [('bridge','../../a',1),('bridge','html',1),('bridge','mp4',0),
                              ('bridge','webm',MAX_MEDIA+1),('missing','wav',1),('../','mp4',1)]:
            with self.assertRaises(ValueError):
                self.library.save_media(song,ext,io.BytesIO(b'x'),size)
        url = '/api/media?id=bridge&ext=mp4'
        self.assertEqual(self.request('POST',url,b'x',{'Origin':'https://example.org'})[0],400)
        self.assertEqual(self.request('GET',url,headers={'Sec-Fetch-Site':'cross-site'})[0],400)
        self.assertFalse(self.folder.exists())
        self.folder.mkdir(parents=True)
        meta = self.folder/'media.json'
        meta.write_text(json.dumps(dict(token='../../test',ext='mp4',size=1)))
        self.assertIsNone(self.library.open('bridge')['media'])

    def test_sidecar_cannot_overwrite_different_cached_revision(self):
        self.folder.mkdir(parents=True)
        old = self.folder/'2.guitartap'
        old.write_bytes(b'other revision data')
        song = self.library.open('bridge')
        self.assertIn('保留原文件',song['message'])
        self.assertEqual(old.read_bytes(),b'other revision data')


if __name__ == '__main__':
    unittest.main()
