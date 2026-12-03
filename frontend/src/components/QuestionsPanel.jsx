import { useCallback, useEffect, useState } from "react";
import api, { errorText } from "../api/client";
import { useAuth } from "../auth";
import { fmtDate } from "../utils";
import { Alert } from "./common";

export default function QuestionsPanel({ tender }) {
  const { user } = useAuth();
  const [items, setItems] = useState([]);
  const [text, setText] = useState("");
  const [answers, setAnswers] = useState({});
  const [error, setError] = useState("");

  const load = useCallback(() => {
    api.get(`/tenders/${tender.id}/questions`).then((r) => setItems(r.data));
  }, [tender.id]);
  useEffect(load, [load]);

  const ask = async (e) => {
    e.preventDefault();
    try {
      await api.post(`/tenders/${tender.id}/questions`, { text });
      setText("");
      setError("");
      load();
    } catch (err) {
      setError(errorText(err));
    }
  };

  const answer = async (q) => {
    try {
      await api.post(`/questions/${q.id}/answer`, { answer: answers[q.id] || "" });
      setError("");
      load();
    } catch (err) {
      setError(errorText(err));
    }
  };

  const canAsk = user?.role === "supplier" && tender.can_bid;

  return (
    <section className="card">
      <h2>Разъяснения документации</h2>
      <Alert error={error} />
      {items.length === 0 && <p className="muted">Вопросов пока нет</p>}
      {items.map((q) => (
        <div key={q.id} className="qa">
          <p><b>Вопрос{q.is_mine && " (ваш)"}:</b> {q.text} <small className="muted">{fmtDate(q.created_at)}</small></p>
          {q.answer ? (
            <p className="answer"><b>Ответ:</b> {q.answer} <small className="muted">{fmtDate(q.answered_at)}</small></p>
          ) : tender.can_edit ? (
            <div className="inline-form">
              <input placeholder="Текст ответа" value={answers[q.id] || ""}
                     onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })} />
              <button className="btn" onClick={() => answer(q)}>Ответить</button>
            </div>
          ) : (
            <p className="muted">Ответ готовится</p>
          )}
        </div>
      ))}
      {canAsk && (
        <form className="inline-form" onSubmit={ask}>
          <input required minLength={5} placeholder="Задать вопрос по документации" value={text}
                 onChange={(e) => setText(e.target.value)} />
          <button className="btn" type="submit">Отправить</button>
        </form>
      )}
    </section>
  );
}
