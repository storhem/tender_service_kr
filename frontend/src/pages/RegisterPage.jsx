import { useState } from "react";
import { useNavigate } from "react-router-dom";
import api, { errorText } from "../api/client";
import { useAuth } from "../auth";
import { Alert, Field } from "../components/common";

const EMPTY = { email: "", password: "", password2: "", full_name: "", name: "", inn: "", address: "", phone: "" };

export default function RegisterPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [f, setF] = useState(EMPTY);
  const [error, setError] = useState("");
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    if (f.password !== f.password2) return setError("Пароли не совпадают");
    if (!/^\d{10}$|^\d{12}$/.test(f.inn)) return setError("ИНН должен содержать 10 или 12 цифр");
    try {
      await api.post("/auth/register", {
        email: f.email.trim(), password: f.password, full_name: f.full_name.trim(),
        organization: { name: f.name.trim(), inn: f.inn, address: f.address, phone: f.phone },
      });
      await login(f.email.trim(), f.password);
      navigate("/");
    } catch (err) {
      setError(errorText(err));
    }
  };

  return (
    <form className="card narrow" onSubmit={submit}>
      <h1>Регистрация поставщика</h1>
      <p className="muted">После регистрации организация проходит аккредитацию у администратора. До её
        завершения можно просматривать тендеры, но нельзя подавать заявки.</p>
      <Alert error={error} />
      <h3>Представитель</h3>
      <Field label="ФИО"><input required minLength={2} value={f.full_name} onChange={set("full_name")} /></Field>
      <Field label="E-mail"><input type="email" required value={f.email} onChange={set("email")} /></Field>
      <div className="grid2">
        <Field label="Пароль" hint="Не менее 8 символов">
          <input type="password" required minLength={8} value={f.password} onChange={set("password")} />
        </Field>
        <Field label="Повтор пароля">
          <input type="password" required value={f.password2} onChange={set("password2")} />
        </Field>
      </div>
      <h3>Организация</h3>
      <Field label="Наименование"><input required minLength={2} value={f.name} onChange={set("name")} /></Field>
      <div className="grid2">
        <Field label="ИНН" hint="10 цифр — организация, 12 — ИП">
          <input required inputMode="numeric" maxLength={12} value={f.inn}
                 onChange={(e) => setF({ ...f, inn: e.target.value.replace(/\D/g, "") })} />
        </Field>
        <Field label="Телефон"><input value={f.phone} onChange={set("phone")} /></Field>
      </div>
      <Field label="Адрес"><input value={f.address} onChange={set("address")} /></Field>
      <button className="btn" type="submit">Зарегистрироваться</button>
    </form>
  );
}
