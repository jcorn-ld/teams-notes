import json
import re

import pytest
from django.test import Client

pytestmark = pytest.mark.django_db

JSON = "application/json"
# One character outside ASCII (a check mark). ASCII bytes are the same in every encoding, so the UTF-8 test
# needs one such character to tell UTF-8 apart from anything else.
NON_ASCII = chr(0x2713)


def make_user(client, name="Ada Lovelace", email="ada@example.com"):
	return client.post("/api/users/", {"name": name, "email": email}, content_type=JSON).json()


def test_hello(client):
	response = client.get("/api/hello/")
	assert response.status_code == 200
	assert response.json() == {"message": "hello world"}


def test_user_crud_round_trip(client):
	response = client.post("/api/users/", {"name": "Ada Lovelace", "email": "Ada@Example.com"}, content_type=JSON)
	assert response.status_code == 201
	user = response.json()
	assert set(user) == {"id", "name", "email", "creation_time"}
	assert user["name"] == "Ada Lovelace" and user["email"] == "ada@example.com"
	assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:00Z", user["creation_time"])
	path = f"/api/users/{user['id']}/"

	assert client.get(path).json() == user

	response = client.put(path, {"name": "Ada King", "email": "ada@example.com"}, content_type=JSON)
	assert response.status_code == 200
	assert response.json() == {**user, "name": "Ada King"}

	response = client.delete(path)
	assert response.status_code == 204 and response.content == b""
	response = client.get(path)
	assert response.status_code == 404
	assert response.json() == {"error": "not_found", "message": f"user {user['id']} does not exist"}


def test_team_crud_round_trip_with_a_complete_members_update(client):
	a, b, c, d = (make_user(client, f"User {n}", f"user{n}@example.com")["id"] for n in range(4))
	response = client.post("/api/teams/", {"name": "Platform", "point_of_contact": a, "members": [c, b, a]}, content_type=JSON)
	assert response.status_code == 201
	team = response.json()
	assert team == {"id": team["id"], "name": "Platform", "point_of_contact": a, "members": [a, b, c]}
	path = f"/api/teams/{team['id']}/"

	assert client.get(path).json() == team

	response = client.put(path, {"name": "Platform", "point_of_contact": d, "members": [a, c, d]}, content_type=JSON)
	assert response.status_code == 200
	assert response.json() == {"id": team["id"], "name": "Platform", "point_of_contact": d, "members": [a, c, d]}
	assert client.get(path).json()["members"] == [a, c, d]

	assert client.delete(path).status_code == 204
	assert client.get(path).status_code == 404
	assert client.get(f"/api/users/{b}/").status_code == 200


def test_note_crud_round_trip(client):
	author = make_user(client, "Bob Smith", "bob@example.com")["id"]
	editor = make_user(client, "Alice Jones", "alice@example.com")["id"]
	team = client.post("/api/teams/", {"name": "Platform", "point_of_contact": author}, content_type=JSON).json()["id"]
	markdown = "# Standup\n\n- item one\n- item two  \n"

	body = {"team": team, "title": "Standup notes", "contents": markdown, "last_modify_user": author}
	response = client.post("/api/notes/", body, content_type=JSON)
	assert response.status_code == 201
	note = response.json()
	assert set(note) == {"id", "team", "title", "contents", "last_modify_user", "modify_time"}
	assert {key: note[key] for key in body} == body
	assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:00Z", note["modify_time"])
	path = f"/api/notes/{note['id']}/"

	assert client.get(path).json() == note

	body = {"team": team, "title": "Retro notes", "contents": "## Retro\n", "last_modify_user": editor}
	response = client.put(path, body, content_type=JSON)
	assert response.status_code == 200
	assert {key: response.json()[key] for key in body} == body

	response = client.delete(path)
	assert response.status_code == 204 and response.content == b""
	response = client.get(path)
	assert response.status_code == 404
	assert response.json() == {"error": "not_found", "message": f"note {note['id']} does not exist"}


def test_a_note_naming_an_unknown_team_or_user_is_a_400(client):
	body = {"team": 901, "title": "Standup notes", "contents": "# Standup\n", "last_modify_user": 902}
	response = client.post("/api/notes/", body, content_type=JSON)
	assert response.status_code == 400
	assert response.json() == {
		"error": "invalid",
		"message": "invalid note",
		"fields": {"team": "team 901 does not exist", "last_modify_user": "user 902 does not exist"},
	}


def test_deleting_a_team_that_has_notes_is_a_409_listing_them(client):
	user = make_user(client, "Bob Smith", "bob@example.com")["id"]
	team = client.post("/api/teams/", {"name": "Platform", "point_of_contact": user}, content_type=JSON).json()["id"]
	body = {"team": team, "title": "Standup notes", "contents": "# Standup\n", "last_modify_user": user}
	note = client.post("/api/notes/", body, content_type=JSON).json()["id"]

	response = client.delete(f"/api/teams/{team}/")
	assert response.status_code == 409
	assert response.json() == {"error": "conflict", "message": f"team {team} still has notes", "references": {"notes": [note]}}

	assert client.delete(f"/api/notes/{note}/").status_code == 204
	assert client.delete(f"/api/teams/{team}/").status_code == 204


