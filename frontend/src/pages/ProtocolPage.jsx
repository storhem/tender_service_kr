import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import api, { errorText } from "../api/client";
import { Alert } from "../components/common";
import { fmtDate, fmtMoney, fmtNum, PROCEDURE, STATUS } from "../utils";

export default function ProtocolPage() {
  const { id } = useParams();
  const [p, setP] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.get(`/tenders/${id}/protocol`).then((r) => setP(r.data)).catch((e) => setError(errorText(e)));
  }, [id]);

  if (!p) return <Alert error={error} />;
  const t = p.tender;

  return (
    <div className="card protocol">
      <div className="actions no-print">
        <Link className="btn ghost" to={`/tenders/${id}`}>К тендеру</Link>
        <button className="btn" onClick={() => window.print()}>Печать / PDF</button>
      </div>
      <h1 className="center">Протокол подведения итогов № {t.number}</h1>
      <p className="center">{PROCEDURE[t.procedure_type]} «{t.title}»</p>
      <dl className="props">
        <dt>Организатор</dt><dd>{t.organizer.full_name}</dd>
        <dt>Начальная (максимальная) цена</dt><dd>{fmtMoney(t.start_price)}</dd>
        <dt>Окончание приёма заявок</dt><dd>{fmtDate(t.bids_deadline)}</dd>
        <dt>Дата подведения итогов</dt><dd>{fmtDate(t.completed_at)}</dd>
        <dt>Результат</dt><dd>{STATUS[t.status]}{t.status_reason && ` — ${t.status_reason}`}</dd>
        <dt>Состав комиссии</dt><dd>{t.commission.map((m) => m.full_name).join(", ") || "—"}</dd>
      </dl>

      {p.rows.length > 0 && (
        <>
          <h3>Рейтинг допущенных заявок</h3>
          <table className="table">
            <thead>
              <tr>
                <th>Место</th><th>Участник</th><th>Цена</th>
                {t.criteria.map((c) => <th key={c.id}>{c.name} ({Number(c.weight)} %)</th>)}
                <th>Итоговый балл</th>
              </tr>
            </thead>
            <tbody>
              {p.rows.map((r) => (
                <tr key={r.bid_id} className={r.rank === 1 ? "winner" : ""}>
                  <td>{r.rank}</td><td>{r.organization}<br /><small>ИНН {r.inn}</small></td>
                  <td>{fmtMoney(r.price)}</td>
                  {t.criteria.map((c) => <td key={c.id}>{fmtNum(r.scores[c.id])}</td>)}
                  <td><b>{fmtNum(r.total)}</b></td>
                </tr>
              ))}
            </tbody>
          </table>
          <p>Победитель: <b>{p.rows[0].organization}</b> (ИНН {p.rows[0].inn}), цена договора{" "}
            <b>{fmtMoney(p.rows[0].price)}</b>. Экономия относительно начальной цены:{" "}
            <b>{fmtMoney(p.economy)} ({fmtNum(p.economy_percent)} %)</b>.</p>
        </>
      )}

      {p.rejected.length > 0 && (
        <>
          <h3>Отклонённые заявки</h3>
          <table className="table">
            <thead><tr><th>Участник</th><th>ИНН</th><th>Причина отклонения</th></tr></thead>
            <tbody>
              {p.rejected.map((r) => <tr key={r.bid_id}><td>{r.organization}</td><td>{r.inn}</td><td>{r.reason}</td></tr>)}
            </tbody>
          </table>
        </>
      )}
      <p className="muted small">Баллы по критериям рассчитаны по формулам Положения об оценке заявок
        (постановление Правительства РФ от 31.12.2021 № 2604), итоговый балл — сумма баллов, умноженных на значимость.</p>
    </div>
  );
}
