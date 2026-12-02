"""
Persistence tier: the rows behind the `bluestaq` domain objects. Only `web/stores.py` reads or writes them.
Rules (formats, uniqueness of team names, what may be deleted) are checked in `bluestaq.service.*`, not here.
"""

from django.db import models

from bluestaq.service.notes import CONFIG as NOTES
from bluestaq.service.teams import CONFIG as TEAMS
from bluestaq.service.users import CONFIG as USERS


class User(models.Model):
	name = models.CharField(max_length=USERS.NAME_MAX_LENGTH)
	email = models.CharField(max_length=USERS.EMAIL_MAX_LENGTH, unique=True)
	creation_time = models.DateTimeField()


class Team(models.Model):
	name = models.CharField(max_length=TEAMS.NAME_MAX_LENGTH)
	point_of_contact = models.ForeignKey(User, on_delete=models.PROTECT)


class TeamMember(models.Model):
	"""Join table: one row per (team, user). It surfaces only as the `members` list of a team."""
	team = models.ForeignKey(Team, on_delete=models.CASCADE)
	user = models.ForeignKey(User, on_delete=models.PROTECT)

	class Meta:
		constraints = [models.UniqueConstraint(fields=["team", "user"], name="team_member_unique")]


class Note(models.Model):
	team = models.ForeignKey(Team, on_delete=models.PROTECT)
	title = models.CharField(max_length=NOTES.TITLE_MAX_LENGTH)
	contents = models.TextField()
	last_modify_user = models.ForeignKey(User, null=True, on_delete=models.PROTECT)
	modify_time = models.DateTimeField()
