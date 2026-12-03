import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import api, { errorText } from "../api/client";
import { useAuth } from "../auth";
import BidPanel from "../components/BidPanel";
import { Alert, StatusBadge } from "../components/common";
import EvaluationPanel from "../components/EvaluationPanel";
import FilesPanel from "../components/FilesPanel";
import QuestionsPanel from "../components/QuestionsPanel";
import { ACCESS, CRITERION, fmtDate, fmtMoney, PROCEDURE, timeLeft } from "../utils";

export default function TenderPage() {
  const { id } = useParams();
  const { user } = useAuth();
  const navigate = useNavigate();
  const [t, setT] = useState(null);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const load = useCallback(() => {
    api.get(`/tenders/${id}`).then((r) => setT(r.data)).catch((e) => setError(errorText(e)));
  }, [id]);
  useEffect(load, [load, user]);

  const action = async (fn, okText) => {
    setError("");
    setMessage("");
    try {
      await fn();
      setMessage(okText);
      load();
    } catch (e) {
      setError(errorText(e));
    }
  };

  if (!t) return <Alert error={error} />;

  const publish = () => action(() => api.post(`/tenders/${id}/publish`), "Тендер опубликован");
  const cancel = () => {
    const reason = window.prompt("Укажите причину отмены тендера");
    if (reason) action(() => api.post(`/tenders/${id}/cancel`, { reason }), "Тендер отменён");
  };
  const remove = async () => {
    if (!window.confirm("Удалить черновик?")) return;
    try {
      await api.delete(`/tenders/${id}`);
      navigate("/");
    } catch (e) {
      setError(errorText(e));
    }
  };

  const reviewer = t.can_edit || t.is_commission;

  return (
    <>
      <div className="page-head">
        <div>
          <p className="tender-reference">{t.number}. {PROCEDURE[t.procedure_type]}. {ACCESS[t.access_type]} процедура</p>
          <h1>{t.title}</h1>
        </div>
        <StatusBadge status={t.status} />
      </div>
      <Alert error={error} success={message} />
      {t.status_reason && <div className="alert info">{t.status_reason}</div>}

      {t.can_edit && (
        <div className="actions">
          {t.status === "draft" && <Link className="btn ghost" to={`/tenders/${id}/edit`}>Редактировать</Link>}
          {t.status === "draft" && <button className="btn" onClick={publish}>Опубликовать</button>}
          {["draft", "published"].includes(t.status) && <button className="btn danger" onClick={cancel}>Отменить</button>}
          {t.status === "draft" && <button className="btn ghost" onClick={remove}>Удалить</button>}
        </div>
      )}
      {["completed", "failed"].includes(t.status) && (
        <div className="actions"><Link className="btn" to={`/tenders/${id}/protocol`}>Протокол подведения итогов</Link></div>
      )}

      <div className="layout-2">
        <div>
          <section className="card">
            <h2>Сведения о закупке</h2>
            <dl className="props">
              <dt>Начальная (максимальная) цена</dt><dd><b>{fmtMoney(t.start_price)}</b></dd>
              <dt>Окончание приёма заявок</dt>
              <dd>{fmtDate(t.bids_deadline)}{t.status === "published" && ` (осталось ${timeLeft(t.bids_deadline)})`}</dd>
              <dt>Категория</dt><dd>{t.category || "—"}</dd>
              <dt>Место поставки</dt><dd>{t.delivery_place || "—"}</dd>
              <dt>Условия поставки и оплаты</dt><dd>{t.delivery_terms || "—"}</dd>
              <dt>Организатор</dt><dd>{t.organizer.full_name}</dd>
              <dt>Опубликован</dt><dd>{fmtDate(t.published_at)}</dd>
              {t.bids_count != null && (<><dt>Подано заявок</dt><dd>{t.bids_count}</dd></>)}
            </dl>
            {t.description && <p className="pre">{t.description}</p>}
          </section>

          <section className="card">
            <h2>Критерии оценки заявок</h2>
            <table className="table">
              <thead><tr><th>Критерий</th><th>Вид</th><th>Значимость</th></tr></thead>
              <tbody>
                {t.criteria.map((c) => (
                  <tr key={c.id}><td>{c.name}{c.unit && `, ${c.unit}`}</td><td>{CRITERION[c.kind]}</td>
                    <td>{Number(c.weight)} %</td></tr>
                ))}
              </tbody>
            </table>
            {t.commission.length > 0 && (
              <p className="muted">Комиссия: {t.commission.map((m) => m.full_name).join(", ")}</p>
            )}
          </section>

          {reviewer && ["evaluation", "completed", "failed"].includes(t.status) && (
            <EvaluationPanel tender={t} onChange={load} />
          )}
          <QuestionsPanel tender={t} />
        </div>

        <aside>
          {user?.role === "supplier" && <BidPanel tender={t} onChange={load} />}
          <FilesPanel tender={t} />
        </aside>
      </div>
    </>
  );
}
