import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import api, { errorText } from "../api/client";
import { useAuth } from "../auth";
import { Alert, Pagination, StatusBadge } from "../components/common";
import { fmtDate, fmtMoney, PROCEDURE, STATUS } from "../utils";

const SIZE = 10;

export default function CatalogPage() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const [data, setData] = useState({ items: [], total: 0 });
  const [categories, setCategories] = useState([]);
  const [error, setError] = useState("");
  const [q, setQ] = useState(params.get("q") || "");
  const page = Number(params.get("page") || 1);

  useEffect(() => {
    api.get("/tenders/categories").then((r) => setCategories(r.data)).catch(() => {});
  }, []);

  useEffect(() => {
    const query = Object.fromEntries(params.entries());
    if (query.mine) query.mine = true;
    api.get("/tenders", { params: { size: SIZE, ...query } })
      .then((r) => { setData(r.data); setError(""); })
      .catch((e) => setError(errorText(e)));
  }, [params, user]);

  const setParam = (key, value) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value); else next.delete(key);
    if (key !== "page") next.delete("page");
    setParams(next);
  };

  const staff = user && ["admin", "organizer"].includes(user.role);

  return (
    <>
      <div className="page-head">
        <h1>Тендеры</h1>
        <span className="muted">Найдено: {data.total}</span>
      </div>

      <form className="filters card" onSubmit={(e) => { e.preventDefault(); setParam("q", q.trim()); }}>
        <label className="field search-field"><span>Поиск тендера</span>
          <input placeholder="Номер, название или описание" value={q} onChange={(e) => setQ(e.target.value)} />
        </label>
        <label className="field"><span>Статус</span>
        <select value={params.get("status") || ""} onChange={(e) => setParam("status", e.target.value)}>
          <option value="">Все статусы</option>
          {Object.entries(STATUS).filter(([k]) => staff || k !== "draft")
            .map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select></label>
        <label className="field"><span>Способ закупки</span>
        <select value={params.get("procedure_type") || ""} onChange={(e) => setParam("procedure_type", e.target.value)}>
          <option value="">Любой способ</option>
          {Object.entries(PROCEDURE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select></label>
        <label className="field"><span>Категория</span>
        <select value={params.get("category") || ""} onChange={(e) => setParam("category", e.target.value)}>
          <option value="">Все категории</option>
          {categories.map((c) => <option key={c}>{c}</option>)}
        </select></label>
        <label className="field price-field"><span>Цена от, ₽</span>
        <input type="number" min="0" placeholder="Цена от" defaultValue={params.get("price_min") || ""}
               onBlur={(e) => setParam("price_min", e.target.value)} /></label>
        <label className="field price-field"><span>Цена до, ₽</span>
        <input type="number" min="0" placeholder="Цена до" defaultValue={params.get("price_max") || ""}
               onBlur={(e) => setParam("price_max", e.target.value)} /></label>
        <label className="field"><span>Порядок вывода</span>
        <select value={params.get("sort") || "-created"} onChange={(e) => setParam("sort", e.target.value)}>
          <option value="-created">Сначала новые</option>
          <option value="deadline">По сроку подачи</option>
          <option value="-price">Цена по убыванию</option>
          <option value="price">Цена по возрастанию</option>
        </select></label>
        <div className="filter-actions">
        {user && (
          <label className="check">
            <input type="checkbox" checked={!!params.get("mine")}
                   onChange={(e) => setParam("mine", e.target.checked ? "1" : "")} />
            {user.role === "supplier" ? "С моим участием" : "Только мои"}
          </label>
        )}
        <button className="btn" type="submit">Найти</button>
        </div>
      </form>

      <Alert error={error} />
      {data.items.length === 0 && !error && <p className="muted">Тендеры не найдены</p>}

      <div className="table-wrap">
        <table className="table tender-register">
          <caption className="sr-only">Перечень тендеров</caption>
          <thead><tr>
            <th scope="col">Номер и наименование</th>
            <th scope="col">Способ закупки и статус</th>
            <th scope="col">Начальная цена</th>
            <th scope="col">Окончание приёма заявок</th>
            {staff && <th scope="col">Заявок</th>}
          </tr></thead>
          <tbody>
        {data.items.map((t) => (
          <tr key={t.id}>
            <td><div className="muted small">{t.number}</div>
              <Link className="tender-title" to={`/tenders/${t.id}`}>{t.title}</Link>
              {t.category && <div className="muted small">{t.category}</div>}
            </td>
            <td><div>{PROCEDURE[t.procedure_type]}</div>
              {t.access_type === "closed" && <div className="muted small">Закрытая процедура</div>}
              <StatusBadge status={t.status} />
            </td>
            <td className="nowrap">{fmtMoney(t.start_price)}</td>
            <td>{fmtDate(t.bids_deadline)}</td>
            {staff && <td>{t.bids_count ?? "—"}</td>}
          </tr>
        ))}
          </tbody>
        </table>
      </div>
      <Pagination page={page} size={SIZE} total={data.total} onChange={(p) => setParam("page", String(p))} />
    </>
  );
}
