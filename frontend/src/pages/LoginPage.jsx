import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { errorText } from "../api/client";
import { useAuth } from "../auth";
import { Alert, Field } from "../components/common";

export default function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ email: "", password: "" });
  const [error, setError] = useState("");

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    try {
      await login(form.email.trim(), form.password);
      navigate("/");
    } catch (err) {
      setError(errorText(err));
    }
  };

  return (
    <form className="card narrow" onSubmit={submit}>
      <h1>Вход в систему</h1>
      <Alert error={error} />
      <Field label="E-mail">
        <input type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
      </Field>
      <Field label="Пароль">
        <input type="password" required value={form.password}
               onChange={(e) => setForm({ ...form, password: e.target.value })} />
      </Field>
      <button className="btn" type="submit">Войти</button>
      <p className="muted">Нет учётной записи? <Link to="/register">Зарегистрируйтесь как поставщик</Link></p>
    </form>
  );
}