def test_deleting_a_user_leaves_their_notes_with_a_null_last_modify_user(client):
	lead = make_user(client, "Bob Smith", "bob@example.com")["id"]
	editor = make_user(client, "Alice Jones", "alice@example.com")["id"]
	team = client.post("/api/teams/", {"name": "Platform", "point_of_contact": lead}, content_type=JSON).json()["id"]
	body = {"team": team, "title": "Standup notes", "contents": "# Standup\n", "last_modify_user": editor}
	note = client.post("/api/notes/", body, content_type=JSON).json()

	assert client.delete(f"/api/users/{editor}/").status_code == 204
	assert client.get(f"/api/notes/{note['id']}/").json() == {**note, "last_modify_user": None}


@pytest.mark.parametrize("body, message", [
	("{not json", "request body is not valid JSON"),
	("", "request body is not valid JSON"),
	("[1, 2]", "request body must be a JSON object"),
	('"text"', "request body must be a JSON object"),
])
def test_a_body_that_is_not_a_json_object_is_a_400(client, body, message):
	response = client.post("/api/users/", body, content_type=JSON)
	assert response.status_code == 400
	assert response.json() == {"error": "invalid", "message": message}


def test_text_is_utf8_in_and_out(client):
	name = f"Bob Smith {NON_ASCII}"
	body = json.dumps({"name": name, "email": "bob@example.com"}, ensure_ascii=False).encode("utf-8")
	response = client.post("/api/users/", body, content_type=JSON)
	assert response.status_code == 201
	assert response["Content-Type"] == "application/json; charset=utf-8"
	assert name.encode("utf-8") in response.content   # written as itself, not as an escape sequence
	user = response.json()
	assert user["name"] == name
	assert client.get(f"/api/users/{user['id']}/").content == response.content


def test_a_body_that_is_not_utf8_is_a_400(client):
	body = '{"name": "Zoë École", "email": "zoe@example.com"}'.encode("latin-1")
	response = client.post("/api/users/", body, content_type=JSON)
	assert response.status_code == 400
	assert response.json() == {"error": "invalid", "message": "request body is not valid UTF-8"}


def test_invalid_fields_are_a_400_naming_each_one(client):
	response = client.post("/api/users/", {"name": "", "email": "nope", "id": 3}, content_type=JSON)
	assert response.status_code == 400
	assert response.json() == {
		"error": "invalid",
		"message": "invalid user",
		"fields": {"name": "must not be blank", "email": "must be a valid email address", "id": "read-only"},
	}


def test_a_team_naming_unknown_users_is_a_400_and_changes_nothing(client):
	a = make_user(client)["id"]
	team = client.post("/api/teams/", {"name": "Platform", "point_of_contact": a, "members": [a]}, content_type=JSON).json()
	path = f"/api/teams/{team['id']}/"
	response = client.put(path, {"name": "Renamed", "point_of_contact": 901, "members": [a, 902]}, content_type=JSON)
	assert response.status_code == 400
	assert response.json()["fields"] == {"point_of_contact": "user 901 does not exist", "members": "unknown user ids: 902"}
	assert client.get(path).json() == team


def test_duplicates_are_a_409(client):
	a = make_user(client)["id"]
	response = client.post("/api/users/", {"name": "Another Ada", "email": "ADA@example.com"}, content_type=JSON)
	assert response.status_code == 409
	assert response.json() == {"error": "conflict", "message": "email ada@example.com is already in use", "fields": {"email": "already in use"}}

	client.post("/api/teams/", {"name": "Platform", "point_of_contact": a}, content_type=JSON)
	response = client.post("/api/teams/", {"name": "platform", "point_of_contact": a}, content_type=JSON)
	assert response.status_code == 409
	assert response.json()["fields"] == {"name": "already in use"}


def test_deleting_a_user_still_on_a_team_is_a_409_listing_the_teams(client):
	a = make_user(client)["id"]
	team = client.post("/api/teams/", {"name": "Platform", "point_of_contact": a, "members": [a]}, content_type=JSON).json()
	response = client.delete(f"/api/users/{a}/")
	assert response.status_code == 409
	assert response.json() == {
		"error": "conflict",
		"message": f"user {a} is still on a team",
		"references": {"point_of_contact_of": [team["id"]], "member_of": [team["id"]]},
	}
	assert client.get(f"/api/users/{a}/").status_code == 200


@pytest.mark.parametrize("method, path", [
	("get", "/api/users/"), ("put", "/api/users/"), ("delete", "/api/teams/"),
	("post", "/api/users/1/"), ("patch", "/api/users/1/"), ("post", "/api/teams/1/"), ("patch", "/api/teams/1/"),
	("get", "/api/notes/"), ("put", "/api/notes/"), ("post", "/api/notes/1/"), ("patch", "/api/notes/1/"),
])
def test_other_methods_are_a_405(client, method, path):
	assert getattr(client, method)(path).status_code == 405


def test_writes_work_without_a_csrf_token():
	"""The default test client skips CSRF checks, which would hide a 403 that every real client gets."""
	client = Client(enforce_csrf_checks=True)
	response = client.post("/api/users/", {"name": "Ada Lovelace", "email": "ada@example.com"}, content_type=JSON)
	assert response.status_code == 201
	path = f"/api/users/{response.json()['id']}/"
	assert client.put(path, {"name": "Ada King", "email": "ada@example.com"}, content_type=JSON).status_code == 200
	assert client.delete(path).status_code == 204
