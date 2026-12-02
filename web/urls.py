from django.urls import path

from web import views

urlpatterns = [
	path("api/hello/", views.hello, name="hello"),
	path("api/users/", views.users, name="users"),
	path("api/users/<int:user_id>/", views.user, name="user"),
	path("api/teams/", views.teams, name="teams"),
	path("api/teams/<int:team_id>/", views.team, name="team"),
	path("api/notes/", views.notes, name="notes"),
	path("api/notes/<int:note_id>/", views.note, name="note"),
]
