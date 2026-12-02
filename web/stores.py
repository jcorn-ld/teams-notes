"""
The only code that touches the ORM: turns `bluestaq` domain objects into rows and back, and stores them.
No business rules here: an object is stored as given, and a lookup matches exactly what it is handed.
Each store is called only by its own service (UserStore by UserService, TeamStore by TeamService,
NoteStore by NoteService).
"""

import datetime

from django.db import transaction
from django.db.models import Value
from django.db.models.functions import Lower

from bluestaq.data.utc_time import UTCTime
from bluestaq.service.notes import Note
from bluestaq.service.teams import Team
from bluestaq.service.users import User
from web import models


class UserStore:
	def insert(self, user):
		row = models.User.objects.create(name=user.name, email=user.email, creation_time=to_row_time(user.creation_time))
		return user_from_row(row)

	def get(self, user_id):
		row = models.User.objects.filter(pk=user_id).first()
		return user_from_row(row) if row else None

	def get_by_email(self, email):
		row = models.User.objects.filter(email=email).first()
		return user_from_row(row) if row else None

	def existing_ids(self, user_ids):
		"""The subset of `user_ids` that are stored users."""
		return set(models.User.objects.filter(pk__in=set(user_ids)).values_list("pk", flat=True))

	def update(self, user):
		row = models.User.objects.get(pk=user.id)
		row.name = user.name
		row.email = user.email
		row.save()
		return user_from_row(row)

	def delete(self, user_id):
		models.User.objects.filter(pk=user_id).delete()


class TeamStore:
	@transaction.atomic
	def insert(self, team):
		row = models.Team.objects.create(name=team.name, point_of_contact_id=team.point_of_contact)
		models.TeamMember.objects.bulk_create(models.TeamMember(team=row, user_id=user_id) for user_id in team.members)
		return self.get(row.pk)

	def get(self, team_id):
		row = models.Team.objects.filter(pk=team_id).first()
		return team_from_row(row) if row else None

	def get_by_name(self, name):
		"""
		Find by name ignoring case: one query on lower(name). The database lowers both sides so that they
		fold the same way (SQLite folds ASCII letters only; Python's lower() folds more).
		"""
		row = models.Team.objects.annotate(lower_name=Lower("name")).filter(lower_name=Lower(Value(name))).first()
		return team_from_row(row) if row else None

	@transaction.atomic
	def update(self, team):
		"""
		Writes the team row, then makes the join rows match `team.members`: rows of users no longer listed
		are deleted, rows for new users are inserted, and the rows of users who stay are left untouched.
		"""
		models.Team.objects.filter(pk=team.id).update(name=team.name, point_of_contact_id=team.point_of_contact)
		rows = models.TeamMember.objects.filter(team_id=team.id)
		current = set(rows.values_list("user_id", flat=True))
		wanted = set(team.members)
		rows.filter(user_id__in=current - wanted).delete()
		models.TeamMember.objects.bulk_create(
			models.TeamMember(team_id=team.id, user_id=user_id) for user_id in sorted(wanted - current)
		)
		return self.get(team.id)

	def delete(self, team_id):
		"""The team's join rows go with it (CASCADE)."""
		models.Team.objects.filter(pk=team_id).delete()

	def ids_with_point_of_contact(self, user_id):
		return list(models.Team.objects.filter(point_of_contact_id=user_id).order_by("pk").values_list("pk", flat=True))

	def ids_with_member(self, user_id):
		rows = models.TeamMember.objects.filter(user_id=user_id).order_by("team_id")
		return list(rows.values_list("team_id", flat=True))


class NoteStore:
	def insert(self, note):
		row = models.Note.objects.create(
			team_id=note.team, title=note.title, contents=note.contents,
			last_modify_user_id=note.last_modify_user, modify_time=to_row_time(note.modify_time),
		)
		return note_from_row(row)

	def get(self, note_id):
		row = models.Note.objects.filter(pk=note_id).first()
		return note_from_row(row) if row else None

	def update(self, note):
		models.Note.objects.filter(pk=note.id).update(
			team_id=note.team, title=note.title, contents=note.contents,
			last_modify_user_id=note.last_modify_user, modify_time=to_row_time(note.modify_time),
		)
		return self.get(note.id)

	def delete(self, note_id):
		models.Note.objects.filter(pk=note_id).delete()

	def ids_for_team(self, team_id):
		return list(models.Note.objects.filter(team_id=team_id).order_by("pk").values_list("pk", flat=True))

	def clear_last_modify_user(self, user_id):
		models.Note.objects.filter(last_modify_user_id=user_id).update(last_modify_user=None)


def user_from_row(row):
	return User(id=row.pk, name=row.name, email=row.email, creation_time=from_row_time(row.creation_time))


def team_from_row(row):
	members = models.TeamMember.objects.filter(team_id=row.pk).order_by("user_id").values_list("user_id", flat=True)
	return Team(id=row.pk, name=row.name, point_of_contact=row.point_of_contact_id, members=list(members))


def note_from_row(row):
	return Note(
		id=row.pk, team=row.team_id, title=row.title, contents=row.contents,
		last_modify_user=row.last_modify_user_id, modify_time=from_row_time(row.modify_time),
	)


def to_row_time(value):
	"""UTCTime carries no zone; the ORM (USE_TZ) wants UTC attached."""
	return datetime.datetime(value.year, value.month, value.day, value.hour, value.minute, tzinfo=datetime.timezone.utc)


def from_row_time(value):
	value = value.astimezone(datetime.timezone.utc)
	return UTCTime(value.year, value.month, value.day, value.hour, value.minute)
