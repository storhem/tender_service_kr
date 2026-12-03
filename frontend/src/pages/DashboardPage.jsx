import { useEffect, useState } from "react";
import api, { errorText } from "../api/client";
import { Alert } from "../components/common";
import { fmtMoney, fmtNum, STATUS } from "../utils";

export default function DashboardPage() {
  const [s, setS] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.get("/stats").then((r) => setS(r.data)).catch((e) => setError(errorText(e)));
  }, []);
  if (!s) return <Alert error={error} />;

  return (
    <>
      <h1>Статистика закупок</h1>
      <section className="card">
        <h2>Общие сведения</h2>
        <dl className="props">
          <dt>Всего тендеров</dt><dd>{s.tenders_total}</dd>
          <dt>Подано заявок</dt><dd>{s.bids_total}</dd>
          <dt>Заявок на процедуру</dt><dd>{fmtNum(s.avg_bids_per_tender)}</dd>
          <dt>Аккредитовано поставщиков</dt><dd>{s.suppliers_approved}</dd>
          <dt>Ожидают проверки</dt><dd>{s.suppliers_pending}</dd>
        </dl>
      </section>
      <div className="layout-2">
        <section className="card">
          <h2>Тендеры по статусам</h2>
          <table className="table">
            <thead><tr><th scope="col">Статус</th><th scope="col">Количество</th></tr></thead>
            <tbody>{Object.entries(s.by_status).map(([k, v]) => (
              <tr key={k}><td>{STATUS[k]}</td><td>{v}</td></tr>
            ))}</tbody>
          </table>
        </section>
        <section className="card">
          <h2>Экономия по завершённым процедурам</h2>
          <dl className="props">
            <dt>Сумма начальных цен</dt><dd>{fmtMoney(s.completed_start_sum)}</dd>
            <dt>Сумма цен договоров</dt><dd>{fmtMoney(s.completed_contract_sum)}</dd>
            <dt>Экономия</dt><dd><b>{fmtMoney(s.economy)} ({fmtNum(s.economy_percent)} %)</b></dd>
          </dl>
        </section>
      </div>
    </>
  );
}
