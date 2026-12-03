export const STATUS = {
  draft: "Черновик",
  published: "Приём заявок",
  evaluation: "Рассмотрение заявок",
  completed: "Завершён",
  failed: "Не состоялся",
  cancelled: "Отменён",
};

export const PROCEDURE = { quotation: "Запрос котировок", proposal: "Запрос предложений" };
export const ACCESS = { open: "Открытая", closed: "Закрытая" };
export const ROLE = {
  admin: "Администратор",
  organizer: "Организатор закупок",
  commission: "Член комиссии",
  supplier: "Поставщик",
};
export const BID_STATUS = {
  submitted: "Подана",
  withdrawn: "Отозвана",
  admitted: "Допущена",
  rejected: "Отклонена",
};
export const ACCREDITATION = { pending: "На проверке", approved: "Аккредитован", rejected: "Отказано" };
export const CRITERION = {
  price: "Цена (лучше меньше)",
  min_best: "Количественный (лучше меньше)",
  max_best: "Количественный (лучше больше)",
  quality: "Качественный (оценка комиссии)",
};

const money = new Intl.NumberFormat("ru-RU", { style: "currency", currency: "RUB" });
export const fmtMoney = (v) => (v == null ? "—" : money.format(Number(v)));

/** Число без лишних нулей: 14.00 → «14», 2.50 → «2,5». */
export const fmtNum = (v) => (v == null ? "—" : Number(v).toLocaleString("ru-RU"));

export const fmtDate = (v) =>
  v ? new Date(v).toLocaleString("ru-RU", { dateStyle: "short", timeStyle: "short" }) : "—";

export const fmtSize = (b) => (b > 1048576 ? `${(b / 1048576).toFixed(1)} МБ` : `${Math.ceil(b / 1024)} КБ`);

/** Сколько осталось до срока: «2 дн. 5 ч.» или «срок истёк». */
export function timeLeft(deadline) {
  const ms = new Date(deadline) - new Date();
  if (ms <= 0) return "срок истёк";
  const h = Math.floor(ms / 3600000);
  return h >= 24 ? `${Math.floor(h / 24)} дн. ${h % 24} ч.` : `${h} ч. ${Math.floor((ms % 3600000) / 60000)} мин.`;
}

/** Значение для <input type="datetime-local"> из ISO-строки (в местном времени). */
export function toLocalInput(iso) {
  const d = new Date(iso);
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** ISO-строка с часовым поясом из значения <input type="datetime-local">. */
export const fromLocalInput = (v) => new Date(v).toISOString();
