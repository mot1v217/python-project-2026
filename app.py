from flask import Flask, render_template
import csv
from io import StringIO, BytesIO
from flask import send_file
import os
import uuid
from datetime import date
from flask import request, redirect, url_for
from geocoder import get_coordinates
from flask_login import (
    LoginManager,
    login_user,
    logout_user,
    login_required,
    current_user
)
from flask import flash, abort, session
import secrets
from PIL import Image, ImageOps
from sqlalchemy.exc import IntegrityError
from secret import SECRET_KEY

app = Flask(__name__)

app.config["SECRET_KEY"] = SECRET_KEY
app.config["MAX_CONTENT_LENGTH"] = 9 * 1024 * 1024
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///app.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

from models import db, Report, District, User, ReportHistory, Status
db.init_app(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"
login_manager.login_message = "Для доступа необходимо войти в аккаунт"


@login_manager.user_loader
def load_user(user_id):
    user = db.session.get(User, int(user_id))

    if user and user.is_active:
        return user

    return None

UPLOAD_FOLDER = os.path.join(app.static_folder, "uploads")
ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png"}
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def form_token():
    return session.setdefault("form_token", secrets.token_urlsafe(32))


def valid_token():
    expected = session.get("form_token", "")
    supplied = request.form.get("token", "")
    return bool(expected) and secrets.compare_digest(expected.encode(), supplied.encode())


@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("index"))

    login = request.form.get("login", "").strip()
    error = None
    if request.method == "POST":
        password = request.form.get("password", "")
        if not valid_token():
            error = "Форма устарела. Введите пароль ещё раз."
        elif not 3 <= len(login) <= 50:
            error = "Логин должен содержать от 3 до 50 символов."
        elif len(password) < 8:
            error = "Используйте не менее 8 символов в пароле."
        elif password != request.form.get("confirm_password"):
            error = "Пароли не совпадают."
        elif User.query.filter_by(login=login).first():
            error = "Этот логин уже занят. Выберите другой."
        else:
            user = User(login=login, role="user")
            user.set_password(password)
            db.session.add(user)
            try:
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                error = "Не удалось создать аккаунт. Проверьте логин."
            else:
                flash("Аккаунт создан. Войдите с новым логином и паролем.")
                return redirect(url_for("login"))

    return render_template("register.html", token=form_token(), login=login, error=error)


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("index"))

    if request.method == "POST":
        login = request.form.get("login", "").strip()
        password = request.form.get("password", "")

        user = User.query.filter_by(login=login).first()

        if not user or not user.check_password(password):
            flash("Неверный логин или пароль")
            return redirect(url_for("login"))

        if not user.is_active:
            flash("Ваш аккаунт заблокирован")
            return redirect(url_for("login"))

        login_user(user)

        flash("Вы успешно вошли в аккаунт")
        return redirect(url_for("index"))

    return render_template("login.html")

@app.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("Вы вышли из аккаунта")
    return redirect(url_for("index"))

@app.route("/")
def index():
    return report_list(Report.query, "Обзор заявок",
                       "Заявки жителей Иркутска на устранение нежелательных граффити")


@app.route("/my-reports")
@login_required
def my_reports():
    return report_list(Report.query.filter_by(user_id=current_user.id),
                       "Мои заявки", "Обращения, которые вы отправили")


@app.route("/my-tasks")
@login_required
def my_tasks():
    if current_user.role not in ("employee", "admin"):
        abort(403)
    return report_list(Report.query.filter_by(assigned_to=current_user.id),
                       "Мои задачи", "Заявки, которые вы взяли в работу, включая завершённые")


# Базовый запрос определяет, чьи заявки попадут в список и статистику.
def report_list(base_query, title, subtitle):

    search = request.args.get("search", "").strip()
    district_id = request.args.get("district", type=int)
    status_id = request.args.get("status", type=int)
    selected_date = request.args.get("date", "")

    query = base_query

    if district_id is not None:
        query = query.filter_by(district_id=district_id)

    if status_id is not None:
        query = query.filter_by(status_id=status_id)

    if selected_date:
        try:
            filter_date = date.fromisoformat(selected_date)
            query = query.filter_by(date=filter_date)
        except ValueError:
            flash("Некорректная дата")
            return redirect(url_for(request.endpoint))

    reports = query.order_by(Report.id.desc()).all()

    if search:
        reports = [
            report for report in reports
            if search.casefold() in report.address.casefold()
            or search.lstrip("№").strip() == str(report.id)
        ]

    districts = District.query.all()
    statuses = Status.query.all()

    total = base_query.count()
    new = base_query.filter_by(status_id=0).count()
    in_progress = base_query.filter_by(status_id=1).count()
    resolved = base_query.filter_by(status_id=2).count()

    return render_template(
        "index.html",
        title=title, subtitle=subtitle, reports=reports,
        districts=districts,
        statuses=statuses,
        total=total,
        new=new,
        in_progress=in_progress,
        resolved=resolved,
        search=search,
        district_id=district_id,
        status_id=status_id,
        selected_date=selected_date
    )

