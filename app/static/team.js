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

  const finish = document.getElementById('finish');
  if (finish) {
    finish.addEventListener('click', async () => {
      await fetch(location.pathname + '/finish', { method: 'POST' });
      location.reload();
    });
  }
})();
