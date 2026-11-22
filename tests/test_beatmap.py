# -*- coding: utf-8 -*-
"""节拍事件导出测试。"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from beatmap import Timeline, events, main, to_jsonl


def _data() -> dict:
    return {
        'duration': 4.0, 'bpm': 60.0, 'beat_period': 1.0,
        'beats': [1.0, 0.0], 'downbeats': [0.0],
        'sections': [{'name': 'verse', 'start': 2.0, 'end': 4.0}],
        'fps': 2, 'rms': [0, 0], 'low': [0, 0], 'mid': [0, 0], 'high': [0, 0],
        'onsets': {'kick': [[1.0, 0.9]], 'snare': [[2.0, 0.5]]},
    }


def test_missing_field_fails():
    with pytest.raises(ValueError, match='缺字段'):
        Timeline.from_dict({'duration': 1})


def test_events_sorted_and_typed():
    ev = events(Timeline.from_dict(_data()))
    assert [e['t'] for e in ev] == sorted(e['t'] for e in ev)
    types = {e['type'] for e in ev}
    assert types == {'beat', 'downbeat', 'onset', 'section'}
    assert any(e['value'] == {'kind': 'kick', 'strength': 0.9} for e in ev)
    assert any(e['value'] == 'verse' for e in ev)


def test_jsonl_deterministic(tmp_path: Path):
    tl = Timeline.from_dict(_data())
    a = to_jsonl(tl, tmp_path / 'a.jsonl')
    b = to_jsonl(tl, tmp_path / 'nested' / 'b.jsonl')
    assert a.read_bytes() == b.read_bytes()
    assert all(json.loads(line) for line in a.read_text(encoding='utf-8').splitlines())


def test_cli_roundtrip(tmp_path: Path):
    src = tmp_path / 'audio.json'
    src.write_text(json.dumps(_data()), encoding='utf-8')
    out = tmp_path / 'events.jsonl'
    assert main([str(src), '--out', str(out)]) == 0
    assert len(out.read_text(encoding='utf-8').splitlines()) == 6
    assert main(['--selfcheck']) == 0
