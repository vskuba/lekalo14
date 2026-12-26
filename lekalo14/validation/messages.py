"""The checks of what comes over the pipe from a child."""
from __future__ import annotations

from .base import MAX_PATH, MAX_TEXT, _BadChild


def _safe_text(value, limit: int = MAX_TEXT) -> str:
    """A text field from a child: a plain string of a sane length."""
    if type(value) is not str or len(value) > limit:
        raise _BadChild("a validator that sends one valid answer")
    return value


def _check_error(error, text_lines: int, source_lines: int) -> dict:
    """Check one error object from a child: its kind, keys, line and texts."""
    kind = error.get("kind") if type(error) is dict else None
    words = {"view": ("expected", "fix"), "answer": ("expected", "fix"),
             "load": ("type", "message"), "exception": ("type", "message")}.get(
                 kind if type(kind) is str else "")
    if words is None or set(error) - {"kind", "line", *words} or not all(word in error for word in words):
        raise _BadChild("a validator that sends one valid answer")
    line = error.get("line", 1)
    if type(line) is not int or not 1 <= line <= (text_lines if words[0] == "expected" else source_lines):
        raise _BadChild("a validator that sends one valid answer")
    for word in words:
        _safe_text(error[word])
    return {**error, "line": line}


def _check_answer(answer, text_lines: int, source_lines: int) -> dict:
    """Check one answer object from a child: exactly answer or error."""
    if type(answer) is not dict:
        raise _BadChild("a validator that returns True or the text of the error")
    keys = set(answer)
    if keys == {"answer"}:
        value = answer["answer"]
        if value is True:
            return {"answer": True}
        if type(value) is not str or not value or len(value) > MAX_TEXT:
            raise _BadChild("a validator that returns True or the text of the error")
        return {"answer": value}
    if keys == {"error"}:
        return {"error": _check_error(answer["error"], text_lines, source_lines)}
    raise _BadChild("a validator that returns True or the text of the error")


def _check_child_message(payload, ident: int, *, text_lines: list[int] | None = None,
                         source_lines: int = 1) -> dict:
    """The one shape check for every message of a child: a read, or an answer for every file."""
    if type(payload) is not dict:
        raise _BadChild("a validator that sends one JSON object per answer")
    if type(payload.get("id")) is not int or payload.get("id") != ident:
        raise _BadChild("a validator that answers the request it was asked")
    if text_lines is None:
        if set(payload) != {"id", "read"}:
            raise _BadChild("a validator that sends one valid answer")
        _safe_text(payload.get("read"), MAX_PATH)
        return payload
    answers = payload.get("answers")
    if set(payload) != {"id", "answers"} or type(answers) is not list \
            or len(answers) != len(text_lines):
        raise _BadChild("a validator that answers every file")
    return {"id": ident, "answers": [_check_answer(answer, limit, source_lines)
                                     for answer, limit in zip(answers, text_lines)]}


def _view_error(line: int, expected: str, fix: str) -> dict:
    """One ViewError as the parent sends it over the pipe."""
    return {"type": "ViewError", "line": line, "expected": expected, "fix": fix}


def _file_missing(message: str) -> dict:
    """One FileNotFoundError as the parent sends it over the pipe."""
    return {"type": "FileNotFoundError", "message": message}


def _broken(expected: str) -> dict:
    """One child failure in the same shape as a validator error."""
    return {"kind": "child", "expected": expected, "fix": "fix the validator", "line": 1}


def _item_lines(item: dict) -> int:
    """The number of lines in the text a child judges for one answer."""
    texts = []
    sample = item.get("sample")
    if sample is not None:
        texts.extend(text for _path, text in sample if type(text) is str)
    elif type(item.get("text")) is str:
        texts.append(item["text"])
    return max([text.count("\n") + 1 for text in texts] + [1])

