import helpers


def test_api_requires_login(client):
    assert client.get("/api/habits").status_code == 401
    assert client.post("/api/habits", json={"name": "x", "goal": 3}).status_code == 401


def test_page_redirects_to_login(client):
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/login"
    assert client.get("/login").status_code == 200


def test_register_logs_in_with_an_empty_habit_list(client):
    assert helpers.register(client, "alice").status_code == 303
    response = client.get("/api/habits")
    assert response.status_code == 200
    assert response.json() == []

    categories = client.get("/api/categories").json()
    names = {category["name"] for category in categories}
    assert {"Health", "Learning"} <= names


def test_admin_keeps_the_default_habits(client, second_client):
    helpers.login_admin(second_client)
    habits = second_client.get("/api/habits").json()
    assert len(habits) >= 3
    for habit in habits:
        assert {"id", "name", "goal", "week_streak", "bonus_weeks", "weeks"} <= set(habit)
        assert habit["weeks"] == []          # no seeded check-ins: statistics start empty
        assert habit["total_check_ins"] == 0


def test_duplicate_username_is_rejected(client):
    assert helpers.register(client, "alice").status_code == 303
    helpers.logout(client)
    response = helpers.register(client, "alice")
    assert response.status_code == 400
    assert "already taken" in response.text


def test_wrong_password_is_rejected(client):
    helpers.register(client, "alice")
    helpers.logout(client)
    response = helpers.login(client, "alice", "wrong-password")
    assert response.status_code == 401
    assert "Wrong username or password" in response.text


def test_login_works_after_logout(client):
    helpers.register(client, "alice")
    helpers.logout(client)
    assert client.get("/api/habits").status_code == 401
    assert helpers.login(client, "alice").status_code == 303
    assert client.get("/api/habits").status_code == 200


def test_logout_clears_the_session(client):
    helpers.register(client, "alice")
    assert client.get("/api/habits").status_code == 200
    assert helpers.logout(client).status_code == 303
    assert client.get("/api/habits").status_code == 401


