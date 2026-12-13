"""사용량 기록 저장, 소진 예측·남은 세션 수, 하루별 사용량 계산을 확인한다.

예측과 그래프는 화면에 "몇 시쯤 한도 도달", "화요일에 몇 %p"처럼 사실처럼
보여지는 값이라, 기록이 부족하거나 리셋이 끼었을 때 엉뚱한 값을 내지 않는지가
중요하다. 실제 사용자 폴더 대신 pytest의 임시 폴더에 기록 파일을 만든다.
"""

from datetime import datetime, timedelta

import pytest

from usage_widget import main
from usage_widget.fetcher import LimitInfo, UsageData
from usage_widget.usage_history import UsageHistory

T0 = datetime(2026, 12, 10, 12, 0)
RESET = datetime(2026, 12, 10, 16, 0)


def _usage(at, session, weekly=10, session_reset=RESET):
    return UsageData(
        session_percent=session,
        week_percent=weekly,
        limits=[
            LimitInfo("session", session, session_reset),
            LimitInfo("weekly_all", weekly, datetime(2026, 12, 14, 7, 0)),
        ],
        fetched_at=at,
    )


@pytest.fixture
def history(tmp_path):
    return UsageHistory(tmp_path / "history.sqlite3")


def test_outlook_reach_from_steady_rate(history):
    # 30분 동안 20% -> 35%: 2분에 1%. 남은 65%는 130분 뒤인 14:40에 닿는다.
    for minute, pct in [(0, 20), (10, 25), (20, 30), (30, 35)]:
        history.record(_usage(T0 + timedelta(minutes=minute), pct))
    o = history.outlook(now=T0 + timedelta(minutes=30))
    assert o.state == "reach"
    assert o.reach_at == datetime(2026, 12, 10, 14, 40)
    assert o.blocked == timedelta(minutes=80)
    assert o.resets_at == RESET


def test_outlook_safe_when_reset_comes_first(history):
    # 1시간에 10%씩이면 16:00 리셋 전에 100%에 닿지 않는다. 12:30에 25%,
    # 남은 3시간 30분 동안 35%가 더 올라 리셋 때 약 60%.
    history.record(_usage(T0, 20))
    history.record(_usage(T0 + timedelta(minutes=30), 25))
    o = history.outlook(now=T0 + timedelta(minutes=30))
    assert o.state == "safe"
    assert o.projected == 60
    assert o.reach_at is None


def test_outlook_waits_with_too_little_history(history):
    assert history.outlook(now=T0).state == "wait", "기록이 하나도 없는데 예측했다"
    history.record(_usage(T0, 20))
    history.record(_usage(T0 + timedelta(minutes=5), 40))
    o = history.outlook(now=T0 + timedelta(minutes=5))
    assert o.state == "wait", "5분짜리 기록으로 예측했다"
    assert o.percent == 40


def test_outlook_idle_and_full(history):
    history.record(_usage(T0, 30))
    history.record(_usage(T0 + timedelta(minutes=20), 30))
    o = history.outlook(now=T0 + timedelta(minutes=20))
    assert (o.state, o.percent) == ("idle", 30), "사용량이 그대로인데 예측했다"
    history.record(_usage(T0 + timedelta(minutes=40), 100))
    o = history.outlook(now=T0 + timedelta(minutes=40))
    assert (o.state, o.resets_at) == ("full", RESET)


def test_outlook_ignores_samples_before_reset(history):
    # 리셋 전 90%와 리셋 뒤 기록이 섞이면 속도가 음수가 된다. 리셋 뒤 기록만 써야 한다.
    old_reset = T0 + timedelta(minutes=5)
    history.record(_usage(T0, 90, session_reset=old_reset))
    for minute, pct in [(10, 0), (20, 10), (30, 20)]:
        history.record(_usage(T0 + timedelta(minutes=minute), pct, session_reset=T0 + timedelta(hours=5)))
    o = history.outlook(now=T0 + timedelta(minutes=30))
    assert o.state == "reach"
    # 20분에 20% -> 1분에 1%, 남은 80%는 80분 뒤
    assert o.reach_at == T0 + timedelta(minutes=110)


def test_outlook_tolerates_jittery_reset_time(history):
    # API의 리셋 시각은 요청마다 조금씩 흔들린다. 같은 구간으로 봐야 한다.
    for minute, pct in [(0, 20), (30, 35)]:
        history.record(_usage(T0 + timedelta(minutes=minute), pct, session_reset=RESET + timedelta(seconds=minute)))
    assert history.outlook(now=T0 + timedelta(minutes=30)).state == "reach"


