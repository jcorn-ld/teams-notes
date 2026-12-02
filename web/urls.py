from django.urls import path

from web import views

urlpatterns = [
	path("api/hello/", views.hello, name="hello"),
]
