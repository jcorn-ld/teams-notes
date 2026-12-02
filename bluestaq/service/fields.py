class CONFIG:
	ID_MAX = 2 ** 63 - 1         # the largest primary id the persistence tier can hold

def unexpected_fields(data:dict, writable:tuple, read_only:tuple, errors:dict):
	"""Flags every key the caller may not send: read-only ones as such, anything else as unknown."""
	for key in data:
		if key in read_only:
			errors[key] = 'read-only'
		elif key not in writable:
			errors[key] = 'unknown field'

def text_field(data:dict, name:str, max_length:int, errors:dict) -> str | None:
	"""A required string, trimmed, 1..max_length characters. Returns None and records the problem in `errors` otherwise."""
	if name not in data:
		errors[name] = 'required'
		return None
	value = data[name]
	if not isinstance(value, str):
		errors[name] = 'must be a string'
		return None
	value = value.strip()
	if not value:
		errors[name] = 'must not be blank'
		return None
	if len(value) > max_length:
		errors[name] = f'must be at most {max_length} characters'
		return None
	return value

def is_id(value) -> bool:
	"""True for an integer in the primary id range. A bool is an int in Python and is refused."""
	return isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= CONFIG.ID_MAX
