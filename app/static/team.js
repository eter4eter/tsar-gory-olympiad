(function () {
  const timer = document.querySelector('[data-deadline]');
  if (timer) {
    const deadline = Number(timer.dataset.deadline);
    const serverNow = Number(timer.dataset.serverNow);
    const offsetMs = serverNow * 1000 - Date.now();
    const render = () => {
      const left = Math.max(0, Math.round((deadline * 1000 - (Date.now() + offsetMs)) / 1000));
      const minutes = String(Math.floor(left / 60)).padStart(2, '0');
      const seconds = String(left % 60).padStart(2, '0');
      timer.textContent = minutes + ':' + seconds;
      if (left === 0) timer.classList.add('over');
    };
    render();
    setInterval(render, 250);
  }

  const post = (body) =>
    fetch(location.pathname + '/answer', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body)
    });

  const boxes = Array.from(document.querySelectorAll('input[name="statement"]'));
  const counter = document.getElementById('counter');
  let pending = null;

  boxes.forEach((box) => {
    box.addEventListener('change', () => {
      if (boxes.filter((item) => item.checked).length > 3) {
        box.checked = false;
        return;
      }
      const selected = boxes.filter((item) => item.checked).map((item) => item.value);
      if (counter) counter.textContent = 'выбрано ' + selected.length + ' из 3';
      clearTimeout(pending);
      pending = setTimeout(() => post({ selected: selected }), 300);
    });
  });

  const textArea = document.getElementById('answer-text');
  if (textArea) {
    let saveTimer = null;
    const save = () => post({ text: textArea.value });
    textArea.addEventListener('input', () => {
      clearTimeout(saveTimer);
      saveTimer = setTimeout(save, 1500);
    });
    textArea.addEventListener('blur', () => {
      clearTimeout(saveTimer);
      save();
    });
  }

  Array.from(document.querySelectorAll('input[name="option"]')).forEach((radio) => {
    radio.addEventListener('change', () => post({ selected: radio.value }));
  });

  document.querySelectorAll('[data-hint]').forEach((button) => {
    button.addEventListener('click', async () => {
      const response = await fetch(location.pathname.replace(/\/$/, '') + '/hint', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ index: Number(button.dataset.hint) })
      });
      if (response.ok) location.reload();
    });
  });

  const finish = document.getElementById('finish');
  if (finish) {
    finish.addEventListener('click', async () => {
      await fetch(location.pathname + '/finish', { method: 'POST' });
      location.reload();
    });
  }

  const quiz = document.querySelector('.quiz');
  if (quiz) {
    const postQuiz = (path, body) =>
      fetch(location.pathname + path, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body || {})
      });
    document.querySelectorAll('.quiz-cell[data-task]').forEach((cell) => {
      cell.addEventListener('click', async () => {
        if (cell.disabled) return;
        const response = await postQuiz('/quiz/select', { task_id: cell.dataset.task });
        if (response.ok) location.reload();
      });
    });
    const buzz = document.getElementById('buzz');
    if (buzz) {
      const hit = async () => {
        const response = await postQuiz('/buzz');
        if (response.ok) location.reload();
      };
      buzz.addEventListener('click', hit);
      window.addEventListener('keydown', (event) => {
        if (event.code === 'Space') {
          event.preventDefault();
          hit();
        }
      });
    }
  }

  let reloading = false;
  const pageVersion = document.body.dataset.version || '';
  const source = new EventSource(location.pathname.replace(/\/$/, '') + '/events');
  source.onmessage = (event) => {
    if (reloading) return;
    let state;
    try {
      state = JSON.parse(event.data);
    } catch (error) {
      state = null;
    }
    if (state && state.version === pageVersion) return;
    reloading = true;
    setTimeout(() => location.reload(), 500);
  };
})();
