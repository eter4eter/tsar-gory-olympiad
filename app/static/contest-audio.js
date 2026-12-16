(function () {
  const audioEl = document.querySelector('[data-role="contest-audio"]');
  const popup = document.querySelector('[data-role="contest-audio-popup"]');
  if (!audioEl || !popup) return;

  let key = '';
  let finishedKey = '';
  let sources = [];
  let trackIndex = 0;

  function finish(contestId, currentKey) {
    if (!contestId || finishedKey === currentKey) return;
    finishedKey = currentKey;
    popup.hidden = true;
    fetch('/screen/audio/finished', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ contest_id: contestId })
    }).catch(() => {});
  }

  function stop() {
    key = '';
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

  function render(audio, contestId) {
    const list = audio
      ? (Array.isArray(audio.srcs) ? audio.srcs : audio.src ? [audio.src] : [])
      : [];
    if (!list.length || !contestId) {
      stop();
      return;
    }
    const nextKey =
      contestId + '|' + list.join('|') + '|' + (audio.started_at || '');
    if (nextKey === key) return;
    key = nextKey;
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
      finish(contestId, nextKey);
    };
    playCurrent();
  }

  function retry() {
    if (key && audioEl.paused && !audioEl.ended) {
      audioEl.play().catch(() => {});
    }
  }

  window.ContestAudio = { render, stop, retry };

  if (audioEl.dataset.srcs && audioEl.dataset.contest) {
    render(
      {
        srcs: audioEl.dataset.srcs.split('|').filter(Boolean),
        started_at: audioEl.dataset.started || ''
      },
      audioEl.dataset.contest
    );
  }
  document.addEventListener('click', retry);
})();
