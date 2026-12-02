import logging
import re
from dataclasses import dataclass

from bluestaq.data.utc_time import UTCTime
from bluestaq.service.errors import ConflictError, NotFoundError, ValidationError
from bluestaq.service.fields import is_id, text_field, unexpected_fields


@dataclass
class User:
	id: int | None              # None until the store assigns one
	name: str
	email: str                  # lowercased; unique
	creation_time: UTCTime      # set here on create, never editable

class CONFIG:
	NAME_MAX_LENGTH = 100
	EMAIL_MAX_LENGTH = 254
	# something@domain.tld with no whitespace and a single @. Deliverability is not checked.
	EMAIL_PATTERN = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')
	WRITABLE_FIELDS = ('name', 'email')
	READ_ONLY_FIELDS = ('id', 'creation_time')

class UserService:
	"""
	CRUD for users. Every rule about a user is checked here; the user store only translates and stores, and
	nothing but this service calls it. What this service needs from teams and notes it asks their services.
	The store is handed in so that this package never imports the persistence tier.
	"""
	def __init__(self, user_store):
		self.user_store = user_store
		self.team_service = None    # these two are set once every service exists, since they need each other
		self.note_service = None

	def create(self, data:dict) -> User:
		name, email = clean_user(data)
		self.check_email_is_free(email)
		user = self.user_store.insert(User(id=None, name=name, email=email, creation_time=UTCTime.now()))
		logging.debug(f'created user {user.id}')
		return user

	def get(self, user_id:int) -> User:
		user = self.user_store.get(user_id) if is_id(user_id) else None
		if user is None:
			raise NotFoundError('user', user_id)
		return user

	def update(self, user_id:int, data:dict) -> User:
		"""A complete update: `data` carries every writable field."""
		user = self.get(user_id)
		user.name, user.email = clean_user(data)
		self.check_email_is_free(user.email, except_user_id=user_id)
		return self.user_store.update(user)

	def delete(self, user_id:int):
		"""
		Refused while any team still names the user as its point of contact or as a member.
		Notes the user last modified are kept, and lose their last modify user.
		"""
		self.get(user_id)
		references = self.team_service.teams_naming_user(user_id)
		if any(references.values()):
			raise ConflictError(f'user {user_id} is still on a team', references=references)
		self.note_service.forget_user(user_id)
		self.user_store.delete(user_id)
		logging.debug(f'deleted user {user_id}')

	def existing_ids(self, user_ids:[int]) -> set:
		"""The subset of `user_ids` that are users. TeamService and NoteService ask this before naming a user."""
		return self.user_store.existing_ids(user_ids)

	def check_email_is_free(self, email:str, except_user_id:int | None = None):
		"""`email` is already lowercased by clean_user, as is every stored email, so the store's exact match is enough."""
		holder = self.user_store.get_by_email(email)
		if holder is not None and holder.id != except_user_id:
			raise ConflictError(f'email {email} is already in use', fields={'email': 'already in use'})

def clean_user(data:dict) -> (str, str):
	"""Field checks, no lookups: (name, email) trimmed and normalized, or a ValidationError naming every bad field."""
	errors = {}
	unexpected_fields(data, CONFIG.WRITABLE_FIELDS, CONFIG.READ_ONLY_FIELDS, errors)
	name = text_field(data, 'name', CONFIG.NAME_MAX_LENGTH, errors)
	email = text_field(data, 'email', CONFIG.EMAIL_MAX_LENGTH, errors)
	if email is not None:
		email = email.lower()    # BoB@edify.com and bob@edify.com are one address: compared and stored lowercased
		if not CONFIG.EMAIL_PATTERN.match(email):
			errors['email'] = 'must be a valid email address'
	if errors:
		raise ValidationError('invalid user', errors)
	return name, email