def test_weekly_outlook_uses_last_day_of_history(history):
    # 30시간 전 10%는 24시간 밖이라 빼야 한다. 20시간 전 40% -> 지금 60%: 1시간에 1%,
    # 남은 40%는 40시간 뒤(12월 12일 04:00)로 12월 14일 리셋보다 먼저 닿는다.
    history.record(_usage(T0 - timedelta(hours=30), 0, weekly=10))
    history.record(_usage(T0 - timedelta(hours=20), 0, weekly=40))
    history.record(_usage(T0, 0, weekly=60))
    o = history.outlook("weekly_all", now=T0)
    assert o.state == "reach"
    assert o.reach_at == T0 + timedelta(hours=40)


def test_weekly_outlook_needs_an_hour_of_history(history):
    history.record(_usage(T0, 0, weekly=40))
    history.record(_usage(T0 + timedelta(minutes=30), 0, weekly=45))
    assert history.outlook("weekly_all", now=T0 + timedelta(minutes=30)).state == "wait", \
        "30분짜리 기록으로 주간을 예측했다"


def _record_session(history, start, weekly_from, session_gain, weekly_gain):
    """5시간 세션 하나를 기록한다: 세션은 0%에서 session_gain까지, 그동안 주간은
    weekly_from에서 weekly_gain만큼 오른다."""
    reset = start + timedelta(hours=5)
    for step in range(3):
        history.record(_usage(start + timedelta(hours=step), session_gain * step // 2,
                              weekly=weekly_from + weekly_gain * step // 2, session_reset=reset))


def test_sessions_left_from_past_sessions(history):
    # 세션 50%p마다 주간 5%p -> 꽉 찬 세션 한 번 = 주간 10%p. 주간 25%면 75 / 10 = 7.5번.
    for i in range(3):
        _record_session(history, T0 + timedelta(hours=6 * i), 10 + 5 * i, 50, 5)
    assert history.sessions_left(now=T0 + timedelta(hours=18)) == pytest.approx(7.5)


def test_sessions_left_waits_for_enough_sessions(history):
    # 세션이 10%p 미만 오른 세션은 세지 않는다. 제대로 쓴 세션이 2번뿐이면 아직 모른다.
    _record_session(history, T0, 10, 50, 5)
    _record_session(history, T0 + timedelta(hours=6), 15, 50, 5)
    _record_session(history, T0 + timedelta(hours=12), 20, 4, 1)
    assert history.sessions_left(now=T0 + timedelta(hours=18)) is None


def test_daily_usage_sums_increases_and_handles_reset(history):
    day1 = datetime(2026, 12, 8, 9, 0)
    history.record(_usage(day1, 0, weekly=10))
    history.record(_usage(day1 + timedelta(hours=3), 0, weekly=25))  # 12월 8일 +15
    history.record(_usage(day1 + timedelta(days=1), 0, weekly=30))   # 12월 9일 +5
    history.record(_usage(day1 + timedelta(days=2), 0, weekly=95))   # 12월 10일 +65
    history.record(_usage(day1 + timedelta(days=2, hours=2), 0, weekly=4))  # 리셋 뒤 4% 사용
    daily = dict(history.daily_usage(days=7, now=datetime(2026, 12, 10, 18, 0)))
    assert daily[datetime(2026, 12, 8).date()] == 15
    assert daily[datetime(2026, 12, 9).date()] == 5
    assert daily[datetime(2026, 12, 10).date()] == 69
    assert daily[datetime(2026, 12, 7).date()] is None, "기록 없는 날을 0으로 꾸몄다"
    assert len(daily) == 7


def test_old_records_are_pruned(history):
    history.record(_usage(T0 - timedelta(days=9), 50))
    history.record(_usage(T0, 20))
    daily = dict(history.daily_usage(days=7, now=T0))
    assert all(v is None for d, v in daily.items() if d != T0.date())
    # 지워졌는지 직접 확인
    assert history._samples("session", None, T0 - timedelta(days=30)) == [(T0, 20, RESET)]


def test_scoped_limits_are_kept_apart(history):
    usage = UsageData(0, 0, limits=[
        LimitInfo("weekly_scoped", 40, None, model="Fable"),
        LimitInfo("weekly_scoped", 70, None, model="Other"),
    ], fetched_at=T0)
    history.record(usage)
    assert [p for _, p, _ in history._samples("weekly_scoped", "Fable", T0 - timedelta(days=1))] == [40]


def test_record_failure_does_not_break_refresh(monkeypatch, tmp_path):
    # 기록 파일 자리에 폴더가 있으면 SQLite가 열지 못한다. 예외가 밖으로
    # 새지 않고 _history_error에 남아야 한다.
    bad = tmp_path / "is_a_dir"
    bad.mkdir()
    monkeypatch.setattr(main, "usage_history_path", lambda: bad)
    monkeypatch.setattr(main, "_history_error", None)
    main._record_history(_usage(T0, 10))
    assert main._history_error

    good = tmp_path / "ok.sqlite3"
    monkeypatch.setattr(main, "usage_history_path", lambda: good)
    main._record_history(_usage(T0, 10))
    assert main._history_error is None, "저장이 다시 되면 오류 표시가 지워져야 한다"
