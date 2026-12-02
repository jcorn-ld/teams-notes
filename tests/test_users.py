import pytest

from bluestaq.data.utc_time import UTCTime
from bluestaq.service.errors import ConflictError, NotFoundError, ValidationError
from bluestaq.service.fields import CONFIG as FIELDS
from bluestaq.service.users import CONFIG, User
from web import models
from web.views import team_service as teams, user_service as users

pytestmark = pytest.mark.django_db


def ada():
	return users.create({"name": "Ada Lovelace", "email": "ada@example.com"})


def test_create_assigns_id_and_creation_time_and_normalizes():
	before = UTCTime.now()
	user = users.create({"name": "  Ada Lovelace ", "email": " Ada@Example.COM "})
	assert isinstance(user, User)
	assert user.id is not None
	assert user.name == "Ada Lovelace"
	assert user.email == "ada@example.com"
	assert isinstance(user.creation_time, UTCTime)
	assert before <= user.creation_time <= UTCTime.now()
	assert users.get(user.id) == user


@pytest.mark.parametrize("data, fields", [
	({}, {"name": "required", "email": "required"}),
	({"name": "Ada"}, {"email": "required"}),
	({"name": "   ", "email": "ada@example.com"}, {"name": "must not be blank"}),
	({"name": 7, "email": "ada@example.com"}, {"name": "must be a string"}),
	({"name": "x" * (CONFIG.NAME_MAX_LENGTH + 1), "email": "ada@example.com"}, {"name": "must be at most 100 characters"}),
	({"name": "Ada", "email": None}, {"email": "must be a string"}),
	({"name": "Ada", "email": "ada"}, {"email": "must be a valid email address"}),
	({"name": "Ada", "email": "ada@example"}, {"email": "must be a valid email address"}),
	({"name": "Ada", "email": "ada @example.com"}, {"email": "must be a valid email address"}),
	({"name": "Ada", "email": "a@b@example.com"}, {"email": "must be a valid email address"}),
	({"name": "Ada", "email": "ada@example.com", "id": 9}, {"id": "read-only"}),
	({"name": "Ada", "email": "ada@example.com", "creation_time": "2026-01-01T00:00:00Z"}, {"creation_time": "read-only"}),
	({"name": "Ada", "email": "ada@example.com", "role": "admin"}, {"role": "unknown field"}),
	({"name": "", "email": "nope", "role": "admin"}, {"name": "must not be blank", "email": "must be a valid email address", "role": "unknown field"}),
])
def test_create_reports_every_bad_field(data, fields):
	with pytest.raises(ValidationError) as raised:
		users.create(data)
	assert raised.value.fields == fields


def test_email_is_unique_ignoring_case():
	ada()
	with pytest.raises(ConflictError) as raised:
		users.create({"name": "Another Ada", "email": "ADA@example.com"})
	assert raised.value.fields == {"email": "already in use"}


@pytest.mark.parametrize("first, second", [
	("bob@edify.com", "BoB@edify.com"),
	("BoB@edify.com", "bob@edify.com"),
	("BoB@edify.com", "BOB@EDIFY.COM"),
])
def test_email_match_ignores_case_whichever_form_is_created_first(first, second):
	assert users.create({"name": "Bob", "email": first}).email == "bob@edify.com"
	with pytest.raises(ConflictError) as raised:
		users.create({"name": "Bob", "email": second})
	assert raised.value.fields == {"email": "already in use"}
	assert models.User.objects.count() == 1


def test_two_users_may_share_a_name():
	first = ada()
	second = users.create({"name": "Ada Lovelace", "email": "ada.two@example.com"})
	assert first.id != second.id


def test_update_replaces_name_and_email_only():
	user = ada()
	updated = users.update(user.id, {"name": "Ada King", "email": "Countess@Example.com"})
	assert updated == User(id=user.id, name="Ada King", email="countess@example.com", creation_time=user.creation_time)
	assert users.get(user.id) == updated


def test_update_is_complete_so_every_field_is_required():
	user = ada()
	with pytest.raises(ValidationError) as raised:
		users.update(user.id, {"name": "Ada King"})
	assert raised.value.fields == {"email": "required"}
	assert users.get(user.id) == user


def test_update_may_keep_its_own_email_but_not_take_another():
	user = ada()
	other = users.create({"name": "Grace Hopper", "email": "grace@example.com"})
	assert users.update(user.id, {"name": "Ada King", "email": "ada@example.com"}).name == "Ada King"
	with pytest.raises(ConflictError):
		users.update(other.id, {"name": "Grace Hopper", "email": "ada@example.com"})
	assert users.get(other.id) == other


@pytest.mark.parametrize("user_id", [999, 0, -1, FIELDS.ID_MAX + 1, 10 ** 30])
def test_unknown_id_is_not_found(user_id):
	for call in (users.get, users.delete, lambda id: users.update(id, {"name": "Ada", "email": "ada@example.com"})):
		with pytest.raises(NotFoundError):
			call(user_id)


def test_delete_removes_the_user():
	user = ada()
	users.delete(user.id)
	with pytest.raises(NotFoundError):
		users.get(user.id)


def test_delete_is_refused_while_a_team_names_the_user():
	lead = ada()
	member = users.create({"name": "Grace Hopper", "email": "grace@example.com"})
	first = teams.create({"name": "Platform", "point_of_contact": lead.id, "members": [member.id]})
	second = teams.create({"name": "Research", "point_of_contact": lead.id, "members": [lead.id, member.id]})

	with pytest.raises(ConflictError) as raised:
		users.delete(lead.id)
	assert raised.value.references == {"point_of_contact_of": [first.id, second.id], "member_of": [second.id]}

	with pytest.raises(ConflictError) as raised:
		users.delete(member.id)
	assert raised.value.references == {"point_of_contact_of": [], "member_of": [first.id, second.id]}
	assert users.get(lead.id) == lead and users.get(member.id) == member


def test_delete_is_allowed_once_no_team_names_the_user():
	lead = ada()
	member = users.create({"name": "Grace Hopper", "email": "grace@example.com"})
	team = teams.create({"name": "Platform", "point_of_contact": lead.id, "members": [member.id]})
	teams.update(team.id, {"name": "Platform", "point_of_contact": lead.id, "members": []})
	users.delete(member.id)
	teams.delete(team.id)
	users.delete(lead.id)


def test_each_service_reaches_only_its_own_store():
	"""UserService -> TeamService -> TeamStore is the path to team data, and the same the other way round."""
	assert not hasattr(users, "team_store") and users.team_service is teams
	assert not hasattr(teams, "user_store") and teams.user_service is users
