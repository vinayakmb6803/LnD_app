from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SubmitField, TextAreaField, BooleanField, FloatField, DateField, TimeField
from wtforms.validators import DataRequired, Email, Length

class LoginForm(FlaskForm):
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired(), Length(min=6)])
    submit = SubmitField('Login')

class TrainingRequestForm(FlaskForm):
    title = StringField('Training Title', validators=[DataRequired()])
    description = TextAreaField('Training Description', validators=[DataRequired()])
    participants = StringField('Participants (comma-separated)', validators=[DataRequired()])
    submit = SubmitField('Submit Request')

class BudgetApprovalForm(FlaskForm):
    cost = FloatField('Training Cost', validators=[DataRequired()])
    approve_budget = BooleanField('Approve Budget')
    submit = SubmitField('Submit Budget Approval')

class ScheduleForm(FlaskForm):
    trainer_name = StringField('Trainer Name', validators=[DataRequired()])
    scheduled_date = DateField('Scheduled Date', validators=[DataRequired()])
    scheduled_time = TimeField('Scheduled Time', validators=[DataRequired()])
    location = StringField('Location')
    submit = SubmitField('Schedule Training')
