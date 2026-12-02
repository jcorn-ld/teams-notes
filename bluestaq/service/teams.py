import logging
from collections import Counter
from dataclasses import dataclass

from bluestaq.service.errors import ConflictError, NotFoundError, ValidationError
from bluestaq.service.fields import id_field, is_id, text_field, unexpected_fields


@dataclass
class Team:
	id: int | None              # None until the store assigns one
	name: str                   # kept as typed; unique ignoring case
	point_of_contact: int       # user id; need not be a member
	members: [int]              # user ids, ascending. The join rows behind this list never leave the store.

class CONFIG:
	NAME_MAX_LENGTH = 100
	WRITABLE_FIELDS = ('name', 'point_of_contact', 'members')
	READ_ONLY_FIELDS = ('id',)

class TeamService:
	"""
	CRUD for teams. Every rule about a team is checked here; the team store only translates and stores, and
	nothing but this service calls it. What this service needs to know about users and notes it asks their services.
	The store is handed in so that this package never imports the persistence tier.
	"""
	def __init__(self, team_store, user_service):
		self.team_store = team_store
		self.user_service = user_service
		self.note_service = None    # set once every service exists, since they need each other

	def create(self, data:dict) -> Team:
		"""`members` may be left out, which makes an empty team."""
		name, point_of_contact, members = clean_team(data, members_required=False)
		self.check_users_exist(point_of_contact, members)
		self.check_name_is_free(name)
		team = self.team_store.insert(Team(id=None, name=name, point_of_contact=point_of_contact, members=members))
		logging.debug(f'created team {team.id} with {len(team.members)} members')
		return team

	def get(self, team_id:int) -> Team:
		team = self.team_store.get(team_id) if is_id(team_id) else None
		if team is None:
			raise NotFoundError('team', team_id)
		return team

	def update(self, team_id:int, data:dict) -> Team:
		"""
		A complete update: `data` carries every writable field, and `members` is the whole list. A team of
		[1, 2, 3] updated with [1, 3, 4] loses user 2 and gains user 4; the store makes those two row changes.
		"""
		team = self.get(team_id)
		team.name, team.point_of_contact, team.members = clean_team(data, members_required=True)
		self.check_users_exist(team.point_of_contact, team.members)
		self.check_name_is_free(team.name, except_team_id=team_id)
		return self.team_store.update(team)

	def delete(self, team_id:int):
		"""
		Removes the team and its membership rows; the users themselves are untouched.
		Refused while the team still has notes, since a note must always have its team.
		"""
		self.get(team_id)
		notes = self.note_service.ids_for_team(team_id)
		if notes:
			raise ConflictError(f'team {team_id} still has notes', references={'notes': notes})
		self.team_store.delete(team_id)
		logging.debug(f'deleted team {team_id}')

	def exists(self, team_id:int) -> bool:
		"""NoteService asks this before a note may name the team."""
		return is_id(team_id) and self.team_store.get(team_id) is not None

	def teams_naming_user(self, user_id:int) -> dict:
		"""Ids of the teams that still name this user, by role. UserService asks this before it deletes a user."""
		return {
			'point_of_contact_of': self.team_store.ids_with_point_of_contact(user_id),
			'member_of': self.team_store.ids_with_member(user_id),
		}

	def check_users_exist(self, point_of_contact:int, members:[int]):
		"""Foreign object check: every user id the team names must be a stored user."""
		existing = self.user_service.existing_ids([point_of_contact] + members)
		errors = {}
		if point_of_contact not in existing:
			errors['point_of_contact'] = f'user {point_of_contact} does not exist'
		unknown = [user_id for user_id in members if user_id not in existing]
		if unknown:
			errors['members'] = f'unknown user ids: {joined(unknown)}'
		if errors:
			raise ValidationError('invalid team', errors)

	def check_name_is_free(self, name:str, except_team_id:int | None = None):
		"""Find by name ignoring case, then decide here. The stored name keeps the casing it was given."""
		holder = self.team_store.get_by_name(name)
		if holder is not None and holder.id != except_team_id:
			raise ConflictError(f'team name {name} is already in use', fields={'name': 'already in use'})

def clean_team(data:dict, members_required:bool) -> (str, int, [int]):
	"""Field checks, no lookups: (name, point_of_contact, members), or a ValidationError naming every bad field."""
	errors = {}
	unexpected_fields(data, CONFIG.WRITABLE_FIELDS, CONFIG.READ_ONLY_FIELDS, errors)
	name = text_field(data, 'name', CONFIG.NAME_MAX_LENGTH, errors)
	point_of_contact = id_field(data, 'point_of_contact', 'user', errors)
	members = clean_members(data, members_required, errors)
	if errors:
		raise ValidationError('invalid team', errors)
	return name, point_of_contact, members

def clean_members(data:dict, required:bool, errors:dict) -> [int]:
	"""The `members` list sorted ascending. An empty list is valid; a repeated id is not."""
	if 'members' not in data:
		if required:
			errors['members'] = 'required'
		return []
	members = data['members']
	if not isinstance(members, list) or not all(is_id(user_id) for user_id in members):
		errors['members'] = 'must be a list of user ids'
		return []
	duplicates = sorted(user_id for user_id, count in Counter(members).items() if count > 1)
	if duplicates:
		errors['members'] = f'duplicate user ids: {joined(duplicates)}'
		return []
	return sorted(members)

def joined(user_ids:[int]) -> str:
	return ', '.join(str(user_id) for user_id in user_ids)
