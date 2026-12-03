# Teams Notes: Design Whitepaper

This document describes the design of the Teams Notes backend: the
objective it was built to meet, the considerations that shaped it, its
structure and technical specifications, and the work that would follow.
Setup instructions, the endpoint list and the complete rule set are in
the [README](README.md).

## Objective

The ask was a backend for "a note-taking service used and shared amongst
several small teams. Users need somewhere to capture and work with their
notes." The deliverable was a runnable REST service and a README.

The work had a three-hour window, and that window was the largest design
consideration. The goal was a minimum working model: the design pared
down to what the ask needs, with the time that remained spent on the
foundations that are expensive to change later.

What exists at the end of the window is three domain objects (user, team
and note), each behind a CRUD service and a REST endpoint.

## Design considerations

### Delivery inside the window

Speed of delivery outranked performance. It selected the language, the
project structure and the persistence tier.

* **Language and framework:** Python on Django, chosen for how quickly a
  working service can be delivered and not for raw performance.

* **Structure:** the layout uses a Django project template instead of
  one designed fresh.

* **Persistence:** one sqlite file, embedded in the service's runtime.
  Delivery by the deadline mattered more than scalability, and sqlite
  has no server to install or run.

The minimum model leaves out authentication, list and search endpoints,
and note history. Those are under [Future work](#future-work).

### Domain objects

Each domain object stands for one distinct concept, and each was pared
down to its minimum.

* **User:** a human-readable name and a unique identifier, the email.

* **Team:** a collection of users with its own identity. It has a
  recognizable name, a list of members, and a point of contact: the
  person who acts as the team's lead or contact.

* **Note:** a title and markdown contents, attached to a team.

As the project is extended these objects will be enhanced, and the
boundaries between the concepts are meant to stay as clear as they are
now.

### Notes are built for collaboration

The ask is "somewhere to capture and work with their notes", and the
teams in it imply collaboration. Notes were designed for that first.

* **No owner.** A note is not owned by a user and is not fixed to a
  team. It has no author field; it records the user who last modified
  it and when.

* **Only the team is required.** A team has to survive member turnover,
  such as a reorganization, so the one reference a note must always hold
  is its team. The last modify user becomes empty when that user is
  deleted, and the note stays.

* **A note can move.** An update may name a different team.

* **A curator for each team.** The point of contact gives a team a
  designated curator. They need not be one of its members.

* **Two ways in.** A note references both a team and a user, so finding
  notes by either could be supported. Today every fetch is by id.

### Service <-> Service -> Model

The project is small, but its structure was designed for longevity and
growth. This is where time went into foundation instead of features.

Each service owns the persistence of one domain object. A service that
needs another object's data, or needs that object changed, asks that
object's service and never reaches into its storage. FooService ->
BarService -> BarStore is allowed; FooService -> BarStore is not.

* **Services hold every rule:** validation, field checks, foreign object
  checks, uniqueness, and what may be deleted.

* **Stores only translate and store.** A store turns a domain object
  into rows and back. It stores what it is given and matches exactly
  what it is handed; it decides nothing.

* **Controllers only parse and respond.** A view reads the request,
  calls a service, and returns JSON.

* **The library is framework-free.** `bluestaq/` imports nothing from
  Django. Each service is handed its store, so the persistence tier can
  change without touching a rule.

### Rules live in code, not in the database

Business logic is not split between the code and the database. Team
names are the example: they are unique ignoring case, and they keep the
casing they were given. The service does a find-by-name and then
decides. There is no hidden lowercased column, no index on an
expression, and no unique constraint on the name.

What the database does hold is plain: columns, foreign keys, a unique
email column and a unique (team, user) pair in the join table.

### Text encoding

User-entered text raises the ASCII / UTF question. The project has no
strong bias toward either, so the aim was consistency: one encoding,
checked at the edge, so that later use cases do not inherit
encode/decode bugs.

Text is UTF-8 from the moment a request body is read. A body that is not
valid UTF-8 is refused, responses declare UTF-8 and write text beyond
ASCII as itself, and the sqlite file stores UTF-8.

### Time

Timestamps are the other common pitfall, and a collaborative tool
depends on a clear timeline of events. Every time is handled and stored
in UTC, and the server sets all of them: no endpoint accepts a time from
a client. Translating to a local time is better left to frontend
components.

## Project structure and technical specifications

### Stack

* Python 3.11 and Django 5.2. Django itself serves as the REST
  component, through plain Django views.

* sqlite3 through the Django ORM and its migrations.

* `python-dotenv` for settings, `pytz` and `python-dateutil` for the
  time class.

* pytest with pytest-django: 134 tests, run against their own in-memory
  database.

### Layout

	manage.py
	web/                    the django project and its one app
	    settings.py         env-driven settings and the sqlite config
	    urls.py             routes under /api/
	    views.py            controllers, service wiring, JSON in and out
	    models.py           ORM rows: User, Team, TeamMember, Note
	    stores.py           the only code that touches the ORM
	    migrations/
	bluestaq/               pure-python library; no django imports
	    service/
	        users.py        User, UserService
	        teams.py        Team, TeamService
	        notes.py        Note, NoteService
	        fields.py       field checks the services share
	        errors.py       ValidationError, NotFoundError, ConflictError
	    data/
	        utc_time.py     UTCTime
	tests/                  pytest with pytest-django

### Request path

	view -> service -> store -> ORM model -> sqlite

Each request runs in one database transaction. A service error rolls it
back and becomes the JSON error response.

The three services are built and pointed at each other in
`web/views.py`. What each asks of the others:

* **UserService** asks TeamService which teams still name a user before
  deleting them, and tells NoteService to clear that user from the notes
  they last modified.

* **TeamService** asks UserService whether its point of contact and
  members exist, and asks NoteService which notes a team has before
  deleting it.

* **NoteService** asks TeamService and UserService whether the team and
  user a note names exist.

### Entity relationships

	                       point_of_contact
	        +--------------------------------------------+
	        |                                            v
	   +--------+   team    +------------+   user    +--------+
	   |  Team  |<----------| TeamMember |---------->|  User  |
	   +--------+           +------------+           +--------+
	        ^                                            ^
	        | team                      last_modify_user |
	        |               +------------+               |
	        +---------------|    Note    |---------------+
	                        +------------+

An arrow points from the object that holds a reference to the object it
names.

* **Team to User, `point_of_contact`:** many to one, and required. One
  user may be the point of contact of several teams.

* **Team to User, through TeamMember:** many to many. This is the
  `members` list: a team may have no members, and a user may be on
  several teams.

* **Note to Team, `team`:** many to one, and required.

* **Note to User, `last_modify_user`:** many to one, and optional. It is
  empty once that user has been deleted.

### Data model

| Object | Field | Stored as | Rule |
|---|---|---|---|
| User | `id` | integer primary key | set by the server |
| | `name` | varchar(100) | required, trimmed, 1 to 100 characters |
| | `email` | varchar(254), unique | required, trimmed, lowercased, pattern-checked |
| | `creation_time` | datetime | set by the server on create, never editable |
| Team | `id` | integer primary key | set by the server |
| | `name` | varchar(100) | required, trimmed, 1 to 100 characters; casing kept; unique ignoring case |
| | `point_of_contact` | foreign key to User | required; an existing user; need not be a member |
| | `members` | TeamMember rows | user ids, no repeats, all existing users; may be empty |
| TeamMember | `team`, `user` | foreign keys, unique as a pair | join table; never appears in the API |
| Note | `id` | integer primary key | set by the server |
| | `team` | foreign key to Team | required; an existing team |
| | `title` | varchar(200) | required, trimmed, 1 to 200 characters |
| | `contents` | text | markdown, stored exactly as sent; may be empty; at most 100,000 characters |
| | `last_modify_user` | foreign key to User, nullable | sent on every write; an existing user; cleared when that user is deleted |
| | `modify_time` | datetime | set by the server on create and on every update |

### REST API

| Object | Create | Fetch, replace, delete |
|---|---|---|
| User | `POST /api/users/` | `GET`, `PUT`, `DELETE /api/users/<id>/` |
| Team | `POST /api/teams/` | `GET`, `PUT`, `DELETE /api/teams/<id>/` |
| Note | `POST /api/notes/` | `GET`, `PUT`, `DELETE /api/notes/<id>/` |

A create returns 201, a fetch or replace 200, a delete 204.
`GET /api/hello/` is a placeholder that shows the server is up.

* **Complete updates.** PUT carries every writable field, and there is
  no PATCH. A team's `members` is the whole list: [1, 2, 3] put as
  [1, 3, 4] removes user 2 and adds user 4.

* **Strict bodies.** Server-set fields and unknown fields are refused. A
  400 names every field that failed its check, not only the first.

* **Errors** are `{"error", "message"}`, with `fields` or `references`
  where they apply: 400 `invalid`, 404 `not_found`, 409 `conflict`.

* **Times** on the wire are UTC to the minute, as
  `2026-12-02T22:41:00Z`.

* **Text** is UTF-8 in and out, as `application/json; charset=utf-8`.

### Deletes

* **User:** refused with a 409 while any team names them as point of
  contact or member. Otherwise the user goes, and the notes they last
  modified stay with an empty last modify user and an unmoved modify
  time.

* **Team:** refused with a 409 while it has notes. Otherwise the team
  and its membership rows go, and the users stay.

* **Note:** removed. Deletes are permanent.

### Current limits

* There is no login. `last_modify_user` is taken from the request body
  as the user making the change, and the API views are exempt from
  Django's CSRF check.

* Every fetch is by primary id. Nothing lists or searches.

* An update overwrites the note. Only the last modifier and the last
  modify time are kept.

* Team-name matching ignores case for ASCII letters only.

## Future work

Multi-user and multi-team use is the core of the design, so with more
time the first work is hardening for it.

* **Authentication and permissions.** This comes first. Users should be
  able to edit only the notes they have proper access to. It also
  replaces the `last_modify_user` sent in the body with the identity of
  the signed-in user.

* **Note migration tool.** Batch-move notes from one team to another, or
  from one user to another. Today a note moves one at a time, and a team
  cannot be deleted while it has notes, so a reorganization that retires
  a team needs this. Moving by user needs a decision first on what ties
  a note to a user, since today that is only its last modifier.

* **Version history.** An audit trail of modifications is critical in a
  collaborative environment. Versioning notes would keep every change
  instead of only the latest.

* **Query endpoints.** Finding the notes of a team and the notes of a
  user could be supported by the references a note already holds.

* **AI reader.** Not in the original scope. A reader over the notes
  could summarize them, look for overlaps in responsibilities and
  observations, and narrate how a set of notes changed over time.
  Through MCP it could act proactively, for example by noticing that two
  members of a team are independently working on the same thing,
  reinventing the wheel, and telling them.
