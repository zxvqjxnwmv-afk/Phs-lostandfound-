import os
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, flash, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from werkzeug.utils import secure_filename

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'static', 'uploads')
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(BASE_DIR, 'data.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECRET_KEY'] = 'dev-secret-key'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

db = SQLAlchemy(app)

class Item(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, nullable=True)
    location = db.Column(db.String(120), nullable=True)
    found_date = db.Column(db.Date, nullable=True)
    image = db.Column(db.String(256), nullable=True)
    approved = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Claim(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey('item.id'), nullable=False)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), nullable=False)
    message = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

@app.before_first_request
def create_tables():
    db.create_all()

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route('/')
def home():
    q = request.args.get('q', '')
    items = Item.query.filter(Item.approved==True).order_by(Item.created_at.desc())
    if q:
        items = items.filter((Item.title.ilike(f'%{q}%')) | (Item.description.ilike(f'%{q}%')))
    items = items.all()
    return render_template('home.html', items=items, q=q)

@app.route('/submit', methods=['GET','POST'])
def submit():
    if request.method == 'POST':
        title = request.form.get('title')
        description = request.form.get('description')
        location = request.form.get('location')
        found_date = request.form.get('found_date') or None
        file = request.files.get('image')
        filename = None
        if file and allowed_file(file.filename):
            filename = secure_filename(f"{datetime.utcnow().timestamp()}_{file.filename}")
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        item = Item(title=title, description=description, location=location, image=filename)
        if found_date:
            try:
                item.found_date = datetime.strptime(found_date, '%Y-%m-%d').date()
            except ValueError:
                pass
        db.session.add(item)
        db.session.commit()
        flash('Item submitted — pending admin approval', 'success')
        return redirect(url_for('home'))
    return render_template('submit.html')

@app.route('/item/<int:item_id>', methods=['GET','POST'])
def item_detail(item_id):
    item = Item.query.get_or_404(item_id)
    if request.method == 'POST':
        name = request.form.get('name')
        email = request.form.get('email')
        message = request.form.get('message')
        claim = Claim(item_id=item.id, name=name, email=email, message=message)
        db.session.add(claim)
        db.session.commit()
        flash('Claim submitted — admin will contact you', 'success')
        return redirect(url_for('item_detail', item_id=item.id))
    claims = Claim.query.filter_by(item_id=item.id).order_by(Claim.created_at.desc()).all()
    return render_template('item.html', item=item, claims=claims)

@app.route('/uploads/<path:filename>')
def uploads(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

# Simple admin auth (demo only)
from functools import wraps
from flask import session

ADMIN_USER = 'admin'
ADMIN_PASS = 'secret'

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('admin'):
            return redirect(url_for('admin_login', next=request.path))
        return f(*args, **kwargs)
    return decorated

@app.route('/admin/login', methods=['GET','POST'])
def admin_login():
    if request.method == 'POST':
        if request.form.get('username') == ADMIN_USER and request.form.get('password') == ADMIN_PASS:
            session['admin'] = True
            flash('Logged in as admin', 'success')
            return redirect(url_for('admin_dashboard'))
        flash('Invalid credentials', 'danger')
    return render_template('admin_login.html')

@app.route('/admin/logout')
def admin_logout():
    session.pop('admin', None)
    flash('Logged out', 'info')
    return redirect(url_for('home'))

@app.route('/admin')
@login_required
def admin_dashboard():
    items = Item.query.order_by(Item.created_at.desc()).all()
    claims = Claim.query.order_by(Claim.created_at.desc()).all()
    return render_template('admin_dashboard.html', items=items, claims=claims)

@app.route('/admin/approve/<int:item_id>')
@login_required
def admin_approve(item_id):
    item = Item.query.get_or_404(item_id)
    item.approved = True
    db.session.commit()
    flash('Item approved', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/delete/<int:item_id>')
@login_required
def admin_delete(item_id):
    item = Item.query.get_or_404(item_id)
    if item.image:
        try:
            os.remove(os.path.join(app.config['UPLOAD_FOLDER'], item.image))
        except Exception:
            pass
    db.session.delete(item)
    db.session.commit()
    flash('Item deleted', 'info')
    return redirect(url_for('admin_dashboard'))

if __name__ == '__main__':
    app.run(debug=True)
