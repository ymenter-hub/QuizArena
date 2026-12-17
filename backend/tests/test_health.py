from django.test import Client


def test_health_is_public_and_needs_no_database():
    response = Client().get("/health/")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_swagger_ui_and_schema_are_public():
    client = Client()
    assert client.get("/docs/").status_code == 200
    assert client.get("/api/schema/").status_code == 200
