"""
Контрольный пример: полный цикл тендера через пользовательский интерфейс.

Сценарий выполняется в браузере Chromium (Playwright) на развернутом
сервисе (docker compose up) с демонстрационными данными
(python -m app.seed --demo). На каждом шаге сохраняется снимок экрана.

    python e2e/control_example.py [адрес] [каталог для снимков]
"""
import sys
import os
import time
from datetime import datetime, timedelta
from pathlib import Path

from docx import Document
from playwright.sync_api import Page, expect, sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3000"
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "screenshots")
OUT.mkdir(parents=True, exist_ok=True)
PWD = "Demo12345"
TITLE = "Поставка ноутбуков для бухгалтерии"
log = []


def shot(page: Page, name: str, full: bool = True) -> None:
    page.wait_for_timeout(400)
    page.screenshot(path=OUT / f"{name}.png", full_page=full)
    log.append(name)
    print("снимок:", name)


def login(page: Page, email: str, password: str = PWD) -> None:
    page.goto(f"{BASE}/login")
    page.get_by_label("E-mail").fill(email)
    page.get_by_label("Пароль").fill(password)
    page.get_by_role("button", name="Войти").click()
    expect(page.get_by_role("button", name="Выйти")).to_be_visible()


def logout(page: Page) -> None:
    page.get_by_role("button", name="Выйти").click()


def make_doc() -> Path:
    path = OUT.parent / "Техническое задание.docx"
    d = Document()
    d.add_heading("Техническое задание", 1)
    d.add_paragraph("Ноутбук: диагональ не менее 15,6\", ОЗУ не менее 16 ГБ, SSD не менее 512 ГБ. Количество: 10 шт.")
    d.save(path)
    return path


