import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import api, { errorText } from "../api/client";
import { Alert, Field } from "../components/common";
import { CRITERION, fromLocalInput, toLocalInput } from "../utils";

const DEFAULT_CRITERIA = [
  { name: "Цена договора", kind: "price", weight: 60, unit: "руб." },
  { name: "Срок поставки", kind: "min_best", weight: 20, unit: "дн." },
  { name: "Квалификация участника", kind: "quality", weight: 20, unit: "балл" },
];

function inDays(n) {
  const d = new Date(Date.now() + n * 86400000);
  d.setHours(12, 0, 0, 0);
  return d.toISOString();
}

export default function TenderFormPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [f, setF] = useState({
    title: "", description: "", category: "", procedure_type: "quotation", access_type: "open",
    start_price: "", delivery_place: "", delivery_terms: "", bids_deadline: toLocalInput(inDays(7)),
    criteria: DEFAULT_CRITERIA, commission_ids: [], invited_org_ids: [],
  });
  const [members, setMembers] = useState([]);
  const [orgs, setOrgs] = useState([]);
  const [error, setError] = useState("");

  useEffect(() => {
    api.get("/staff/commission").then((r) => setMembers(r.data));
    api.get("/organizations", { params: { status: "approved" } }).then((r) => setOrgs(r.data));
    if (id) {
      api.get(`/tenders/${id}`).then(({ data: t }) => setF({
        ...t, bids_deadline: toLocalInput(t.bids_deadline),
        criteria: t.criteria.map((c) => ({ ...c, weight: Number(c.weight) })),
        commission_ids: t.commission.map((m) => m.id), invited_org_ids: t.invited.map((o) => o.id),
      })).catch((e) => setError(errorText(e)));
    }
  }, [id]);

  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const setCrit = (i, k, v) => setF({ ...f, criteria: f.criteria.map((c, j) => (i === j ? { ...c, [k]: v } : c)) });
  const toggle = (k, v) => setF({ ...f, [k]: f[k].includes(v) ? f[k].filter((x) => x !== v) : [...f[k], v] });
  const weightSum = f.criteria.reduce((s, c) => s + Number(c.weight || 0), 0);
  const proposal = f.procedure_type === "proposal";

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    if (proposal && weightSum !== 100) return setError(`Сумма весов критериев ${weightSum} %, должна быть 100 %`);
    const payload = {
      title: f.title, description: f.description, category: f.category, procedure_type: f.procedure_type,
      access_type: f.access_type, start_price: f.start_price, delivery_place: f.delivery_place,
      delivery_terms: f.delivery_terms, bids_deadline: fromLocalInput(f.bids_deadline),
      criteria: proposal ? f.criteria.map((c) => ({ ...c, weight: Number(c.weight) })) : [],
      commission_ids: f.commission_ids, invited_org_ids: f.access_type === "closed" ? f.invited_org_ids : [],
    };
    try {
      const { data } = id ? await api.put(`/tenders/${id}`, payload) : await api.post("/tenders", payload);
      navigate(`/tenders/${data.id}`);
    } catch (err) {
      setError(errorText(err));
    }
  };

  return (
    <form className="card" onSubmit={submit}>
      <h1>{id ? "Редактирование тендера" : "Новый тендер"}</h1>
      <Alert error={error} />
      <Field label="Предмет закупки"><input required minLength={5} value={f.title} onChange={set("title")} /></Field>
      <Field label="Описание и требования">
        <textarea rows={4} value={f.description} onChange={set("description")} />
      </Field>
      <div className="grid3">
        <Field label="Способ закупки">
          <select value={f.procedure_type} onChange={set("procedure_type")}>
            <option value="quotation">Запрос котировок (по цене)</option>
            <option value="proposal">Запрос предложений (по критериям)</option>
          </select>
        </Field>
        <Field label="Форма участия">
          <select value={f.access_type} onChange={set("access_type")}>
            <option value="open">Открытая</option>
            <option value="closed">Закрытая (по приглашению)</option>
          </select>
        </Field>
        <Field label="Категория"><input value={f.category} onChange={set("category")} /></Field>
        <Field label="Начальная (максимальная) цена, руб.">
          <input type="number" required min="0.01" step="0.01" value={f.start_price} onChange={set("start_price")} />
        </Field>
        <Field label="Окончание приёма заявок">
          <input type="datetime-local" required value={f.bids_deadline} onChange={set("bids_deadline")} />
        </Field>
        <Field label="Место поставки"><input value={f.delivery_place} onChange={set("delivery_place")} /></Field>
      </div>
      <Field label="Условия поставки и оплаты">
        <textarea rows={2} value={f.delivery_terms} onChange={set("delivery_terms")} />
      </Field>

      {proposal && (
        <section>
          <h3>Критерии оценки <small className={weightSum === 100 ? "ok" : "bad"}>сумма весов: {weightSum} %</small></h3>
          <div className="table-wrap">
          <table className="table criteria-table">
            <thead><tr><th>Наименование</th><th>Вид</th><th>Вес, %</th><th>Ед. изм.</th><th /></tr></thead>
            <tbody>
              {f.criteria.map((c, i) => (
                <tr key={i}>
                  <td><input required value={c.name} onChange={(e) => setCrit(i, "name", e.target.value)} /></td>
                  <td>
                    <select value={c.kind} onChange={(e) => setCrit(i, "kind", e.target.value)}>
                      {Object.entries(CRITERION).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                    </select>
                  </td>
                  <td><input type="number" min="1" max="100" required value={c.weight}
                             onChange={(e) => setCrit(i, "weight", e.target.value)} /></td>
                  <td><input value={c.unit} onChange={(e) => setCrit(i, "unit", e.target.value)} /></td>
                  <td><button type="button" className="btn ghost"
                              aria-label={`Удалить критерий ${c.name || i + 1}`}
                              onClick={() => setF({ ...f, criteria: f.criteria.filter((_, j) => j !== i) })}>Удалить</button></td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
          <button type="button" className="btn ghost" onClick={() => setF({
            ...f, criteria: [...f.criteria, { name: "", kind: "quality", weight: 0, unit: "" }] })}>
            Добавить критерий
          </button>
        </section>
      )}

      <section>
        <h3>Закупочная комиссия</h3>
        {members.length === 0 && <p className="muted">Нет пользователей с ролью «Член комиссии»</p>}
        <div className="checks">
          {members.map((m) => (
            <label key={m.id} className="check">
              <input type="checkbox" checked={f.commission_ids.includes(m.id)}
                     onChange={() => toggle("commission_ids", m.id)} />{m.full_name}
            </label>
          ))}
        </div>
      </section>

      {f.access_type === "closed" && (
        <section>
          <h3>Приглашённые поставщики <small className="muted">(не менее двух)</small></h3>
          <div className="checks">
            {orgs.map((o) => (
              <label key={o.id} className="check">
                <input type="checkbox" checked={f.invited_org_ids.includes(o.id)}
                       onChange={() => toggle("invited_org_ids", o.id)} />{o.name} (ИНН {o.inn})
              </label>
            ))}
          </div>
        </section>
      )}

      <div className="actions">
        <button className="btn" type="submit">Сохранить черновик</button>
        <button className="btn ghost" type="button" onClick={() => navigate(-1)}>Отмена</button>
      </div>
    </form>
  );
}
