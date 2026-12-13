from app.domain.quiz import buzz, judge, judge_partial, select_question, start_quiz, tick


def _in_think(team="t1", value=10, now=0.0):
    quiz = start_quiz({"q1": "open", "q2": "open"}, team, now=now)
    return select_question(quiz, "q1", team, value, now=now)


def _in_steal():
    quiz = _in_think("t1", 20, 0.0)
    quiz, _ = judge(quiz, "t1", False, 20, now=0.0)
    return quiz


def test_think_time_by_value():
    quiz = start_quiz({"q1": "open"}, "t1", now=0.0)
    assert select_question(quiz, "q1", "t1", 30, now=10.0).think_deadline == 25.0


def test_correct_keeps_chooser_and_closes_question():
    quiz, out = judge(_in_think("t1", 10, 0.0), "t1", True, 10, now=5.0)
    assert quiz.phase == "select" and quiz.chooser == "t1"
    assert quiz.questions["q1"] == "closed"
    assert out == {"award": ("t1", 10), "penalty": None}


def test_wrong_opens_steal_budget():
    quiz, out = judge(_in_think("t1", 20, 0.0), "t1", False, 20, now=5.0)
    assert quiz.phase == "steal" and quiz.steal_deadline == 35.0 and quiz.excluded == ["t1"]
    assert out == {"award": None, "penalty": ("t1", 20)}


def test_first_buzz_wins_and_duplicate_ignored():
    quiz = _in_steal()
    quiz = buzz(quiz, "t2", now=11.0)
    quiz = buzz(quiz, "t3", now=11.1)
    assert quiz.buzz == "t2" and quiz.phase == "answering"


def test_wrong_stealer_excluded_and_chain_continues():
    quiz = buzz(_in_steal(), "t2", now=11.0)
    quiz, _ = judge(quiz, "t2", False, 20, now=12.0)
    assert quiz.phase == "steal" and "t2" in quiz.excluded and quiz.buzz is None
    assert quiz.steal_deadline == 30.0


def test_budget_expiry_returns_choice_to_original_chooser():
    quiz = tick(_in_steal(), 31.0)
    assert quiz.phase == "select" and quiz.chooser == "t1" and quiz.questions["q1"] == "closed"


def test_wrong_stealer_after_deadline_returns_choice_to_original_chooser():
    quiz = buzz(_in_steal(), "t2", now=11.0)
    quiz, out = judge(quiz, "t2", False, 20, now=31.0)
    assert quiz.phase == "select" and quiz.chooser == "t1"
    assert out == {"award": None, "penalty": ("t2", 20)}


def test_last_question_finishes():
    quiz = start_quiz({"q1": "open"}, "t1", now=0.0)
    quiz = select_question(quiz, "q1", "t1", 10, now=0.0)
    quiz, _ = judge(quiz, "t1", True, 10, now=1.0)
    assert quiz.phase == "finished"


def test_partial_award_closes_question_and_keeps_chooser():
    quiz, out = judge_partial(_in_think("t1", 10, 0.0), "t1", 4, now=1.0)
    assert out == {"award": ("t1", 4), "penalty": None}
    assert quiz.questions["q1"] == "closed" and quiz.phase == "select"
    assert quiz.chooser == "t1"


def test_partial_award_after_steal_makes_buzzer_chooser():
    quiz = buzz(_in_steal(), "t2", now=11.0)
    quiz, out = judge_partial(quiz, "t2", 5, now=12.0)
    assert out == {"award": ("t2", 5), "penalty": None}
    assert quiz.chooser == "t2"
