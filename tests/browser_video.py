"""Exercise local video synchronization with a generated test clip (requires ffmpeg and Playwright)."""
import json, os, re, subprocess, sys, tempfile, threading, time, zipfile
from pathlib import Path
from playwright.sync_api import expect, sync_playwright
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from guitartap import Handler, Library, ROOT, ThreadingHTTPServer

with tempfile.TemporaryDirectory() as directory,sync_playwright() as p:
    path=Path(directory)
    clip=path/'test-video.webm'
    subprocess.run(['ffmpeg','-nostdin','-hide_banner','-loglevel','error','-f','lavfi','-i',
                    'testsrc2=size=320x180:rate=20','-f','lavfi','-i','sine=frequency=330:sample_rate=48000',
                    '-t','14','-c:v','libvpx','-deadline','realtime','-c:a','libopus',str(clip)],check=True)
    with zipfile.ZipFile(ROOT/'library/songs/pulse/1.guitartap') as original_pack, \
         zipfile.ZipFile(path/'multi.guitartap','w',zipfile.ZIP_DEFLATED) as multi:
        m=json.loads(original_pack.read('score.json')); m.update(id='test-mix',title='三轨试听')
        for key,label in [('keys','键盘'),('drums','鼓')]:
            m['tracks'].append(dict(id=key,name=label,notation='audio',audio=f'audio/{key}.wav'))
        raw=original_pack.read('audio/lead.wav')
        multi.writestr('score.json',json.dumps(m).encode())
        for key in ('lead','keys','drums'):multi.writestr(f'audio/{key}.wav',raw)
    def offline(*_):
        raise OSError('test offline')
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    server.library=Library(path/'cache',offline,path)
    worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
    browser=p.chromium.launch(executable_path=os.environ.get('GUITARTAP_CHROMIUM','/tmp/chromium'),
                              args=['--no-sandbox','--autoplay-policy=no-user-gesture-required'])
    page=browser.new_page(viewport={'width':1440,'height':900});errors=[];requests=[]
    page.on('pageerror',lambda e:errors.append(str(e)));page.on('request',lambda request:requests.append(request.url))
    def wait(js):
        for _ in range(180):
            if page.evaluate(js):return
            time.sleep(.05)
        raise AssertionError(js+'; '+str(page.evaluate('[now(),original?.currentTime,original?.seeking]')))
    page.goto(f'http://127.0.0.1:{server.server_port}')
    page.get_by_role('button',name=re.compile('三轨试听')).click()
    expect(page.locator('#title')).to_have_text('三轨试听')
    expect(page.locator('#notation [data-track=lead]')).to_have_count(2)
    expect(page.locator('#notation [data-track=keys]')).to_have_count(0)
    page.locator('#mixer summary').click()
    page.get_by_role('checkbox',name='鼓').uncheck()
    wait('tracks.map(t=>t.muted).join() === "false,false,true"')
    page.get_by_role('button',name='单听 键盘').click()
    wait('tracks.map(t=>t.muted).join() === "true,false,true"')
    page.get_by_role('slider',name='键盘 音量').evaluate(
        "(el)=>{el.value='45';el.dispatchEvent(new Event('input',{bubbles:true}))}")
    wait('Math.abs(tracks[1].volume-.45)<.001')
    page.get_by_role('button',name='全部播放').click()
    wait('tracks.every(t=>!t.muted)')
    page.get_by_role('checkbox',name='鼓').uncheck()
    page.locator('#mixer summary').click()
    page.locator('#original').set_input_files(str(clip))
    expect(page.locator('#video-mode')).to_contain_text('已同步')
    expect(page.locator('#media-screen video')).to_be_visible()
    wait('original.videoWidth===320 && original.readyState>=2')
    assert page.locator('#notation').bounding_box()['x'] < page.locator('#media-preview').bounding_box()['x']
    page.get_by_role('button',name='跳到第 3 小节',exact=True).click()
    wait('Math.abs(original.currentTime - 4.8) < .07 && !original.seeking')
    def scrub(value):
        page.locator('#video-position').evaluate("(el,t)=>{el.value=String(t);el.dispatchEvent(new Event('input',{bubbles:true}))}",value)
    scrub(2.65);wait('Math.abs(now()-2.65)<.07 && !original.seeking')
    page.locator('#calibration summary').click()
    page.locator('#video-later').click()
    wait('Math.abs(now()-2.65)<.07 && Math.abs(original.currentTime-2.75)<.07')
    page.locator('#video-align').click()
    expect(page.locator('#video-mode')).to_contain_text('校准中')
    page.get_by_role('button',name='跳到第 3 小节',exact=True).click()
    scrub(5.4)
    wait('Math.abs(original.currentTime-5.4)<.07 && !original.seeking')
    page.locator('#video-align').click()
    expect(page.locator('#offset')).to_have_value('0.6')
    wait('Math.abs(now()-4.8)<.07 && Math.abs(original.currentTime-5.4)<.07')
    page.locator('#speed').select_option('0.65');page.locator('#play').click()
    wait('original.currentTime>5.52 && original.playbackRate===.65 && original.preservesPitch && !original.paused')
    page.locator('#play').click();wait('original.paused')
    page.get_by_role('button',name='跳到第 1 小节',exact=True).click();page.locator('#loop').click()
    page.evaluate('seek(4.65)');page.locator('#play').click()
    wait('playing && !original.seeking && original.currentTime>.59 && original.currentTime<1.1')
    page.locator('#play').click();page.locator('#loop').click()
    page.locator('#offset').fill('-1.5');page.locator('#offset').press('Tab')
    page.get_by_role('button',name='跳到第 1 小节',exact=True).click()
    wait('now()===0 && original.currentTime===0')
    page.locator('#play').click()
    wait('playing && now()>=1.5 && original.currentTime>0')
    page.locator('#play').click()
    page.locator('#video-reset').click()
    page.locator('#compare').click()
    expect(page.locator('#video-mode')).to_contain_text('视频静音')
    wait('tracks.map(t=>t.muted).join() === "false,false,true" && original.muted')
    page.get_by_role('button',name='跳到第 3 小节',exact=True).click()
    wait('Math.abs(original.currentTime-4.8)<.16')
    page.locator('#play').click()
    wait('source==="synth" && playing && !original.paused && original.muted')
    page.locator('#play').click()
    page.locator('#video-later').click()
    wait('pending.size===0')
    # Simulate a fresh app process with neither of the source files nearby.
    (path/'multi.guitartap').rename(path/'multi.moved')
    page.goto("about:blank")
    clip.rename(path/'video.moved')
    server.library=Library(path/'cache',offline,path)
    page.goto(f'http://127.0.0.1:{server.server_port}')
    page.get_by_role('button',name=re.compile('三轨试听')).click()
    wait('original?.readyState>=2 && source==="original"')
    assert '/api/media?' in page.locator('video').get_attribute('src')
    expect(page.locator('#offset')).to_have_value('0.1')
    assert not page.locator('#bar,#sections,#backing').count()
    page.wait_for_timeout(300)
    width=page.locator('#notation').bounding_box()['width']
    page.locator('#library-toggle').click()
    page.wait_for_timeout(350)
    assert page.locator('#notation').bounding_box()['width']>width+100
    top=page.locator('#play').bounding_box()['y']
    page.evaluate("document.querySelector('main').style.minHeight='300vh'; scrollTo(0,900)")
    wait('scrollY>500')
    assert page.locator('#play').bounding_box()['y']==top
    expect(page.locator('video')).to_be_in_viewport()
    page.locator('#fold').click()
    expect(page.locator('#play')).to_be_in_viewport()
    page.set_viewport_size({'width':800,'height':700})
    page.locator('#fold').click()
    expect(page.locator('video')).to_be_in_viewport()
    assert not errors,errors
    assert all(u.startswith(('http://127.0.0.1:','blob:http://127.0.0.1:')) for u in requests),requests
    print('PASS: three-track mixing, source selection, video follower, seek, calibration, slow play, loop, offline')
    browser.close();server.shutdown();worker.join()
