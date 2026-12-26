"""Chromium integration against actual localhost app with deterministic GitHub responses."""
from pathlib import Path
import os,sys,threading,tempfile,io,zipfile,time,json
from playwright.sync_api import sync_playwright,expect
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from guitartap import ThreadingHTTPServer,Handler,Library,ROOT
from test_library import Remote
with tempfile.TemporaryDirectory() as d:
  s=ThreadingHTTPServer(('127.0.0.1',0),Handler);r=Remote();s.library=Library(d,r)
  threading.Thread(target=s.serve_forever,daemon=True).start()
  with sync_playwright() as p:
    b=p.chromium.launch(executable_path=os.environ.get('GUITARTAP_CHROMIUM','/tmp/chromium'),args=['--no-sandbox','--autoplay-policy=no-user-gesture-required'])
    page=b.new_page(viewport={'width':1330,'height':850});err=[];page.on('pageerror',lambda e:err.append(str(e)))
    def wait(js):
      for _ in range(50):
        if page.evaluate(js):return
        time.sleep(.1)
      raise AssertionError(js)
    page.goto(f'http://127.0.0.1:{s.server_port}')
    expect(page.locator('#sync-status')).to_have_text('曲库已同步')
    expect(page.locator('#songs .song')).to_have_count(1)
    page.get_by_role('button',name='跨小节练习').click()
    expect(page.locator('#title')).to_have_text('跨小节练习')
    expect(page.locator('#meta')).to_contain_text('r1')
    expect(page.locator('#notation [data-track]')).to_have_count(4)
    expect(page.locator('#notation .marker').first).to_have_text('sl.')
    expect(page.locator('#notation .noattack').first).to_have_text('(7)')
    expect(page.locator('#notation').get_by_text('6/8',exact=False).first).to_be_visible()
    expect(page.locator('#notation').get_by_text('4/4',exact=False).first).to_be_visible()
    page.locator('#speed').select_option('0.65')
    page.locator('#loop').click();page.locator('#play').click()
    expect(page.locator('#play')).to_have_text('暂停')
    wait('tracks[0].currentTime > 0.20')
    assert page.evaluate('tracks.every(a=>a.preservesPitch && a.playbackRate===0.65)')
    page.locator('#mix').select_option('lead'); assert page.evaluate('!tracks[0].muted && tracks[1].muted')
    page.locator('#mix').select_option('low'); assert page.evaluate('tracks[0].muted && !tracks[1].muted')
    page.locator('#mix').select_option('mix'); assert page.evaluate('tracks.every(a=>!a.muted)')
    assert page.evaluate('Math.abs(tracks[0].currentTime-tracks[1].currentTime)<0.12')
    page.evaluate('direct(4.795)');wait('tracks[0].currentTime < .50')
    page.locator('#play').click();expect(page.locator('#play')).to_have_text('播放')
    page.locator('#loop').click();page.get_by_role('button',name='跳到第 3 小节',exact=True).click();wait('Math.abs(now()-4.8)<.08')
    with zipfile.ZipFile(ROOT/'library/songs/bridge/1.guitartap') as z:
      page.locator('#original').set_input_files({'name':'test-local.wav','mimeType':'audio/wav','buffer':z.read('audio/lead.wav')})
    expect(page.locator('#compare')).to_be_enabled();page.locator('#compare').click()
    wait('source==="original" && Math.abs(now()-4.8)<.08')
    page.locator('#compare').click();wait('source==="synth" && Math.abs(now()-4.8)<.08')
    page.screenshot(path=str(ROOT/'tests/verified-player.png'))
    r.advance();page.locator('#refresh').click();expect(page.locator('#songs .song')).to_have_count(2)
    page.get_by_role('button',name='跨小节练习').click();expect(page.locator('#meta')).to_contain_text('r2')
    page.locator('#search').fill('单轨');expect(page.locator('#songs .song')).to_have_count(1)
    page.get_by_role('button',name='单轨节奏练习').click();expect(page.locator('#mix option')).to_have_count(1)
    r.net=False;page.reload();expect(page.locator('#sync-status')).to_contain_text('已保留原曲库')
    page.get_by_role('button',name='单轨节奏练习').click();expect(page.locator('#title')).to_have_text('单轨节奏练习')
    page.locator('#play').click();expect(page.locator('#play')).to_have_text('暂停')
    raw=io.BytesIO()
    with zipfile.ZipFile(ROOT/'library/songs/pulse/1.guitartap') as z, zipfile.ZipFile(raw,'w') as extra:
      for name in z.namelist():
        value=z.read(name)
        if name=='score.json':
          m=json.loads(value);m.update(id='private-practice',title='本地验收曲');value=json.dumps(m).encode()
        extra.writestr(name,value)
    page.locator('#import-file').set_input_files({'name':'private-practice.guitartap','mimeType':'application/octet-stream','buffer':raw.getvalue()})
    expect(page.locator('#title')).to_have_text('本地验收曲');expect(page.locator('#songs .song')).to_have_count(3)
    page.locator('#import-file').set_input_files({'name':'bad.guitartap','mimeType':'application/octet-stream','buffer':b'not a package'})
    expect(page.locator('#sync-status')).to_contain_text('导入失败');expect(page.locator('#title')).to_have_text('本地验收曲')
    page.reload();expect(page.get_by_role('button',name='本地验收曲')).to_be_visible()
    assert not err,err
    print('PASS: startup, discover new song, r1→r2, history search, notation, mix, slow, loop, local audio, cached restart, local import and rejection')
    b.close()
  s.shutdown();s.server_close()