def main() -> None:
    with sync_playwright() as p:
        executable = os.environ.get("E2E_BROWSER_EXECUTABLE")
        browser = p.chromium.launch(**({"executable_path": executable} if executable else {}))
        page = browser.new_page(viewport={"width": 1366, "height": 860}, locale="ru-RU")
        reasons = iter(["Не представлены документы, подтверждающие характеристики товара"])
        page.on("dialog", lambda d: d.accept(next(reasons, "")) if d.type == "prompt" else d.accept())

        # 1. Каталог для неавторизованного пользователя
        page.goto(BASE)
        expect(page.get_by_role("heading", name="Тендеры")).to_be_visible()
        shot(page, "01_catalog")

        # 2. Регистрация нового поставщика
        page.goto(f"{BASE}/register")
        page.get_by_label("ФИО").fill("Николаев Артём Викторович")
        page.get_by_label("E-mail").fill("supplier5@example.com")
        page.get_by_label("Пароль", exact=False).first.fill(PWD)
        page.get_by_label("Повтор пароля").fill(PWD)
        page.get_by_label("Наименование").fill("ООО «Тульские системы»")
        page.get_by_label("ИНН", exact=False).fill("7104123450")  # неверная контрольная цифра
        page.get_by_role("button", name="Зарегистрироваться").click()
        expect(page.locator(".alert.error")).to_be_visible()
        shot(page, "02_register_invalid_inn")
        page.get_by_label("ИНН", exact=False).fill("7104123458")  # корректный ИНН
        page.get_by_role("button", name="Зарегистрироваться").click()
        expect(page.get_by_role("button", name="Выйти")).to_be_visible()
        logout(page)

        # 3. Администратор аккредитует поставщика
        login(page, "admin@example.com", "Admin12345")
        page.goto(f"{BASE}/admin")
        row = page.locator("tr", has_text="Тульские системы")
        shot(page, "03_admin_accreditation")
        row.get_by_role("button", name="Аккредитовать").click()
        expect(row).to_contain_text("Аккредитован")
        logout(page)

        # 4. Организатор создаёт тендер «запрос предложений»
        login(page, "zakupki@example.com")
        page.goto(f"{BASE}/tenders/new")
        page.get_by_label("Предмет закупки").fill(TITLE)
        page.get_by_label("Описание и требования").fill(
            "Поставка 10 ноутбуков для отдела бухгалтерии. Требования к характеристикам приведены "
            "в техническом задании. Поставка единовременная, товар новый, не бывший в употреблении.")
        page.get_by_label("Способ закупки").select_option("proposal")
        page.get_by_label("Категория").fill("Компьютерная техника")
        page.get_by_label("Начальная (максимальная) цена", exact=False).fill("1250000")
        deadline = datetime.now() + timedelta(minutes=float(os.environ.get("E2E_DEADLINE_MINUTES", "6")))
        page.get_by_label("Окончание приёма заявок").fill(deadline.strftime("%Y-%m-%dT%H:%M"))
        page.get_by_label("Место поставки").fill("г. Тула, ул. Примерная, д. 1")
        page.get_by_label("Условия поставки и оплаты").fill("Оплата в течение 30 дней после поставки")
        # Критерии: цена 60 %, срок поставки 20 %, гарантия 10 %, квалификация 10 %
        page.get_by_role("button", name="Добавить критерий", exact=True).click()
        rows = page.locator("section table tbody tr")
        rows.nth(2).locator("td").nth(2).locator("input").fill("10")
        rows.nth(3).locator("input").first.fill("Гарантийный срок")
        rows.nth(3).locator("select").select_option("max_best")
        rows.nth(3).locator("td").nth(2).locator("input").fill("10")
        rows.nth(3).locator("td").nth(3).locator("input").fill("мес.")
        for name in ["Петров Игорь Владимирович", "Смирнова Ольга Николаевна", "Кузнецов Дмитрий Андреевич"]:
            page.get_by_label(name).check()
        shot(page, "04_tender_form")
        page.get_by_role("button", name="Сохранить черновик").click()
        expect(page.get_by_role("heading", name=TITLE)).to_be_visible()
        page.locator("aside input[type=file]").set_input_files(make_doc())
        expect(page.locator("aside")).to_contain_text("Техническое задание.docx")
        page.get_by_role("button", name="Опубликовать").click()
        expect(page.locator(".alert.success")).to_contain_text("опубликован")
        tender_url = page.url
        shot(page, "05_tender_published")
        logout(page)

        # 5. Поставщики подают заявки (цена, срок поставки в днях, гарантия в месяцах)
        offers = [
            ("supplier1@example.com", "1150000", "14", "12", "Ноутбуки 15,6\", 16 ГБ, SSD 512 ГБ"),
            ("supplier2@example.com", "1190000", "7", "24", "Ноутбуки 15,6\", 16 ГБ, SSD 1 ТБ"),
            ("supplier3@example.com", "1220000", "10", "36", "Ноутбуки 16\", 32 ГБ, SSD 1 ТБ"),
            ("supplier5@example.com", "1100000", "21", "12", "Ноутбуки 15,6\""),
        ]
        for i, (email, price, days, warranty, comment) in enumerate(offers):
            login(page, email)
            page.goto(tender_url)
            page.get_by_label("Цена предложения", exact=False).fill(price)
            page.get_by_label("Срок поставки", exact=False).fill(days)
            page.get_by_label("Гарантийный срок", exact=False).fill(warranty)
            page.get_by_label("Комментарий", exact=False).fill(comment)
            if i == 0:
                shot(page, "06_bid_form")
            page.get_by_role("button", name="Подать заявку").click()
            expect(page.locator("aside")).to_contain_text("Подана")
            if i == 0:
                page.get_by_placeholder("Задать вопрос по документации").fill(
                    "Допускается ли поставка ноутбуков с диагональю 16 дюймов?")
                page.get_by_role("button", name="Отправить").click()
                expect(page.locator(".qa")).to_be_visible()
                shot(page, "07_bid_submitted")
            logout(page)

        # 6. Организатор отвечает на вопрос; содержимое заявок до окончания срока недоступно
        login(page, "zakupki@example.com")
        page.goto(tender_url)
        page.get_by_placeholder("Текст ответа").fill("Да, допускается диагональ от 15,6 до 16 дюймов включительно.")
        page.get_by_role("button", name="Ответить").click()
        expect(page.locator(".answer")).to_be_visible()
        shot(page, "08_organizer_before_deadline")
        logout(page)

        # 7. Ожидание окончания срока приёма заявок
        wait = (deadline.replace(second=0, microsecond=0) - datetime.now()).total_seconds() + 5
        print(f"ожидание окончания приёма заявок: {max(0, int(wait))} с")
        time.sleep(max(0, wait))

        # 8. Комиссия рассматривает заявки и выставляет баллы
        quality = {
            "commission1@example.com": ["70", "80", "90"],
            "commission2@example.com": ["60", "85", "95"],
            "commission3@example.com": ["75", "80", "85"],
        }
        for j, (email, marks) in enumerate(quality.items()):
            login(page, email)
            page.goto(tender_url)
            expect(page.get_by_role("heading", name="Рассмотрение заявок")).to_be_visible()
            if j == 0:
                for org in ["Альфа-Снаб", "ТехноКомплект", "Промресурс"]:
                    page.locator("tr", has_text=org).get_by_role("button", name="Допустить").click()
                    expect(page.locator("tr", has_text=org).first).to_contain_text("Допущена")
                page.locator("tr", has_text="Тульские системы").get_by_role("button", name="Отклонить").click()
                expect(page.locator("tr", has_text="Тульские системы").first).to_contain_text("Отклонена")
            score_rows = page.locator("h3:has-text('Мои баллы') + .table-wrap tbody tr")
            for org, mark in zip(["Альфа-Снаб", "ТехноКомплект", "Промресурс"], marks):
                score_rows.filter(has_text=org).locator("input").fill(mark)
            page.get_by_role("button", name="Сохранить баллы").click()
            expect(page.locator(".alert.success")).to_contain_text("Баллы сохранены")
            if j == 0:
                shot(page, "09_commission_evaluation")
            logout(page)

        # 9. Организатор подводит итоги
        login(page, "zakupki@example.com")
        page.goto(tender_url)
        shot(page, "10_before_finalize")
        page.get_by_role("button", name="Подвести итоги").click()
        expect(page.locator(".badge")).to_contain_text("Завершён")
        page.get_by_role("link", name="Протокол подведения итогов").click()
        expect(page.get_by_role("heading", name="Протокол", exact=False)).to_be_visible()
        shot(page, "11_protocol")
        page.goto(f"{BASE}/dashboard")
        expect(page.get_by_role("heading", name="Статистика закупок")).to_be_visible()
        shot(page, "12_dashboard")
        page.goto(f"{BASE}/admin")
        shot(page, "13_audit", full=False)
        logout(page)

        # 10. Поставщик видит результат в разделе «Мои заявки»
        login(page, "supplier2@example.com")
        page.goto(f"{BASE}/my/bids")
        shot(page, "14_my_bids")
        browser.close()
    print("Контрольный пример выполнен, снимков:", len(log))


if __name__ == "__main__":
    main()
