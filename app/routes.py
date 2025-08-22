from flask import Blueprint, render_template, redirect, url_for, flash, request, send_file
from flask_login import login_user, logout_user, login_required, current_user
from app.models import *
from app.forms import *
from app import db
from werkzeug.security import check_password_hash
from io import BytesIO
import pandas as pd
import matplotlib.pyplot as plt
import base64

main = Blueprint('main', __name__)

# Helper functions
def log_action(user_id, action):
    db.session.add(AuditLog(user_id=user_id, action=action))
    db.session.commit()

def create_notification(user_id, message):
    db.session.add(Notification(user_id=user_id, message=message))
    db.session.commit()

def create_next_approval(request_id, current_role_name):
    workflow = ['Manager', 'Practice Leader', 'L&D Executive', 'HR Practice Leader']
    try:
        next_index = workflow.index(current_role_name) + 1
        next_role_name = workflow[next_index]
        next_role = Role.query.filter_by(name=next_role_name).first()
        approval = Approval(request_id=request_id, role_id=next_role.id, status='Pending')
        db.session.add(approval)
        db.session.commit()
        return approval
    except IndexError:
        training_request = TrainingRequest.query.get(request_id)
        training_request.status = 'Approved'
        db.session.commit()
        return None

# Routes
@main.route('/')
def index():
    return redirect(url_for('main.login'))

