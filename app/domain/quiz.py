from __future__ import annotations

from dataclasses import dataclass, field

STEAL_SECONDS = 30


@dataclass
class QuizState:
    questions: dict[str, str]
    chooser: str
    fallback_chooser: str
    current: str | None = None
    phase: str = "select"
    think_deadline: float | None = None
    steal_deadline: float | None = None
    excluded: list[str] = field(default_factory=list)
    buzz: str | None = None


def think_seconds(value: int) -> int:
    if value <= 20:
        return 10
    if value == 30:
        return 15
    return 20


def start_quiz(questions: dict[str, str], first_chooser: str, fallback_chooser: str, now: float) -> QuizState:
    quiz = QuizState(questions=dict(questions), chooser=first_chooser, fallback_chooser=fallback_chooser)
    if "open" not in quiz.questions.values():
        quiz.phase = "finished"
    return quiz


def select_question(quiz: QuizState, task_id: str, team_id: str, value: int, now: float) -> QuizState:
    if quiz.phase != "select" or team_id != quiz.chooser:
        return quiz
    if quiz.questions.get(task_id) != "open":
        return quiz
    quiz.current = task_id
    quiz.phase = "think"
    quiz.think_deadline = now + think_seconds(value)
    quiz.steal_deadline = None
    quiz.excluded = []
    quiz.buzz = None
    return quiz


def _close(quiz: QuizState, chooser: str) -> None:
    if quiz.current is not None:
        quiz.questions[quiz.current] = "closed"
    quiz.current = None
    quiz.think_deadline = None
    quiz.steal_deadline = None
    quiz.buzz = None
    quiz.excluded = []
    quiz.chooser = chooser
    quiz.phase = "finished" if "open" not in quiz.questions.values() else "select"


def _open_steal(quiz: QuizState, team_id: str, now: float) -> None:
    quiz.phase = "steal"
    quiz.think_deadline = None
    quiz.steal_deadline = now + STEAL_SECONDS
    quiz.excluded = [team_id]
    quiz.buzz = None


def judge(quiz: QuizState, team_id: str, correct: bool, value: int, now: float) -> tuple[QuizState, dict]:
    outcome = {"award": None, "penalty": None}
    if quiz.phase == "think":
        if team_id != quiz.chooser:
            return quiz, outcome
        if correct:
            outcome["award"] = (team_id, value)
            _close(quiz, quiz.chooser)
        else:
            outcome["penalty"] = (team_id, value)
            _open_steal(quiz, team_id, now)
        return quiz, outcome
    if quiz.phase == "answering":
        if team_id != quiz.buzz:
            return quiz, outcome
        if correct:
            outcome["award"] = (team_id, value)
            _close(quiz, team_id)
        else:
            outcome["penalty"] = (team_id, value)
            quiz.excluded.append(team_id)
            quiz.buzz = None
            if quiz.steal_deadline is not None and now < quiz.steal_deadline:
                quiz.phase = "steal"
            else:
                _close(quiz, quiz.fallback_chooser)
        return quiz, outcome
    return quiz, outcome


def judge_partial(
    quiz: QuizState, team_id: str, points: int, now: float
) -> tuple[QuizState, dict]:
    outcome = {"award": None, "penalty": None}
    if quiz.phase == "think" and team_id == quiz.chooser:
        outcome["award"] = (team_id, points)
        _close(quiz, quiz.chooser)
    elif quiz.phase == "answering" and team_id == quiz.buzz:
        outcome["award"] = (team_id, points)
        _close(quiz, team_id)
    return quiz, outcome


def buzz(quiz: QuizState, team_id: str, now: float) -> QuizState:
    if quiz.phase != "steal" or quiz.buzz is not None or team_id in quiz.excluded:
        return quiz
    quiz.buzz = team_id
    quiz.phase = "answering"
    return quiz


def tick(quiz: QuizState, now: float) -> QuizState:
    if quiz.phase == "think" and quiz.think_deadline is not None and now >= quiz.think_deadline:
        _open_steal(quiz, quiz.chooser, now)
    elif quiz.phase == "steal" and quiz.steal_deadline is not None and now >= quiz.steal_deadline:
        _close(quiz, quiz.fallback_chooser)
    return quiz
