import pytest

from bluestaq.data.utc_time import UTCTime
from bluestaq.service.errors import ConflictError, NotFoundError, ValidationError
from bluestaq.service.fields import CONFIG as FIELDS
from bluestaq.service.notes import CONFIG, Note
from web import models
from web.views import note_service as notes, team_service as teams, user_service as users

pytestmark = pytest.mark.django_db

MARKDOWN = "# Standup\n\n- item one\n- item two  \n\n    indented code\n"
MORNING = UTCTime(2026, 12, 2, 9, 0)
EVENING = UTCTime(2026, 12, 2, 21, 30)


def make_user(n=0):
	return users.create({"name": f"User {n}", "email": f"user{n}@example.com"}).id


def make_team(point_of_contact, name="Platform"):
	return teams.create({"name": name, "point_of_contact": point_of_contact}).id


def at(monkeypatch, time):
	"""Pins UTCTime.now(), which otherwise only moves once a minute."""
	monkeypatch.setattr(UTCTime, "now", classmethod(lambda cls, tz=None: time))


def test_create_returns_the_note_with_its_id_and_modify_time(monkeypatch):
	user = make_user()
	team = make_team(user)
	at(monkeypatch, MORNING)
	note = notes.create({"team": team, "title": "  Standup notes ", "contents": MARKDOWN, "last_modify_user": user})
	assert note == Note(id=note.id, team=team, title="Standup notes", contents=MARKDOWN, last_modify_user=user, modify_time=MORNING)
	assert note.id is not None
	assert notes.get(note.id) == note


@pytest.mark.parametrize("contents", [MARKDOWN, "", "   ", "\n\ttabbed\n", "trailing spaces  "])
def test_contents_are_kept_exactly_as_sent(contents):
	user = make_user()
	note = notes.create({"team": make_team(user), "title": "Standup notes", "contents": contents, "last_modify_user": user})
	assert notes.get(note.id).contents == contents


@pytest.mark.parametrize("change, fields", [
	({"title": "   "}, {"title": "must not be blank"}),
	({"title": 7}, {"title": "must be a string"}),
	({"title": "x" * (CONFIG.TITLE_MAX_LENGTH + 1)}, {"title": "must be at most 200 characters"}),
	({"contents": None}, {"contents": "must be a string"}),
	({"contents": ["# Standup"]}, {"contents": "must be a string"}),
	({"contents": "x" * (CONFIG.CONTENTS_MAX_LENGTH + 1)}, {"contents": "must be at most 100000 characters"}),
	({"team": "1"}, {"team": "must be a team id"}),
	({"team": None}, {"team": "must be a team id"}),
	({"team": FIELDS.ID_MAX + 1}, {"team": "must be a team id"}),
	({"last_modify_user": True}, {"last_modify_user": "must be a user id"}),
	({"last_modify_user": None}, {"last_modify_user": "must be a user id"}),
	({"id": 4}, {"id": "read-only"}),
	({"modify_time": "2026-01-01T00:00:00Z"}, {"modify_time": "read-only"}),
	({"author": 1}, {"author": "unknown field"}),
	({"title": "", "contents": 5, "author": 1}, {"title": "must not be blank", "contents": "must be a string", "author": "unknown field"}),
])
def test_create_reports_every_bad_field(change, fields):
	data = {"team": 1, "title": "Standup notes", "contents": MARKDOWN, "last_modify_user": 1, **change}
	with pytest.raises(ValidationError) as raised:
		notes.create(data)
	assert raised.value.fields == fields


def test_every_field_is_required():
	with pytest.raises(ValidationError) as raised:
		notes.create({})
	assert raised.value.fields == {"team": "required", "title": "required", "contents": "required", "last_modify_user": "required"}


def test_the_team_and_user_a_note_names_must_exist():
	with pytest.raises(ValidationError) as raised:
		notes.create({"team": 901, "title": "Standup notes", "contents": MARKDOWN, "last_modify_user": 902})
	assert raised.value.fields == {"team": "team 901 does not exist", "last_modify_user": "user 902 does not exist"}
	assert models.Note.objects.count() == 0


def test_the_modifying_user_need_not_be_on_the_team():
	lead, outsider = make_user(0), make_user(1)
	team = teams.create({"name": "Platform", "point_of_contact": lead, "members": [lead]}).id
	note = notes.create({"team": team, "title": "Standup notes", "contents": MARKDOWN, "last_modify_user": outsider})
	assert note.last_modify_user == outsider


def test_update_replaces_every_field_and_moves_the_modify_time(monkeypatch):
	author, editor = make_user(0), make_user(1)
	platform, research = make_team(author, "Platform"), make_team(author, "Research")
	at(monkeypatch, MORNING)
	note = notes.create({"team": platform, "title": "Standup notes", "contents": MARKDOWN, "last_modify_user": author})

	at(monkeypatch, EVENING)
	updated = notes.update(note.id, {"team": research, "title": "Retro notes", "contents": "## Retro\n", "last_modify_user": editor})

	assert updated == Note(id=note.id, team=research, title="Retro notes", contents="## Retro\n", last_modify_user=editor, modify_time=EVENING)
	assert notes.get(note.id) == updated


