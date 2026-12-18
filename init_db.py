import json
import os
from getpass import getpass
from app import app
from models import db, District, Status, User


def init_db():
    print("ВНИМАНИЕ! Все данные в базе будут удалены.")

    if input("Для продолжения введи YES: ") != "YES":
        print("Операция отменена")
        return

    login = input("Логин администратора: ").strip()
    password = getpass("Пароль администратора: ")

    if not login or len(password) < 8:
        print("Некорректный логин или слишком короткий пароль")
        return

    with app.app_context():
        db.drop_all()
        db.create_all()
        print("Таблицы созданы")

        os.makedirs("static/uploads", exist_ok=True)

        with open("data/districts.json", encoding="utf-8") as f:
            for d in json.load(f):
                db.session.add(District(**d))

        print("Округа загружены")

        with open("data/statuses.json", encoding="utf-8") as f:
            for s in json.load(f):
                db.session.add(Status(**s))

        print("Статусы загружены")

        admin = User(login=login, role="admin")
        admin.set_password(password)
        db.session.add(admin)

        db.session.commit()
        print("Главный администратор создан")
        print("База данных готова")


if __name__ == "__main__":
    init_db()