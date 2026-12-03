(function () {
  const body = document.body;
  const title = document.querySelector('[data-role="title"]');
  const message = document.querySelector('[data-role="message"]');
  const timer = document.querySelector('[data-role="timer"]');
  const slide = document.querySelector('[data-role="slide"]');
  const boardBody = document.querySelector('[data-role="board"] tbody');

  const MESSAGES = {
    idle: 'Скоро начало',
    rules: 'Правила конкурса',
    collect: 'Жюри оценивает',
    review: 'Жюри оценивает',
    results: 'Итоги конкурса',
    round_results: 'Итоги раунда',
    final: 'Итоги олимпиады'
  };

  function renderBoard(teams) {
    if (!boardBody) return;
    boardBody.textContent = '';
    Array.from(teams)
      .sort((left, right) => right.total - left.total)
      .forEach((team, index) => {
        const row = document.createElement('tr');
        const place = document.createElement('td');
        place.textContent = String(index + 1);
        const name = document.createElement('td');
        name.textContent = team.name;
        const total = document.createElement('td');
        total.textContent = String(team.total);
        row.append(place, name, total);
        boardBody.append(row);
      });
  }

  let deadline = null;

  function renderTimer() {
    if (!timer || deadline === null) return;
    const left = Math.max(0, Math.round(deadline - Date.now() / 1000));
    timer.textContent =
      String(Math.floor(left / 60)).padStart(2, '0') + ':' + String(left % 60).padStart(2, '0');
  }
  setInterval(renderTimer, 250);

  function apply(state) {
    body.dataset.phase = state.phase || 'idle';
    if (title && state.contest) title.textContent = state.contest.title;
    if (message) message.textContent = MESSAGES[state.phase] || '';
    if (slide && state.slides && state.slides.images && state.slides.images.length) {
      slide.hidden = false;
      slide.src = state.slides.images[state.slides_index] || state.slides.images[0];
    }
    if (typeof state.server_now === 'number') {
      deadline = state.work_remaining > 0 ? state.server_now + state.work_remaining : null;
      renderTimer();
    }
    if (state.teams) renderBoard(state.teams);
  }

  const source = new EventSource('/screen/events');
  source.onmessage = (event) => apply(JSON.parse(event.data));
})();
