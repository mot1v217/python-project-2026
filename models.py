from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()

class District(db.Model):
    '''Модель округов и их id'''
    __tablename__ = "districts"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)

class Status(db.Model):
    '''Модель статусов и их id'''
    __tablename__ = "statuses"

    id = db.Column(db.Integer, primary_key=True)
    status_name = db.Column(db.String(50), nullable=False)

class Report(db.Model):
    '''Модель обращений'''
    __tablename__ = "reports"

    id = db.Column(db.Integer, primary_key=True)
    address = db.Column(db.String(255), nullable=False)
    district_id = db.Column(db.Integer, db.ForeignKey("districts.id"))
    status_id = db.Column(db.Integer, db.ForeignKey("statuses.id"))
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    assigned_to = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    lat = db.Column(db.Float, nullable=True)
    lon = db.Column(db.Float, nullable=True)
    photo_path = db.Column(db.String(255))
    date = db.Column(db.Date)
    resolved_date = db.Column(db.Date, nullable=True)
    comment = db.Column(db.Text)

    district = db.relationship("District", backref="reports")
    status = db.relationship("Status", backref="reports")
    author = db.relationship("User", foreign_keys=[user_id], backref="created_reports")
    employee = db.relationship("User", foreign_keys=[assigned_to], backref="assigned_reports")

class User(UserMixin, db.Model):
    '''Модель пользователей'''
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    login = db.Column(db.String(50), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="user")
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, input_password):
        return check_password_hash(self.password_hash, input_password)

class ReportHistory(db.Model):
    '''История действий с заявками'''
    __tablename__ = "report_history"

    id = db.Column(db.Integer, primary_key=True)
    report_id = db.Column(db.Integer, db.ForeignKey("reports.id"), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    action = db.Column(db.String(50), nullable=False)
    comment = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.now)
    report = db.relationship("Report", foreign_keys=[report_id], backref="history")
    user = db.relationship("User", foreign_keys=[user_id], backref="actions")