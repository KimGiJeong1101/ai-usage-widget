"""사용량 기록을 PC에 저장하고, 그 기록으로 소진 예측과 하루별 사용량을 계산한다.

갱신할 때마다(기본 60초) 한도별 퍼센트를 SQLite 파일 한 개에 쌓는다. 파일은
설정 파일과 같은 사용자 데이터 폴더에 둔다. SQLite는 파이썬 표준 라이브러리
(sqlite3)라 따로 설치할 것이 없다.

호출마다 연결을 새로 열고 닫는다. 갱신 스레드와 팝업(화면) 스레드가 동시에
부를 수 있는데, sqlite3 연결 객체는 만든 스레드에서만 쓸 수 있어서 공유하지
않는 편이 단순하다. 1분에 한 번 정도라 여는 비용은 문제가 되지 않는다.

시각은 이 프로젝트의 다른 곳(fetcher)과 같이 시간대 정보 없는 로컬 시각이다.
"""

import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import List, Optional, Tuple

from usage_widget.fetcher import UsageData

# 하루별 막대가 7일을 보여 주므로, 첫날의 시작 기준값을 구할 하루를 더해 8일을 둔다.
RETENTION = timedelta(days=8)
# 예측은 최근 이 시간 안의 기록으로 "지금 속도"를 잰다. 너무 길면 한참 전에
# 몰아 쓴 것이 섞이고, 너무 짧으면 퍼센트가 정수라 속도가 들쭉날쭉하다.
FORECAST_LOOKBACK = timedelta(minutes=60)
# 기록이 이보다 짧은 구간뿐이면 속도를 믿을 수 없어서 예측하지 않는다.
FORECAST_MIN_SPAN = timedelta(minutes=10)
# 주간 한도는 리셋 시각에 0%에서 시작해 7일 동안 간다(API 이름도 seven_day). 그래서
# 속도를 "이번 주 시작부터 지금까지의 평균"으로 잰다. 최근 기록 구간으로 재면 PC가
# 밤새 꺼져 있던 날, 출근 후 한 시간 동안의 속도를 밤낮없이 쓰는 것처럼 계산해서
# 4% 쓴 아침에 "내일 한도 도달"이라고 했다(2026-12-14).
WEEK_LENGTH = timedelta(days=7)
# 주가 시작되고 이만큼 지나기 전에는 평균이 몇 시간 치뿐이라 크게 튀어서 예측하지 않는다.
WEEKLY_MIN_ELAPSED = timedelta(hours=12)
# 주간은 마지막 기록 하나만 쓰는데, 그 기록이 이보다 오래됐으면(앱이 꺼져 있었음) 믿지 않는다.
WEEKLY_LATEST_WITHIN = timedelta(hours=24)
# "세션 몇 번 더"는 세션이 이만큼 이상 오른 세션이 이 횟수 이상 쌓였을 때만 계산한다.
# 조금 쓰고 만 세션까지 세면 비율이 정수 퍼센트 오차에 휘둘린다.
SESSION_MIN_GAIN = 10
SESSIONS_NEEDED = 3
# API가 주는 리셋 시각은 요청마다 조금씩 흔들린다(main.py의 _limit_alert_levels
# 설명 참고). 이 차이 안이면 같은 한도 구간으로 본다.
_SAME_WINDOW_TOLERANCE = timedelta(minutes=5)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS samples (
    ts TEXT NOT NULL,
    kind TEXT NOT NULL,
    model TEXT,
    percent INTEGER NOT NULL,
    resets_at TEXT
);
CREATE INDEX IF NOT EXISTS samples_kind_ts ON samples (kind, ts);
"""


@dataclass
class Outlook:
    """한 한도의 "지금 속도라면" 상황. state는 다음 중 하나다.

    - "full": 이미 100%
    - "reach": 지금 속도로 계속 쓰면 reach_at에 100%에 닿는다. blocked는 그 뒤
      리셋까지 못 쓰는 시간(리셋 시각을 모르면 None)
    - "safe": 리셋 전에는 안 닿는다. projected는 리셋 때 예상 퍼센트
    - "idle": 최근에 오르지 않았다
    - "wait": 기록이 모자라 속도를 모른다
    """

    state: str
    percent: Optional[int] = None
    resets_at: Optional[datetime] = None
    reach_at: Optional[datetime] = None
    blocked: Optional[timedelta] = None
    projected: Optional[int] = None


def _parse(value: Optional[str]) -> Optional[datetime]:
    return datetime.fromisoformat(value) if value else None


class UsageHistory:
    def __init__(self, path: Path):
        self._path = Path(path)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._path)
        conn.executescript(_SCHEMA)
        return conn

    def record(self, usage: UsageData) -> None:
        """한도마다 한 줄씩 저장하고, 보관 기간이 지난 기록은 지운다."""
        ts = usage.fetched_at
        rows = [
            (ts.isoformat(), limit.kind, limit.model, limit.percent,
             limit.resets_at.isoformat() if limit.resets_at else None)
            for limit in usage.limits
        ]
        conn = self._connect()
        try:
            with conn:
                conn.executemany("INSERT INTO samples VALUES (?, ?, ?, ?, ?)", rows)
                conn.execute("DELETE FROM samples WHERE ts < ?", ((ts - RETENTION).isoformat(),))
        finally:
            conn.close()

    def _samples(self, kind: str, model: Optional[str], since: datetime) -> List[Tuple[datetime, int, Optional[datetime]]]:
        # 읽기만 하는 쪽(팝업)이 기록 파일을 새로 만들지 않게 한다. 아직 한 번도
        # 저장하지 않았으면 기록이 없는 것과 같다.
        if not self._path.exists():
            return []
        conn = self._connect()
        try:
            cur = conn.execute(
                "SELECT ts, percent, resets_at FROM samples WHERE kind = ? AND model IS ? AND ts >= ? ORDER BY ts",
                (kind, model, since.isoformat()),
            )
            return [(datetime.fromisoformat(ts), percent, _parse(resets)) for ts, percent, resets in cur]
        finally:
            conn.close()

    def outlook(self, kind: str = "session", model: Optional[str] = None,
                now: Optional[datetime] = None) -> Outlook:
        """지금 속도로 한도 상황을 예측한다(Outlook 설명 참고).
        세션은 최근 1시간 기록의 속도, 주간은 이번 주 시작부터의 평균 속도를 쓴다."""
        now = now or datetime.now()
        is_session = kind == "session"
        samples = self._samples(kind, model, now - (FORECAST_LOOKBACK if is_session else WEEKLY_LATEST_WITHIN))
        if not samples:
            return Outlook("wait")
        last_ts, last_pct, last_resets = samples[-1]
        if last_pct >= 100:
            return Outlook("full", last_pct, last_resets)
        if is_session:
            # 리셋을 사이에 둔 기록이 섞이면 속도가 음수나 엉뚱한 값이 되므로,
            # 마지막 기록과 같은 한도 구간의 기록만 쓴다.
            window = [s for s in samples if _same_window(s[2], last_resets)]
            first_ts, first_pct, _ = window[0]
            span = last_ts - first_ts
            if span < FORECAST_MIN_SPAN:
                return Outlook("wait", last_pct, last_resets)
            rate = (last_pct - first_pct) / span.total_seconds()  # 초당 퍼센트
        else:
            # 리셋 시각을 모르거나 이미 지났으면(지난주 기록) 이번 주 시작을 알 수 없다.
            if last_resets is None or last_resets <= now:
                return Outlook("wait", last_pct, last_resets)
            elapsed = last_ts - (last_resets - WEEK_LENGTH)
            if elapsed < WEEKLY_MIN_ELAPSED:
                return Outlook("wait", last_pct, last_resets)
            rate = last_pct / elapsed.total_seconds()
        if rate <= 0:
            return Outlook("idle", last_pct, last_resets)
        reach_at = last_ts + timedelta(seconds=(100 - last_pct) / rate)
        if last_resets is not None and reach_at >= last_resets:
            projected = last_pct + rate * (last_resets - last_ts).total_seconds()
            # 리셋 직전에 닿는 경우 반올림으로 100%가 되면 "여유"와 어긋나서 99에서 멈춘다.
            return Outlook("safe", last_pct, last_resets, projected=min(99, round(projected)))
        blocked = last_resets - reach_at if last_resets is not None else None
        return Outlook("reach", last_pct, last_resets, reach_at=reach_at, blocked=blocked)

    def sessions_left(self, now: Optional[datetime] = None) -> Optional[float]:
        """지금 주간 한도로 5시간 세션을 꽉 채워(0→100%) 몇 번 더 쓸 수 있는지.

        지난 세션들 동안 세션이 오른 양과 그 사이 주간(전체)이 오른 양의 비율로
        "꽉 찬 세션 한 번 = 주간 몇 %p"를 구하고, 남은 주간 퍼센트를 그 값으로
        나눈다. 쓰는 모델을 구분하지 못해 평균값이다. SESSION_MIN_GAIN 이상
        오른 세션이 SESSIONS_NEEDED번 이상 쌓이기 전에는 None."""
        now = now or datetime.now()
        since = now - RETENTION
        sessions = self._samples("session", None, since)
        weekly = {ts: percent for ts, percent, _ in self._samples("weekly_all", None, since)}
        if not sessions or not weekly:
            return None
        # 세션 기록을 리셋 구간별로 나눈다.
        windows: List[List[Tuple[datetime, int]]] = []
        last_resets = object()
        for ts, percent, resets in sessions:
            if not windows or not _same_window(resets, last_resets):
                windows.append([])
            windows[-1].append((ts, percent))
            last_resets = resets
        session_gain = weekly_gain = 0
        counted = 0
        for window in windows:
            gain = window[-1][1] - window[0][1]
            if gain < SESSION_MIN_GAIN:
                continue
            # 두 한도는 한 번에 같이 저장하므로 같은 시각의 주간 기록을 짝지을 수 있다.
            paired = [weekly[ts] for ts, _ in window if ts in weekly]
            w_gain = 0
            for before, after in zip(paired, paired[1:]):
                # 줄었으면 그 사이 주간이 리셋된 것이라 리셋 뒤 0%부터 다시 쓴 양을 더한다.
                w_gain += after - before if after >= before else after
            session_gain += gain
            weekly_gain += w_gain
            counted += 1
        if counted < SESSIONS_NEEDED or weekly_gain <= 0:
            return None
        per_session = weekly_gain / session_gain * 100  # 꽉 찬 세션 한 번에 주간 몇 %p
        latest_weekly = weekly[max(weekly)]
        return max(0, 100 - latest_weekly) / per_session

    def daily_usage(self, kind: str = "weekly_all", model: Optional[str] = None, days: int = 7,
                    now: Optional[datetime] = None) -> List[Tuple[date, Optional[int]]]:
        """최근 days일(오늘 포함) 동안 날마다 몇 %p를 썼는지. 그날 기록이 하나도
        없으면 0이 아니라 None이다(앱이 꺼져 있어서 모르는 날).

        이웃한 두 기록의 차이를 뒤쪽 기록의 날짜에 더한다. 그래서 앱이 밤새
        꺼져 있었다면 그동안 쓴 양은 다음 날 첫 기록에 몰린다. 차이가 음수면
        그 사이에 리셋된 것이라, 리셋 뒤 0%부터 다시 쓴 양(뒤쪽 퍼센트)을 더한다."""
        now = now or datetime.now()
        first_day = now.date() - timedelta(days=days - 1)
        # 첫날 첫 기록의 차이를 구하려고 하루 전 기록부터 읽는다.
        since = datetime.combine(first_day - timedelta(days=1), datetime.min.time())
        samples = self._samples(kind, model, since)
        totals = {first_day + timedelta(days=i): None for i in range(days)}
        previous = None
        for ts, percent, _ in samples:
            day = ts.date()
            if day in totals:
                if totals[day] is None:
                    totals[day] = 0
                if previous is not None:
                    delta = percent - previous
                    totals[day] += delta if delta >= 0 else percent
            previous = percent
        return list(totals.items())


def _same_window(a: Optional[datetime], b: Optional[datetime]) -> bool:
    if a is None or b is None:
        return a is b
    return abs(a - b) <= _SAME_WINDOW_TOLERANCE
