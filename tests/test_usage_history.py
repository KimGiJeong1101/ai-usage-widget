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


WEEK_RESET = datetime(2026, 12, 21, 1, 0)  # 이번 주는 12월 14일 01:00에 시작
WEEK_START = WEEK_RESET - timedelta(days=7)


def _weekly(at, weekly, reset=WEEK_RESET):
    return UsageData(session_percent=0, week_percent=weekly,
                     limits=[LimitInfo("weekly_all", weekly, reset)], fetched_at=at)


def test_weekly_outlook_not_fooled_by_morning_burst_after_overnight_gap(history):
    """2026-12-14 실제 사례: 새벽 1시에 리셋, PC가 꺼져 있다가 9시부터 기록, 10:04에 4%.
    예전 계산은 출근 후 한 시간 속도를 밤낮없이 쓴다고 보고 "내일 오후 2시쯤 도달"이라고 했다."""
    history.record(_weekly(datetime(2026, 12, 14, 9, 0), 0))
    history.record(_weekly(datetime(2026, 12, 14, 10, 4), 4))

    o = history.outlook("weekly_all", now=datetime(2026, 12, 14, 10, 4))

    assert o.state == "wait"


def test_weekly_outlook_uses_average_since_week_start(history):
    # 시작 24시간 뒤 12% -> 시간당 0.5%. 남은 144시간이면 12 + 72 = 84%로 리셋 전엔 안 닿는다.
    # 기록은 마지막 한 건뿐이어도 된다(시작 시각에 0%였다는 걸 알기 때문).
    now = WEEK_START + timedelta(hours=24)
    history.record(_weekly(now, 12))

    o = history.outlook("weekly_all", now=now)

    assert o.state == "safe"
    assert o.projected == 84


def test_weekly_outlook_reaches_when_average_is_fast(history):
    # 시작 20시간 뒤 40% -> 시간당 2%. 남은 60%는 30시간 뒤.
    now = WEEK_START + timedelta(hours=20)
    history.record(_weekly(now, 40))

    o = history.outlook("weekly_all", now=now)

    assert o.state == "reach"
    assert o.reach_at == now + timedelta(hours=30)
    assert o.blocked == WEEK_RESET - (now + timedelta(hours=30))


def test_weekly_outlook_waits_for_first_12_hours_of_week(history):
    history.record(_weekly(WEEK_START + timedelta(hours=11, minutes=59), 30))
    assert history.outlook("weekly_all", now=WEEK_START + timedelta(hours=12)).state == "wait"

    history.record(_weekly(WEEK_START + timedelta(hours=12), 30))
    assert history.outlook("weekly_all", now=WEEK_START + timedelta(hours=12)).state != "wait"


def test_weekly_outlook_waits_without_reset_time(history):
    now = WEEK_START + timedelta(hours=30)
    history.record(_weekly(now, 20, reset=None))

    assert history.outlook("weekly_all", now=now).state == "wait"


def test_weekly_outlook_idle_at_zero_percent(history):
    now = WEEK_START + timedelta(hours=30)
    history.record(_weekly(now, 0))

    assert history.outlook("weekly_all", now=now).state == "idle"


def test_weekly_outlook_ignores_record_older_than_a_day(history):
    """앱이 하루 넘게 꺼져 있었으면 마지막 기록을 지금 값으로 믿지 않는다."""
    history.record(_weekly(WEEK_START + timedelta(hours=30), 20))

    assert history.outlook("weekly_all", now=WEEK_START + timedelta(hours=55)).state == "wait"


def test_weekly_outlook_waits_when_record_is_from_last_week(history):
    """마지막 기록의 리셋 시각이 이미 지났으면(지난주 기록) 그 주 기준으로 예측하지 않는다."""
    history.record(_weekly(WEEK_RESET - timedelta(hours=2), 70))

    assert history.outlook("weekly_all", now=WEEK_RESET + timedelta(hours=1)).state == "wait"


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
