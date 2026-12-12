(function () {
  const timer = document.querySelector('[data-role="timer"]');
  const workOutput = document.querySelector('[data-role="work-remaining"]');
  const reviewMarker = document.querySelector('[data-review-version]');
  let offsetMs = 0;
  let workDeadline = null;

  const clock = (seconds) => {
    const left = Math.max(0, Math.round(seconds));
    return String(Math.floor(left / 60)).padStart(2, '0') + ':' +
      String(left % 60).padStart(2, '0');
  };

  const render = () => {
    const now = (Date.now() + offsetMs) / 1000;
    const work = workDeadline === null ? '—' : clock(workDeadline - now);
    if (timer) timer.textContent = workDeadline === null ? '' : work;
    if (workOutput) workOutput.textContent = work;
  };
  setInterval(render, 250);
  render();

  const source = new EventSource('/master/events');
  source.onmessage = (event) => {
    const state = JSON.parse(event.data);
    const phase = document.querySelector('[data-role="phase"]');
    if (phase) phase.textContent = state.phase || '—';
    if (
      'followPhase' in document.body.dataset &&
      document.body.dataset.phase !== (state.phase || 'idle')
    ) {
      location.reload();
      return;
    }
    const review = state.review;
    if (
      reviewMarker &&
      review &&
      review.contest_id === reviewMarker.dataset.reviewContest &&
      review.version !== reviewMarker.dataset.reviewVersion
    ) {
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
      render();
    }
    (state.teams || []).forEach((team) => {
      const cell = document.querySelector(
        '[data-role="team-total"][data-team="' + team.id + '"]'
      );
      if (cell) cell.textContent = team.total;
    });
    const scores = document.querySelector('[data-role="team-scores"] tbody');
    if (scores) {
      const points = (row) => {
        const cell = row.querySelector('[data-role="team-total"]');
        return cell ? Number(cell.textContent) || 0 : 0;
      };
      Array.from(scores.querySelectorAll('tr'))
        .sort((left, right) => points(right) - points(left))
        .forEach((row) => scores.append(row));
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

document.querySelectorAll('[data-color]').forEach((swatch) => {
  swatch.addEventListener('click', () => {
    const field = swatch.closest('[data-color-field]');
    const input = field && field.querySelector('input[name="color"]');
    if (input) input.value = swatch.dataset.color;
  });
});

document.querySelectorAll('[data-choice-rows]').forEach((box) => {
  const kind = box.dataset.choiceRows;
  const name = kind === 'statement' ? 'correct' : 'correct_index';
  const rows = box.querySelector('[data-rows]');
  if (!rows) return;

  const renumber = () => {
    Array.from(rows.querySelectorAll('[data-choice-row]')).forEach((row, index) => {
      row.querySelectorAll('input[name="' + name + '"]').forEach((input) => {
        input.value = String(index);
      });
    });
  };

  box.addEventListener('click', (event) => {
    const add = event.target.closest('[data-row-add]');
    if (add) {
      const template = document.getElementById('row-' + kind);
      if (template) rows.append(template.content.firstElementChild.cloneNode(true));
      renumber();
      return;
    }
    const remove = event.target.closest('[data-row-remove]');
    if (!remove) return;
    if (rows.querySelectorAll('[data-choice-row]').length <= 1) return;
    remove.closest('[data-choice-row]').remove();
    renumber();
  });
});
