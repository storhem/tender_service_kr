from app.models import Role
from tests.conftest import deadline, multi_criteria_tender, quotation_tender


async def test_create_quotation_forces_price_criterion(client, factory):
    _, org = await factory.staff(Role.ORGANIZER)
    r = await client.post("/api/tenders", headers=org, json=quotation_tender())
    assert r.status_code == 201, r.text
    t = r.json()
    assert t["status"] == "draft" and t["number"].startswith("T-")
    assert [(c["kind"], float(c["weight"])) for c in t["criteria"]] == [("price", 100.0)]


async def test_publish_validation(client, factory):
    _, org = await factory.staff(Role.ORGANIZER)
    data = multi_criteria_tender([], criteria=[{"name": "Цена", "kind": "price", "weight": 50}])
    tid = (await client.post("/api/tenders", headers=org, json=data)).json()["id"]
    r = await client.post(f"/api/tenders/{tid}/publish", headers=org)
    assert r.status_code == 422
    errors = r.json()["detail"]
    assert any("100 %" in e for e in errors) and any("комиссию" in e for e in errors)


async def test_publish_and_visibility(client, factory):
    _, org = await factory.staff(Role.ORGANIZER)
    _, sup = await factory.supplier()
    tid = (await client.post("/api/tenders", headers=org, json=quotation_tender())).json()["id"]
    # Черновик не виден поставщику и анонимному пользователю
    assert (await client.get(f"/api/tenders/{tid}", headers=sup)).status_code == 404
    assert (await client.get("/api/tenders")).json()["total"] == 0
    r = await client.post(f"/api/tenders/{tid}/publish", headers=org)
    assert r.json()["status"] == "published"
    r = await client.get(f"/api/tenders/{tid}", headers=sup)
    assert r.status_code == 200 and r.json()["can_bid"] is True
    assert (await client.get("/api/tenders")).json()["total"] == 1


async def test_edit_only_in_draft(client, factory):
    _, org = await factory.staff(Role.ORGANIZER)
    tid = (await client.post("/api/tenders", headers=org, json=quotation_tender())).json()["id"]
    r = await client.put(f"/api/tenders/{tid}", headers=org, json=quotation_tender(title="Новое название закупки"))
    assert r.json()["title"] == "Новое название закупки"
    await client.post(f"/api/tenders/{tid}/publish", headers=org)
    r = await client.put(f"/api/tenders/{tid}", headers=org, json=quotation_tender())
    assert r.status_code == 409


async def test_foreign_organizer_cannot_manage(client, factory):
    _, org1 = await factory.staff(Role.ORGANIZER)
    _, org2 = await factory.staff(Role.ORGANIZER)
    tid = (await client.post("/api/tenders", headers=org1, json=quotation_tender())).json()["id"]
    assert (await client.post(f"/api/tenders/{tid}/publish", headers=org2)).status_code == 403


async def test_closed_tender_only_for_invited(client, factory):
    _, org = await factory.staff(Role.ORGANIZER)
    o1, s1 = await factory.supplier()
    o2, _ = await factory.supplier()
    _, s3 = await factory.supplier()
    data = quotation_tender(access_type="closed", invited_org_ids=[o1, o2])
    tid = (await client.post("/api/tenders", headers=org, json=data)).json()["id"]
    assert (await client.post(f"/api/tenders/{tid}/publish", headers=org)).status_code == 200
    assert (await client.get(f"/api/tenders/{tid}", headers=s1)).status_code == 200
    assert (await client.get(f"/api/tenders/{tid}", headers=s3)).status_code == 404
    assert (await client.get("/api/tenders", headers=s3)).json()["total"] == 0


async def test_catalog_search_filter_and_paging(client, factory):
    _, org = await factory.staff(Role.ORGANIZER)
    for i, (title, price) in enumerate([("Поставка бумаги", 50000), ("Поставка мебели", 300000),
                                        ("Ремонт кровли", 900000)]):
        tid = (await client.post("/api/tenders", headers=org, json=quotation_tender(
            title=title, start_price=str(price), bids_deadline=deadline(i + 1)))).json()["id"]
        await client.post(f"/api/tenders/{tid}/publish", headers=org)
    r = (await client.get("/api/tenders", params={"q": "поставка"})).json()
    assert r["total"] == 2
    r = (await client.get("/api/tenders", params={"price_min": 100000, "sort": "-price"})).json()
    assert [t["title"] for t in r["items"]] == ["Ремонт кровли", "Поставка мебели"]
    r = (await client.get("/api/tenders", params={"size": 2, "page": 2})).json()
    assert r["total"] == 3 and len(r["items"]) == 1
    assert r["items"][0]["bids_count"] is None  # анониму число заявок не раскрывается


async def test_cancel_requires_reason(client, factory):
    _, org = await factory.staff(Role.ORGANIZER)
    tid = (await client.post("/api/tenders", headers=org, json=quotation_tender())).json()["id"]
    await client.post(f"/api/tenders/{tid}/publish", headers=org)
    assert (await client.post(f"/api/tenders/{tid}/cancel", headers=org, json={"reason": ""})).status_code == 422
    r = await client.post(f"/api/tenders/{tid}/cancel", headers=org, json={"reason": "Изменилась потребность"})
    assert r.json()["status"] == "cancelled"
