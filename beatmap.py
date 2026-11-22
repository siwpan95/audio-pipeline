#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""节拍时间轴导出阶段（反哺 OpenFilm one-prompt 的 audio.json 格式）。

`audio-pipeline` 负责拆歌 / 分轨 / 混音，但下游做音画对齐时还需要一份
**确定的时间轴事件流**。本模块读 one-prompt 风格 `audio.json`
（beats / downbeats / onsets / sections），输出按时间排序的 JSONL：

    {"t": 1.086, "type": "downbeat", "value": null}
    {"t": 1.100, "type": "onset", "value": {"kind": "kick", "strength": 1.5}}
    {"t": 7.800, "type": "section", "value": "verse1a"}

同一份输入永远得到逐字节相同的输出（无时间戳、无绝对音频路径），可以直接
作为流水线中间产物入库、做 diff、喂给下游视频生成器。
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

REQUIRED = ('duration', 'bpm', 'beat_period', 'beats', 'downbeats',
            'sections', 'fps', 'rms', 'low', 'mid', 'high', 'onsets')


@dataclass(frozen=True)
class Timeline:
    duration: float
    bpm: float
    beats: tuple[float, ...]
    downbeats: tuple[float, ...]
    sections: tuple[dict, ...]
    onsets: dict[str, tuple[tuple[float, float], ...]]

    @classmethod
    def load(cls, path: str | Path) -> 'Timeline':
        return cls.from_dict(json.loads(Path(path).read_text(encoding='utf-8')))

    @classmethod
    def from_dict(cls, data: dict) -> 'Timeline':
        missing = [k for k in REQUIRED if k not in data]
        if missing:
            raise ValueError(f'audio.json 缺字段: {", ".join(missing)}')
        return cls(
            duration=float(data['duration']), bpm=float(data['bpm']),
            beats=tuple(float(v) for v in data['beats']),
            downbeats=tuple(float(v) for v in data['downbeats']),
            sections=tuple(dict(s) for s in data['sections']),
            onsets={str(k): tuple((float(a), float(b)) for a, b in v)
                    for k, v in data['onsets'].items()},
        )


def _fmt(t: float) -> float:
    """固定 4 位小数，避免浮点尾差让 diff 抖。"""
    return round(float(t), 4)


def events(timeline: Timeline) -> list[dict]:
    """展开成确定顺序的事件列表；同 t 按 type / value 字典序排。"""
    out: list[dict] = []
    for t in timeline.beats:
        out.append({'t': _fmt(t), 'type': 'beat', 'value': None})
    for t in timeline.downbeats:
        out.append({'t': _fmt(t), 'type': 'downbeat', 'value': None})
    for kind, pairs in timeline.onsets.items():
        for at, strength in pairs:
            out.append({'t': _fmt(at), 'type': 'onset',
                        'value': {'kind': kind, 'strength': _fmt(strength)}})
    for s in timeline.sections:
        out.append({'t': _fmt(s['start']), 'type': 'section', 'value': str(s['name'])})
    out.sort(key=lambda e: (e['t'], e['type'], json.dumps(e['value'], sort_keys=True)))
    return out


def to_jsonl(timeline: Timeline, path: str | Path) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(''.join(json.dumps(e, ensure_ascii=False, sort_keys=True) + '\n'
                         for e in events(timeline)), encoding='utf-8')
    return p


def selfcheck() -> int:
    tl = Timeline.from_dict({
        'duration': 4.0, 'bpm': 60.0, 'beat_period': 1.0,
        'beats': [1.0, 0.0], 'downbeats': [0.0],
        'sections': [{'name': 'verse', 'start': 2.0, 'end': 4.0}],
        'fps': 2, 'rms': [0, 0], 'low': [0, 0], 'mid': [0, 0], 'high': [0, 0],
        'onsets': {'kick': [[1.0, 0.9]]},
    })
    ev = events(tl)
    assert [e['t'] for e in ev] == sorted(e['t'] for e in ev)
    assert ev[0]['t'] == 0.0
    print(f'BEATMAP_SELFCHECK_PASSED ({len(ev)} events)')
    return 0


def main(argv: Iterable[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description='audio.json → 节拍事件 JSONL')
    ap.add_argument('audio_json', nargs='?')
    ap.add_argument('--out', help='输出 events.jsonl 路径')
    ap.add_argument('--selfcheck', action='store_true')
    args = ap.parse_args(list(argv) if argv is not None else None)
    if args.selfcheck:
        return selfcheck()
    if not args.audio_json or not args.out:
        ap.error('需要 <audio.json> 与 --out <events.jsonl>')
    tl = Timeline.load(args.audio_json)
    p = to_jsonl(tl, args.out)
    print(f'BEATMAP_OK {p} ({len(events(tl))} events)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
