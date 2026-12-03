import { useCallback, useEffect, useState } from "react";
import api, { errorText } from "../api/client";
import { BID_STATUS, fmtDate, fmtMoney, fmtNum } from "../utils";
import { Alert } from "./common";
import { downloadFile } from "./FilesPanel";

export default function EvaluationPanel({ tender, onChange }) {
  const [bids, setBids] = useState([]);
  const [scores, setScores] = useState({}); // ключ `${bid}_${criterion}` → балл
  const [allScores, setAllScores] = useState([]);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const quantitative = tender.criteria.filter((c) => ["min_best", "max_best"].includes(c.kind));
  const quality = tender.criteria.filter((c) => c.kind === "quality");
  const evaluating = tender.status === "evaluation";

  const load = useCallback(async () => {
    try {
      setBids((await api.get(`/tenders/${tender.id}/bids`)).data);
      const s = (await api.get(`/tenders/${tender.id}/scores`)).data;
      setAllScores(s);
      if (tender.is_commission) {
        // члену комиссии сервер возвращает только его собственные баллы
        setScores(Object.fromEntries(s.map((x) => [`${x.bid_id}_${x.criterion_id}`, x.score])));
      }
    } catch (e) {
      setError(errorText(e));
    }
  }, [tender.id, tender.is_commission]);
  useEffect(() => { load(); }, [load]);

  const run = async (fn, ok) => {
    setError("");
    setMessage("");
    try {
      await fn();
      setMessage(ok);
      await load();
      onChange();
    } catch (e) {
      setError(errorText(e));
    }
  };

  const decide = (bid, admit) => {
    const reason = admit ? null : window.prompt("Причина отклонения заявки");
    if (!admit && !reason) return;
    run(() => api.post(`/bids/${bid.id}/admission`, { admit, reason }), admit ? "Заявка допущена" : "Заявка отклонена");
  };

  const saveScores = () => {
    const payload = Object.entries(scores)
      .filter(([, v]) => v !== "" && v != null)
      .map(([k, score]) => {
        const [bid_id, criterion_id] = k.split("_").map(Number);
        return { bid_id, criterion_id, score: Number(score) };
      });
    run(() => api.put(`/tenders/${tender.id}/scores`, payload), "Баллы сохранены");
  };

  const finalize = () => {
    if (window.confirm("Подвести итоги? Рейтинг будет рассчитан автоматически, изменить результат будет нельзя."))
      run(() => api.post(`/tenders/${tender.id}/finalize`), "Итоги подведены");
  };

  const admitted = bids.filter((b) => b.status === "admitted");
  const expected = quality.length * admitted.length * tender.commission.length;
  const undecided = bids.filter((b) => b.status === "submitted").length;

  return (
    <section className="card">
      <h2>Рассмотрение заявок</h2>
      <Alert error={error} success={message} />
      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th>Участник</th><th>Цена</th>
              {quantitative.map((c) => <th key={c.id}>{c.name}</th>)}
              <th>Подана</th><th>Статус</th>
              {!evaluating && <th>Балл / место</th>}
              {evaluating && <th>Решение</th>}
            </tr>
          </thead>
          <tbody>
            {bids.map((b) => (
              <tr key={b.id} className={tender.winner_bid_id === b.id ? "winner" : ""}>
                <td>
                  {b.organization.name}<br /><small className="muted">ИНН {b.organization.inn}</small>
                  {b.attachments.map((f) => (
                    <div key={f.id}><a href="#" onClick={(e) => { e.preventDefault(); downloadFile(f); }}>{f.filename}</a></div>
                  ))}
                  {b.comment && <div className="muted small">{b.comment}</div>}
                </td>
                <td>{fmtMoney(b.price)}</td>
                {quantitative.map((c) => (
                  <td key={c.id}>{fmtNum(b.values.find((v) => v.criterion_id === c.id)?.value)} {c.unit}</td>
                ))}
                <td>{fmtDate(b.submitted_at)}</td>
                <td>{BID_STATUS[b.status]}{b.reject_reason && <div className="small muted">{b.reject_reason}</div>}</td>
                {!evaluating && <td>{fmtNum(b.total_score)}{b.rank && ` / ${b.rank}`}</td>}
                {evaluating && (
                  <td>
                    <div className="decision">
                      <button className="btn small" disabled={b.status === "admitted"} onClick={() => decide(b, true)}>Допустить</button>
                      <button className="btn small danger" disabled={b.status === "rejected"} onClick={() => decide(b, false)}>Отклонить</button>
                    </div>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {evaluating && tender.is_commission && quality.length > 0 && admitted.length > 0 && (
        <>
          <h3>Мои баллы по качественным критериям (0–100)</h3>
          <div className="table-wrap">
          <table className="table">
            <thead><tr><th>Участник</th>{quality.map((c) => <th key={c.id}>{c.name}</th>)}</tr></thead>
            <tbody>
              {admitted.map((b) => (
                <tr key={b.id}>
                  <td>{b.organization.name}</td>
                  {quality.map((c) => (
                    <td key={c.id}>
                      <input type="number" min="0" max="100" step="1" value={scores[`${b.id}_${c.id}`] ?? ""}
                             onChange={(e) => setScores({ ...scores, [`${b.id}_${c.id}`]: e.target.value })} />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          </div>
          <button className="btn" onClick={saveScores}>Сохранить баллы</button>
        </>
      )}

      {evaluating && tender.can_edit && (
        <div className="finalize">
          <p className="muted">
            Не рассмотрено заявок: {undecided}
            {quality.length > 0 && ` · оценок комиссии: ${allScores.filter((s) => admitted.some((b) => b.id === s.bid_id)).length} из ${expected}`}
          </p>
          <button className="btn" onClick={finalize}>Подвести итоги</button>
        </div>
      )}
    </section>
  );
}