def test_create_and_get_habit(client):
    helpers.register(client, "alice")
    response = helpers.create_habit(client, "Read", goal=4)
    assert response.status_code == 201
    habit = response.json()
    assert habit["name"] == "Read"
    assert habit["goal"] == 4
    assert response.headers["location"] == f"/api/habits/{habit['id']}"

    fetched = client.get(f"/api/habits/{habit['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["name"] == "Read"


def test_habit_validation_returns_422(client):
    helpers.register(client, "alice")
    assert client.post("/api/habits", json={"name": "", "goal": 3}).status_code == 422
    assert client.post("/api/habits", json={"name": "x", "goal": 0}).status_code == 422
    assert client.post("/api/habits", json={"name": "x", "goal": 8}).status_code == 422


def test_update_habit_put_and_patch(client):
    helpers.register(client, "alice")
    habit = helpers.create_habit(client, "Read", goal=4).json()

    put = client.put(
        f"/api/habits/{habit['id']}",
        json={"name": "Read more", "goal": 5, "active": True, "category_id": None},
    )
    assert put.status_code == 200
    assert put.json()["name"] == "Read more"
    assert put.json()["goal"] == 5

    patch = client.patch(f"/api/habits/{habit['id']}", json={"goal": 2})
    assert patch.status_code == 200
    assert patch.json()["goal"] == 2


def test_delete_habit(client):
    helpers.register(client, "alice")
    habit = helpers.create_habit(client).json()
    assert client.delete(f"/api/habits/{habit['id']}").status_code == 204
    assert client.get(f"/api/habits/{habit['id']}").status_code == 404
    assert client.delete(f"/api/habits/{habit['id']}").status_code == 404


def test_another_user_gets_404(client, second_client):
    helpers.register(client, "alice")
    habit_id = helpers.create_habit(client, "Alice habit").json()["id"]
    helpers.register(second_client, "bob")

    assert second_client.get(f"/api/habits/{habit_id}").status_code == 404
    assert (
        second_client.patch(f"/api/habits/{habit_id}", json={"goal": 1}).status_code == 404
    )
    assert second_client.delete(f"/api/habits/{habit_id}").status_code == 404
    assert (
        second_client.post(f"/api/habits/{habit_id}/check-in").status_code == 404
    )


def test_check_in_and_undo(client):
    helpers.register(client, "alice")
    habit_id = helpers.create_habit(client, "Run", goal=2).json()["id"]

    assert client.post(f"/api/habits/{habit_id}/check-in").status_code == 201
    assert client.post(f"/api/habits/{habit_id}/check-in").status_code == 409

    detail = client.get(f"/api/habits/{habit_id}").json()
    assert detail["week_check_ins"] == 1
    assert detail["checked_today"] is True

    assert client.delete(f"/api/habits/{habit_id}/check-in").status_code == 204
    assert client.delete(f"/api/habits/{habit_id}/check-in").status_code == 404


def test_week_streak_extra_and_bonus(client, second_client):
    helpers.register(client, "alice")
    habit_id = helpers.create_habit(client, "Gym", goal=2).json()["id"]
    helpers.login_admin(second_client)

    assert client.post(f"/api/habits/{habit_id}/check-in").status_code == 201
    assert helpers.next_day(second_client).status_code == 200
    assert client.post(f"/api/habits/{habit_id}/check-in").status_code == 201

    habit = client.get(f"/api/habits/{habit_id}").json()
    assert habit["week_met"] is True
    assert habit["week_streak"] == 1
    assert habit["status"] == 2

    assert helpers.next_day(second_client).status_code == 200
    assert client.post(f"/api/habits/{habit_id}/check-in").status_code == 201

    habit = client.get(f"/api/habits/{habit_id}").json()
    assert habit["week_extra"] == 1
    assert habit["bonus_weeks"] == 1
    assert habit["weeks"][0]["count"] == 3


def test_goal_change_recomputes_the_current_week(client):
    helpers.register(client, "alice")
    habit_id = helpers.create_habit(client, "Stretch", goal=1).json()["id"]
    assert client.post(f"/api/habits/{habit_id}/check-in").status_code == 201
    assert client.get(f"/api/habits/{habit_id}").json()["status"] == 2

    patched = client.patch(f"/api/habits/{habit_id}", json={"goal": 2}).json()
    assert patched["week_target"] == 2
    assert patched["week_met"] is False
    assert patched["status"] == 1


def test_clock_routes_are_admin_only(client, second_client):
    helpers.register(client, "alice")
    assert client.post("/api/clock/next-day").status_code == 403
    assert client.post("/api/clock/reset").status_code == 403

    helpers.login_admin(second_client)
    assert helpers.next_day(second_client).status_code == 200


def test_admin_users_page_is_for_admins(client, second_client):
    helpers.register(client, "alice")
    assert client.get("/admin/users").status_code == 403

    helpers.login_admin(second_client)
    assert second_client.get("/admin/users").status_code == 200


def test_categories_api(client):
    helpers.register(client, "alice")
    created = client.post("/api/categories", json={"name": "Sport"})
    assert created.status_code == 201
    category_id = created.json()["id"]
    assert client.get("/api/categories").status_code == 200

    habit = client.post(
        "/api/habits", json={"name": "Swim", "goal": 2, "category_id": category_id}
    ).json()
    assert habit["category_name"] == "Sport"
    assert client.post("/api/categories", json={"name": "Sport"}).status_code == 409
    assert client.delete(f"/api/categories/{category_id}").status_code == 204
    habit = client.get(f"/api/habits/{habit['id']}").json()
    assert habit["category_id"] is None


def test_tests_use_a_temporary_database():
    from app import db

    assert "test_habits.db" in str(db.engine.url)
    assert "habits.db" != str(db.engine.url).rsplit("/", 1)[-1]