def test_an_update_that_changes_nothing_still_moves_the_modify_time(monkeypatch):
	user = make_user()
	data = {"team": make_team(user), "title": "Standup notes", "contents": MARKDOWN, "last_modify_user": user}
	at(monkeypatch, MORNING)
	note = notes.create(data)
	at(monkeypatch, EVENING)
	assert notes.update(note.id, data).modify_time == EVENING


def test_update_is_complete_so_every_field_is_required(monkeypatch):
	user = make_user()
	at(monkeypatch, MORNING)
	note = notes.create({"team": make_team(user), "title": "Standup notes", "contents": MARKDOWN, "last_modify_user": user})
	at(monkeypatch, EVENING)
	with pytest.raises(ValidationError) as raised:
		notes.update(note.id, {"title": "Retro notes", "contents": "## Retro\n"})
	assert raised.value.fields == {"team": "required", "last_modify_user": "required"}
	assert notes.get(note.id) == note


def test_update_naming_an_unknown_team_or_user_changes_nothing(monkeypatch):
	user = make_user()
	at(monkeypatch, MORNING)
	note = notes.create({"team": make_team(user), "title": "Standup notes", "contents": MARKDOWN, "last_modify_user": user})
	at(monkeypatch, EVENING)
	with pytest.raises(ValidationError) as raised:
		notes.update(note.id, {"team": 901, "title": "Retro notes", "contents": "## Retro\n", "last_modify_user": 902})
	assert raised.value.fields == {"team": "team 901 does not exist", "last_modify_user": "user 902 does not exist"}
	assert notes.get(note.id) == note


def test_delete_removes_the_note_and_leaves_its_team_and_user():
	user = make_user()
	team = make_team(user)
	note = notes.create({"team": team, "title": "Standup notes", "contents": MARKDOWN, "last_modify_user": user})
	notes.delete(note.id)
	with pytest.raises(NotFoundError):
		notes.get(note.id)
	assert teams.get(team).id == team and users.get(user).id == user


@pytest.mark.parametrize("note_id", [999, 0, -1, FIELDS.ID_MAX + 1, 10 ** 30])
def test_unknown_id_is_not_found(note_id):
	data = {"team": 1, "title": "Standup notes", "contents": MARKDOWN, "last_modify_user": 1}
	for call in (notes.get, notes.delete, lambda id: notes.update(id, data)):
		with pytest.raises(NotFoundError):
			call(note_id)


def test_deleting_the_last_modify_user_keeps_the_note_without_one(monkeypatch):
	lead, editor = make_user(0), make_user(1)
	team = make_team(lead)
	at(monkeypatch, MORNING)
	kept = notes.create({"team": team, "title": "Standup notes", "contents": MARKDOWN, "last_modify_user": editor})
	other = notes.create({"team": team, "title": "Retro notes", "contents": "## Retro\n", "last_modify_user": lead})

	at(monkeypatch, EVENING)
	users.delete(editor)

	assert notes.get(kept.id) == Note(id=kept.id, team=team, title="Standup notes", contents=MARKDOWN, last_modify_user=None, modify_time=MORNING)
	assert notes.get(other.id) == other


def test_a_note_without_a_last_modify_user_gets_one_on_its_next_update():
	lead, editor = make_user(0), make_user(1)
	team = make_team(lead)
	note = notes.create({"team": team, "title": "Standup notes", "contents": MARKDOWN, "last_modify_user": editor})
	users.delete(editor)
	updated = notes.update(note.id, {"team": team, "title": "Standup notes", "contents": MARKDOWN, "last_modify_user": lead})
	assert updated.last_modify_user == lead


def test_a_team_with_notes_cannot_be_deleted():
	user = make_user()
	team = make_team(user)
	first = notes.create({"team": team, "title": "Standup notes", "contents": MARKDOWN, "last_modify_user": user})
	second = notes.create({"team": team, "title": "Retro notes", "contents": "## Retro\n", "last_modify_user": user})

	with pytest.raises(ConflictError) as raised:
		teams.delete(team)
	assert raised.value.references == {"notes": [first.id, second.id]}
	assert teams.get(team).id == team

	notes.delete(first.id)
	notes.delete(second.id)
	teams.delete(team)
	with pytest.raises(NotFoundError):
		teams.get(team)


def test_the_note_service_reaches_only_its_own_store():
	assert not hasattr(notes, "user_store") and not hasattr(notes, "team_store")
	assert notes.user_service is users and notes.team_service is teams
	assert users.note_service is notes and teams.note_service is notes
