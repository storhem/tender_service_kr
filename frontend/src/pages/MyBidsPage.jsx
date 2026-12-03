import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api, { errorText } from "../api/client";
import { useAuth } from "../auth";
import { Alert, StatusBadge } from "../components/common";
import { ACCREDITATION, BID_STATUS, fmtDate, fmtMoney } from "../utils";

export default function MyBidsPage() {
  const { user } = useAuth();
  const [bids, setBids] = useState([]);
  const [error, setError] = useState("");

  useEffect(() => {
    api.get("/bids/my").then((r) => setBids(r.data)).catch((e) => setError(errorText(e)));
  }, []);

  const org = user.organization;
  return (
    <>
      <h1>Мои заявки</h1>
      {org && (
        <p className="muted">{org.name}, ИНН {org.inn} — статус аккредитации: <b>{ACCREDITATION[org.status]}</b>
          {org.reject_reason && ` (${org.reject_reason})`}</p>
      )}
      <Alert error={error} />
      <div className="table-wrap">
      <table className="table wide-table">
        <thead>
          <tr><th>Тендер</th><th>Статус тендера</th><th>Моя цена</th><th>Статус заявки</th><th>Изменена</th><th>Результат</th></tr>
        </thead>
        <tbody>
          {bids.map((b) => (
            <tr key={b.id}>
              <td><Link to={`/tenders/${b.tender_id}`}>{b.tender_number}</Link><br />{b.tender_title}</td>
              <td><StatusBadge status={b.tender_status} /></td>
              <td>{fmtMoney(b.price)}</td>
              <td>{BID_STATUS[b.status]}{b.reject_reason && <div className="small muted">{b.reject_reason}</div>}</td>
              <td>{fmtDate(b.updated_at)}</td>
              <td>{b.rank ? (b.rank === 1 ? "Победа" : `${b.rank} место`) : "—"}</td>
            </tr>
          ))}
          {bids.length === 0 && <tr><td colSpan={6} className="muted">Заявок пока нет</td></tr>}
        </tbody>
      </table>
      </div>
    </>
  );
}
