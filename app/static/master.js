(function () {
  const timer = document.querySelector('[data-role="timer"]');
  let deadline = null;

  const render = () => {
    if (!timer || deadline === null) return;
    const left = Math.max(0, Math.round(deadline - Date.now() / 1000));
    timer.textContent = String(Math.floor(left / 60)).padStart(2, '0') + ':' +
      String(left % 60).padStart(2, '0');
  };
  setInterval(render, 250);

  const source = new EventSource('/master/events');
  source.onmessage = (event) => {
    const state = JSON.parse(event.data);
    const phase = document.querySelector('[data-role="phase"]');
    if (phase) phase.textContent = state.phase || '—';
    if (document.body.dataset.phase !== (state.phase || 'idle')) {
      location.reload();
      return;
    }
    if (typeof state.server_now === 'number' && state.work_remaining >= 0) {
      deadline = state.server_now + state.work_remaining;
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
