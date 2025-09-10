from flask import Flask, render_template, request, jsonify, flash, redirect, url_for, send_file
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from flask_migrate import Migrate
import pandas as pd
import os
import re
from io import BytesIO
import json
from flask_sqlalchemy import SQLAlchemy
from urllib.parse import quote_plus
from sqlalchemy import func, and_, or_, inspect, text
from sqlalchemy.orm import joinedload
from functools import wraps
import uuid

# Initialize SQLAlchemy
db = SQLAlchemy()

# Password with special characters must be URL-encoded
password = "Johnh4k3r@123"
encoded_password = quote_plus(password)

# Database URI
# DATABASE_URI = f"postgresql://postgres:{encoded_password}@db.okwpnjobjxrcxhtzvysw.supabase.co:5432/postgres"
DATABASE_URI = "postgresql://db_7xk8_user:GJqN6o43COFJFcaX7ZsbmBnPoZk2O6bu@dpg-d30ojvemcj7s73eabu8g-a.singapore-postgres.render.com/db_7xk8"

def create_app():
    app = Flask(__name__)
    app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'pharmacy-pos-secret-key')
    
    # Configure the database URI
    app.config["SQLALCHEMY_DATABASE_URI"] = DATABASE_URI
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    # Initialize the app with the extension
    db.init_app(app)
    migrate = Migrate(app, db)

    # Initialize Flask-Login
    login_manager = LoginManager()
    login_manager.init_app(app)
    login_manager.login_view = 'login'
    login_manager.login_message = 'Please log in to access this page.'
    login_manager.login_message_category = 'warning'
    
    @login_manager.user_loader
    def load_user(user_id):
        try:
            return User.query.get(int(user_id))
        except:
            return None
    
    with app.app_context():
        try:
            # Create tables if they don't exist
            db.create_all()
            print("✅ Tables created successfully!")
            
            # Check if admin user exists, create if not
            admin_user = User.query.filter_by(username='admin').first()
            if not admin_user:
                try:
                    admin_user = User(
                        username='admin',
                        email='admin@pharmacy.com',
                        role='admin',
                        is_approved=True,
                        is_active=True
                    )
                    admin_user.set_password('admin123')
                    
                    db.session.add(admin_user)
                    db.session.commit()
                    print("✅ Admin user created: username='admin', password='admin123'")
                except Exception as e:
                    db.session.rollback()
                    print(f"❌ Error creating admin user: {str(e)}")
        except Exception as e:
            print(f"❌ Error creating tables: {str(e)}")
            # Try to create just the users table first
            try:
                User.__table__.create(db.engine)
                print("✅ Users table created")
                
                # Create admin user
                admin_user = User(
                    username='admin',
                    email='admin@pharmacy.com',
                    role='admin',
                    is_approved=True,
                    is_active=True
                )
                admin_user.set_password('admin123')
                
                db.session.add(admin_user)
                db.session.commit()
                print("✅ Admin user created: username='admin', password='admin123'")
                
                # Try to create other tables
                try:
                    Medication.__table__.create(db.engine)
                    Sale.__table__.create(db.engine)
                    SaleTransaction.__table__.create(db.engine)
                    Customer.__table__.create(db.engine)
                    print("✅ All tables created successfully!")
                except Exception as e2:
                    print(f"❌ Error creating other tables: {str(e2)}")
            except Exception as e1:
                print(f"❌ Error creating users table: {str(e1)}")
    
    return app

# Add User model
class User(UserMixin, db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), default='user', nullable=False)
    created_at = db.Column(db.DateTime, server_default=func.now())
    is_active = db.Column(db.Boolean, default=False, nullable=False)
    is_approved = db.Column(db.Boolean, default=False, nullable=False)
    
    def set_password(self, password, method='pbkdf2:sha256'):
        self.password_hash = generate_password_hash(password, method=method)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    def is_admin(self):
        return self.role == 'admin'
    
    def can_login(self):
        return self.is_active and self.is_approved
    
    def __repr__(self):
        return f'<User {self.username}>'

# Define models
class Medication(db.Model):
    __tablename__ = 'medications'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False)
    generic_name = db.Column(db.String(255), nullable=True)
    manufacturer = db.Column(db.String(255), nullable=True)
    price = db.Column(db.Numeric(10, 2), nullable=False)
    cost_price = db.Column(db.Numeric(10, 2), nullable=True)  # Added for profit calculation
    stock_quantity = db.Column(db.Integer, nullable=False)
    expiry_date = db.Column(db.Date, nullable=True)
    category = db.Column(db.String(100), nullable=True)
    barcode = db.Column(db.String(100), unique=True, nullable=True)
    created_at = db.Column(db.DateTime, server_default=func.now())
    deleted = db.Column(db.Boolean, default=False, nullable=False)
    
    # Relationship to sale items
    sale_items = db.relationship('SaleItem', backref='medication', lazy=True)

    def __repr__(self):
        return f"<Medication {self.name}>"

class Customer(db.Model):
    __tablename__ = 'customers'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False)
    phone = db.Column(db.String(20), nullable=True)
    email = db.Column(db.String(255), nullable=True)
    address = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, server_default=func.now())
    
    # Relationship to sales
    sales = db.relationship('SaleTransaction', backref='customer', lazy=True)
    
    def __repr__(self):
        return f"<Customer {self.name}>"