@app.route("/report/<int:report_id>")
def report_detail(report_id):
    report = Report.query.get_or_404(report_id)
    staff = current_user.is_authenticated and current_user.role in ("admin", "employee")
    token = session.setdefault("report_token", secrets.token_hex(32)) if staff else None
    return render_template("report.html", report=report, token=token)


@app.route("/report/<int:report_id>/status", methods=["POST"])
@login_required
def change_report(report_id):
    if current_user.role not in ("admin", "employee"):
        abort(403)
    token = session.get("report_token")
    if not token or not secrets.compare_digest(token.encode(), request.form.get("token", "").encode()):
        abort(400)

    target = url_for("report_detail", report_id=report_id)
    action = request.form.get("action")
    actor = current_user.id
    query = Report.query.filter_by(id=report_id)
    reason = None

    # Условия входят в UPDATE, чтобы два сотрудника не забрали одну заявку.
    if action == "take":
        query = query.filter(Report.status_id.in_([0, 1]), Report.assigned_to.is_(None))
        changes = {"status_id": 1, "assigned_to": actor}
        event = "Заявка принята в работу"
    elif action == "finish":
        query = query.filter_by(status_id=1, assigned_to=actor)
        changes = {"status_id": 2, "resolved_date": date.today()}
        event = "Нарушение устранено"
    elif action == "reject":
        reason = request.form.get("reason", "").strip()
        if not 1 <= len(reason) <= 500:
            flash("Укажите причину отклонения до 500 символов.")
            return redirect(target)
        query = query.filter_by(status_id=0, assigned_to=None)
        changes = {"status_id": 3}
        event = "Заявка отклонена"
    else:
        abort(400)

    if query.update(changes, synchronize_session=False) != 1:
        db.session.rollback()
        flash("Действие недоступно. Проверьте статус и исполнителя.")
        return redirect(target)

    db.session.add(ReportHistory(report_id=report_id, user_id=actor,
                                 action=event, comment=reason))
    db.session.commit()
    return redirect(target)

@app.route("/export/reports.csv")
@login_required
def export_reports():
    if current_user.role not in ("employee", "admin"):
        abort(403)
    reports = Report.query.all()
    
    output = StringIO()
    def cell(value):
        if value and value.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + value
        return value or ""

    writer = csv.writer(output)
    writer.writerow(["id", "address", "district", "status", "date", "resolved_date", "comment"])
    
    for r in reports:
        writer.writerow([
            r.id,
            cell(r.address),
            r.district.name if r.district else "",
            r.status.status_name if r.status else "",
            r.date,
            r.resolved_date or "",
            cell(r.comment),
        ])
    
    bytes_output = BytesIO(output.getvalue().encode("utf-8-sig"))
    
    return send_file(
        bytes_output,
        mimetype="text/csv",
        as_attachment=True,
        download_name="reports.csv",
    )

@app.errorhandler(413)
def too_large(error):
    flash("Фотография слишком большая. Выберите файл до 8 МБ.")
    return redirect(url_for("add_report_form"))


@app.route("/report/add", methods=["GET", "POST"])
@login_required
def add_report_form():
    districts = District.query.order_by(District.name).all()
    address = request.form.get("address", "").strip()
    district_id = request.form.get("district_id", type=int)
    comment = request.form.get("comment", "").strip()

    def show(error=None):
        return render_template("add_report.html", districts=districts,
                               address=address, district_id=district_id,
                               comment=comment, token=form_token(), error=error)

    if request.method == "GET":
        return show()
    if not valid_token():
        return show("Форма устарела. Выберите фото и отправьте заявку повторно.")
    if not 1 <= len(address) <= 255:
        return show("Укажите адрес длиной до 255 символов.")
    if district_id not in {d.id for d in districts}:
        return show("Выберите округ из списка.")
    if len(comment) > 1000:
        return show("Сократите комментарий до 1000 символов.")

    photo = request.files.get("photo")
    if not photo or photo.filename.rsplit(".", 1)[-1].lower() not in ALLOWED_EXTENSIONS:
        return show("Прикрепите фото JPG или PNG.")
    data = photo.read(8 * 1024 * 1024 + 1)
    if len(data) > 8 * 1024 * 1024:
        return show("Выберите фотографию до 8 МБ.")
    try:
        with Image.open(BytesIO(data), formats=["JPEG", "PNG"]) as original:
            if original.width * original.height > 32000000:
                return show("Разрешение слишком большое. Выберите фото до 32 Мп.")
            original.thumbnail((2400, 2400))
            image = ImageOps.exif_transpose(original).convert("RGB")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return show("Файл не читается. Выберите другое фото JPG или PNG.")

    lat, lon = get_coordinates(address)
    filename = uuid.uuid4().hex + ".jpg"
    path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
    report = Report(address=address, district_id=district_id, status_id=0,
                    user_id=current_user.id, photo_path="uploads/" + filename,
                    date=date.today(), comment=comment, lat=lat, lon=lon)
    try:
        image.save(path, "JPEG", quality=90)
        db.session.add(report)
        db.session.add(ReportHistory(report=report, user_id=current_user.id,
                                     action="Заявка создана"))
        db.session.flush()
        report_id = report.id
        db.session.commit()
    except Exception:
        db.session.rollback()
        if os.path.isfile(path):
            os.remove(path)
        raise

    flash(f"Заявка № {report_id} создана.")
    return redirect(url_for("report_detail", report_id=report_id))



