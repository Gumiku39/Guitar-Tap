"""Exercise the new score notation and responsive controls in offline Chromium."""
import os
from pathlib import Path
import re
import sys
import tempfile
import threading
from playwright.sync_api import expect, sync_playwright

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR))
from guitartap import Handler, Library, ThreadingHTTPServer
from tools.make_technique_demo import make

with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
    folder = Path(tmp)
    (folder/'技法练习.guitartap').write_bytes(make())
    def offline(*_):
        raise OSError('test offline')
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    server.library = Library(folder/'cache', offline, folder)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    browser = p.chromium.launch(executable_path=os.environ.get('GUITARTAP_CHROMIUM', '/tmp/chromium'),
                                args=['--no-sandbox', '--autoplay-policy=no-user-gesture-required'])
    page = browser.new_page(viewport={'width': 1440, 'height': 880})
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(f'http://127.0.0.1:{server.server_port}')
    page.get_by_role('button', name=re.compile('吉他技巧练习')).click()
    expect(page.locator('#title')).to_have_text('吉他技巧练习')
    expect(page.locator('#notation')).to_contain_text('P.M.')
    expect(page.locator('#notation')).to_contain_text('×')
    expect(page.locator('#notation .marker').filter(has_text=re.compile('^sl\\.$')).first).to_be_attached()
    for art in ('H', 'P'):
        expect(page.locator('#notation .marker').filter(has_text=re.compile('^'+art+'$')).first).to_be_attached()
    page.locator('#technique-guide summary').click()
    expect(page.locator('#technique-legend')).to_contain_text('闷音')
    expect(page.locator('#technique-legend')).to_contain_text('延音')
    page.locator('#technique-guide summary').click()
    page.get_by_role('button',name='跳到第 3 小节',exact=True).click()
    expect(page.locator('#clock')).to_contain_text('00:04.8')
    page.locator('#play').click()
    expect(page.locator('#play')).to_have_text('暂停')
    page.locator('#play').click()
    expect(page.locator('#play')).to_have_text('播放')
    shot = os.environ.get('GUITARTAP_SHOT')
    if shot:
        page.screenshot(path=shot)
    page.set_viewport_size({'width': 750, 'height': 740})
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 2'), 'page should not overflow'
    expect(page.locator('#play')).to_be_visible()
    if shot:
        page.screenshot(path=str(Path(shot).with_name('guitartap-narrow.png')))
    assert not errors, errors
    print('PASS: offline technique exercise, symbols and legend, playback, desktop and narrow layout')
    browser.close()
    server.shutdown()
    worker.join()