@main.route('/login', methods=['GET','POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('main.dashboard'))
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()
        if user and check_password_hash(user.password, form.password.data):
            login_user(user)
            return redirect(url_for('main.dashboard'))
        flash('Invalid email or password','danger')
    return render_template('login.html', form=form)

@main.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Logged out','info')
    return redirect(url_for('main.login'))

@main.route('/dashboard')
@login_required
def dashboard():
    role_name = current_user.role.name
    pending_approvals = Approval.query.filter_by(role_id=current_user.role.id, status='Pending').all()
    notifications = Notification.query.filter_by(user_id=current_user.id, is_read=False).all()
    total_requests = TrainingRequest.query.count()
    approved_requests = TrainingRequest.query.filter_by(status='Approved').count()
    rejected_requests = TrainingRequest.query.filter_by(status='Rejected').count()
    scheduled_requests = TrainingRequest.query.filter_by(status='Scheduled').count()
    return render_template('dashboard.html', role=role_name,
                           pending_approvals=pending_approvals,
                           notifications=notifications,
                           total_requests=total_requests,
                           approved_requests=approved_requests,
                           rejected_requests=rejected_requests,
                           scheduled_requests=scheduled_requests)

# New Training Request
@main.route('/request/new', methods=['GET','POST'])
@login_required
def new_request():
    form = TrainingRequestForm()
    if form.validate_on_submit():
        training_request = TrainingRequest(title=form.title.data,
                                           description=form.description.data,
                                           participants=form.participants.data,
                                           created_by=current_user.id)
        db.session.add(training_request)
        db.session.commit()
        manager_role = Role.query.filter_by(name='Manager').first()
        approval = Approval(request_id=training_request.id, role_id=manager_role.id, status='Pending')
        db.session.add(approval)
        db.session.commit()
        flash('Training request submitted successfully!','success')
        return redirect(url_for('main.dashboard'))
    return render_template('request_form.html', form=form)

# Approve / Reject
@main.route('/request/<int:request_id>/approve', methods=['POST'])
@login_required
def approve_request(request_id):
    approval = Approval.query.filter_by(request_id=request_id, role_id=current_user.role.id, status='Pending').first()
    if approval:
        approval.status = 'Approved'
        approval.approver_id = current_user.id
        db.session.commit()
        log_action(current_user.id, f"Approved request ID {request_id}")
        next_approval = create_next_approval(request_id, current_user.role.name)
        if next_approval:
            create_notification(next_approval.role_id, f"Request ID {request_id} pending your approval")
        flash('Request approved!','success')
    else:
        flash('No pending approval found.','warning')
    return redirect(url_for('main.dashboard'))

@main.route('/request/<int:request_id>/reject', methods=['POST'])
@login_required
def reject_request(request_id):
    approval = Approval.query.filter_by(request_id=request_id, role_id=current_user.role.id, status='Pending').first()
    if approval:
        approval.status = 'Rejected'
        approval.approver_id = current_user.id
        db.session.commit()
        training_request = TrainingRequest.query.get(request_id)
        training_request.status = 'Rejected'
        db.session.commit()
        log_action(current_user.id, f"Rejected request ID {request_id}")
        create_notification(training_request.created_by, f"Your training request ID {request_id} was rejected")
        flash('Request rejected!','danger')
    else:
        flash('No pending approval found.','warning')
    return redirect(url_for('main.dashboard'))

# HR Budget Approval
@main.route('/request/<int:request_id>/budget', methods=['GET','POST'])
@login_required
def budget_approval(request_id):
    if current_user.role.name != 'HR Practice Leader':
        flash('Access denied','danger')
        return redirect(url_for('main.dashboard'))
    training_request = TrainingRequest.query.get_or_404(request_id)
    form = BudgetApprovalForm(cost=training_request.cost)
    if form.validate_on_submit():
        training_request.cost = form.cost.data
        training_request.budget_approved = form.approve_budget.data
        training_request.status = 'Approved' if form.approve_budget.data else 'Rejected'
        db.session.commit()
        log_action(current_user.id, f"HR {'approved' if form.approve_budget.data else 'rejected'} budget for request ID {request_id}")
        create_notification(training_request.created_by, f"HR {'approved' if form.approve_budget.data else 'rejected'} budget for your request")
        flash('Budget processed successfully!','success')
        return redirect(url_for('main.dashboard'))
    return render_template('budget_approval.html', form=form, request=training_request)

# Schedule Training
@main.route('/request/<int:request_id>/schedule', methods=['GET','POST'])
@login_required
def schedule_training(request_id):
    if current_user.role.name != 'L&D Executive':
        flash('Access denied','danger')
        return redirect(url_for('main.dashboard'))
    training_request = TrainingRequest.query.get_or_404(request_id)
    form = ScheduleForm()
    if form.validate_on_submit():
        schedule = TrainingSchedule(request_id=request_id,
                                    trainer_name=form.trainer_name.data,
                                    scheduled_date=form.scheduled_date.data,
                                    scheduled_time=form.scheduled_time.data,
                                    location=form.location.data)
        training_request.status = 'Scheduled'
        db.session.add(schedule)
        db.session.commit()
        log_action(current_user.id, f"Scheduled training ID {request_id}")
        create_notification(training_request.created_by, f"Your training request '{training_request.title}' has been scheduled")
        flash('Training scheduled!','success')
        return redirect(url_for('main.dashboard'))
    return render_template('schedule_training.html', form=form, request=training_request)

# Export Excel
@main.route('/export/training_requests')
@login_required
def export_training_requests():
    if current_user.role.name not in ['L&D Executive','HR Practice Leader']:
        flash('Access denied','danger')
        return redirect(url_for('main.dashboard'))
    requests = TrainingRequest.query.all()
    data = [{'ID': r.id,'Title': r.title,'Description': r.description,
             'Participants': r.participants,'Cost': r.cost,
             'Budget Approved': r.budget_approved,'Status': r.status,
             'Created By': r.created_by,'Created At': r.created_at} for r in requests]
    df = pd.DataFrame(data)
    output = BytesIO()
    df.to_excel(output,index=False, engine='openpyxl')
    output.seek(0)
    return send_file(output, attachment_filename="training_requests.xlsx", as_attachment=True)

# Analytics Chart
@main.route('/dashboard/charts')
@login_required
def dashboard_charts():
    statuses = ['Pending','Approved','Rejected','Scheduled']
    counts = [TrainingRequest.query.filter_by(status=s).count() for s in statuses]
    fig, ax = plt.subplots()
    ax.pie(counts, labels=statuses, autopct='%1.1f%%', startangle=90)
    ax.set_title("Training Request Status Distribution")
    img = BytesIO()
    plt.savefig(img, format='png')
    img.seek(0)
    chart_url = base64.b64encode(img.getvalue()).decode()
    return render_template('charts.html', chart_url=chart_url)
