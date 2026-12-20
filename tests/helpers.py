PASSWORD = "password123"
ADMIN_PASSWORD = "12345678"


def register(client, username, password=PASSWORD):
    return client.post(
        "/register",
        data={"username": username, "password": password, "password_again": password},
        follow_redirects=False,
    )


def login(client, username, password=PASSWORD):
    return client.post(
        "/login",
        data={"username": username, "password": password},
        follow_redirects=False,
    )


def login_admin(client):
    return login(client, "admin", ADMIN_PASSWORD)


def logout(client):
    return client.post("/logout", follow_redirects=False)


def create_habit(client, name="Test habit", goal=3):
    return client.post("/api/habits", json={"name": name, "goal": goal})


def next_day(client):
    return client.post("/api/clock/next-day")
