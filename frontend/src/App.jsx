import { NavLink, Route, Routes, useNavigate } from "react-router-dom";
import { RequireRole, useAuth } from "./auth";
import { ROLE } from "./utils";
import AdminPage from "./pages/AdminPage";
import CatalogPage from "./pages/CatalogPage";
import DashboardPage from "./pages/DashboardPage";
import LoginPage from "./pages/LoginPage";
import MyBidsPage from "./pages/MyBidsPage";
import ProtocolPage from "./pages/ProtocolPage";
import RegisterPage from "./pages/RegisterPage";
import TenderFormPage from "./pages/TenderFormPage";
import TenderPage from "./pages/TenderPage";

const STAFF = ["admin", "organizer"];

export default function App() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  return (
    <>
      <header className="topbar">
        <div className="container topbar-inner">
          <NavLink to="/" className="brand">
            Тендерный сервис
            <span className="brand-caption">Коммерческие закупки компании</span>
          </NavLink>
          <div className="user-box">
            {user ? (
              <>
                <span title={user.email}>
                  {user.full_name}
                  <small>{user.organization ? user.organization.name : ROLE[user.role]}</small>
                </span>
                <button className="btn ghost" onClick={() => { logout(); navigate("/"); }}>
                  Выйти
                </button>
              </>
            ) : (
              <>
                <NavLink to="/login">Вход</NavLink>
                <NavLink to="/register">Регистрация поставщика</NavLink>
              </>
            )}
          </div>
        </div>
        <div className="navigation">
          <nav className="container" aria-label="Основная навигация">
            <NavLink to="/" end>Тендеры</NavLink>
            {user?.role === "supplier" && <NavLink to="/my/bids">Мои заявки</NavLink>}
            {user?.role === "commission" && <NavLink to="/?mine=1">Мои процедуры</NavLink>}
            {STAFF.includes(user?.role) && <NavLink to="/tenders/new">Создать тендер</NavLink>}
            {STAFF.includes(user?.role) && <NavLink to="/dashboard">Статистика</NavLink>}
            {STAFF.includes(user?.role) && <NavLink to="/admin">Администрирование</NavLink>}
          </nav>
        </div>
      </header>

      <main className="container">
        <Routes>
          <Route path="/" element={<CatalogPage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/tenders/:id" element={<TenderPage />} />
          <Route path="/tenders/:id/protocol" element={<ProtocolPage />} />
          <Route path="/tenders/new" element={<RequireRole roles={STAFF}><TenderFormPage /></RequireRole>} />
          <Route path="/tenders/:id/edit" element={<RequireRole roles={STAFF}><TenderFormPage /></RequireRole>} />
          <Route path="/my/bids" element={<RequireRole roles={["supplier"]}><MyBidsPage /></RequireRole>} />
          <Route path="/dashboard" element={<RequireRole roles={STAFF}><DashboardPage /></RequireRole>} />
          <Route path="/admin" element={<RequireRole roles={STAFF}><AdminPage /></RequireRole>} />
          <Route path="*" element={<p className="alert error">Страница не найдена</p>} />
        </Routes>
      </main>
    </>
  );
}
