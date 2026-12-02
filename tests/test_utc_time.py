import datetime

from bluestaq.data.utc_time import UTCTime


def test_now_is_utc_whatever_zone_the_machine_is_in():
	expected = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
	now = UTCTime.now()
	assert isinstance(now, UTCTime)
	assert now.tzinfo is None
	assert abs((expected - now).total_seconds()) < 120   # now() drops the seconds, so allow a minute either side


def test_constructor_drops_seconds_and_microseconds():
	time = UTCTime(2026, 12, 2, 22, 41, 46, 449123)
	assert (time.hour, time.minute, time.second, time.microsecond) == (22, 41, 0, 0)


def test_from_timestamp_converts_to_utc():
	instant = datetime.datetime(2026, 12, 2, 22, 41, 46, tzinfo=datetime.timezone.utc)
	assert UTCTime.from_timestamp(instant.timestamp() * 1000) == UTCTime(2026, 12, 2, 22, 41)


def test_plus_delta_rolls_over_the_year():
	assert UTCTime(2026, 12, 31, 23, 30).plus_delta(hours=1) == UTCTime(2027, 1, 1, 0, 30)
