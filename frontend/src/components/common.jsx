import { STATUS } from "../utils";

export function StatusBadge({ status }) {
  return <span className={`badge st-${status}`}>{STATUS[status] || status}</span>;
}

export function Alert({ error, success }) {
  if (error) return <div className="alert error">{error}</div>;
  if (success) return <div className="alert success">{success}</div>;
  return null;
}

export function Pagination({ page, size, total, onChange }) {
  const pages = Math.max(1, Math.ceil(total / size));
  if (pages <= 1) return null;
  return (
    <div className="pagination">
      <button className="btn ghost" disabled={page <= 1} onClick={() => onChange(page - 1)}>Назад</button>
      <span>Страница {page} из {pages}</span>
      <button className="btn ghost" disabled={page >= pages} onClick={() => onChange(page + 1)}>Вперёд</button>
    </div>
  );
}

export function Field({ label, children, hint }) {
  return (
    <label className="field">
      <span>{label}</span>
      {children}
      {hint && <small className="muted">{hint}</small>}
    </label>
  );
}
