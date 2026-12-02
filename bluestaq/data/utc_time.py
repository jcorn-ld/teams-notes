import datetime

import pytz
from dateutil.relativedelta import relativedelta


class UTCTime(datetime.datetime):
	TIME_ZONE = pytz.timezone("UTC")
	FRIDAY = 4
	SATURDAY = 5
	SUNDAY = 6

	def __new__(cls, year=None, month=None, day=None, hour=0, minute=0, second=0, microsecond=0, tzinfo=None):
		if isinstance(year, (bytes, bytearray)):
			# Called by pickle
			self = super().__new__(cls, year)
		else:
			self = super().__new__(cls, year=year, month=month, day=day, hour=hour, minute=minute, second=0, microsecond=0, tzinfo=None)
		# No tz attach here: datetime is immutable, so replace() returned a discarded copy on 3.11 and on 3.13
		# (where replace() re-enters this constructor for subclasses) it recursed until the process died.
		return self

	@staticmethod
	def from_timestamp(milliseconds=None):
		time = milliseconds / 1000
		date_time = datetime.datetime.fromtimestamp(time).astimezone(UTCTime.TIME_ZONE)
		utc_time = UTCTime(date_time.year, date_time.month, date_time.day, date_time.hour, date_time.minute,
							 date_time.second)
		return utc_time

	@classmethod
	def now(cls, tz=None):
		# The one addition to the NYSETime copy: datetime.now() is the machine's local time, which is UTC only
		# where the process zone happens to be UTC.
		return UTCTime.from_timestamp(datetime.datetime.now(datetime.timezone.utc).timestamp() * 1000)

	def plus_delta(self, years=0, months=0, weeks=0, days=0, hours=0, minutes=0, seconds=0):
		new_date = self + relativedelta(years=years, weeks=weeks, months=months, days=days, hours=hours, minutes=minutes, seconds=seconds)
		return new_date