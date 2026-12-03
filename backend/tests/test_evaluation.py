from app.models import Role
from tests.conftest import multi_criteria_tender, quotation_tender


async def setup_evaluation(client, factory):
    """Тендер с тремя заявками, срок приёма которых истёк."""
    m1, h1 = await factory.staff(Role.COMMISSION)
    m2, h2 = await factory.staff(Role.COMMISSION)
    _, org = await factory.staff(Role.ORGANIZER)
    t = (await client.post("/api/tenders", headers=org, json=multi_criteria_tender([m1, m2]))).json()
    await client.post(f"/api/tenders/{t['id']}/publish", headers=org)
    crit = {c["kind"]: c["id"] for c in t["criteria"]}
    offers = [("900000", 30, 12), ("950000", 10, 36), ("980000", 20, 24)]
    bids = []
    for price, days, warranty in offers:
        _, sup = await factory.supplier()
        r = await client.post(f"/api/tenders/{t['id']}/bids", headers=sup, json={
            "price": price, "values": [{"criterion_id": crit["min_best"], "value": days},
                                       {"criterion_id": crit["max_best"], "value": warranty}]})
        assert r.status_code == 201, r.text
        bids.append(r.json()["id"])
    await factory.expire_deadline(t["id"])
    return t["id"], crit, bids, org, (h1, h2)


async def test_full_evaluation_flow(client, factory):
    tid, crit, bids, org, (h1, h2) = await setup_evaluation(client, factory)
    # Итоги нельзя подвести, пока не рассмотрены все заявки
    assert (await client.post(f"/api/tenders/{tid}/finalize", headers=org)).status_code == 409
    await client.post(f"/api/bids/{bids[0]}/admission", headers=h1, json={"admit": True})
    await client.post(f"/api/bids/{bids[1]}/admission", headers=h1, json={"admit": True})
    r = await client.post(f"/api/bids/{bids[2]}/admission", headers=h1, json={"admit": False})
    assert r.status_code == 400  # нет причины
    await client.post(f"/api/bids/{bids[2]}/admission", headers=h1,
                      json={"admit": False, "reason": "Не представлены сертификаты"})
    # Нельзя подвести итоги, пока комиссия не выставила все баллы
    await client.put(f"/api/tenders/{tid}/scores", headers=h1, json=[
        {"bid_id": bids[0], "criterion_id": crit["quality"], "score": 70},
        {"bid_id": bids[1], "criterion_id": crit["quality"], "score": 90}])
    assert (await client.post(f"/api/tenders/{tid}/finalize", headers=org)).status_code == 409
    r = await client.put(f"/api/tenders/{tid}/scores", headers=h2, json=[
        {"bid_id": bids[2], "criterion_id": crit["quality"], "score": 50}])
    assert r.status_code == 400  # отклонённая заявка не оценивается
    await client.put(f"/api/tenders/{tid}/scores", headers=h2, json=[
        {"bid_id": bids[0], "criterion_id": crit["quality"], "score": 80},
        {"bid_id": bids[1], "criterion_id": crit["quality"], "score": 90}])

    r = await client.post(f"/api/tenders/{tid}/finalize", headers=org)
    assert r.status_code == 200 and r.json()["winner_bid_id"] == bids[1]
    p = (await client.get(f"/api/tenders/{tid}/protocol")).json()
    assert [(row["bid_id"], row["total"]) for row in p["rows"]] == [(bids[1], "95.66"), (bids[0], "67.50")]
    assert p["rejected"][0]["reason"] == "Не представлены сертификаты"
    assert p["economy"] == "50000.00" and p["economy_percent"] == "5.00"

    stats = (await client.get("/api/stats", headers=org)).json()
    assert stats["by_status"]["completed"] == 1 and stats["economy"] == "50000.00"


async def test_scores_only_by_members(client, factory):
    tid, crit, bids, org, _ = await setup_evaluation(client, factory)
    _, stranger = await factory.staff(Role.COMMISSION)
    r = await client.put(f"/api/tenders/{tid}/scores", headers=stranger, json=[])
    assert r.status_code == 403
    assert (await client.post(f"/api/bids/{bids[0]}/admission", headers=stranger,
                              json={"admit": True})).status_code == 403


async def test_all_rejected_makes_failed(client, factory):
    tid, _, bids, org, (h1, _) = await setup_evaluation(client, factory)
    for b in bids:
        await client.post(f"/api/bids/{b}/admission", headers=h1, json={"admit": False, "reason": "Несоответствие"})
    r = await client.post(f"/api/tenders/{tid}/finalize", headers=org)
    assert r.json()["status"] == "failed"
    assert (await client.get(f"/api/tenders/{tid}/protocol")).json()["rows"] == []


async def test_questions_and_answers(client, factory):
    _, org = await factory.staff(Role.ORGANIZER)
    tid = (await client.post("/api/tenders", headers=org, json=quotation_tender())).json()["id"]
    await client.post(f"/api/tenders/{tid}/publish", headers=org)
    _, sup = await factory.supplier()
    r = await client.post(f"/api/tenders/{tid}/questions", headers=sup, json={"text": "Какая плотность бумаги?"})
    qid = r.json()["id"]
    assert (await client.post(f"/api/questions/{qid}/answer", headers=sup, json={"answer": "x"})).status_code == 403
    await client.post(f"/api/questions/{qid}/answer", headers=org, json={"answer": "80 г/м²"})
    qs = (await client.get(f"/api/tenders/{tid}/questions")).json()
    assert qs[0]["answer"] == "80 г/м²" and qs[0]["is_mine"] is False


async def test_files_upload_and_access(client, factory):
    _, org = await factory.staff(Role.ORGANIZER)
    tid = (await client.post("/api/tenders", headers=org, json=quotation_tender())).json()["id"]
    r = await client.post(f"/api/tenders/{tid}/files", headers=org,
                          files={"file": ("ТЗ.pdf", b"%PDF-1.4 test", "application/pdf")})
    assert r.status_code == 201
    r = await client.post(f"/api/tenders/{tid}/files", headers=org,
                          files={"file": ("virus.exe", b"MZ", "application/octet-stream")})
    assert r.status_code == 400
    await client.post(f"/api/tenders/{tid}/publish", headers=org)
    files = (await client.get(f"/api/tenders/{tid}/files")).json()
    r = await client.get(f"/api/files/{files[0]['id']}")
    assert r.status_code == 200 and r.content == b"%PDF-1.4 test"

    _, sup = await factory.supplier()
    bid_id = (await client.post(f"/api/tenders/{tid}/bids", headers=sup, json={"price": "1000"})).json()["id"]
    fid = (await client.post(f"/api/bids/{bid_id}/files", headers=sup,
                             files={"file": ("КП.docx", b"offer", "application/octet-stream")})).json()["id"]
    assert (await client.get(f"/api/files/{fid}", headers=sup)).status_code == 200
    assert (await client.get(f"/api/files/{fid}", headers=org)).status_code == 403  # до вскрытия
