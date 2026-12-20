import helpers


def test_index_page_renders_for_a_logged_in_user(client):
    helpers.register(client, "alice")
    response = client.get("/")
    assert response.status_code == 200
    assert "Habits" in response.text
    assert "New habit" in response.text
    assert "Weekly target" in response.text


def test_login_page_renders(client):
    response = client.get("/login")
    assert response.status_code == 200
    assert "Log in" in response.text
    assert "Register" in response.text


def test_register_page_renders(client):
    response = client.get("/register")
    assert response.status_code == 200
    assert "Create account" in response.text


def test_pages_require_login(client):
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/login"


def test_index_page_does_not_show_the_demo_clock_to_regular_users(client):
    helpers.register(client, "alice")
    response = client.get("/")
    assert "Next day" not in response.text
    assert "Demo clock" not in response.text


def test_habit_form_creates_a_habit(client):
    helpers.register(client, "alice")
    response = client.post(
        "/habits",
        data={"name": "Swim", "goal": "3", "category_id": ""},
        follow_redirects=False,
    )
    assert response.status_code == 303
    habits = client.get("/api/habits").json()
    assert any(habit["name"] == "Swim" for habit in habits)
