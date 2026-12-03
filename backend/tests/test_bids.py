from app.models import Role
from tests.conftest import multi_criteria_tender, quotation_tender


async def published_quotation(client, factory, **over):
    _, org = await factory.staff(Role.ORGANIZER)
    tid = (await client.post("/api/tenders", headers=org, json=quotation_tender(**over))).json()["id"]
    await client.post(f"/api/tenders/{tid}/publish", headers=org)
    return tid, org


async def test_submit_and_sealed(client, factory):
    tid, org = await published_quotation(client, factory)
    _, sup = await factory.supplier()
    r = await client.post(f"/api/tenders/{tid}/bids", headers=sup, json={"price": "90000"})
    assert r.status_code == 201, r.text
    bid_id = r.json()["id"]
    # До окончания срока организатор видит только количество заявок, но не их содержимое
    assert (await client.get(f"/api/tenders/{tid}", headers=org)).json()["bids_count"] == 1
    assert (await client.get(f"/api/tenders/{tid}/bids", headers=org)).status_code == 403
    assert (await client.get(f"/api/bids/{bid_id}", headers=org)).status_code == 403
    assert (await client.get(f"/api/bids/{bid_id}", headers=sup)).status_code == 200


async def test_bid_validation(client, factory):
    tid, _ = await published_quotation(client, factory)
    _, pending = await factory.supplier(approved=False)
    assert (await client.post(f"/api/tenders/{tid}/bids", headers=pending, json={"price": "1"})).status_code == 403
    _, sup = await factory.supplier()
    assert (await client.post(f"/api/tenders/{tid}/bids", headers=sup, json={"price": "100001"})).status_code == 400
    assert (await client.post(f"/api/tenders/{tid}/bids", headers=sup, json={"price": "0"})).status_code == 422
    assert (await client.post(f"/api/tenders/{tid}/bids", headers=sup, json={"price": "500"})).status_code == 201
    assert (await client.post(f"/api/tenders/{tid}/bids", headers=sup, json={"price": "400"})).status_code == 409


async def test_quantitative_values_required(client, factory):
    m, _ = await factory.staff(Role.COMMISSION)
    _, org = await factory.staff(Role.ORGANIZER)
    tid = (await client.post("/api/tenders", headers=org, json=multi_criteria_tender([m]))).json()["id"]
    await client.post(f"/api/tenders/{tid}/publish", headers=org)
    _, sup = await factory.supplier()
    r = await client.post(f"/api/tenders/{tid}/bids", headers=sup, json={"price": "900000"})
    assert r.status_code == 400 and "Срок поставки" in r.json()["detail"]


async def test_update_withdraw_resubmit(client, factory):
    tid, _ = await published_quotation(client, factory)
    _, sup = await factory.supplier()
    bid_id = (await client.post(f"/api/tenders/{tid}/bids", headers=sup, json={"price": "95000"})).json()["id"]
    r = await client.put(f"/api/bids/{bid_id}", headers=sup, json={"price": "93000", "comment": "Скидка"})
    assert r.json()["price"] == "93000.00"
    assert (await client.post(f"/api/bids/{bid_id}/withdraw", headers=sup)).json()["status"] == "withdrawn"
    r = await client.post(f"/api/tenders/{tid}/bids", headers=sup, json={"price": "92000"})
    assert r.status_code == 201 and r.json()["id"] == bid_id and r.json()["status"] == "submitted"
    my = (await client.get("/api/bids/my", headers=sup)).json()
    assert len(my) == 1 and my[0]["tender_status"] == "published"


async def test_deadline_closes_acceptance(client, factory):
    tid, org = await published_quotation(client, factory)
    _, s1 = await factory.supplier()
    _, s2 = await factory.supplier()
    b1 = (await client.post(f"/api/tenders/{tid}/bids", headers=s1, json={"price": "90000"})).json()["id"]
    await client.post(f"/api/tenders/{tid}/bids", headers=s2, json={"price": "85000"})
    await factory.expire_deadline(tid)
    assert (await client.get(f"/api/tenders/{tid}")).json()["status"] == "evaluation"
    assert (await client.put(f"/api/bids/{b1}", headers=s1, json={"price": "1000"})).status_code == 409
    assert len((await client.get(f"/api/tenders/{tid}/bids", headers=org)).json()) == 2


async def test_single_bid_makes_tender_failed(client, factory):
    tid, _ = await published_quotation(client, factory)
    _, sup = await factory.supplier()
    await client.post(f"/api/tenders/{tid}/bids", headers=sup, json={"price": "90000"})
    await factory.expire_deadline(tid)
    t = (await client.get(f"/api/tenders/{tid}")).json()
    assert t["status"] == "failed" and "Подано заявок: 1" in t["status_reason"]
