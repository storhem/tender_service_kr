from app.models import Role
from app.seed import make_inn

REG = {
    "email": "new@supplier.ru", "password": "Secret12345", "full_name": "Иван Иванов",
    "organization": {"name": "ООО «Новый поставщик»", "inn": make_inn("710499999")},
}


async def test_register_login_me(client):
    r = await client.post("/api/auth/register", json=REG)
    assert r.status_code == 201, r.text
    assert r.json()["organization"]["status"] == "pending"
    r = await client.post("/api/auth/login", json={"email": REG["email"], "password": REG["password"]})
    assert r.status_code == 200
    token = r.json()["access_token"]
    r = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.json()["role"] == "supplier"


async def test_register_duplicate_and_invalid_inn(client):
    await client.post("/api/auth/register", json=REG)
    r = await client.post("/api/auth/register", json=REG)
    assert r.status_code == 409
    bad = {**REG, "email": "x@y.ru", "organization": {"name": "ООО «Тест»", "inn": "1234567890"}}
    r = await client.post("/api/auth/register", json=bad)
    assert r.status_code == 422
    short = {**REG, "email": "z@y.ru", "password": "123"}
    assert (await client.post("/api/auth/register", json=short)).status_code == 422


async def test_wrong_password_and_no_token(client):
    await client.post("/api/auth/register", json=REG)
    r = await client.post("/api/auth/login", json={"email": REG["email"], "password": "wrongpass"})
    assert r.status_code == 401
    assert (await client.get("/api/auth/me")).status_code == 401
    r = await client.get("/api/auth/me", headers={"Authorization": "Bearer abc.def.ghi"})
    assert r.status_code == 401


async def test_role_restrictions(client, factory):
    _, sup = await factory.supplier()
    assert (await client.get("/api/users", headers=sup)).status_code == 403
    assert (await client.post("/api/tenders", headers=sup, json={})).status_code in (403, 422)
    _, org = await factory.staff(Role.ORGANIZER)
    assert (await client.get("/api/users", headers=org)).status_code == 403
    assert (await client.get("/api/organizations", headers=org)).status_code == 200


async def test_admin_creates_staff_and_blocks(client, factory):
    _, admin = await factory.staff(Role.ADMIN)
    r = await client.post("/api/users", headers=admin, json={
        "email": "member@co.ru", "password": "Member12345", "full_name": "Член комиссии", "role": "commission"})
    assert r.status_code == 201
    uid = r.json()["id"]
    r = await client.post("/api/users", headers=admin, json={
        "email": "s@co.ru", "password": "Member12345", "full_name": "Поставщик", "role": "supplier"})
    assert r.status_code == 422
    r = await client.patch(f"/api/users/{uid}", headers=admin, json={"is_active": False})
    assert r.json()["is_active"] is False
    r = await client.post("/api/auth/login", json={"email": "member@co.ru", "password": "Member12345"})
    assert r.status_code == 403


async def test_accreditation_and_audit(client, factory):
    _, admin = await factory.staff(Role.ADMIN)
    r = await client.post("/api/auth/register", json=REG)
    org_id = r.json()["organization"]["id"]
    r = await client.post(f"/api/organizations/{org_id}/accreditation", headers=admin, json={"approve": False})
    assert r.status_code == 400  # отказ без причины
    r = await client.post(f"/api/organizations/{org_id}/accreditation", headers=admin, json={"approve": True})
    assert r.json()["status"] == "approved"
    log = (await client.get("/api/audit", headers=admin)).json()
    assert [x["action"] for x in log][:2] == ["accredit", "register"]
