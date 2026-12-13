"""Score syntax and backwards compatibility for guitar articulation markers."""
import copy
import io
import json
from pathlib import Path
import sys
import unittest
from zipfile import ZipFile

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))
from guitartap import verify_pack, verify_score
from tools.make_technique_demo import make


class TechniqueTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pack = make()
        cls.score = verify_pack(cls.pack)

    def find(self, score, *, technique):
        return next(n for t in score['tracks'] for e in t['events'] for n in e['notes']
                    if n.get('technique') == technique)

    def test_original_demo_covers_notation_and_sound(self):
        s = self.score
        articulations = {v for t in s['tracks'] for e in t['events'] for n in e['notes']
                         for v in n.get('articulations', [])}
        self.assertEqual(articulations, {'dead', 'palm-mute', 'let-ring', 'vibrato', 'harmonic',
                                       'artificial-harmonic', 'bend', 'release', 'tap', 'staccato',
                                       'accent', 'tremolo', 'ghost'})
        for kind in ('slide', 'tie', 'hammer-on', 'pull-off'):
            self.assertIn('to', self.find(s, technique=kind))
        with ZipFile(io.BytesIO(self.pack)) as z:
            self.assertTrue(z.read('audio/guitar.wav').startswith(b'RIFF'))
            self.assertEqual(s, json.loads(z.read('score.json')))

    def test_old_practice_packs_still_open(self):
        for path in (ROOT_DIR/'library/songs/bridge/2.guitartap',
                     ROOT_DIR/'library/songs/pulse/1.guitartap'):
            self.assertEqual(verify_pack(path.read_bytes())['schemaVersion'], 1)

    def test_invalid_articulation_shape_and_correction(self):
        for invalid in ({'articulations': ['wrong-flag']}, {'articulations': {}},
                        {'articulations': ['dead', 'dead']}, {'bendSemitones': 2},
                        {'articulations': ['bend'], 'bendSemitones': 7}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                s = copy.deepcopy(self.score)
                n = s['tracks'][0]['events'][0]['notes'][0]
                n.pop('articulations')
                n.update(invalid)
                verify_score(s)

    def test_hammer_and_pull_need_real_nonattacked_endpoints(self):
        for kind in ('hammer-on', 'pull-off'):
            for change in ('missing', 'wrong-direction', 'reattack'):
                with self.subTest(kind=kind, change=change), self.assertRaises(ValueError):
                    s = copy.deepcopy(self.score)
                    note = self.find(s, technique=kind)
                    if change == 'missing':
                        del note['to']
                    else:
                        to = note['to']
                        event = next(e for e in s['tracks'][0]['events'] if (e['bar'], e['tick']) ==
                                     (to['bar'], to['tick']))
                        matching = next(n for n in event['notes'] if n['string'] == note['string'])
                        if change == 'reattack':
                            matching['attack'] = True
                        else:
                            to['fret'] = matching['fret'] = note['fret'] + (-1 if kind == 'hammer-on' else 1)
                    verify_score(s)


if __name__ == '__main__':
    unittest.main()
