class ServiceError(Exception):
	"""Base for every failure a CRUD service reports to its caller."""

class ValidationError(ServiceError):
	"""The data sent breaks a field rule. `fields` maps each offending field to what is wrong with it."""
	def __init__(self, message:str, fields:dict | None = None):
		super().__init__(message)
		self.fields = fields or {}

class NotFoundError(ServiceError):
	"""No object of this kind has this primary id."""
	def __init__(self, kind:str, id:int):
		super().__init__(f'{kind} {id} does not exist')
		self.kind = kind
		self.id = id

class ConflictError(ServiceError):
	"""
	The data is well-formed but collides with what is stored. `fields` names a value already in use;
	`references` lists the objects that still depend on the one being deleted.
	"""
	def __init__(self, message:str, fields:dict | None = None, references:dict | None = None):
		super().__init__(message)
		self.fields = fields or {}
		self.references = references or {}
