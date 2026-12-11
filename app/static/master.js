(function () {
  const timer = document.querySelector('[data-role="timer"]');
  const workOutput = document.querySelector('[data-role="work-remaining"]');
  const contestOutput = document.querySelector('[data-role="contest-remaining"]');
  let offsetMs = 0;
  let workDeadline = null;
  let contestDeadline = null;

  const clock = (seconds) => {
    const left = Math.max(0, Math.round(seconds));
    return String(Math.floor(left / 60)).padStart(2, '0') + ':' +
      String(left % 60).padStart(2, '0');
  };

  const render = () => {
    const now = (Date.now() + offsetMs) / 1000;
    const work = workDeadline === null ? '—' : clock(workDeadline - now);
    const contest = contestDeadline === null ? '—' : clock(contestDeadline - now);
    if (timer) timer.textContent = workDeadline === null ? '' : work;
    if (workOutput) workOutput.textContent = work;
    if (contestOutput) contestOutput.textContent = contest;
  };
  setInterval(render, 250);
  render();

  const source = new EventSource('/master/events');
  source.onmessage = (event) => {
    const state = JSON.parse(event.data);
    const phase = document.querySelector('[data-role="phase"]');
    if (phase) phase.textContent = state.phase || '—';
    if (document.body.dataset.phase !== (state.phase || 'idle')) {
      location.reload();
      return;
    }
    if (typeof state.server_now === 'number') {
      offsetMs = state.server_now * 1000 - Date.now();
      const contest = state.contest || {};
      const active = state.phase === 'work';
      workDeadline = active && contest.work_seconds && typeof state.work_remaining === 'number'
        ? state.server_now + state.work_remaining
        : null;
      contestDeadline = active && contest.contest_seconds && typeof state.contest_remaining === 'number'
        ? state.server_now + state.contest_remaining
        : null;
      render();
    }
  };
})();

document.querySelectorAll('button[data-points]').forEach((button) => {
  button.addEventListener('click', () => {
    const form = button.closest('form');
    const input = form && form.querySelector('input[name="value"]');
    if (input) input.value = button.dataset.points;
  });
});

const mediaForm = document.getElementById('media-form');
if (mediaForm) {
  mediaForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    const output = mediaForm.querySelector('[data-role="media-path"]');
    const response = await fetch('/master/media', { method: 'POST', body: new FormData(mediaForm) });
    if (!response.ok) {
      if (output) output.textContent = 'Не загрузилось: ' + response.status;
      return;
    }
    const data = await response.json();
    if (output) output.textContent = data.path;
  });
}

document.querySelectorAll('[data-media-upload]').forEach((input) => {
  input.addEventListener('change', async () => {
    const field = input.closest('[data-media-field]');
    const target = field && field.querySelector('[data-media-target]');
    const body = new FormData();
    body.append('file', input.files[0]);
    const response = await fetch('/master/media', { method: 'POST', body });
    if (!response.ok || !target) return;
    const data = await response.json();
    target.value = target.dataset.mediaAppend
      ? (target.value.trim() + '\n' + data.path).trim()
      : data.path;
  });
});

document.querySelectorAll('[data-copy]').forEach((button) => {
  button.addEventListener('click', async () => {
    await navigator.clipboard.writeText(button.dataset.copy);
    button.textContent = 'Скопировано';
  });
});
