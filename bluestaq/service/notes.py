import logging
from dataclasses import dataclass

from bluestaq.data.utc_time import UTCTime
from bluestaq.service.errors import NotFoundError, ValidationError
from bluestaq.service.fields import id_field, is_id, raw_text_field, text_field, unexpected_fields


@dataclass
class Note:
	id: int | None                  # None until the store assigns one
	team: int                       # team id; a note always belongs to a team
	title: str
	contents: str                   # markdown, kept exactly as sent. Rendering it is the client's job.
	last_modify_user: int | None    # user id; None once that user has been deleted
	modify_time: UTCTime            # set here on create and again on every update

class CONFIG:
	TITLE_MAX_LENGTH = 200
	CONTENTS_MAX_LENGTH = 100000
	WRITABLE_FIELDS = ('team', 'title', 'contents', 'last_modify_user')
	READ_ONLY_FIELDS = ('id', 'modify_time')

class NoteService:
	"""
	CRUD for notes. Every rule about a note is checked here; the note store only translates and stores, and
	nothing but this service calls it. What this service needs to know about teams and users it asks their services.
	The store is handed in so that this package never imports the persistence tier.
	"""
	def __init__(self, note_store, user_service, team_service):
		self.note_store = note_store
		self.user_service = user_service
		self.team_service = team_service

	def create(self, data:dict) -> Note:
		"""`last_modify_user` is the user creating the note."""
		team, title, contents, user = clean_note(data)
		self.check_team_and_user_exist(team, user)
		note = self.note_store.insert(
			Note(id=None, team=team, title=title, contents=contents, last_modify_user=user, modify_time=UTCTime.now())
		)
		logging.debug(f'created note {note.id} for team {note.team}')
		return note

	def get(self, note_id:int) -> Note:
		note = self.note_store.get(note_id) if is_id(note_id) else None
		if note is None:
			raise NotFoundError('note', note_id)
		return note

	def update(self, note_id:int, data:dict) -> Note:
		"""
		A complete update: `data` carries every writable field, and `last_modify_user` is the user making
		this change. The modify time moves to now on every update, whatever changed.
		"""
		note = self.get(note_id)
		note.team, note.title, note.contents, note.last_modify_user = clean_note(data)
		self.check_team_and_user_exist(note.team, note.last_modify_user)
		note.modify_time = UTCTime.now()
		return self.note_store.update(note)

	def delete(self, note_id:int):
		self.get(note_id)
		self.note_store.delete(note_id)
		logging.debug(f'deleted note {note_id}')

	def ids_for_team(self, team_id:int) -> [int]:
		"""Ids of the notes that belong to this team. TeamService asks this before it deletes a team."""
		return self.note_store.ids_for_team(team_id)

	def forget_user(self, user_id:int):
		"""
		UserService calls this as it deletes a user: the notes that user last modified stay, with no last
		modify user. That is not an update of the note, so the modify time is left alone.
		"""
		self.note_store.clear_last_modify_user(user_id)

	def check_team_and_user_exist(self, team:int, user:int):
		"""Foreign object check: the team and the user a note names must both be stored."""
		errors = {}
		if not self.team_service.exists(team):
			errors['team'] = f'team {team} does not exist'
		if user not in self.user_service.existing_ids([user]):
			errors['last_modify_user'] = f'user {user} does not exist'
		if errors:
			raise ValidationError('invalid note', errors)

def clean_note(data:dict) -> (int, str, str, int):
	"""Field checks, no lookups: (team, title, contents, last_modify_user), or a ValidationError naming every bad field."""
	errors = {}
	unexpected_fields(data, CONFIG.WRITABLE_FIELDS, CONFIG.READ_ONLY_FIELDS, errors)
	team = id_field(data, 'team', 'team', errors)
	title = text_field(data, 'title', CONFIG.TITLE_MAX_LENGTH, errors)
	contents = raw_text_field(data, 'contents', CONFIG.CONTENTS_MAX_LENGTH, errors)
	user = id_field(data, 'last_modify_user', 'user', errors)
	if errors:
		raise ValidationError('invalid note', errors)
	return team, title, contents, user
