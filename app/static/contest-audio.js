(function () {
  const audioEl = document.querySelector('[data-role="contest-audio"]');
  const popup = document.querySelector('[data-role="contest-audio-popup"]');
  if (!audioEl || !popup) return;

  let key = '';
  let finishedKey = '';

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
    audioEl.onended = null;
    audioEl.pause();
    audioEl.removeAttribute('src');
    audioEl.load();
    popup.hidden = true;
  }

  function render(audio, contestId) {
    if (!audio || !audio.src || !contestId) {
      stop();
      return;
    }
    const nextKey =
      contestId + '|' + audio.src + '|' + (audio.started_at || '');
    if (nextKey === key) return;
    key = nextKey;
    finishedKey = '';
    audioEl.src = audio.src;
    popup.hidden = false;
    audioEl.onended = () => finish(contestId, nextKey);
    audioEl.play().catch(() => {});
  }

  function retry() {
    if (key && audioEl.paused && !audioEl.ended) {
      audioEl.play().catch(() => {});
    }
  }

  window.ContestAudio = { render, stop, retry };

  if (audioEl.dataset.src && audioEl.dataset.contest) {
    render(
      { src: audioEl.dataset.src, started_at: audioEl.dataset.started || '' },
      audioEl.dataset.contest
    );
  }
  document.addEventListener('click', retry);
})();
