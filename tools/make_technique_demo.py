"""Build one original technique exercise, leave the repository index untouched."""
import argparse
from array import array
import io
import json
import math
from pathlib import Path
import random
import sys
import wave
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from guitartap import verify_pack

TUNING = [64, 59, 55, 50, 45, 40]
SR = 16000
STEP = 0.3
TITLE = '吉他技巧练习'


def note(string, fret, *articulations, attack=True, technique=None, to=None, bend=None):
    n = dict(string=string, fret=fret, attack=attack)
    if articulations:
        n['articulations'] = list(articulations)
    if technique:
        n['technique'] = technique
    if to:
        n['to'] = dict(bar=to[0], tick=to[1] * 480, fret=to[2])
    if bend:
        n['bendSemitones'] = bend
    return n


EXERCISE = [
    [note(6, 0, 'dead'), note(6, 2, 'palm-mute'), note(6, 3, 'palm-mute'),
     note(4, 2, technique='hammer-on', to=(1, 4, 4)), note(4, 4, attack=False),
     note(4, 4, technique='pull-off', to=(1, 6, 2)), note(4, 2, attack=False),
     note(3, 12, 'harmonic')],
    [note(3, 4, technique='slide', to=(2, 1, 7)), note(3, 7, attack=False),
     note(4, 5, 'staccato'), note(3, 7, 'accent'), note(2, 8, 'vibrato'),
     note(4, 0, 'let-ring'), note(2, 7), note(3, 7, technique='tie', to=(3, 0, 7))],
    [note(3, 7, attack=False), note(2, 8, 'bend', bend=1), note(2, 8, 'release', bend=1),
     note(1, 12, 'tap'), note(1, 10, 'tremolo'), note(1, 7, 'ghost'),
     note(1, 5, 'artificial-harmonic'), None],
    [note(6, 0, 'dead'), note(6, 0, 'palm-mute'), note(5, 2, 'palm-mute'), note(5, 3),
     note(4, 2, 'let-ring'), note(3, 0), note(2, 0), note(1, 0, 'accent')],
]


def render(score_events):
    duration = len(EXERCISE) * 8 * STEP
    samples = [0.] * round(SR * duration)
    rng = random.Random(72)
    for index, event in enumerate(score_events):
        if not event['notes'] or not event['notes'][0]['attack']:
            continue
        n = event['notes'][0]
        marks = set(n.get('articulations', []))
        start, end = index * STEP, (index + 1) * STEP
        phase = 0.
        length = STEP
        destination = n['fret']
        arrival = end
        if 'to' in n:
            target = n['to']
            arrival = ((target['bar'] - 1) * 8 + target['tick'] / 480) * STEP
            end = arrival + STEP
            destination = target['fret']
            length = end - start
        if 'dead' in marks or 'ghost' in marks:
            end = start + (.09 if 'dead' in marks else .15)
        if 'staccato' in marks:
            end = start + .13
        if 'palm-mute' in marks:
            end = start + .16
        if 'let-ring' in marks:
            end = min(duration, start + .78)
        for i in range(round(start * SR), min(len(samples), round(end * SR))):
            age = max(0., i / SR - start)
            u = min(1., age / STEP)
            edge = min(1., age / .006, max(0., (end - i / SR) / .018))
            if 'dead' in marks:
                signal = .33 * rng.uniform(-1, 1) * math.exp(-38 * age)
            else:
                fret = n['fret']
                if n.get('technique') == 'slide':
                    f = min(1., max(0., (i / SR - (arrival - .14)) / .14))
                    fret += (destination - fret) * f
                elif n.get('technique') in ('hammer-on', 'pull-off') and i / SR >= arrival:
                    fret = destination
                if 'bend' in marks:
                    fret += n['bendSemitones'] * min(1., u * 1.5)
                if 'release' in marks:
                    fret += n['bendSemitones'] * (1. - min(1., u * 1.5))
                if 'vibrato' in marks:
                    fret += .28 * math.sin(math.tau * 6.4 * age)
                midi = TUNING[n['string'] - 1] + fret
                if 'harmonic' in marks or 'artificial-harmonic' in marks:
                    midi += 12 if 'artificial-harmonic' in marks else 0
                phase += math.tau * 440 * 2 ** ((midi - 69) / 12) / SR
                gain = .24 if 'accent' in marks else .17
                if 'ghost' in marks:
                    gain *= .36
                if 'tap' in marks:
                    gain *= .75
                if 'tremolo' in marks:
                    gain *= .45 + .55 * math.exp(-17 * (age % .075))
                tone = math.sin(phase) + (.1 if 'harmonic' in marks else .27) * math.sin(phase * 2)
                signal = gain * tone * math.exp(-age * (16 if 'palm-mute' in marks else 2.8))
                if 'tie' == n.get('technique') and length > STEP:
                    signal *= .98
            samples[i] += edge * signal
    raw = array('h', [round(max(-1., min(1., x)) * 32767) for x in samples])
    if sys.byteorder != 'little':
        raw.byteswap()
    out = io.BytesIO()
    with wave.open(out, 'wb') as w:
        w.setparams((1, 2, SR, 0, 'NONE', ''))
        w.writeframes(raw.tobytes())
    return out.getvalue()


def make():
    sections = ['闷音与击勾弦', '滑音与延音', '推弦与演奏记号', '综合']
    events = [dict(bar=bar, tick=j * 480, duration=480, value=8, dots=0,
                   beam=f'{bar}-{j//2}', notes=[n] if n else [])
              for bar, row in enumerate(EXERCISE, 1) for j, n in enumerate(row)]
    measures = [dict(number=i, numerator=4, denominator=4, bpm=100, section=label)
                for i, label in enumerate(sections, 1)]
    score = dict(schemaVersion=1, ppq=960, id='technique-practice', title=TITLE, artist='GuitarTap 原创示例',
                 revision=1, sourceOffsetMs=0, measures=measures,
                 tracks=[dict(id='guitar', name='练习吉他', tuning=TUNING, capo=0, audio='audio/guitar.wav', events=events)],
                 annotations=[dict(firstBar=1, lastBar=4, kind='arranged',
                                   text='独立创作的技巧练习。声音是合成示意，打开读谱符号可对照。')])
    output = io.BytesIO()
    with ZipFile(output, 'w') as z:
        for name, data in (('score.json', json.dumps(score, ensure_ascii=False).encode()),
                           ('audio/guitar.wav', render(events))):
            z.writestr(ZipInfo(name, (2026, 1, 1, 0, 0, 0)), data, compress_type=ZIP_DEFLATED)
    blob = output.getvalue()
    verify_pack(blob)
    return blob


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    path = parser.parse_args().output
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(make())
    print(path)
