'use strict';

// A muted stem keeps playing so that unmuting stays on the same beat.
function createInstrumentMixer({getScore, getTracks, getSource, onUpdate}) {
  const element = id => document.getElementById(id);
  const presets = element('mix');
  const choices = element('track-choices');
  const all = element('mix-all');
  const none = element('mix-none');
  const hint = element('mixer-hint');
  const channels = new Map();
  const synth = () => getSource() === 'synth';

  function isOn(id) {
    const channel = channels.get(id);
    return !channel || (channel.checked.checked && channel.level.valueAsNumber > 0);
  }

  function apply() {
    const media = getTracks();
    (getScore()?.tracks || []).forEach(({id}, i) => {
      const channel = channels.get(id);
      if (!media[i] || !channel) return;
      media[i].muted = !synth() || !isOn(id);
      media[i].volume = channel.level.valueAsNumber / 100;
    });
  }

  function refresh() {
    const disabled = !synth() || !channels.size;
    presets.disabled = all.disabled = none.disabled = disabled;
    const selected = [];
    for (const [id, {checked, solo, level}] of channels) {
      checked.disabled = solo.disabled = level.disabled = disabled;
      const percent = level.value + '%';
      level.title = percent;
      level.setAttribute('aria-valuetext', percent);
      if (checked.checked) selected.push(id);
    }
    if (channels.size === 1) {
      presets.selectedIndex = 0;
      const first = channels.values().next().value;
      first.option.text = first.name + (isOn(first.id) ? '' : '（静音）');
    } else if (channels.size > 1) {
      if (selected.length === channels.size) presets.value = 'mix';
      else if (selected.length === 1) presets.value = channels.get(selected[0]).option.value;
      else {
        presets.value = 'custom';
        presets.selectedOptions[0].text = selected.length ? '自选组合' : '全部静音';
      }
    }
    const audible = [...channels.keys()].filter(isOn).length;
    hint.textContent = disabled
      ? '原声和本地伴奏是混合音频。切回「合成分轨」可调整乐器。'
      : audible === 0
        ? '当前没有乐器发声。点「全部播放」恢复，或勾选乐器并调高音量。'
        : '正在听 ' + audible + ' / ' + channels.size + ' 轨。勾选乐器可自由组合，拖动滑块调整音量。';
  }

  function commit() {
    refresh();
    apply();
    onUpdate?.();
  }

  function choose(id) {
    if (!synth()) return;
    for (const c of channels.values()) {
      c.checked.checked = id === null || id === c.id;
      if (c.checked.checked && !c.level.valueAsNumber) c.level.value = '100';
    }
    commit();
  }

  function reset() {
    channels.clear();
    choices.replaceChildren();
    presets.replaceChildren();
    refresh();
  }

  function build() {
    reset();
    const tracks = getScore()?.tracks || [];
    if (tracks.length > 1) presets.add(new Option('全部乐器', 'mix'));
    for (const {id, name} of tracks) {
      // Track IDs may legitimately be named "mix" or "custom".
      const value = id === 'mix' || id === 'custom' ? 'track:' + id : id;
      const option = new Option(name, value);
      presets.add(option);
      const row = document.createElement('div');
      row.className = 'track-choice';
      const label = document.createElement('label');
      const checked = document.createElement('input');
      checked.type = 'checkbox';
      checked.value = id;
      checked.checked = true;
      label.append(checked, document.createTextNode(name));
      const solo = document.createElement('button');
      solo.type = 'button';
      solo.textContent = '单听';
      solo.setAttribute('aria-label', '单听 ' + name);
      solo.onclick = () => choose(id);
      const level = document.createElement('input');
      level.type = 'range';
      level.min = '0';
      level.max = '100';
      level.value = '100';
      level.setAttribute('aria-label', name + ' 音量');
      level.oninput = commit;
      checked.onchange = () => {
        if (checked.checked && !level.valueAsNumber) level.value = '100';
        commit();
      };
      row.append(label, solo, level);
      choices.append(row);
      channels.set(id, {id, name, checked, level, solo, option});
    }
    if (tracks.length > 1) {
      const custom = new Option('自选组合', 'custom');
      custom.disabled = true;
      presets.add(custom);
    }
    refresh();
    apply();
  }

  presets.onchange = () => {
    if (presets.value === 'mix') choose(null);
    else if (presets.value !== 'custom') choose(presets.value.replace(/^track:/, ''));
  };
  all.onclick = () => choose(null);
  none.onclick = () => choose(undefined);
  return {build, reset, refresh, apply, isOn};
}
