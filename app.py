from flask import Flask, render_template, redirect, url_for, flash, request, abort, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, login_user, login_required, logout_user, current_user, UserMixin
from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SubmitField, BooleanField, TextAreaField, SelectField
from wtforms.validators import DataRequired, Length, Email, EqualTo, ValidationError
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import os
from dotenv import load_dotenv

# Local .env load karega (Render pe ignore ho jayega)
load_dotenv()

app = Flask(__name__)

# SECRET_KEY ko env variable se le raha hai (Render ke liye)
app.config['SECRET_KEY'] = os.environ.get("SECRET_KEY", "fallback_secret_key")

# Database config
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

# --------------------
# Models
# --------------------
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120))
    email = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    notes = db.relationship('Note', backref='author', lazy=True)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Note(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(250), nullable=False)
    subject = db.Column(db.String(120), default='General')  # e.g., Constitutional Law
    tags = db.Column(db.String(250), default='')  # comma-separated
    content = db.Column(db.Text, nullable=False)  # rich text (HTML)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, onupdate=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)

# --------------------
# Forms
# --------------------
class RegistrationForm(FlaskForm):
    name = StringField('Full name', validators=[DataRequired(), Length(min=2, max=120)])
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired(), Length(min=6)])
    password2 = PasswordField('Repeat Password', validators=[DataRequired(), EqualTo('password')])
    submit = SubmitField('Register')

    def validate_email(self, field):
        if User.query.filter_by(email=field.data.lower()).first():
            raise ValidationError('Email already registered.')

class LoginForm(FlaskForm):
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired()])
    remember = BooleanField('Remember me')
    submit = SubmitField('Login')

class NoteForm(FlaskForm):
    title = StringField('Title', validators=[DataRequired(), Length(max=250)])
    subject = SelectField('Subject', choices=[
        'Constitutional Law', 'Criminal Law', 'Contract Law', 'Tort Law', 'Property Law', 'Administrative Law', 'International Law', 'Other'
    ])
    tags = StringField('Tags (comma separated)')
    content = TextAreaField('Content', validators=[DataRequired()])
    submit = SubmitField('Save')

# --------------------
# Login loader
# --------------------
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# --------------------
# Routes
# --------------------
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/register', methods=['GET','POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    form = RegistrationForm()
    if form.validate_on_submit():
        user = User(name=form.name.data, email=form.email.data.lower())
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()
        flash('Account created. Please login.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html', form=form)

@app.route('/login', methods=['GET','POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data.lower()).first()
        if user and user.check_password(form.password.data):
            login_user(user, remember=form.remember.data)
            flash('Logged in successfully.', 'success')
            return redirect(url_for('dashboard'))
        flash('Invalid credentials.', 'danger')
    return render_template('login.html', form=form)

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('index'))

@app.route('/dashboard')
@login_required
def dashboard():
    # search and filter
    q = request.args.get('q', '').strip()
    subject = request.args.get('subject', '')
    notes_query = Note.query.filter_by(user_id=current_user.id)
    if subject:
        notes_query = notes_query.filter(Note.subject == subject)
    if q:
        # simple keyword search in title, tags, content
        keyword = f"%{q}%"
        notes_query = notes_query.filter(
            db.or_(Note.title.ilike(keyword), Note.tags.ilike(keyword), Note.content.ilike(keyword))
        )
    notes = notes_query.order_by(Note.created_at.desc()).all()
    subjects = ['All'] + [s[0] for s in db.session.query(Note.subject).filter_by(user_id=current_user.id).distinct()]
    return render_template('dashboard.html', notes=notes, q=q, subject=subject, subjects=subjects)

@app.route('/note/add', methods=['GET','POST'])
@login_required
def add_note():
    form = NoteForm()
    if form.validate_on_submit():
        note = Note(
            title=form.title.data,
            subject=form.subject.data if form.subject.data else 'Other',
            tags=form.tags.data,
            content=form.content.data,
            user_id=current_user.id
        )
        db.session.add(note)
        db.session.commit()
        flash('Note added.', 'success')
        return redirect(url_for('dashboard'))
    return render_template('add_edit_note.html', form=form, action='Add')

@app.route('/note/<int:note_id>')
@login_required
def view_note(note_id):
    note = Note.query.get_or_404(note_id)
    if note.user_id != current_user.id:
        abort(403)
    return render_template('view_note.html', note=note)

@app.route('/note/<int:note_id>/edit', methods=['GET','POST'])
@login_required
def edit_note(note_id):
    note = Note.query.get_or_404(note_id)
    if note.user_id != current_user.id:
        abort(403)
    form = NoteForm()
    if form.validate_on_submit():
        note.title = form.title.data
        note.subject = form.subject.data
        note.tags = form.tags.data
        note.content = form.content.data
        note.updated_at = datetime.utcnow()
        db.session.commit()
        flash('Note updated.', 'success')
        return redirect(url_for('view_note', note_id=note.id))
    # pre-fill
    form.title.data = note.title
    form.subject.data = note.subject
    form.tags.data = note.tags
    form.content.data = note.content
    return render_template('add_edit_note.html', form=form, action='Edit')

@app.route('/note/<int:note_id>/delete', methods=['POST'])
@login_required
def delete_note(note_id):
    note = Note.query.get_or_404(note_id)
    if note.user_id != current_user.id:
        abort(403)
    db.session.delete(note)
    db.session.commit()
    flash('Note deleted.', 'info')
    return redirect(url_for('dashboard'))

# Simple API endpoint for AJAX quick search (optional)
@app.route('/api/search_notes')
@login_required
def api_search_notes():
    q = request.args.get('q','').strip()
    if not q:
        return jsonify([])
    keyword = f"%{q}%"
    notes = Note.query.filter(
        Note.user_id==current_user.id,
        db.or_(Note.title.ilike(keyword), Note.content.ilike(keyword), Note.tags.ilike(keyword))
    ).limit(8).all()
    result = [{'id': n.id, 'title': n.title, 'snippet': (n.content[:120] + '...') if n.content else ''} for n in notes]
    return jsonify(result)

# --------------------
# Create DB helper
# --------------------
def create_db():
    if not os.path.exists('database.db'):
        with app.app_context():
            db.create_all()
            print("Database created.")


if __name__ == '__main__':
    create_db()
    app.run(debug=True)
