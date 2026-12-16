(function () {
  const audioEl = document.querySelector('[data-role="contest-audio"]');
  const popup = document.querySelector('[data-role="contest-audio-popup"]');
  const soundEl = document.querySelector('[data-role="sound-audio"]');
  if (!audioEl || !popup) return;

  let key = '';
  let finishedKey = '';
  let current = null;
  let sources = [];
  let trackIndex = 0;
  let soundKey = '';
  let soundSources = [];
  let soundIndex = 0;

  function finish(stage, contestId, currentKey) {
    if (!currentKey || finishedKey === currentKey) return;
    finishedKey = currentKey;
    popup.hidden = true;
    fetch('/screen/audio/finished', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        key: currentKey,
        stage: stage || 'intro',
        contest_id: contestId || ''
      })
    }).catch(() => {});
  }

  function stop() {
    key = '';
    current = null;
    sources = [];
    trackIndex = 0;
    audioEl.onended = null;
    audioEl.pause();
    audioEl.removeAttribute('src');
    audioEl.load();
    popup.hidden = true;
  }

  function playCurrent() {
    if (!sources.length) return;
    audioEl.src = sources[trackIndex];
    audioEl.play().catch(() => {});
  }

  function render(audio) {
    const list = audio
      ? (Array.isArray(audio.srcs) ? audio.srcs : audio.src ? [audio.src] : [])
      : [];
    if (!list.length) {
      stop();
      return;
    }
    const stage = audio.stage || 'intro';
    const contestId = audio.contest_id || '';
    const nextKey =
      audio.key || (stage + '|' + contestId + '|' + list.join('|') + '|' + (audio.started_at || ''));
    if (nextKey === key) return;
    key = nextKey;
    current = audio;
    finishedKey = '';
    sources = list.filter(Boolean);
    trackIndex = 0;
    popup.hidden = false;
    audioEl.onended = () => {
      trackIndex += 1;
      if (trackIndex < sources.length) {
        playCurrent();
        return;
      }
      finish(stage, contestId, nextKey);
    };
    playCurrent();
  }

  function renderSound(audio, serverNow) {
    if (!soundEl) return;
    const list = audio
      ? (Array.isArray(audio.srcs) ? audio.srcs : audio.src ? [audio.src] : [])
      : [];
    if (!list.length) return;
    const nextKey =
      audio.key || (list.join('|') + '|' + (audio.started_at || ''));
    if (nextKey === soundKey) return;
    if (serverNow && audio.started_at) {
      const now = Number(serverNow);
      const started = Number(audio.started_at);
      if (Number.isFinite(now) && Number.isFinite(started) && Math.abs(now - started) > 15) {
        soundKey = nextKey;
        return;
      }
    }
    soundKey = nextKey;
    soundSources = list.filter(Boolean);
    soundIndex = 0;
    const playSound = () => {
      if (!soundSources.length) return;
      soundEl.src = soundSources[soundIndex];
      soundEl.play().catch(() => {});
    };
    soundEl.onended = () => {
      soundIndex += 1;
      if (soundIndex < soundSources.length) playSound();
    };
    playSound();
  }

  function retry() {
    if (key && audioEl.paused && !audioEl.ended) {
      audioEl.play().catch(() => {});
    }
  }

  window.ContestAudio = { render, renderSound, stop, retry };

  if (audioEl.dataset.srcs) {
    render({
      srcs: audioEl.dataset.srcs.split('|').filter(Boolean),
      key: audioEl.dataset.key || '',
      stage: audioEl.dataset.stage || 'intro',
      contest_id: audioEl.dataset.contest || '',
      started_at: audioEl.dataset.started || ''
    });
  }
  if (soundEl && soundEl.dataset.srcs) {
    renderSound(
      {
        srcs: soundEl.dataset.srcs.split('|').filter(Boolean),
        key: soundEl.dataset.key || '',
        started_at: soundEl.dataset.started || ''
      },
      soundEl.dataset.serverNow || ''
    );
  }
  document.addEventListener('click', retry);
})();
