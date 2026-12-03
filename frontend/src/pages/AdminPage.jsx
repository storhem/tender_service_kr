import { useCallback, useEffect, useState } from "react";
import api, { errorText } from "../api/client";
import { useAuth } from "../auth";
import { Alert, Field } from "../components/common";
import { ACCREDITATION, fmtDate, ROLE } from "../utils";

const ACTIONS = {
  register: "Регистрация", accredit: "Аккредитация", reject_accreditation: "Отказ в аккредитации",
  create: "Создание", update: "Изменение", publish: "Публикация", cancel: "Отмена", delete: "Удаление",
  submit: "Подача заявки", withdraw: "Отзыв заявки", deadline_reached: "Окончание приёма заявок",
  admit: "Допуск заявки", reject: "Отклонение заявки", score: "Оценка комиссии", finalize: "Подведение итогов",
  ask: "Вопрос", answer: "Ответ", upload: "Загрузка файла", delete_file: "Удаление файла",
  create_user: "Создание пользователя", block_user: "Блокировка", unblock_user: "Разблокировка",
};

export default function AdminPage() {
  const { user } = useAuth();
  const isAdmin = user.role === "admin";
  const [tab, setTab] = useState(isAdmin ? "orgs" : "audit");
  const [orgs, setOrgs] = useState([]);
  const [users, setUsers] = useState([]);
  const [audit, setAudit] = useState([]);
  const [form, setForm] = useState({ email: "", password: "", full_name: "", role: "organizer" });
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const load = useCallback(() => {
    api.get("/organizations").then((r) => setOrgs(r.data));
    api.get("/audit").then((r) => setAudit(r.data));
    if (isAdmin) api.get("/users").then((r) => setUsers(r.data));
  }, [isAdmin]);
  useEffect(load, [load]);

  const run = async (fn, ok) => {
    setError("");
    setMessage("");
    try {
      await fn();
      setMessage(ok);
      load();
    } catch (e) {
      setError(errorText(e));
    }
  };

  const decide = (org, approve) => {
    const reason = approve ? null : window.prompt("Причина отказа в аккредитации");
    if (!approve && !reason) return;
    run(() => api.post(`/organizations/${org.id}/accreditation`, { approve, reason }),
      approve ? "Организация аккредитована" : "В аккредитации отказано");
  };

  const createUser = (e) => {
    e.preventDefault();
    run(async () => {
      await api.post("/users", form);
      setForm({ email: "", password: "", full_name: "", role: "organizer" });
    }, "Пользователь создан");
  };

  return (
    <>
      <h1>Администрирование</h1>
      <div className="tabs">
        {isAdmin && <button className={tab === "orgs" ? "active" : ""} onClick={() => setTab("orgs")}>Поставщики</button>}
        {isAdmin && <button className={tab === "users" ? "active" : ""} onClick={() => setTab("users")}>Пользователи</button>}
        <button className={tab === "audit" ? "active" : ""} onClick={() => setTab("audit")}>Журнал действий</button>
      </div>
      <Alert error={error} success={message} />

      {tab === "orgs" && (
        <div className="table-wrap">
        <table className="table wide-table">
          <thead><tr><th>Организация</th><th>ИНН</th><th>Контакты</th><th>Дата регистрации</th><th>Статус</th><th /></tr></thead>
          <tbody>
            {orgs.map((o) => (
              <tr key={o.id}>
                <td>{o.name}</td><td>{o.inn}</td><td>{o.phone}<br /><small>{o.address}</small></td>
                <td>{fmtDate(o.created_at)}</td>
                <td>{ACCREDITATION[o.status]}{o.reject_reason && <div className="small muted">{o.reject_reason}</div>}</td>
                <td className="nowrap">
                  {o.status !== "approved" && <button className="btn small" onClick={() => decide(o, true)}>Аккредитовать</button>}{" "}
                  {o.status !== "rejected" && <button className="btn small danger" onClick={() => decide(o, false)}>Отказать</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      )}

      {tab === "users" && (
        <div className="layout-2">
          <div className="table-wrap">
          <table className="table wide-table">
            <thead><tr><th>ФИО</th><th>E-mail</th><th>Роль</th><th>Статус</th><th /></tr></thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id}>
                  <td>{u.full_name}</td><td>{u.email}</td><td>{ROLE[u.role]}</td>
                  <td>{u.is_active ? "Активен" : "Заблокирован"}</td>
                  <td>{u.id !== user.id && (
                    <button className="btn small ghost" onClick={() => run(
                      () => api.patch(`/users/${u.id}`, { is_active: !u.is_active }),
                      u.is_active ? "Пользователь заблокирован" : "Пользователь разблокирован")}>
                      {u.is_active ? "Заблокировать" : "Разблокировать"}
                    </button>)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
          <form className="card" onSubmit={createUser}>
            <h3>Новый сотрудник</h3>
            <Field label="ФИО"><input required value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} /></Field>
            <Field label="E-mail"><input type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></Field>
            <Field label="Пароль"><input type="password" required minLength={8} value={form.password}
                                         onChange={(e) => setForm({ ...form, password: e.target.value })} /></Field>
            <Field label="Роль">
              <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
                <option value="organizer">Организатор закупок</option>
                <option value="commission">Член комиссии</option>
                <option value="admin">Администратор</option>
              </select>
            </Field>
            <button className="btn" type="submit">Создать</button>
          </form>
        </div>
      )}

      {tab === "audit" && (
        <div className="table-wrap">
        <table className="table wide-table">
          <thead><tr><th>Время</th><th>Пользователь</th><th>Действие</th><th>Объект</th><th>Подробности</th></tr></thead>
          <tbody>
            {audit.map((a) => (
              <tr key={a.id}>
                <td className="nowrap">{fmtDate(a.created_at)}</td><td>{a.user_name}</td>
                <td>{ACTIONS[a.action] || a.action}</td><td>{a.entity} #{a.entity_id}</td><td>{a.details}</td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      )}
    </>
  );
}
