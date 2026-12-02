"""
Controllers. Each view parses the request, calls into `bluestaq.*`, and returns JSON.
"""

from django.http import JsonResponse


def hello(request):
	"""Placeholder endpoint: proves the server is up and routing."""
	return JsonResponse({"message": "hello world"})
