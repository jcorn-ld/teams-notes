import pytest

from bluestaq.service.errors import ConflictError, NotFoundError, ValidationError
from bluestaq.service.fields import CONFIG as FIELDS
from bluestaq.service.teams import CONFIG, Team
from web import models
from web.views import team_service as teams, user_service as users

pytestmark = pytest.mark.django_db


def make_users(count):
	"""Ids of `count` new users, ascending."""
	return [users.create({"name": f"User {n}", "email": f"user{n}@example.com"}).id for n in range(count)]


def member_rows(team_id):
	"""user id -> primary id of the join row."""
	return dict(models.TeamMember.objects.filter(team_id=team_id).values_list("user_id", "pk"))


def test_create_returns_the_team_with_sorted_members():
	a, b, c = make_users(3)
	team = teams.create({"name": "  Platform ", "point_of_contact": a, "members": [c, a, b]})
	assert team == Team(id=team.id, name="Platform", point_of_contact=a, members=[a, b, c])
	assert teams.get(team.id) == team


def test_create_without_members_makes_an_empty_team():
	(a,) = make_users(1)
	assert teams.create({"name": "Platform", "point_of_contact": a}).members == []
	assert teams.create({"name": "Research", "point_of_contact": a, "members": []}).members == []


def test_point_of_contact_need_not_be_a_member():
	a, b = make_users(2)
	team = teams.create({"name": "Platform", "point_of_contact": a, "members": [b]})
	assert team.point_of_contact == a and team.members == [b]


@pytest.mark.parametrize("data, fields", [
	({}, {"name": "required", "point_of_contact": "required"}),
	({"name": "", "point_of_contact": 1}, {"name": "must not be blank"}),
	({"name": "x" * (CONFIG.NAME_MAX_LENGTH + 1), "point_of_contact": 1}, {"name": "must be at most 100 characters"}),
	({"name": "Platform", "point_of_contact": "1"}, {"point_of_contact": "must be a user id"}),
	({"name": "Platform", "point_of_contact": True}, {"point_of_contact": "must be a user id"}),
	({"name": "Platform", "point_of_contact": 1.0}, {"point_of_contact": "must be a user id"}),
	({"name": "Platform", "point_of_contact": 0}, {"point_of_contact": "must be a user id"}),
	({"name": "Platform", "point_of_contact": FIELDS.ID_MAX + 1}, {"point_of_contact": "must be a user id"}),
	({"name": "Platform", "point_of_contact": None}, {"point_of_contact": "must be a user id"}),
	({"name": "Platform", "point_of_contact": 1, "members": "1,2"}, {"members": "must be a list of user ids"}),
	({"name": "Platform", "point_of_contact": 1, "members": [1, "2"]}, {"members": "must be a list of user ids"}),
	({"name": "Platform", "point_of_contact": 1, "members": [1, None]}, {"members": "must be a list of user ids"}),
	({"name": "Platform", "point_of_contact": 1, "members": [3, 1, 3, 2, 1]}, {"members": "duplicate user ids: 1, 3"}),
	({"name": "Platform", "point_of_contact": 1, "id": 4}, {"id": "read-only"}),
	({"name": "Platform", "point_of_contact": 1, "owner": 1}, {"owner": "unknown field"}),
])
def test_create_reports_every_bad_field(data, fields):
	with pytest.raises(ValidationError) as raised:
		teams.create(data)
	assert raised.value.fields == fields


def test_users_named_by_a_team_must_exist():
	a, b = make_users(2)
	with pytest.raises(ValidationError) as raised:
		teams.create({"name": "Platform", "point_of_contact": 901, "members": [a, 903, b, 902]})
	assert raised.value.fields == {"point_of_contact": "user 901 does not exist", "members": "unknown user ids: 902, 903"}
	assert models.Team.objects.count() == 0


def test_name_is_unique_ignoring_case_and_keeps_its_casing():
	(a,) = make_users(1)
	team = teams.create({"name": "Platform", "point_of_contact": a})
	assert teams.get(team.id).name == "Platform"
	for name in ("Platform", "platform", "PLATFORM", " plATform "):
		with pytest.raises(ConflictError) as raised:
			teams.create({"name": name, "point_of_contact": a})
		assert raised.value.fields == {"name": "already in use"}
	assert models.Team.objects.count() == 1


def test_update_treats_members_as_the_complete_list():
	a, b, c, d = make_users(4)
	team = teams.create({"name": "Platform", "point_of_contact": a, "members": [a, b, c]})
	before = member_rows(team.id)

	updated = teams.update(team.id, {"name": "Platform", "point_of_contact": a, "members": [a, c, d]})

	assert updated.members == [a, c, d]
	assert teams.get(team.id) == updated
	after = member_rows(team.id)
	assert set(after) == {a, c, d}
	assert after[a] == before[a] and after[c] == before[c]   # the rows of users who stay are untouched
	assert after[d] not in before.values()
	assert users.get(b).id == b                               # leaving a team does not delete the user


def test_update_replaces_name_and_point_of_contact():
	a, b = make_users(2)
	team = teams.create({"name": "Platform", "point_of_contact": a, "members": [a]})
	updated = teams.update(team.id, {"name": "Core Platform", "point_of_contact": b, "members": [a]})
	assert updated == Team(id=team.id, name="Core Platform", point_of_contact=b, members=[a])


def test_update_requires_members_and_an_empty_list_empties_the_team():
	a, b = make_users(2)
	team = teams.create({"name": "Platform", "point_of_contact": a, "members": [a, b]})
	with pytest.raises(ValidationError) as raised:
		teams.update(team.id, {"name": "Platform", "point_of_contact": a})
	assert raised.value.fields == {"members": "required"}
	assert teams.get(team.id).members == [a, b]
	assert teams.update(team.id, {"name": "Platform", "point_of_contact": a, "members": []}).members == []
	assert member_rows(team.id) == {}


def test_update_with_an_unknown_user_changes_nothing():
	a, b = make_users(2)
	team = teams.create({"name": "Platform", "point_of_contact": a, "members": [a, b]})
	with pytest.raises(ValidationError) as raised:
		teams.update(team.id, {"name": "Renamed", "point_of_contact": a, "members": [a, 999]})
	assert raised.value.fields == {"members": "unknown user ids: 999"}
	assert teams.get(team.id) == team


def test_update_may_recase_its_own_name_but_not_take_another():
	(a,) = make_users(1)
	platform = teams.create({"name": "Platform", "point_of_contact": a})
	research = teams.create({"name": "Research", "point_of_contact": a})
	assert teams.update(platform.id, {"name": "PLATFORM", "point_of_contact": a, "members": []}).name == "PLATFORM"
	with pytest.raises(ConflictError) as raised:
		teams.update(research.id, {"name": "platform", "point_of_contact": a, "members": []})
	assert raised.value.fields == {"name": "already in use"}
	assert teams.get(research.id) == research


def test_delete_removes_the_team_and_its_memberships_but_not_the_users():
	a, b = make_users(2)
	team = teams.create({"name": "Platform", "point_of_contact": a, "members": [a, b]})
	teams.delete(team.id)
	with pytest.raises(NotFoundError):
		teams.get(team.id)
	assert models.TeamMember.objects.count() == 0
	assert users.get(a).id == a and users.get(b).id == b


@pytest.mark.parametrize("team_id", [999, 0, -1, FIELDS.ID_MAX + 1, 10 ** 30])
def test_unknown_id_is_not_found(team_id):
	for call in (teams.get, teams.delete, lambda id: teams.update(id, {"name": "Platform", "point_of_contact": 1, "members": []})):
		with pytest.raises(NotFoundError):
			call(team_id)