class SaleTransaction(db.Model):
    __tablename__ = 'sale_transactions'
    
    id = db.Column(db.Integer, primary_key=True)
    transaction_id = db.Column(db.String(100), unique=True, nullable=False)
    customer_id = db.Column(db.Integer, db.ForeignKey('customers.id'), nullable=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    total_amount = db.Column(db.Numeric(10, 2), nullable=False)
    tax_amount = db.Column(db.Numeric(10, 2), default=0)
    discount_amount = db.Column(db.Numeric(10, 2), default=0)
    payment_method = db.Column(db.String(20), nullable=False)  # cash, card, digital, etc.
    payment_status = db.Column(db.String(20), default='completed')  # completed, pending, refunded
    sale_date = db.Column(db.DateTime, server_default=func.now())
    notes = db.Column(db.Text, nullable=True)
    
    # Relationships
    user = db.relationship('User', backref='sales')
    items = db.relationship('SaleItem', backref='sale_transaction', lazy=True, cascade='all, delete-orphan')
    
    def __repr__(self):
        return f"<SaleTransaction {self.transaction_id}>"

class SaleItem(db.Model):
    __tablename__ = 'sale_items'
    
    id = db.Column(db.Integer, primary_key=True)
    sale_id = db.Column(db.Integer, db.ForeignKey('sale_transactions.id'), nullable=False)
    medication_id = db.Column(db.Integer, db.ForeignKey('medications.id'), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    unit_price = db.Column(db.Numeric(10, 2), nullable=False)
    total_price = db.Column(db.Numeric(10, 2), nullable=False)
    
    def __repr__(self):
        return f"<SaleItem {self.id}>"

# Add these after the models
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_admin():
            flash('Administrator access required.', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated_function

def login_required_with_redirect(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            flash('Please log in to access this page.', 'warning')
            return redirect(url_for('login', next=request.url))
        return f(*args, **kwargs)
    return decorated_function

# Create app
app = create_app()

# Helper Functions
def get_sales_summary():
    # Total medications (exclude deleted)
    total_medications = Medication.query.filter_by(deleted=False).count()
    
    # Low stock count (exclude deleted)
    low_stock_count = Medication.query.filter(
        and_(
            Medication.stock_quantity <= 10,
            Medication.deleted == False
        )
    ).count()
    
    # Expired medications count (exclude deleted)
    expired_count = Medication.query.filter(
        and_(
            Medication.expiry_date.isnot(None),
            Medication.expiry_date < datetime.now().date(),
            Medication.deleted == False
        )
    ).count()
    
    # Today's sales
    today = datetime.now().date()
    today_sales = db.session.query(
        func.coalesce(func.sum(SaleTransaction.total_amount), 0)
    ).filter(
        func.date(SaleTransaction.sale_date) == today,
        SaleTransaction.payment_status == 'completed'
    ).scalar()
    
    # Month sales
    current_month = datetime.now().strftime('%Y-%m')
    month_sales = db.session.query(
        func.coalesce(func.sum(SaleTransaction.total_amount), 0)
    ).filter(
        func.to_char(SaleTransaction.sale_date, 'YYYY-MM') == current_month,
        SaleTransaction.payment_status == 'completed'
    ).scalar()
    
    # Today's profit
    today_profit = db.session.query(
        func.coalesce(func.sum(SaleItem.quantity * (SaleItem.unit_price - Medication.cost_price)), 0)
    ).join(Medication, SaleItem.medication_id == Medication.id
    ).join(SaleTransaction, SaleItem.sale_id == SaleTransaction.id
    ).filter(
        func.date(SaleTransaction.sale_date) == today,
        SaleTransaction.payment_status == 'completed'
    ).scalar()
    
    return {
        'total_medications': total_medications,
        'low_stock_count': low_stock_count,
        'expired_count': expired_count,
        'today_sales': float(today_sales),
        'month_sales': float(month_sales),
        'today_profit': float(today_profit) if today_profit else 0
    }

def search_medications(search_term):
    search_pattern = f'%{search_term}%'
    results = Medication.query.filter(
        and_(
            Medication.deleted == False,
            or_(
                Medication.name.ilike(search_pattern),
                Medication.generic_name.ilike(search_pattern),
                Medication.category.ilike(search_pattern),
                Medication.barcode == search_term
            )
        )
    ).order_by(Medication.name).all()
    
    return results

def get_low_stock_medications(threshold=10):
    results = Medication.query.filter(
        and_(
            Medication.stock_quantity <= threshold,
            Medication.deleted == False
        )
    ).all()
    return results

def get_expired_medications():
    today = datetime.now().date()
    results = Medication.query.filter(
        and_(
            Medication.expiry_date.isnot(None),
            Medication.expiry_date < today,
            Medication.deleted == False
        )
    ).all()
    return results

def get_expiring_soon_medications(days=30):
    today = datetime.now().date()
    soon_date = today + timedelta(days=days)
    results = Medication.query.filter(
        and_(
            Medication.expiry_date.isnot(None),
            Medication.expiry_date >= today,
            Medication.expiry_date <= soon_date,
            Medication.deleted == False
        )
    ).all()
    return results

def get_medication_by_id(medication_id):
    medication = Medication.query.get(medication_id)
    return medication

def get_all_medications():
    medications = Medication.query.filter_by(deleted=False).order_by(Medication.name).all()
    return medications

def get_medications_with_stock():
    medications = Medication.query.filter(
        Medication.stock_quantity > 0, 
        Medication.deleted == False
    ).order_by(Medication.name).all()
    return medications

def get_all_sales():
    sales = SaleTransaction.query.options(
        joinedload(SaleTransaction.customer),
        joinedload(SaleTransaction.user)
    ).order_by(SaleTransaction.sale_date.desc()).all()
    return sales

def get_filtered_sales(filter_type):
    query = SaleTransaction.query.options(
        joinedload(SaleTransaction.customer),
        joinedload(SaleTransaction.user)
    ).filter(SaleTransaction.payment_status == 'completed')
    
    if filter_type == 'today':
        today = datetime.now().date()
        query = query.filter(func.date(SaleTransaction.sale_date) == today)
    elif filter_type == 'week':
        week_ago = datetime.now() - timedelta(days=7)
        query = query.filter(SaleTransaction.sale_date >= week_ago)
    elif filter_type == 'month':
        current_month = datetime.now().strftime('%Y-%m')
        query = query.filter(func.to_char(SaleTransaction.sale_date, 'YYYY-MM') == current_month)
    
    sales = query.order_by(SaleTransaction.sale_date.desc()).all()
    return sales

def get_customer_by_id(customer_id):
    return Customer.query.get(customer_id)

def search_customers(search_term):
    search_pattern = f'%{search_term}%'
    return Customer.query.filter(
        or_(
            Customer.name.ilike(search_pattern),
            Customer.phone.ilike(search_pattern),
            Customer.email.ilike(search_pattern)
        )
    ).all()

def create_customer(name, phone=None, email=None, address=None):
    customer = Customer(name=name, phone=phone, email=email, address=address)
    db.session.add(customer)
    db.session.commit()
    return customer

def process_sale_transaction(items, customer_id, user_id, payment_method, discount=0, tax_rate=0, notes=None):
    """
    Process a complete sale transaction with multiple items
    """
    try:
        # Validate items
        if not items or len(items) == 0:
            raise Exception("No items in cart")
        
        # Calculate totals
        subtotal = 0
        for item in items:
            # Ensure all required fields are present
            if 'medication_id' not in item:
                raise Exception("Missing medication_id in item")
            if 'unit_price' not in item:
                raise Exception("Missing unit_price in item")
            if 'quantity' not in item:
                raise Exception("Missing quantity in item")
            
            # Convert to proper types
            item['medication_id'] = int(item['medication_id'])
            item['unit_price'] = float(item['unit_price'])
            item['quantity'] = int(item['quantity'])
            
            subtotal += item['quantity'] * item['unit_price']
        
        tax_amount = subtotal * tax_rate
        total_amount = subtotal + tax_amount - discount
        
        # Generate transaction ID
        transaction_id = f"TXN{datetime.now().strftime('%Y%m%d%H%M%S')}"
        
        # Create sale transaction
        sale = SaleTransaction(
            transaction_id=transaction_id,
            customer_id=customer_id,
            user_id=user_id,
            total_amount=total_amount,
            tax_amount=tax_amount,
            discount_amount=discount,
            payment_method=payment_method,
            notes=notes
        )
        
        db.session.add(sale)
        db.session.flush()  # Get the sale ID without committing
        
        # Add sale items and update inventory
        for item in items:
            medication = Medication.query.get(item['medication_id'])
            if not medication:
                raise Exception(f"Medication with ID {item['medication_id']} not found")
            
            if medication.stock_quantity < item['quantity']:
                raise Exception(f"Not enough stock for {medication.name}. Available: {medication.stock_quantity}")
            
            # Create sale item
            sale_item = SaleItem(
                sale_id=sale.id,
                medication_id=item['medication_id'],
                quantity=item['quantity'],
                unit_price=item['unit_price'],
                total_price=item['quantity'] * item['unit_price']
            )
            db.session.add(sale_item)
            
            # Update medication stock
            medication.stock_quantity -= item['quantity']
        
        db.session.commit()
        return sale
        
    except Exception as e:
        db.session.rollback()
        raise e

def get_sale_details(sale_id):
    return SaleTransaction.query.options(
        joinedload(SaleTransaction.items).joinedload(SaleItem.medication),
        joinedload(SaleTransaction.customer),
        joinedload(SaleTransaction.user)
    ).get(sale_id)

def get_sales_report(start_date=None, end_date=None):
    query = SaleTransaction.query.options(
        joinedload(SaleTransaction.customer),
        joinedload(SaleTransaction.user)
    ).filter(SaleTransaction.payment_status == 'completed')
    
    if start_date and end_date:
        query = query.filter(SaleTransaction.sale_date.between(start_date, end_date))
    elif start_date:
        query = query.filter(SaleTransaction.sale_date >= start_date)
    elif end_date:
        query = query.filter(SaleTransaction.sale_date <= end_date)
    
    return query.order_by(SaleTransaction.sale_date.desc()).all()

def get_daily_sales_chart_data(days=30):
    end_date = datetime.now().date()
    start_date = end_date - timedelta(days=days)
    
    # Get daily sales data
    daily_sales = db.session.query(
        func.date(SaleTransaction.sale_date).label('sale_date'),
        func.sum(SaleTransaction.total_amount).label('total_sales'),
        func.count(SaleTransaction.id).label('transaction_count')
    ).filter(
        SaleTransaction.sale_date.between(start_date, end_date),
        SaleTransaction.payment_status == 'completed'
    ).group_by(
        func.date(SaleTransaction.sale_date)
    ).order_by(
        func.date(SaleTransaction.sale_date)
    ).all()
    
    # Format data for chart
    dates = []
    sales = []
    transactions = []
    
    for day in daily_sales:
        dates.append(day.sale_date.strftime('%Y-%m-%d'))
        sales.append(float(day.total_sales) if day.total_sales else 0)
        transactions.append(day.transaction_count)
    
    return {
        'dates': dates,
        'sales': sales,
        'transactions': transactions
    }

# Add these routes after the existing routes

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        remember = bool(request.form.get('remember'))
        
        user = User.query.filter_by(username=username).first()
        
        if user and user.check_password(password):
            if not user.is_approved:
                flash('Your account is pending admin approval. Please wait for activation.', 'warning')
                return render_template('login.html')
            
            if not user.is_active:
                flash('Your account has been deactivated. Please contact an administrator.', 'danger')
                return render_template('login.html')
            
            login_user(user, remember=remember)
            next_page = request.args.get('next')
            flash(f'Welcome back, {user.username}!', 'success')
            return redirect(next_page or url_for('index'))
        else:
            flash('Invalid username or password.', 'danger')
    
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('index'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        
        # Basic validation
        if password != confirm_password:
            flash('Passwords do not match.', 'danger')
            return render_template('register.html')
        
        if User.query.filter_by(username=username).first():
            flash('Username already exists.', 'danger')
            return render_template('register.html')
        
        if User.query.filter_by(email=email).first():
            flash('Email already registered.', 'danger')
            return render_template('register.html')
        
        # Create user (first user becomes admin and auto-approved)
        user_count = User.query.count()
        role = 'admin' if user_count == 0 else 'user'
        is_approved = True if user_count == 0 else False
        
        user = User(username=username, email=email, role=role, is_approved=is_approved)
        user.set_password(password, method='pbkdf2:sha256')
        
        try:
            db.session.add(user)
            db.session.commit()
            
            if is_approved:
                flash('Registration successful! Please log in.', 'success')
                return redirect(url_for('login'))
            else:
                flash('Registration submitted! Your account is pending admin approval.', 'info')
                return redirect(url_for('login'))
        except Exception as e:
            db.session.rollback()
            flash(f'Error creating account: {str(e)}', 'danger')
    
    return render_template('register.html')

@app.route('/profile')
@login_required
def profile():
    return render_template('profile.html', user=current_user)

# Admin panel routes
@app.route('/admin')
@login_required
@admin_required
def admin_panel():
    # Get statistics for admin dashboard
    user_count = User.query.count()
    admin_count = User.query.filter_by(role='admin').count()
    sales_count = SaleTransaction.query.count()
    
    stats = {
        'user_count': user_count,
        'admin_count': admin_count,
        'sales_count': sales_count,
        **get_sales_summary()  # Include the existing sales stats
    }
    
    return render_template('admin_panel.html', stats=stats)

@app.route('/admin/users')
@login_required
@admin_required
def admin_users():
    users = User.query.order_by(User.created_at.desc()).all()
    pending_count = User.query.filter_by(is_approved=False).count()
    return render_template('admin_users.html', users=users, pending_count=pending_count)

@app.route('/admin/pending_approvals')
@login_required
@admin_required
def admin_pending_approvals():
    """Show users pending approval"""
    pending_users = User.query.filter_by(is_approved=False).order_by(User.created_at.desc()).all()
    return render_template('admin_pending_approvals.html', users=pending_users)

@app.route('/admin/approve_user/<int:user_id>')
@login_required
@admin_required
def admin_approve_user(user_id):
    """Approve a user registration"""
    user = User.query.get_or_404(user_id)
    
    try:
        user.is_approved = True
        user.is_active = True
        db.session.commit()
        
        flash(f'User {user.username} has been approved and can now log in.', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Error approving user: {str(e)}', 'danger')
    
    return redirect(url_for('admin_pending_approvals'))

@app.route('/admin/reject_user/<int:user_id>')
@login_required
@admin_required
def admin_reject_user(user_id):
    """Reject a user registration and delete the account"""
    user = User.query.get_or_404(user_id)
    username = user.username
    
    try:
        db.session.delete(user)
        db.session.commit()
        flash(f'User {username} has been rejected and their registration deleted.', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Error rejecting user: {str(e)}', 'danger')
    
    return redirect(url_for('admin_pending_approvals'))

@app.route('/admin/delete_user/<int:user_id>')
@login_required
@admin_required
def admin_delete_user(user_id):
    if user_id == current_user.id:
        flash('You cannot delete your own account.', 'danger')
        return redirect(url_for('admin_users'))
    
    user = User.query.get_or_404(user_id)
    
    try:
        db.session.delete(user)
        db.session.commit()
        flash(f'User {user.username} has been deleted.', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Error deleting user: {str(e)}', 'danger')
    
    return redirect(url_for('admin_users'))

@app.route('/admin/promote_user/<int:user_id>')
@login_required
@admin_required
def admin_promote_user(user_id):
    user = User.query.get_or_404(user_id)
    
    try:
        user.role = 'admin'
        db.session.commit()
        flash(f'User {user.username} has been promoted to administrator.', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Error promoting user: {str(e)}', 'danger')
    
    return redirect(url_for('admin_users'))

@app.route('/admin/demote_user/<int:user_id>')
@login_required
@admin_required
def admin_demote_user(user_id):
    if user_id == current_user.id:
        flash('You cannot demote yourself.', 'danger')
        return redirect(url_for('admin_users'))
    
    user = User.query.get_or_404(user_id)
    
    try:
        user.role = 'user'
        db.session.commit()
        flash(f'User {user.username} has been demoted to regular user.', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Error demoting user: {str(e)}', 'danger')
    
    return redirect(url_for('admin_users'))

# Database management routes
@app.route('/admin/database')
@login_required
@admin_required
def admin_database():
    # Get database statistics
    table_stats = {}
    inspector = inspect(db.engine)
    
    for table_name in inspector.get_table_names():
        count = db.session.execute(text(f'SELECT COUNT(*) FROM {table_name}')).scalar()
        table_stats[table_name] = count
    
    return render_template('admin_database.html', table_stats=table_stats)

@app.route('/admin/delete_database', methods=['GET', 'POST'])
@login_required
@admin_required
def admin_delete_database():
    """
    DANGER: This will delete ALL data from the entire database.
    Use with extreme caution - this operation cannot be undone!
    """
    
    if request.method == 'GET':
        # Show confirmation page
        return render_template('admin_delete_database.html')
    
    elif request.method == 'POST':
        # Check for confirmation
        confirmation = request.form.get('confirmation', '').lower().strip()
        if confirmation != 'delete everything':
            flash('Confirmation phrase incorrect. Operation cancelled.', 'warning')
            return redirect(url_for('admin_database'))
        
        try:
            # Delete data from tables in correct order to handle foreign keys
            # Start with tables that have foreign key constraints
            tables_to_delete = ['sale_items', 'sale_transactions', 'medications', 'customers', 'users']
            
            for table_name in tables_to_delete:
                try:
                    db.session.execute(text(f'DELETE FROM {table_name}'))
                    print(f"Deleted all data from {table_name}")
                except Exception as e:
                    print(f"Error deleting from {table_name}: {str(e)}")
                    # Continue with other tables even if one fails
                    continue
            
            db.session.commit()
            flash('Entire database has been deleted successfully!', 'success')
            
        except Exception as e:
            db.session.rollback()
            flash(f'Error deleting database: {str(e)}', 'danger')
            print(f"Database deletion error: {str(e)}")
        
        return redirect(url_for('admin_database'))

@app.route('/admin/backup_database')
@login_required
@admin_required
def admin_backup_database():
    try:
        # Create a backup of all data
        backup_data = {}
        
        # Backup users (exclude admin user)
        users = User.query.filter(User.username != 'admin').all()
        backup_data['users'] = [{
            'username': user.username,
            'email': user.email,
            'password_hash': user.password_hash,
            'role': user.role,
            'created_at': user.created_at.isoformat() if user.created_at else None,
            'is_active': user.is_active,
            'is_approved': user.is_approved
        } for user in users]
        
        # Backup medications
        medications = Medication.query.all()
        backup_data['medications'] = [{
            'name': med.name,
            'generic_name': med.generic_name,
            'manufacturer': med.manufacturer,
            'price': float(med.price),
            'cost_price': float(med.cost_price) if med.cost_price else None,
            'stock_quantity': med.stock_quantity,
            'expiry_date': med.expiry_date.isoformat() if med.expiry_date else None,
            'category': med.category,
            'barcode': med.barcode,
            'created_at': med.created_at.isoformat() if med.created_at else None,
            'deleted': med.deleted
        } for med in medications]
        
        # Backup customers
        customers = Customer.query.all()
        backup_data['customers'] = [{
            'name': customer.name,
            'phone': customer.phone,
            'email': customer.email,
            'address': customer.address,
            'created_at': customer.created_at.isoformat() if customer.created_at else None
        } for customer in customers]
        
        # Backup sales transactions
        sales = SaleTransaction.query.all()
        backup_data['sale_transactions'] = [{
            'transaction_id': sale.transaction_id,
            'customer_id': sale.customer_id,
            'user_id': sale.user_id,
            'total_amount': float(sale.total_amount),
            'tax_amount': float(sale.tax_amount),
            'discount_amount': float(sale.discount_amount),
            'payment_method': sale.payment_method,
            'payment_status': sale.payment_status,
            'sale_date': sale.sale_date.isoformat() if sale.sale_date else None,
            'notes': sale.notes
        } for sale in sales]
        
        # Backup sale items
        sale_items = SaleItem.query.all()
        backup_data['sale_items'] = [{
            'sale_id': item.sale_id,
            'medication_id': item.medication_id,
            'quantity': item.quantity,
            'unit_price': float(item.unit_price),
            'total_price': float(item.total_price)
        } for item in sale_items]
        
        # Create JSON response
        response = jsonify(backup_data)
        response.headers.add('Content-Disposition', 'attachment', filename=f'database_backup_{datetime.now().strftime("%Y%m%d_%H%M%S")}.json')
        return response
        
    except Exception as e:
        flash(f'Error creating backup: {str(e)}', 'danger')
        return redirect(url_for('admin_database'))

@app.route('/admin/add_user', methods=['GET', 'POST'])
@login_required
@admin_required
def admin_add_user():
    """Add a new user from the admin panel"""
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        role = request.form.get('role', 'user')
        
        # Validation
        if not username or not email or not password:
            flash('All fields are required.', 'danger')
            return render_template('admin_add_user.html')
        
        if User.query.filter_by(username=username).first():
            flash('Username already exists.', 'danger')
            return render_template('admin_add_user.html')
        
        if User.query.filter_by(email=email).first():
            flash('Email already registered.', 'danger')
            return render_template('admin_add_user.html')
        
        # Create user
        user = User(username=username, email=email, role=role)
        user.set_password(password, method='pbkdf2:sha256')
        
        try:
            db.session.add(user)
            db.session.commit()
            flash(f'User {username} has been created successfully!', 'success')
            return redirect(url_for('admin_users'))
        except Exception as e:
            db.session.rollback()
            flash(f'Error creating user: {str(e)}', 'danger')
    
    return render_template('admin_add_user.html')

@app.route('/admin/toggle_user/<int:user_id>')
@login_required
@admin_required
def admin_toggle_user(user_id):
    """Activate/Deactivate a user"""
    if user_id == current_user.id:
        flash('You cannot modify your own account status.', 'danger')
        return redirect(url_for('admin_users'))
    
    user = User.query.get_or_404(user_id)
    
    try:
        user.is_active = not user.is_active
        db.session.commit()
        status = "activated" if user.is_active else "deactivated"
        flash(f'User {user.username} has been {status}.', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Error updating user: {str(e)}', 'danger')
    
    return redirect(url_for('admin_users'))

@app.route('/admin/restore_database', methods=['GET', 'POST'])
@login_required
@admin_required
def admin_restore_database():
    """Restore database from a backup file"""
    if request.method == 'POST':
        if 'backup_file' not in request.files:
            flash('No file selected', 'danger')
            return redirect(url_for('admin_database'))
        
        file = request.files['backup_file']
        if file.filename == '':
            flash('No file selected', 'danger')
            return redirect(url_for('admin_database'))
        
        if file and file.filename.endswith('.json'):
            try:
                # Read and parse the backup file
                backup_data = json.load(file)
                
                # Validate backup file structure
                required_tables = ['users', 'medications', 'customers', 'sale_transactions', 'sale_items']
                for table in required_tables:
                    if table not in backup_data:
                        flash(f'Invalid backup file: missing {table} data', 'danger')
                        return redirect(url_for('admin_database'))
                
                # Start restoration process
                flash('Starting database restoration...', 'info')
                
                # Clear existing data first
                try:
                    db.session.execute(text('DELETE FROM sale_items'))
                    db.session.execute(text('DELETE FROM sale_transactions'))
                    db.session.execute(text('DELETE FROM medications'))
                    db.session.execute(text('DELETE FROM customers'))
                    db.session.execute(text('DELETE FROM users'))
                    db.session.commit()
                except Exception as e:
                    db.session.rollback()
                    flash(f'Error clearing existing data: {str(e)}', 'danger')
                    return redirect(url_for('admin_database'))
                
                # Restore users
                users_restored = 0
                for user_data in backup_data['users']:
                    try:
                        user = User(
                            username=user_data['username'],
                            email=user_data['email'],
                            password_hash=user_data['password_hash'],
                            role=user_data['role'],
                            is_active=user_data['is_active'],
                            is_approved=user_data['is_approved']
                        )
                        if 'created_at' in user_data and user_data['created_at']:
                            user.created_at = datetime.fromisoformat(user_data['created_at'])
                        db.session.add(user)
                        users_restored += 1
                    except Exception as e:
                        print(f"Error restoring user {user_data.get('username', 'unknown')}: {str(e)}")
                
                # Restore medications
                meds_restored = 0
                for med_data in backup_data['medications']:
                    try:
                        medication = Medication(
                            name=med_data['name'],
                            generic_name=med_data['generic_name'],
                            manufacturer=med_data['manufacturer'],
                            price=med_data['price'],
                            cost_price=med_data.get('cost_price'),
                            stock_quantity=med_data['stock_quantity'],
                            category=med_data['category'],
                            barcode=med_data['barcode'],
                            deleted=med_data['deleted']
                        )
                        if med_data['expiry_date']:
                            medication.expiry_date = datetime.fromisoformat(med_data['expiry_date']).date()
                        if 'created_at' in med_data and med_data['created_at']:
                            medication.created_at = datetime.fromisoformat(med_data['created_at'])
                        db.session.add(medication)
                        meds_restored += 1
                    except Exception as e:
                        print(f"Error restoring medication {med_data.get('name', 'unknown')}: {str(e)}")
                
                # Restore customers
                customers_restored = 0
                for customer_data in backup_data['customers']:
                    try:
                        customer = Customer(
                            name=customer_data['name'],
                            phone=customer_data['phone'],
                            email=customer_data['email'],
                            address=customer_data['address']
                        )
                        if 'created_at' in customer_data and customer_data['created_at']:
                            customer.created_at = datetime.fromisoformat(customer_data['created_at'])
                        db.session.add(customer)
                        customers_restored += 1
                    except Exception as e:
                        print(f"Error restoring customer {customer_data.get('name', 'unknown')}: {str(e)}")
                
                # Restore sale transactions
                sales_restored = 0
                for sale_data in backup_data['sale_transactions']:
                    try:
                        sale = SaleTransaction(
                            transaction_id=sale_data['transaction_id'],
                            customer_id=sale_data['customer_id'],
                            user_id=sale_data['user_id'],
                            total_amount=sale_data['total_amount'],
                            tax_amount=sale_data['tax_amount'],
                            discount_amount=sale_data['discount_amount'],
                            payment_method=sale_data['payment_method'],
                            payment_status=sale_data['payment_status'],
                            notes=sale_data['notes']
                        )
                        if 'sale_date' in sale_data and sale_data['sale_date']:
                            sale.sale_date = datetime.fromisoformat(sale_data['sale_date'])
                        db.session.add(sale)
                        sales_restored += 1
                    except Exception as e:
                        print(f"Error restoring sale {sale_data.get('transaction_id', 'unknown')}: {str(e)}")
                
                # Restore sale items
                sale_items_restored = 0
                for item_data in backup_data['sale_items']:
                    try:
                        sale_item = SaleItem(
                            sale_id=item_data['sale_id'],
                            medication_id=item_data['medication_id'],
                            quantity=item_data['quantity'],
                            unit_price=item_data['unit_price'],
                            total_price=item_data['total_price']
                        )
                        db.session.add(sale_item)
                        sale_items_restored += 1
                    except Exception as e:
                        print(f"Error restoring sale item {item_data.get('id', 'unknown')}: {str(e)}")
                
                # Commit all changes
                db.session.commit()
                
                flash(
                    f'Database restored successfully! '
                    f'Users: {users_restored}, Medications: {meds_restored}, Customers: {customers_restored}, '
                    f'Sales: {sales_restored}, Sale Items: {sale_items_restored}',
                    'success'
                )
                
            except json.JSONDecodeError:
                flash('Invalid JSON file format', 'danger')
            except Exception as e:
                db.session.rollback()
                flash(f'Error restoring database: {str(e)}', 'danger')
                print(f"Restore error: {str(e)}")
        else:
            flash('Invalid file format. Please upload a JSON backup file.', 'danger')
    
    return redirect(url_for('admin_database'))

# Add decorators to your existing routes
@app.route('/')
def index():
    if current_user.is_authenticated:
        # User is logged in - show dashboard
        stats = get_sales_summary()
        
        # Get additional stats for dashboard
        expiring_soon_count = len(get_expiring_soon_medications())
        
        # Get recent activity counts
        recent_sales_count = SaleTransaction.query.filter(
            SaleTransaction.sale_date >= datetime.now() - timedelta(days=1)
        ).count()
        
        recent_medications_count = Medication.query.filter(
            Medication.created_at >= datetime.now() - timedelta(days=7)
        ).count()
        
        total_users_count = User.query.count()
        
        # Get chart data
        chart_data = get_daily_sales_chart_data(7)
        
        return render_template('index.html', 
                             stats=stats,
                             expiring_soon_count=expiring_soon_count,
                             recent_sales_count=recent_sales_count,
                             recent_medications_count=recent_medications_count,
                             total_users_count=total_users_count,
                             chart_data=chart_data)
    else:
        # User is not logged in - base.html will show welcome page
        return render_template('index.html')

@app.route('/search')
@login_required
def search():
    search_term = request.args.get('q', '')
    results = []
    if search_term:
        results = search_medications(search_term)
    return render_template('search.html', results=results, search_term=search_term)

# Enhanced Sales Routes
@app.route('/sales', methods=['GET', 'POST'])
@login_required
def sales():
    if request.method == 'POST':
        try:
            # Log the raw request data for debugging
            print("Raw request data:", request.data)
            print("Request form:", request.form)
            
            # Check if data is JSON (from AJAX) or form data
            if request.is_json:
                data = request.get_json()
                print("JSON data received:", data)
                items = data.get('items', [])
                customer_id = data.get('customer_id')
                payment_method = data.get('payment_method', 'cash')
                discount = float(data.get('discount', 0))
                tax_rate = float(data.get('tax_rate', 0))
                notes = data.get('notes', '')
            else:
                # Fallback to form data
                items_data = request.form.get('items', '[]')
                print("Form items data:", items_data)
                items = json.loads(items_data)
                customer_id = request.form.get('customer_id')
                payment_method = request.form.get('payment_method', 'cash')
                discount = float(request.form.get('discount', 0))
                tax_rate = float(request.form.get('tax_rate', 0))
                notes = request.form.get('notes', '')
            
            print("Parsed items:", items)
            
            # Validate items
            if not items or len(items) == 0:
                error_msg = 'No items in cart. Please add medications to complete sale.'
                if request.is_json:
                    return jsonify({
                        'success': False,
                        'error': error_msg
                    }), 400
                else:
                    flash(error_msg, 'warning')
                    return redirect(url_for('sales'))
            
            # Validate each item
            for i, item in enumerate(items):
                print(f"Validating item {i}:", item)
                
                if 'medication_id' not in item:
                    error_msg = f'Item {i+1} is missing medication_id. Item data: {item}'
                    if request.is_json:
                        return jsonify({
                            'success': False,
                            'error': error_msg
                        }), 400
                    else:
                        flash(error_msg, 'danger')
                        return redirect(url_for('sales'))
                
                if 'unit_price' not in item:
                    error_msg = f'Item {i+1} is missing unit_price'
                    if request.is_json:
                        return jsonify({
                            'success': False,
                            'error': error_msg
                        }), 400
                    else:
                        flash(error_msg, 'danger')
                        return redirect(url_for('sales'))
                
                if 'quantity' not in item:
                    error_msg = f'Item {i+1} is missing quantity'
                    if request.is_json:
                        return jsonify({
                            'success': False,
                            'error': error_msg
                        }), 400
                    else:
                        flash(error_msg, 'danger')
                        return redirect(url_for('sales'))
            
            # Convert customer_id to integer or None
            if customer_id and customer_id != 'new' and customer_id != 'null' and customer_id != '':
                try:
                    customer_id = int(customer_id)
                except ValueError:
                    customer_id = None
            else:
                customer_id = None
            
            # Process the sale
            sale = process_sale_transaction(
                items=items,
                customer_id=customer_id,
                user_id=current_user.id,
                payment_method=payment_method,
                discount=discount,
                tax_rate=tax_rate,
                notes=notes
            )
            
            if request.is_json:
                return jsonify({
                    'success': True,
                    'message': f'Sale completed successfully! Transaction ID: {sale.transaction_id}',
                    'sale_id': sale.id
                })
            else:
                flash(f'Sale completed successfully! Transaction ID: {sale.transaction_id}', 'success')
                return redirect(url_for('view_receipt', sale_id=sale.id))
            
        except Exception as e:
            error_msg = f'Error processing sale: {str(e)}'
            print("Error details:", error_msg)
            import traceback
            traceback.print_exc()
            
            if request.is_json:
                return jsonify({
                    'success': False,
                    'error': error_msg
                }), 400
            else:
                flash(error_msg, 'danger')
                return redirect(url_for('sales'))
    
    medications = get_medications_with_stock()
    customers = Customer.query.order_by(Customer.name).all()
    return render_template('sales.html', medications=medications, customers=customers)

@app.route('/api/medications/search')
@login_required
def api_medications_search():
    search_term = request.args.get('q', '')
    if search_term:
        medications = search_medications(search_term)
    else:
        medications = get_medications_with_stock()
    
    results = []
    for med in medications:
        results.append({
            'id': med.id,
            'name': med.name,
            'generic_name': med.generic_name,
            'price': float(med.price),
            'stock_quantity': med.stock_quantity,
            'barcode': med.barcode
        })
    
    return jsonify(results)

@app.route('/api/customers/search')
@login_required
def api_customers_search():
    search_term = request.args.get('q', '')
    customers = search_customers(search_term) if search_term else Customer.query.order_by(Customer.name).all()
    
    results = []
    for customer in customers:
        results.append({
            'id': customer.id,
            'name': customer.name,
            'phone': customer.phone,
            'email': customer.email
        })
    
    return jsonify(results)

@app.route('/api/customers/add', methods=['POST'])
@login_required
def api_customers_add():
    try:
        data = request.get_json()
        customer = create_customer(
            name=data.get('name'),
            phone=data.get('phone'),
            email=data.get('email'),
            address=data.get('address')
        )
        
        return jsonify({
            'success': True,
            'customer': {
                'id': customer.id,
                'name': customer.name,
                'phone': customer.phone,
                'email': customer.email
            }
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 400

@app.route('/receipt/<int:sale_id>')
@login_required
def view_receipt(sale_id):
    sale = get_sale_details(sale_id)
    if not sale:
        flash('Sale not found', 'danger')
        return redirect(url_for('transactions'))
    
    return render_template('receipt.html', sale=sale)

@app.route('/receipt/print/<int:sale_id>')
@login_required
def print_receipt(sale_id):
    sale = get_sale_details(sale_id)
    if not sale:
        flash('Sale not found', 'danger')
        return redirect(url_for('transactions'))
    
    return render_template('print_receipt.html', sale=sale)

@app.route('/inventory')
@login_required
def inventory():
    filter_type = request.args.get('filter', 'all')
    today = datetime.now().date()
    
    if filter_type == 'low_stock':
        medications = get_low_stock_medications()
    elif filter_type == 'expired':
        medications = get_expired_medications()
    elif filter_type == 'expiring_soon':
        medications = get_expiring_soon_medications()
    else:
        medications = get_all_medications()
    
    return render_template('inventory.html', medications=medications, filter_type=filter_type, now=today)

@app.route('/add_medication', methods=['GET', 'POST'])
@login_required
def add_medication():
    if request.method == 'POST':
        try:
            name = request.form['name']
            generic_name = request.form.get('generic_name', '')
            manufacturer = request.form.get('manufacturer', '')
            price = float(request.form['price'])
            cost_price = float(request.form.get('cost_price', 0)) or None
            stock_quantity = int(request.form['stock_quantity'])
            expiry_date_str = request.form.get('expiry_date', '')
            category = request.form.get('category', '')
            barcode = request.form.get('barcode', '')
            
            # Convert expiry_date string to date object if provided
            expiry_date = datetime.strptime(expiry_date_str, '%Y-%m-%d').date() if expiry_date_str else None
            
            medication = Medication(
                name=name,
                generic_name=generic_name,
                manufacturer=manufacturer,
                price=price,
                cost_price=cost_price,
                stock_quantity=stock_quantity,
                expiry_date=expiry_date,
                category=category,
                barcode=barcode
            )
            
            db.session.add(medication)
            db.session.commit()
            
            flash('Medication added successfully!', 'success')
            return redirect(url_for('inventory'))
            
        except Exception as e:
            db.session.rollback()
            if 'unique constraint' in str(e).lower() or 'duplicate key' in str(e).lower():
                flash('A medication with this name or barcode already exists.', 'danger')
            else:
                flash(f'Error adding medication: {str(e)}', 'danger')
    
    return render_template('add_medication.html')

@app.route('/edit_medication/<int:id>', methods=['GET', 'POST'])
@login_required
def edit_medication(id):
    medication = get_medication_by_id(id)
    if not medication:
        flash('Medication not found', 'danger')
        return redirect(url_for('inventory'))
    
    if request.method == 'POST':
        try:
            medication.name = request.form['name']
            medication.generic_name = request.form.get('generic_name', '')
            medication.manufacturer = request.form.get('manufacturer', '')
            medication.price = float(request.form['price'])
            medication.cost_price = float(request.form.get('cost_price', 0)) or None
            medication.stock_quantity = int(request.form['stock_quantity'])
            
            expiry_date_str = request.form.get('expiry_date', '')
            medication.expiry_date = datetime.strptime(expiry_date_str, '%Y-%m-%d').date() if expiry_date_str else None
            
            medication.category = request.form.get('category', '')
            medication.barcode = request.form.get('barcode', '')
            
            db.session.commit()
            
            flash('Medication updated successfully!', 'success')
            return redirect(url_for('inventory'))
            
        except Exception as e:
            db.session.rollback()
            if 'unique constraint' in str(e).lower() or 'duplicate key' in str(e).lower():
                flash('A medication with this barcode already exists.', 'danger')
            else:
                flash(f'Error updating medication: {str(e)}', 'danger')
    
    # Convert date to string for form display
    expiry_date_str = medication.expiry_date.strftime('%Y-%m-%d') if medication.expiry_date else ''
    return render_template('edit_medication.html', medication=medication, expiry_date_str=expiry_date_str)

@app.route('/delete_medication/<int:id>')
@login_required
def delete_medication(id):
    medication = get_medication_by_id(id)
    if not medication:
        flash('Medication not found', 'danger')
        return redirect(url_for('inventory'))
    
    try:
        # Soft delete - mark as deleted instead of removing
        medication.deleted = True
        db.session.commit()
        flash('Medication deleted successfully!', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Error deleting medication: {str(e)}', 'danger')
    
    return redirect(url_for('inventory'))

@app.route('/transactions')
@login_required
def transactions():
    filter_type = request.args.get('filter', 'all')
    sales = get_filtered_sales(filter_type)
    
    # Calculate statistics
    total_revenue = 0
    avg_transaction = 0
    today_revenue = 0
    
    if sales:
        # Calculate total revenue and average transaction
        if hasattr(sales[0], 'total_amount'):  # SaleTransaction model
            total_revenue = sum(sale.total_amount for sale in sales)
        else:  # Original Sale model
            total_revenue = sum(float(sale.total_price) for sale in sales)
        
        avg_transaction = total_revenue / len(sales)
    
    # Calculate today's revenue
    today_sales = get_filtered_sales('today')
    if today_sales:
        if hasattr(today_sales[0], 'total_amount'):  # SaleTransaction model
            today_revenue = sum(sale.total_amount for sale in today_sales)
        else:  # Original Sale model
            today_revenue = sum(float(sale.total_price) for sale in today_sales)
    
    return render_template('view_transactions.html', 
                         sales=sales, 
                         filter_type=filter_type,
                         total_revenue=total_revenue,
                         avg_transaction=avg_transaction,
                         today_revenue=today_revenue)

@app.route('/transaction/<int:sale_id>')
@login_required
def view_transaction(sale_id):
    sale = get_sale_details(sale_id)
    if not sale:
        flash('Transaction not found', 'danger')
        return redirect(url_for('transactions'))
    
    return render_template('view_transaction.html', sale=sale)

@app.route('/customers')
@login_required
def customers():
    search_term = request.args.get('q', '')
    if search_term:
        customers = search_customers(search_term)
    else:
        customers = Customer.query.order_by(Customer.name).all()
    
    return render_template('customers.html', customers=customers, search_term=search_term)

@app.route('/add_customer', methods=['GET', 'POST'])
@login_required
def add_customer():
    if request.method == 'POST':
        try:
            name = request.form['name']
            phone = request.form.get('phone', '')
            email = request.form.get('email', '')
            address = request.form.get('address', '')
            
            customer = Customer(name=name, phone=phone, email=email, address=address)
            db.session.add(customer)
            db.session.commit()
            
            flash('Customer added successfully!', 'success')
            return redirect(url_for('customers'))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Error adding customer: {str(e)}', 'danger')
    
    return render_template('add_customer.html')

@app.route('/reports')
@login_required
def reports():
    return render_template('reports.html')

@app.route('/reports/sales')
@login_required
def sales_reports():
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    
    if start_date and end_date:
        try:
            start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
            end_date = datetime.strptime(end_date, '%Y-%m-%d').date()
            sales = get_sales_report(start_date, end_date)
        except ValueError:
            flash('Invalid date format', 'danger')
            sales = []
    else:
        # Default to current month
        current_month = datetime.now().strftime('%Y-%m')
        sales = get_sales_report()
    
    # Calculate totals
    total_sales = sum(sale.total_amount for sale in sales)
    total_transactions = len(sales)
    
    return render_template('sales_reports.html', 
                         sales=sales, 
                         total_sales=total_sales, 
                         total_transactions=total_transactions,
                         start_date=start_date,
                         end_date=end_date)

@app.route('/reports/export/sales')
@login_required
def export_sales_report():
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    
    if start_date and end_date:
        try:
            start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
            end_date = datetime.strptime(end_date, '%Y-%m-%d').date()
            sales = get_sales_report(start_date, end_date)
        except ValueError:
            flash('Invalid date format', 'danger')
            return redirect(url_for('sales_reports'))
    else:
        sales = get_sales_report()
    
    # Create DataFrame
    data = []
    for sale in sales:
        data.append({
            'Transaction ID': sale.transaction_id,
            'Date': sale.sale_date.strftime('%Y-%m-%d %H:%M'),
            'Customer': sale.customer.name if sale.customer else 'Walk-in',
            'Total Amount': float(sale.total_amount),
            'Tax': float(sale.tax_amount),
            'Discount': float(sale.discount_amount),
            'Payment Method': sale.payment_method,
            'Cashier': sale.user.username
        })
    
    df = pd.DataFrame(data)
    
    # Create Excel file in memory
    output = BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, sheet_name='Sales Report', index=False)
    
    output.seek(0)
    
    filename = f'sales_report_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
    return send_file(output, as_attachment=True, download_name=filename)

@app.route('/import_medications', methods=['GET', 'POST'])
@login_required
def import_medications():
    if request.method == 'POST':
        if 'file' not in request.files:
            flash('No file selected', 'danger')
            return redirect(url_for('import_medications'))
        
        file = request.files['file']
        if file.filename == '':
            flash('No file selected', 'danger')
            return redirect(url_for('import_medications'))
        
        if file and (file.filename.endswith('.xlsx') or file.filename.endswith('.xls')):
            try:
                df = pd.read_excel(file)
                success_count = 0
                error_messages = []
                
                for index, row in df.iterrows():
                    try:
                        # Extract data from the row, handling missing values
                        name = row.get('name', '')
                        if not name:
                            error_messages.append(f"Row {index+1}: Missing name")
                            continue
                        
                        generic_name = row.get('generic_name', '')
                        manufacturer = row.get('manufacturer', '')
                        
                        # Handle price conversion
                        price_str = str(row.get('price', 0)).strip()
                        price = float(price_str) if price_str else 0.0
                        
                        if price <= 0:
                            error_messages.append(f"Row {index+1}: Invalid price")
                            continue
                        
                        # Handle cost price conversion
                        cost_price_str = str(row.get('cost_price', '')).strip()
                        cost_price = float(cost_price_str) if cost_price_str else None
                        
                        # Handle stock quantity conversion
                        stock_str = str(row.get('stock_quantity', 0)).strip()
                        stock_quantity = int(stock_str) if stock_str else 0
                        
                        # Handle expiry date
                        expiry_date = row.get('expiry_date', '')
                        if pd.notna(expiry_date) and isinstance(expiry_date, datetime):
                            expiry_date = expiry_date.date()
                        elif pd.isna(expiry_date):
                            expiry_date = None
                        elif isinstance(expiry_date, str):
                            # Try to parse string date
                            try:
                                expiry_date = datetime.strptime(expiry_date, '%Y-%m-%d').date()
                            except ValueError:
                                # If parsing fails, keep as None
                                expiry_date = None
                        
                        category = row.get('category', '')
                        
                        # Handle barcode - ensure it's always treated as a string
                        barcode = row.get('barcode', '')
                        if pd.notna(barcode):
                            barcode = str(barcode).strip()
                        else:
                            barcode = None
                        
                        # Check if medication already exists
                        existing = Medication.query.filter(
                            (Medication.name == name) | 
                            (Medication.barcode.isnot(None) & (Medication.barcode == barcode))
                        ).first()
                        
                        if existing:
                            error_messages.append(f"Row {index+1}: Medication already exists")
                            continue
                        
                        # Add medication to database
                        medication = Medication(
                            name=name,
                            generic_name=generic_name,
                            manufacturer=manufacturer,
                            price=price,
                            cost_price=cost_price,
                            stock_quantity=stock_quantity,
                            expiry_date=expiry_date,
                            category=category,
                            barcode=barcode
                        )
                        
                        db.session.add(medication)
                        success_count += 1
                        
                    except Exception as e:
                        error_messages.append(f"Row {index+1}: {str(e)}")
                        continue
                
                db.session.commit()
                
                if error_messages:
                    flash_message = f"Imported {success_count} medications with {len(error_messages)} errors. First error: {error_messages[0]}"
                    if len(error_messages) > 1:
                        flash_message += f" (and {len(error_messages)-1} more)"
                    flash(flash_message, 'warning')
                else:
                    flash(f"Successfully imported {success_count} medications", 'success')
                
                return redirect(url_for('inventory'))
                
            except Exception as e:
                db.session.rollback()
                flash(f"Failed to read file: {str(e)}", 'danger')
        
        else:
            flash('Invalid file format. Please upload an Excel file.', 'danger')
    
    return render_template('import_medications.html')

@app.route('/generate_sample_excel')
@login_required
def generate_sample_excel():
    # Create sample data
    sample_data = {
        'name': ['Aspirin', 'Paracetamol', 'Ibuprofen'],
        'generic_name': ['Acetylsalicylic acid', 'Acetaminophen', 'Ibuprofen'],
        'manufacturer': ['Bayer', 'GSK', 'Advil'],
        'price': [5.99, 4.50, 6.25],
        'cost_price': [3.50, 2.80, 4.00],
        'stock_quantity': [100, 50, 75],
        'expiry_date': ['2024-12-31', '2025-06-30', '2024-10-15'],
        'category': ['Pain Relief', 'Pain Relief', 'Pain Relief'],
        'barcode': ['1234567890123', '2345678901234', '3456789012345']
    }
    
    # Create DataFrame
    df = pd.DataFrame(sample_data)
    
    # Save to BytesIO buffer
    buffer = BytesIO()
    df.to_excel(buffer, index=False)
    buffer.seek(0)
    
    return send_file(
        buffer,
        as_attachment=True,
        download_name='sample_medications.xlsx',
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )

# API endpoints for AJAX requests
@app.route('/api/medications')
def api_medications():
    search_term = request.args.get('q', '')
    if search_term:
        medications = search_medications(search_term)
    else:
        medications = get_all_medications()
    
    # Convert to list of dictionaries
    medications_list = []
    for med in medications:
        med_dict = {
            'id': med.id,
            'name': med.name,
            'generic_name': med.generic_name,
            'manufacturer': med.manufacturer,
            'price': float(med.price),
            'cost_price': float(med.cost_price) if med.cost_price else None,
            'stock_quantity': med.stock_quantity,
            'expiry_date': med.expiry_date.isoformat() if med.expiry_date else None,
            'category': med.category,
            'barcode': med.barcode,
            'created_at': med.created_at.isoformat() if med.created_at else None
        }
        medications_list.append(med_dict)
    
    return jsonify(medications_list)

@app.route('/api/sales_summary')
def api_sales_summary():
    stats = get_sales_summary()
    return jsonify(stats)

@app.route('/api/sales/chart')
@login_required
def api_sales_chart():
    days = int(request.args.get('days', 30))
    chart_data = get_daily_sales_chart_data(days)
    return jsonify(chart_data)

@app.route('/delete_entire_database', methods=['GET', 'POST'])
@login_required
@admin_required
def delete_entire_database():
    """
    DANGER: This will delete ALL data from the entire database.
    Use with extreme caution - this operation cannot be undone!
    """
    
    if request.method == 'GET':
        # Show confirmation page
        return render_template('confirm_delete_db.html')
    
    elif request.method == 'POST':
        # Check for confirmation
        confirmation = request.form.get('confirmation', '').lower().strip()
        if confirmation != 'delete everything':
            flash('Confirmation phrase incorrect. Operation cancelled.', 'warning')
            return redirect(url_for('index'))
        
        try:
            # Delete data from tables in correct order to handle foreign keys
            tables_to_delete = ['sale_items', 'sale_transactions', 'medications', 'customers', 'users']
            
            for table_name in tables_to_delete:
                try:
                    db.session.execute(text(f'DELETE FROM {table_name}'))
                    print(f"Deleted all data from {table_name}")
                except Exception as e:
                    print(f"Error deleting from {table_name}: {str(e)}")
                    # Continue with other tables even if one fails
                    continue
            
            db.session.commit()
            flash('Entire database has been deleted successfully!', 'success')
            
        except Exception as e:
            db.session.rollback()
            flash(f'Error deleting database: {str(e)}', 'danger')
            print(f"Database deletion error: {str(e)}")
        
        return redirect(url_for('index'))

@app.route('/debug/cart', methods=['POST'])
@login_required
def debug_cart():
    """Debug endpoint to check what's being sent from the frontend"""
    try:
        if request.is_json:
            data = request.get_json()
            return jsonify({
                'received': True,
                'data': data,
                'items_count': len(data.get('items', [])),
                'customer_id': data.get('customer_id'),
                'payment_method': data.get('payment_method')
            })
        else:
            return jsonify({
                'received': False,
                'error': 'No JSON data received'
            }), 400
    except Exception as e:
        return jsonify({
            'error': str(e)
        }), 500

@app.route('/debug/medications')
@login_required
def debug_medications():
    """Debug endpoint to check medication data"""
    medications = Medication.query.filter_by(deleted=False).all()
    result = []
    for med in medications:
        result.append({
            'id': med.id,
            'name': med.name,
            'price': float(med.price),
            'stock': med.stock_quantity
        })
    return jsonify(result)

# This is needed for Vercel
if __name__ == '__main__':
    app.run(debug=True)
else:
    # This is for Vercel deployment
    from flask import Flask
    application = app