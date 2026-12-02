"""
Controllers. Each view parses the request, calls into `bluestaq.*`, and returns JSON.
No validation or rules belong here: the services raise, and `json_api` turns that into the error response.
"""

import functools
import json

from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from bluestaq.service.errors import ConflictError, NotFoundError, ServiceError, ValidationError
from bluestaq.service.notes import NoteService
from bluestaq.service.teams import TeamService
from bluestaq.service.users import UserService
from web.stores import NoteStore, TeamStore, UserStore


class CONFIG:
	ENCODING = "utf-8"                   # every byte in or out is UTF-8, from the moment a body is read
	CONTENT_TYPE = "application/json; charset=utf-8"
	TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"   # every time on the wire is UTC
	ERRORS = {
		ValidationError: (400, "invalid"),
		NotFoundError: (404, "not_found"),
		ConflictError: (409, "conflict"),
	}


# Each service owns one store. They need each other (a team names users, a note names a team and a user, and
# deleting a user or a team depends on what still names it), and they ask through each other's service, never
# another service's store.
user_service = UserService(UserStore())
team_service = TeamService(TeamStore(), user_service)
note_service = NoteService(NoteStore(), user_service, team_service)
user_service.team_service = team_service
user_service.note_service = note_service
team_service.note_service = note_service


def json_api(view):
	"""One transaction per request. A service error rolls it back and becomes the JSON error response."""
	@functools.wraps(view)
	def wrapped(request, *args, **kwargs):
		try:
			with transaction.atomic():
				return view(request, *args, **kwargs)
		except ServiceError as error:
			status, code = CONFIG.ERRORS[type(error)]
			body = {"error": code, "message": str(error)}
			if getattr(error, "fields", None):
				body["fields"] = error.fields
			if getattr(error, "references", None):
				body["references"] = error.references
			return json_response(body, status)
	return wrapped


def read_body(request):
	"""
	The request body, decoded as UTF-8, as a JSON object. From here on text is `str`.
	Field checks are the service's job; this only gets as far as a dict.
	"""
	try:
		text = request.body.decode(CONFIG.ENCODING)
	except UnicodeDecodeError:
		raise ValidationError("request body is not valid UTF-8")
	try:
		data = json.loads(text)
	except ValueError:
		raise ValidationError("request body is not valid JSON")
	if not isinstance(data, dict):
		raise ValidationError("request body must be a JSON object")
	return data


def json_response(body, status=200):
	"""JSON out, encoded as UTF-8: text beyond ASCII is written as itself, not as an escape sequence."""
	return JsonResponse(body, status=status, content_type=CONFIG.CONTENT_TYPE, json_dumps_params={"ensure_ascii": False})


def user_json(user):
	return {
		"id": user.id,
		"name": user.name,
		"email": user.email,
		"creation_time": user.creation_time.strftime(CONFIG.TIME_FORMAT),
	}


def team_json(team):
	return {
		"id": team.id,
		"name": team.name,
		"point_of_contact": team.point_of_contact,
		"members": team.members,
	}


def note_json(note):
	return {
		"id": note.id,
		"team": note.team,
		"title": note.title,
		"contents": note.contents,
		"last_modify_user": note.last_modify_user,
		"modify_time": note.modify_time.strftime(CONFIG.TIME_FORMAT),
	}


def hello(request):
	"""Placeholder endpoint: proves the server is up and routing."""
	return json_response({"message": "hello world"})


@csrf_exempt
@require_http_methods(["POST"])
@json_api
def users(request):
	"""POST {"name", "email"} creates a user."""
	user = user_service.create(read_body(request))
	return json_response(user_json(user), 201)


@csrf_exempt
@require_http_methods(["GET", "PUT", "DELETE"])
@json_api
def user(request, user_id):
	"""GET fetches by primary id, PUT replaces {"name", "email"}, DELETE removes a user no team still names."""
	if request.method == "GET":
		return json_response(user_json(user_service.get(user_id)))
	if request.method == "PUT":
		return json_response(user_json(user_service.update(user_id, read_body(request))))
	user_service.delete(user_id)
	return HttpResponse(status=204)


@csrf_exempt
@require_http_methods(["POST"])
@json_api
def teams(request):
	"""POST {"name", "point_of_contact", "members"} creates a team; `members` is a list of user ids and may be omitted."""
	team = team_service.create(read_body(request))
	return json_response(team_json(team), 201)


@csrf_exempt
@require_http_methods(["GET", "PUT", "DELETE"])
@json_api
def team(request, team_id):
	"""
	GET fetches by primary id, DELETE removes the team and its memberships. PUT replaces
	{"name", "point_of_contact", "members"}, and `members` is the complete list: ids left out are removed.
	"""
	if request.method == "GET":
		return json_response(team_json(team_service.get(team_id)))
	if request.method == "PUT":
		return json_response(team_json(team_service.update(team_id, read_body(request))))
	team_service.delete(team_id)
	return HttpResponse(status=204)


@csrf_exempt
@require_http_methods(["POST"])
@json_api
def notes(request):
	"""POST {"team", "title", "contents", "last_modify_user"} creates a note; `last_modify_user` is the user creating it."""
	note = note_service.create(read_body(request))
	return json_response(note_json(note), 201)


@csrf_exempt
@require_http_methods(["GET", "PUT", "DELETE"])
@json_api
def note(request, note_id):
	"""
	GET fetches by primary id, DELETE removes the note. PUT replaces {"team", "title", "contents",
	"last_modify_user"}, where `last_modify_user` is the user making the change, and moves the modify time to now.
	"""
	if request.method == "GET":
		return json_response(note_json(note_service.get(note_id)))
	if request.method == "PUT":
		return json_response(note_json(note_service.update(note_id, read_body(request))))
	note_service.delete(note_id)
	return HttpResponse(status=204)
