# teams-notes

Backend for a note-taking service shared among several small teams.
Placeholder stage: the server runs and answers one endpoint.

### Setup

Python 3.11, no variables required locally.

	git clone git@github.com:jcorn-ld/teams-notes.git && cd teams-notes
	python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
	pip install -r requirements.txt
	cp .env.example .env
	python manage.py runserver

Persistence is one sqlite file, `db.sqlite3`, beside `manage.py`. There are
no models yet, so there is nothing to migrate. Tests are `python -m pytest`.

### Coding tools

Claude Code in the Claude desktop app (Fable 5.2), in gated steps with me
setting scope and reviewing each one.

### Endpoints

	GET /api/hello/   ->   {"message": "hello world"}

Try it with `curl http://127.0.0.1:8000/api/hello/`.

### Layout

`web/` is the django project and its one app: settings, urls, and the views
(controllers). `bluestaq/` is the pure-python library the views call into;
it imports nothing from django or `web`, and is empty for now. `tests/` is
pytest with pytest-django.
