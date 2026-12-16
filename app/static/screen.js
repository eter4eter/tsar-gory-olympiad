(function () {
  const body = document.body;
  const title = document.querySelector('[data-role="title"]');
  const description = document.querySelector('[data-role="description"]');
  const message = document.querySelector('[data-role="message"]');
  const timer = document.querySelector('[data-role="timer"]');
  const slide = document.querySelector('[data-role="slide"]');
  const boardBody = document.querySelector('[data-role="board"] tbody');
  const resultsRating = document.querySelector('[data-role="results-rating"]');
  const resultsRockets = document.querySelector('[data-role="results-rockets"]');
  const quizBox = document.querySelector('[data-role="quiz"]');
  const quizQuestion = document.querySelector('[data-role="quiz-question"]');
  const quizMedia = document.querySelector('[data-role="quiz-media"]');
  const quizStatus = document.querySelector('[data-role="quiz-status"]');
  const videoEl = document.querySelector('[data-role="video"]');
  const videoQuestion = document.querySelector('[data-role="video-question"]');
  const videoReference = document.querySelector('[data-role="video-reference"]');
  const videoAnswers = document.querySelector('[data-role="video-answers"]');
  let currentVideo = '';
  const voiceEl = document.querySelector('[data-role="voice"]');
  const voiceText = document.querySelector('[data-role="voice-text"]');
  const unlockBtn = document.querySelector('[data-role="unlock"]');
  let currentVoice = '';
  const mainScene = document.querySelector('[data-role="main-scene"]');
  const orbitRing = document.querySelector('.main-orbit');
  const orbitItems = Array.from(document.querySelectorAll('.orbit-item'));
  const reducedMotion =
    window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const MAIN_SCENE_PHASES = ['idle', 'collect', 'review', 'audio', 'outro'];
  const ORBIT_STEP = (Math.PI * 2) / 5;
  const ORBIT_PERIOD_MS = 48000;
  const ORBIT_RING_RX = 0.468;
  const ORBIT_RING_RY = 0.392;
  const ORBIT_SCALE_MIN = 0.7;
  const ORBIT_SCALE_MAX = 1.3;
  const CONTEST_SCENE_KINDS = ['multi_choice3', 'free_text', 'single_choice'];
  const INTRO_MS = 2500;
  const INTRO_SETTLE_MS = 700;
  const INTRO_SHRINK_MS = 700;
  const INTRO_SCALE = 2.6;
  const INTRO_OBJECT_BY_KIND = {
    quiz_board: 'black_hole',
    multi_choice3: 'lava',
    free_text: 'blue',
    video_question: 'ocean',
    single_choice: 'violet',
  };
  let orbitFrame = 0;
  let orbitOffsetMs = 0;
  let intro = null;
  let introTimer = null;
  let audioHold = false;

  function normalizeAngle(angle) {
    const full = Math.PI * 2;
    return ((angle % full) + full) % full;
  }

  function shortestAngleDelta(from, to) {
    return ((to - from + Math.PI * 3) % (Math.PI * 2)) - Math.PI;
  }

  function orbitBase(now) {
    if (reducedMotion) return Math.PI / 2;
    const elapsed =
      (((now - orbitOffsetMs) % ORBIT_PERIOD_MS) + ORBIT_PERIOD_MS) % ORBIT_PERIOD_MS;
    return (elapsed / ORBIT_PERIOD_MS) * Math.PI * 2;
  }

  function setOrbitPhase(now, base) {
    orbitOffsetMs = now - (base / (Math.PI * 2)) * ORBIT_PERIOD_MS;
  }

  function orbitGeometry() {
    if (!mainScene || !orbitRing) return null;
    const sceneRect = mainScene.getBoundingClientRect();
    const ringRect = orbitRing.getBoundingClientRect();
    return {
      cx: ringRect.left - sceneRect.left + ringRect.width / 2,
      cy: ringRect.top - sceneRect.top + ringRect.height / 2,
      rx: ringRect.width * ORBIT_RING_RX,
      ry: ringRect.height * ORBIT_RING_RY
    };
  }

  function renderOrbit(now) {
    if (!mainScene || !orbitRing || !orbitItems.length) return;
    const geometry = orbitGeometry();
    if (!geometry) return;
    let base;
    let introElapsed = 0;
    if (intro) {
      introElapsed = Math.max(0, now - intro.started);
      if (intro.mode === 'out' || intro.held) {
        base = intro.toBase;
      } else if (introElapsed < INTRO_SETTLE_MS) {
        const progress = introElapsed / INTRO_SETTLE_MS;
        const eased = 1 - Math.pow(1 - progress, 3);
        base = intro.fromBase + intro.delta * eased;
      } else {
        base = intro.toBase;
      }
    } else {
      base = orbitBase(now);
    }
    orbitItems.forEach((item, index) => {
      const theta = base + index * ORBIT_STEP;
      let scale =
        ORBIT_SCALE_MIN +
        (ORBIT_SCALE_MAX - ORBIT_SCALE_MIN) * ((Math.sin(theta) + 1) / 2);
      let front = Math.sin(theta) > 0;
      if (intro && item === intro.item) {
        if (intro.mode === 'out') {
          const progress = Math.min(1, introElapsed / INTRO_SHRINK_MS);
          const eased = 1 - Math.pow(1 - progress, 3);
          scale = INTRO_SCALE + (ORBIT_SCALE_MAX - INTRO_SCALE) * eased;
          front = true;
        } else if (intro.held) {
          scale = INTRO_SCALE;
          front = true;
        } else if (introElapsed >= INTRO_SETTLE_MS) {
          const progress = Math.min(
            1,
            (introElapsed - INTRO_SETTLE_MS) / (INTRO_MS - INTRO_SETTLE_MS)
          );
          scale = ORBIT_SCALE_MAX + (INTRO_SCALE - ORBIT_SCALE_MAX) * progress * progress;
          front = true;
        }
      }
      const x = geometry.cx + geometry.rx * Math.cos(theta);
      const y = geometry.cy + geometry.ry * Math.sin(theta);
      item.classList.toggle('is-near', front);
      item.style.transform =
        'translate(' + x + 'px,' + y + 'px) translate(-50%, -50%) scale(' + scale + ')';
      item.style.zIndex = front ? '4' : '3';
    });
  }

  function startOrbit() {
    if (reducedMotion) {
      renderOrbit(performance.now());
      return;
    }
    if (orbitFrame) return;
    const tick = (now) => {
      orbitFrame = 0;
      if (!mainSceneActive()) return;
      renderOrbit(now);
      orbitFrame = requestAnimationFrame(tick);
    };
    orbitFrame = requestAnimationFrame(tick);
  }

  function stopOrbit() {
    if (orbitFrame) cancelAnimationFrame(orbitFrame);
    orbitFrame = 0;
  }

  function pauseSceneMedia() {
    if (videoEl) videoEl.pause();
    if (quizMedia) {
      quizMedia.querySelectorAll('video').forEach((video) => video.pause());
    }
  }

  function startIntro(kind, animate = true) {
    const persistent = audioHold || CONTEST_SCENE_KINDS.includes(kind);
    if (reducedMotion && !persistent) return;
    const objectName = INTRO_OBJECT_BY_KIND[kind];
    if (!objectName) return;
    const index = orbitItems.findIndex((item) => item.dataset.object === objectName);
    if (index < 0) return;
    if (introTimer) clearTimeout(introTimer);
    const now = performance.now();
    const toBase = normalizeAngle(Math.PI / 2 - index * ORBIT_STEP);
    const fromBase = reducedMotion ? toBase : orbitBase(now);
    intro = {
      item: orbitItems[index],
      fromBase,
      toBase,
      delta: shortestAngleDelta(fromBase, toBase),
      started: now,
      persistent,
      held: persistent && (!animate || reducedMotion),
      mode: 'in'
    };
    pauseSceneMedia();
    if (intro.held) {
      body.dataset.mainScene = 'contest';
      renderOrbit(now);
      stopOrbit();
      return;
    }
    body.dataset.mainScene = 'intro';
    startOrbit();
    introTimer = setTimeout(persistent ? holdContestScene : finishIntro, INTRO_MS);
  }

  function finishIntro() {
    const now = performance.now();
    if (intro) setOrbitPhase(now, intro.toBase);
    intro = null;
    introTimer = null;
    delete body.dataset.mainScene;
    if (mainSceneActive()) {
      startOrbit();
    } else {
      stopOrbit();
    }
    if (
      body.dataset.phase === 'work' &&
      body.dataset.scene === 'video' &&
      videoEl &&
      videoEl.src &&
      body.dataset.videoStage !== 'reference'
    ) {
      videoEl.play().catch(() => {});
    }
  }

  function startAudioIntro(kind, animate = true) {
    audioHold = true;
    startIntro(kind, animate);
    audioHold = false;
  }

  function clearAudioIntro() {
    if (introTimer) clearTimeout(introTimer);
    introTimer = null;
    intro = null;
    stopOrbit();
    delete body.dataset.mainScene;
  }

  function holdContestScene() {
    if (!intro) return;
    introTimer = null;
    intro.held = true;
    body.dataset.mainScene = 'contest';
    stopOrbit();
    renderOrbit(performance.now());
  }

  function startShrink() {
    if (!intro || !intro.item || intro.mode === 'out') return;
    if (introTimer) clearTimeout(introTimer);
    introTimer = null;
    const now = performance.now();
    intro = {
      item: intro.item,
      fromBase: intro.toBase,
      toBase: intro.toBase,
      delta: 0,
      started: now,
      persistent: false,
      held: false,
      mode: 'out'
    };
    body.dataset.mainScene = 'contest';
    startOrbit();
    introTimer = setTimeout(finishShrink, INTRO_SHRINK_MS);
  }

  function finishShrink() {
    const now = performance.now();
    if (intro) setOrbitPhase(now, intro.toBase);
    intro = null;
    introTimer = null;
    delete body.dataset.mainScene;
    if (mainSceneActive()) {
      startOrbit();
    } else {
      stopOrbit();
    }
  }

  function mainSceneActive() {
    return (
      MAIN_SCENE_PHASES.includes(body.dataset.phase) ||
      (intro !== null && !intro.held)
    );
  }

  function syncMainScene() {
    if (mainSceneActive()) {
      pauseSceneMedia();
      startOrbit();
    } else {
      stopOrbit();
    }
  }

  window.addEventListener('resize', () => {
    if (reducedMotion || !orbitFrame) renderOrbit(performance.now());
  });
  if (orbitRing) {
    orbitRing.addEventListener('load', () => renderOrbit(performance.now()));
  }

  const MESSAGES = {
    idle: 'Скоро начало',
    rules: 'Правила конкурса',
    audio: 'Правила конкурса',
    outro: 'Жюри оценивает',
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

  function renderResults(state) {
    const standings = (state.board && state.board.standings) || [];
    if (!standings.length) return;
    if (resultsRating) {
      resultsRating.textContent = '';
      standings.forEach((row) => {
        const item = document.createElement('li');
        item.className = 'results-row';
        const place = document.createElement('span');
        place.className = 'results-place';
        place.textContent = String(row.place);
        const name = document.createElement('span');
        name.className = 'results-name';
        name.textContent = row.name || '';
        const total = document.createElement('span');
        total.className = 'results-total';
        total.textContent = String(row.total);
        item.append(place, name, total);
        resultsRating.append(item);
      });
    }
    if (resultsRockets) {
      resultsRockets.textContent = '';
      standings.slice(0, 8).forEach((row, index) => {
        const rocket = document.createElement('div');
        rocket.className = 'results-rocket';
        rocket.dataset.rank = String(index + 1);
        const label = document.createElement('span');
        label.className = 'results-rocket-name';
        label.textContent = row.name || '';
        const image = document.createElement('img');
        image.className = 'results-rocket-image';
        image.src = row.rocket || '';
        image.alt = '';
        rocket.append(label, image);
        resultsRockets.append(rocket);
      });
    }
  }

  let deadline = null;

  function renderTimer() {
    if (!timer) return;
    if (deadline === null) {
      timer.textContent = '';
      return;
    }
    const left = Math.max(0, Math.round(deadline - Date.now() / 1000));
    timer.textContent =
      String(Math.floor(left / 60)).padStart(2, '0') + ':' + String(left % 60).padStart(2, '0');
  }
  setInterval(renderTimer, 250);

  function quizDeadline(state) {
    const quiz = state.board && state.board.quiz;
    if (!state.board || !state.board.current || !quiz) return null;
    if (quiz.phase === 'think' && quiz.think_deadline) return quiz.think_deadline;
    if ((quiz.phase === 'steal' || quiz.phase === 'answering') && quiz.steal_deadline) {
      return quiz.steal_deadline;
    }
    return null;
  }

  let quizMediaKey = null;

  function renderQuizMedia(media) {
    if (!quizMedia) return;
    const items = Array.isArray(media) ? media : [];
    const key = items.map((item) => item.kind + ':' + item.path).join('|');
    if (key === quizMediaKey) return;
    quizMediaKey = key;
    quizMedia.textContent = '';
    let played = false;
    items.forEach((item) => {
      if (item.kind === 'video') {
        const video = document.createElement('video');
        video.controls = true;
        video.playsInline = true;
        video.preload = 'metadata';
        video.src = item.path;
        quizMedia.append(video);
        if (!played) {
          played = true;
          video.play().catch(() => {});
        }
      } else {
        const image = document.createElement('img');
        image.src = item.path;
        image.alt = '';
        quizMedia.append(image);
      }
    });
  }

  function renderQuizGrid(tasks) {
    const rows = [];
    const rowsByCategory = new Map();
    tasks.forEach((task) => {
      let row = rowsByCategory.get(task.category);
      if (!row) {
        row = document.createElement('div');
        row.className = 'quiz-row';
        const head = document.createElement('div');
        head.className = 'quiz-category';
        head.textContent = task.category;
        row.append(head);
        rowsByCategory.set(task.category, row);
        rows.push(row);
        quizBox.append(row);
      }
      const cell = document.createElement('div');
      cell.className = 'quiz-cell' + (task.status === 'closed' ? ' closed' : '');
      const image = document.createElement('img');
      image.className = 'quiz-cell-image';
      image.src = '/static/img/quiz/' + task.image;
      image.alt = '';
      const value = document.createElement('span');
      value.className = 'quiz-cell-value';
      value.textContent = String(task.value);
      cell.append(image, value);
      row.append(cell);
    });
    quizBox.style.setProperty('--quiz-rows', String(rows.length || 1));
  }

  function renderQuiz(board, state) {
    if (!quizBox) return;
    const tasks = (board && board.tasks) || [];
    if (!tasks.length) {
      body.dataset.scene = '';
      body.dataset.quizStage = '';
      body.dataset.quizMedia = 'no';
      quizBox.textContent = '';
      if (quizQuestion) quizQuestion.textContent = '';
      if (quizStatus) quizStatus.textContent = '';
      renderQuizMedia([]);
      return;
    }
    body.dataset.scene = 'quiz';
    body.dataset.quizStage = board.current ? 'question' : 'board';
    body.dataset.quizMedia =
      board.current && (board.current.media || []).length ? 'yes' : 'no';
    quizBox.textContent = '';
    if (!board.current) renderQuizGrid(tasks);
    if (quizQuestion) {
      quizQuestion.textContent = '';
      if (board.current) {
        const head = document.createElement('div');
        head.className = 'quiz-question-head';
        head.textContent = board.current.category + ' · ' + board.current.value;
        const text = document.createElement('div');
        text.textContent = board.current.text;
        quizQuestion.append(head, text);
      }
    }
    renderQuizMedia(board.current ? board.current.media : []);
    if (quizStatus) {
      const names = new Map((state.teams || []).map((team) => [team.id, team.name]));
      const quiz = board.quiz || {};
      const name = (id) => names.get(id) || id || '';
      if (quiz.phase === 'select') quizStatus.textContent = 'Выбирает: ' + name(quiz.chooser);
      else if (quiz.phase === 'think') quizStatus.textContent = 'Отвечает: ' + name(quiz.chooser);
      else if (quiz.phase === 'steal') quizStatus.textContent = 'Перехват';
      else if (quiz.phase === 'answering') quizStatus.textContent = 'Отвечает: ' + name(quiz.buzz);
      else if (quiz.phase === 'finished') quizStatus.textContent = 'Вопросы закончились';
      else quizStatus.textContent = '';
    }
  }

  function renderVideo(board) {
    const video = board && board.video;
    if (!video) {
      if (body.dataset.scene === 'video') body.dataset.scene = '';
      body.dataset.videoStage = '';
      if (videoEl) videoEl.removeAttribute('src');
      if (videoReference) videoReference.textContent = '';
      currentVideo = '';
      return;
    }
    body.dataset.scene = 'video';
    body.dataset.videoStage = video.revealed
      ? 'reference'
      : (video.answers_deadline ? 'answers' : 'watch');
    if (video.revealed) {
      if (videoEl) {
        videoEl.pause();
        videoEl.removeAttribute('src');
      }
      currentVideo = '';
    } else if (video.src && video.src !== currentVideo) {
      currentVideo = video.src;
      if (videoEl) {
        videoEl.src = video.src;
        videoEl.play().catch(() => {});
      }
    }
    if (videoQuestion) {
      videoQuestion.textContent = video.question || '';
    }
    if (videoReference) {
      videoReference.textContent = video.revealed ? video.reference || '' : '';
    }
    if (videoAnswers) {
      videoAnswers.textContent = '';
    }
  }

  function renderVoice(voice) {
    if (!voiceEl) return;
    if (!voice) {
      voiceEl.pause();
      voiceEl.removeAttribute('src');
      currentVoice = '';
      if (voiceText) voiceText.textContent = '';
      return;
    }
    const key = voice.line_id + '@' + voice.started_at;
    if (key !== currentVoice) {
      currentVoice = key;
      voiceEl.src = voice.src;
      voiceEl.play().catch(() => {});
    }
    if (voiceText) voiceText.textContent = voice.text || '';
  }

  if (unlockBtn) {
    unlockBtn.addEventListener('click', () => {
      const silent = new Audio(
        'data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQAAAAA='
      );
      silent.play().catch(() => {});
      unlockBtn.textContent = 'Звук включён';
      unlockBtn.disabled = true;
    });
  }

  let slidesInfo = null;

  function renderSlide() {
    if (!slide || !slidesInfo) return;
    const nowSeconds = (Date.now() + slidesInfo.offsetMs) / 1000;
    let index = Math.floor((nowSeconds - slidesInfo.started) / slidesInfo.seconds);
    index = Math.max(0, Math.min(index, slidesInfo.images.length - 1));
    slide.hidden = false;
    slide.src = slidesInfo.images[index];
  }
  setInterval(renderSlide, 1000);

  function apply(state, initial = false) {
    const paused = Boolean(state.paused);
    if (!initial && (body.dataset.paused === 'yes') !== paused) {
      location.reload();
      return;
    }
    body.dataset.paused = paused ? 'yes' : 'no';
    const prevPhase = body.dataset.phase;
    body.dataset.phase = state.phase || 'idle';
    if (title && state.contest) title.textContent = state.contest.title;
    if (description) {
      description.textContent = state.contest ? state.contest.description || '' : '';
    }
    if (message) message.textContent = MESSAGES[state.phase] || '';
    if (slide && state.slides && state.slides.images && state.slides.images.length) {
      slidesInfo = {
        images: state.slides.images,
        seconds: state.slides.seconds || 8,
        started: state.slides_started_at || state.server_now || 0,
        offsetMs: (state.server_now || 0) * 1000 - Date.now()
      };
      renderSlide();
    } else {
      slidesInfo = null;
      if (slide) slide.hidden = true;
    }
    const quizEnd = quizDeadline(state);
    if (quizEnd !== null) {
      body.dataset.quizTimer = 'yes';
      if (typeof state.server_now === 'number') {
        deadline = quizEnd - state.server_now + Date.now() / 1000;
      } else {
        deadline = quizEnd;
      }
    } else {
      body.dataset.quizTimer = 'no';
      if (typeof state.server_now === 'number') {
        deadline = state.work_remaining > 0 ? state.server_now + state.work_remaining : null;
      }
    }
    renderTimer();
    if (state.teams) renderBoard(state.teams);
    renderResults(state);
    if (state.board && state.board.winner && title) {
      const winner = (state.teams || []).find((team) => team.id === state.board.winner);
      if (winner) title.textContent = winner.name + ' — победитель';
    }
    renderQuiz(state.board, state);
    renderVideo(state.board);
    renderVoice(state.voice);
    if (window.ContestAudio) {
      window.ContestAudio.render(state.audio || null);
      if (state.sound) window.ContestAudio.renderSound(state.sound, state.server_now);
    }
    if (state.phase === 'audio' && state.contest) {
      if (prevPhase !== 'audio' || (initial && !intro)) {
        startAudioIntro(state.contest.kind, !initial);
      }
    } else if (state.phase === 'work' && state.contest) {
      if (prevPhase === 'audio' && intro) {
        if (!CONTEST_SCENE_KINDS.includes(state.contest.kind)) {
          clearAudioIntro();
        }
      } else if (prevPhase !== 'work' || initial) {
        if (CONTEST_SCENE_KINDS.includes(state.contest.kind)) {
          startIntro(state.contest.kind, !initial);
        } else if (!initial && !reducedMotion) {
          startIntro(state.contest.kind);
        }
      }
    } else if (prevPhase === 'work' && intro && intro.persistent) {
      startShrink();
    }
    syncMainScene();
  }

  const initial = document.getElementById('initial-state');
  if (initial) {
    try {
      apply(JSON.parse(initial.textContent), true);
    } catch (error) {
      // initial snapshot is optional; SSE will refresh the scene
    }
  }

  const source = new EventSource('/screen/events');
  source.onmessage = (event) => apply(JSON.parse(event.data));
})();