@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        if not valid_token():
            abort(400)
        password = request.form.get("password", "")
        if not current_user.check_password(request.form.get("old_password", "")):
            flash("Текущий пароль неверен.")
        elif len(password) < 8:
            flash("Новый пароль должен содержать минимум 8 символов.")
        elif password != request.form.get("confirm_password"):
            flash("Новые пароли не совпадают.")
        else:
            current_user.set_password(password)
            db.session.commit()
            flash("Пароль изменён.")
        return redirect(url_for("profile"))

    mine = Report.query.filter_by(user_id=current_user.id)
    tasks = Report.query.filter_by(assigned_to=current_user.id)
    return render_template("profile.html", token=form_token(), sent=mine.count(),
                           resolved=mine.filter_by(status_id=2).count(),
                           active=tasks.filter_by(status_id=1).count(),
                           done=tasks.filter_by(status_id=2).count())


@app.route("/employees", methods=["GET", "POST"])
@login_required
def employees():
    if current_user.role != "admin":
        abort(403)
    if request.method == "POST":
        if not valid_token():
            abort(400)
        action = request.form.get("action")
        if action == "create":
            login = request.form.get("login", "").strip()
            password = request.form.get("password", "")
            if not 3 <= len(login) <= 50 or len(password) < 8:
                flash("Логин от 3 до 50 символов, пароль от 8 символов.")
            else:
                employee = User(login=login, role="employee")
                employee.set_password(password)
                db.session.add(employee)
                try:
                    db.session.commit()
                    flash("Аккаунт сотрудника создан.")
                except IntegrityError:
                    db.session.rollback()
                    flash("Этот логин уже занят.")
        elif action in ("block", "unblock"):
            employee = User.query.filter_by(
                id=request.form.get("employee_id", type=int), role="employee"
            ).first_or_404()
            employee.is_active = action == "unblock"
            db.session.commit()
            flash("Доступ восстановлен." if employee.is_active else
                  "Доступ закрыт. Задачи остались за сотрудником.")
        else:
            abort(400)
        return redirect(url_for("employees"))

    people = User.query.filter_by(role="employee").order_by(User.login).all()
    return render_template("employees.html", people=people, token=form_token())


@app.route("/analytics")
@login_required
def analytics():
    if current_user.role not in ("employee", "admin"):
        abort(403)

    # Группируем один раз по каждому признаку. В справочниках оставляем и нули.
    def counts(column):
        return dict(db.session.query(column, db.func.count(Report.id)).group_by(column).all())

    by_status = counts(Report.status_id)
    by_district = counts(Report.district_id)
    districts = [(d.name, by_district.get(d.id, 0)) for d in District.query.all()]
    districts.sort(key=lambda item: item[1], reverse=True)
    statuses = [(s.status_name.capitalize(), by_status.get(s.id, 0))
                for s in Status.query.order_by(Status.id).all()]

    # Для каждой пары (исполнитель, статус) считаем число заявок.
    workload = {}
    for person_id, status_id, count in db.session.query(
            Report.assigned_to, Report.status_id, db.func.count(Report.id)
    ).group_by(Report.assigned_to, Report.status_id):
        workload[person_id, status_id] = count

    staff = User.query.filter(User.role.in_(["employee", "admin"])).order_by(User.login).all()
    rows = [(u.login, workload.get((u.id, 1), 0), workload.get((u.id, 2), 0)) for u in staff]
    if workload.get((None, 1)) or workload.get((None, 2)):
        rows.append(("Без исполнителя", workload.get((None, 1), 0), workload.get((None, 2), 0)))

    return render_template("analytics.html", total=sum(by_status.values()),
                           districts=districts, statuses=statuses, rows=rows)

if __name__ == "__main__":
    app.run(debug=True)
