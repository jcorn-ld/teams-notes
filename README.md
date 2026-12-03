# teams-notes

Backend for a note-taking service shared among several small teams.
So far: users, teams and notes, each behind a CRUD service and a REST
endpoint.

### Design choices and future work

The three design choices that took the most time, and why they were
made:

* **Service <-> Service -> Model.** Each service owns one domain object
  and its store. A service that needs another object's data asks that
  object's service and never its store. The project is small, and this
  foundation is what lets it survive growth.

* **Rules in code, not in the database.** Every rule is checked in a
  service, and the database holds only plain columns and constraints.
  Team names are unique ignoring case and keep their casing; the service
  does a find-by-name and decides, with no hidden column and no index
  on an expression. The complexity stays in one place instead of being
  spread between the code and the database.

* **Notes built for collaboration.** A note has no owner. The one
  reference it must always hold is its team, and its last modify user
  becomes empty when that user is deleted. A team has to survive
  member turnover, such as a reorganization, and keep its notes.

What would be added with more time:

* **Authentication and permissions,** first. Users edit only the notes
  they have access to, and the signed-in user replaces the
  `last_modify_user` sent in the body.

* **A note migration tool** to batch-move notes from one team to
  another, or from one user to another.

* **Version history** for notes: an audit trail of every modification.

* **Query endpoints** for the notes of a team and the notes of a user.

* **An AI reader** over the notes, for summaries, overlaps between
  people's work, and narratives of notes over time.

The full reasoning for both lists is in the design whitepaper,
[design_info.md](design_info.md), under
[Design considerations](design_info.md#design-considerations) and
[Future work](design_info.md#future-work).

### Setup

Python 3.11, no variables required locally.

	git clone git@github.com:jcorn-ld/teams-notes.git && cd teams-notes
	python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
	pip install -r requirements.txt
	cp .env.example .env
	python manage.py migrate
	python manage.py runserver

Persistence is one sqlite file, `db.sqlite3`, beside `manage.py`; `migrate`
creates its tables. Tests are `python -m pytest` and run against their own
in-memory database.

### Coding tools

Claude Code in the Claude desktop app (Fable 5.2), in gated steps with me
setting scope and reviewing each one.

### Endpoints

	GET    /api/hello/        ->  {"message": "hello world"}

	POST   /api/users/        {"name", "email"}                        ->  201
	GET    /api/users/<id>/                                            ->  200
	PUT    /api/users/<id>/   {"name", "email"}                        ->  200
	DELETE /api/users/<id>/                                            ->  204

	POST   /api/teams/        {"name", "point_of_contact", "members"}  ->  201
	GET    /api/teams/<id>/                                            ->  200
	PUT    /api/teams/<id>/   {"name", "point_of_contact", "members"}  ->  200
	DELETE /api/teams/<id>/                                            ->  204

	POST   /api/notes/        {"team", "title", "contents", "last_modify_user"}  ->  201
	GET    /api/notes/<id>/                                                      ->  200
	PUT    /api/notes/<id>/   {"team", "title", "contents", "last_modify_user"}  ->  200
	DELETE /api/notes/<id>/                                                      ->  204

A user, a team and a note come back as

	{"id": 1, "name": "Ada Lovelace", "email": "ada@example.com", "creation_time": "2026-12-02T22:41:00Z"}
	{"id": 1, "name": "Platform", "point_of_contact": 1, "members": [1, 3, 4]}
	{"id": 1, "team": 1, "title": "Standup notes", "contents": "# Standup", "last_modify_user": 1, "modify_time": "2026-12-02T22:41:00Z"}

where `point_of_contact`, `members` and `last_modify_user` are user ids and
`team` is a team id.

* Fetches are by primary id only.

* PUT is a complete update: every writable field is sent, and `members` is
  the whole list. A team of [1, 2, 3] put as [1, 3, 4] loses user 2 and
  gains user 4. `members` may be left out on POST.

* `id`, `creation_time` and `modify_time` are set by the server and refused
  in a body, as is any unknown field.

* Email is unique and stored lowercased. Team name is unique ignoring case
  and keeps the casing it was given.

* `point_of_contact` and every id in `members` must be existing users. The
  point of contact need not be a member.

* A user cannot be deleted while a team names them as point of contact or
  member. Deleting a team removes its memberships and leaves the users.

* A note's `contents` is markdown, stored and returned exactly as sent;
  rendering it is the client's job. `title` is trimmed.

* A note always has a `team`, which must be an existing team. A team cannot
  be deleted while it has notes.

* `last_modify_user` is sent on POST and PUT as the user making the change
  and must be an existing user; it need not be on the note's team. It comes
  back null once that user has been deleted.

* `modify_time` is set when a note is created and moves to now on every
  PUT. Deleting the last modify user does not move it.

* Times are UTC, to the minute.

* Text is UTF-8 in and out. A request body is decoded as UTF-8 the moment
  it is read, and one that is not valid UTF-8 is a 400. Responses are
  `application/json; charset=utf-8`, with text beyond ASCII written as
  itself. The sqlite file stores UTF-8.

Errors are `{"error", "message"}`, with `fields` or `references` where they
apply: 400 `invalid` for a body that breaks a rule (including a user or
team id that does not exist), 404 `not_found` for the id in the URL, 409
`conflict` for a duplicate email or team name and for a refused delete.

Try it with

	curl -X POST http://127.0.0.1:8000/api/users/ -H "Content-Type: application/json" -d '{"name": "Ada Lovelace", "email": "ada@example.com"}'

### Layout

`web/` is the django project and its one app: settings, urls, the views
(controllers), the models, and `stores.py`, the only code that touches the
ORM. `bluestaq/` is the pure-python library the views call into; it imports
nothing from django or `web`. `bluestaq/service/` holds the domain objects
and the CRUD services that check every rule; `bluestaq/data/utc_time.py`
is the time class. `tests/` is pytest with pytest-django.

Controller -> service -> store. Each service owns one store, handed to it
by the views, and a store only translates objects to rows and stores them.
A service that needs another object's data asks that object's service,
never its store: UserService -> TeamService -> TeamStore.
