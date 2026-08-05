import pytest

from sleuth.llm import LLMError, extract_json


def test_plain_object():
    assert extract_json('{"a": 1}') == {"a": 1}


def test_array():
    assert extract_json('["one", "two"]') == ["one", "two"]


def test_fenced_json():
    assert extract_json('```json\n{"x": true}\n```') == {"x": True}


def test_prose_around_json():
    text = 'Sure! Here are the queries:\n["python gil", "python threads"]\nHope that helps.'
    assert extract_json(text) == ["python gil", "python threads"]


def test_nested_braces_in_strings():
    text = 'noise {"q": "a } b", "n": [1, 2]} trailing'
    assert extract_json(text) == {"q": "a } b", "n": [1, 2]}


def test_no_json_raises():
    with pytest.raises(LLMError):
        extract_json("there is nothing structured here")
