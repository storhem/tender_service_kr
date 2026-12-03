import { useEffect, useState } from "react";
import api, { errorText } from "../api/client";
import { useAuth } from "../auth";
import { BID_STATUS, fmtDate, fmtMoney, fmtNum, fmtSize } from "../utils";
import { Alert, Field } from "./common";
import { downloadFile } from "./FilesPanel";

export default function BidPanel({ tender, onChange }) {
  const { user } = useAuth();
  const [bid, setBid] = useState(null);
  const [form, setForm] = useState({ price: "", comment: "", values: {} });
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState("");
  const quantitative = tender.criteria.filter((c) => ["min_best", "max_best"].includes(c.kind));

  useEffect(() => {
    if (!tender.my_bid_id) return setBid(null);
    api.get(`/bids/${tender.my_bid_id}`).then(({ data }) => {
      setBid(data);
      setForm({
        price: data.price, comment: data.comment,
        values: Object.fromEntries(data.values.map((v) => [v.criterion_id, v.value])),
      });
    });
  }, [tender.my_bid_id]);

  const org = user.organization;
  if (org?.status !== "approved") {
    return (
      <section className="card">
        <h2>Заявка</h2>
        <p className="alert info">Подача заявок станет доступна после аккредитации организации
          (текущий статус: {org?.status === "rejected" ? `отказано — ${org.reject_reason}` : "на проверке"}).</p>
      </section>
    );
  }

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    const payload = {
      price: form.price, comment: form.comment,
      values: quantitative.map((c) => ({ criterion_id: c.id, value: form.values[c.id] })),
    };
    try {
      const canUpdate = bid && bid.status === "submitted";
      const { data } = canUpdate
        ? await api.put(`/bids/${bid.id}`, payload)
        : await api.post(`/tenders/${tender.id}/bids`, payload);
      setBid(data);
      setEditing(false);
      onChange();
    } catch (err) {
      setError(errorText(err));
    }
  };

  const withdraw = async () => {
    if (!window.confirm("Отозвать заявку? Подать её снова можно до окончания срока приёма.")) return;
    try {
      setBid((await api.post(`/bids/${bid.id}/withdraw`)).data);
      onChange();
    } catch (err) {
      setError(errorText(err));
    }
  };

  const upload = async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    const body = new FormData();
    body.append("file", file);
    try {
      await api.post(`/bids/${bid.id}/files`, body);
      setBid((await api.get(`/bids/${bid.id}`)).data);
    } catch (err) {
      setError(errorText(err));
    }
    e.target.value = "";
  };

  const active = bid && bid.status !== "withdrawn";
  const showForm = tender.can_bid && (!active || editing);

  return (
    <section className="card">
      <h2>Моя заявка</h2>
      <Alert error={error} />
      {active && !editing && (
        <>
          <dl className="props">
            <dt>Статус</dt><dd>{BID_STATUS[bid.status]}{bid.reject_reason && ` — ${bid.reject_reason}`}</dd>
            <dt>Цена</dt><dd><b>{fmtMoney(bid.price)}</b></dd>
            {quantitative.map((c) => (
              <span key={c.id} style={{ display: "contents" }}>
                <dt>{c.name}</dt><dd>{fmtNum(form.values[c.id])} {c.unit}</dd>
              </span>
            ))}
            <dt>Подана / изменена</dt><dd>{fmtDate(bid.submitted_at)} / {fmtDate(bid.updated_at)}</dd>
            {bid.rank && (<><dt>Место в рейтинге</dt><dd>{bid.rank} (итоговый балл {fmtNum(bid.total_score)})</dd></>)}
          </dl>
          {bid.comment && <p className="pre">{bid.comment}</p>}
          <h4>Документы заявки</h4>
          <ul className="files">
            {bid.attachments.map((f) => (
              <li key={f.id}><a href="#" onClick={(e) => { e.preventDefault(); downloadFile(f); }}>{f.filename}</a>
                <small className="muted"> {fmtSize(f.size)}</small></li>
            ))}
            {bid.attachments.length === 0 && <li className="muted">нет</li>}
          </ul>
          {tender.can_bid && bid.status === "submitted" && (
            <div className="actions">
              <button className="btn ghost" onClick={() => setEditing(true)}>Изменить</button>
              <label className="btn ghost">Прикрепить файл<input type="file" hidden onChange={upload} /></label>
              <button className="btn danger" onClick={withdraw}>Отозвать</button>
            </div>
          )}
        </>
      )}
      {bid?.status === "withdrawn" && !showForm && <p className="muted">Заявка отозвана</p>}
      {!bid && !tender.can_bid && <p className="muted">Приём заявок не ведётся</p>}

      {showForm && (
        <form onSubmit={submit}>
          <Field label={`Цена предложения, руб. (не выше ${fmtMoney(tender.start_price)})`}>
            <input type="number" required min="0.01" step="0.01" max={tender.start_price} value={form.price}
                   onChange={(e) => setForm({ ...form, price: e.target.value })} />
          </Field>
          {quantitative.map((c) => (
            <Field key={c.id} label={`${c.name}${c.unit ? `, ${c.unit}` : ""}`}
                   hint={c.kind === "min_best" ? "лучше меньшее значение" : "лучше большее значение"}>
              <input type="number" required min="0" step="0.01" value={form.values[c.id] ?? ""}
                     onChange={(e) => setForm({ ...form, values: { ...form.values, [c.id]: e.target.value } })} />
            </Field>
          ))}
          <Field label="Комментарий / описание предложения">
            <textarea rows={3} value={form.comment} onChange={(e) => setForm({ ...form, comment: e.target.value })} />
          </Field>
          <div className="actions">
            <button className="btn" type="submit">{active ? "Сохранить изменения" : "Подать заявку"}</button>
            {editing && <button className="btn ghost" type="button" onClick={() => setEditing(false)}>Отмена</button>}
          </div>
        </form>
      )}
    </section>
  );
}
