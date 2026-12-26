import calendar
from django.shortcuts import render,get_object_or_404,redirect
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth import logout
from django.urls import reverse
from .models import Property,Rooms,Tenant,TenentProfileVerify,Payment,FinancialBreakdown,\
    FinancialOtherModel,PropertyImage,PropertyDocument,TenantDocument,Expenses,Deposit,Discount,DuesWriteOff,EmailSettings,Country,LandlordProfile,LandloadDoucment
from .forms import PropertyForm,PropertyReadOnlyForm,RoomsForm,TenantForm,TenantReadOnlyForm,TenantInviteForm,PaymentForm,\
    PaymentReadOnlyForm,FinancialBreakdownform,MultiImageForm,FinancialBreakdownReadOnlyform,MultiImageReadOnlyForm,ExpensesForm,\
    ExpensesReadOnlyForm,DepositForm,DepositReadOnlyForm,DiscountForm,TenantStep1Form,EmailSettingsForm,LandlordProfileForm,IdProffForm
from .forms import ManagerTenantForm, ManagerTenantDocumentsForm
from users.forms import UserProfileForm
from django.db.models import Q
from django.contrib import messages
from django.core.mail import send_mail
from django.views.decorators.csrf import csrf_exempt
from babel.numbers import get_currency_symbol

from django.http import JsonResponse, FileResponse, Http404
from django.db import transaction
import mimetypes
from django.contrib.auth.decorators import login_required
from users.models import CustomUser
from users.email import tenant_invitation_email
from django.contrib.sites.shortcuts import get_current_site
from django.utils.crypto import get_random_string
from django.utils.safestring import mark_safe
from users.forms import SetLocationForm
from django.core.serializers.json import DjangoJSONEncoder
import json
import calendar
import pytz
from django.utils.timezone import now, localdate
from django.utils.dateparse import parse_date
import datetime
from django.db.models.functions import ExtractMonth
from django.db.models import Sum

def get_symbol(currency_code):
    try:
        return get_currency_symbol(currency_code, locale='en')
    except:
        return '' 

def tenant_rent_cycle_start(tenant, on_date, cadence='Monthly'):
    anchor = tenant.move_in_date or on_date
    step_days = {'Daily': 1, 'Weekly': 7, 'Bi-Weekly': 14, 'Monthly': 30}.get(cadence, 30)
    elapsed_days = max((on_date - anchor).days, 0)
    return anchor + datetime.timedelta(days=(elapsed_days // step_days) * step_days)

def tenant_due_summary(tenant, as_of):
    if not tenant.rent or tenant.rent <= 0 or (tenant.move_in_date and tenant.move_in_date > as_of):
        return {'balance': 0, 'oldest_due': None, 'cycles_due': 0, 'due_cycle_starts': []}
    tenant_name = (f'{tenant.user.first_name} {tenant.user.last_name}'.strip() or tenant.user.email) if tenant.user else ''
    payments = list(Payment.objects.filter(
        landload=tenant.landload, property=tenant.property, tenant_name__iexact=tenant_name, is_active=True,
        paid_date__lte=as_of,
    ))
    cadence_map = {'Weekly Rent': 'Weekly', 'Bi-Weekly Rent': 'Bi-Weekly', 'Monthly Rent': 'Monthly', 'Daily Rent': 'Daily'}
    tenant_cadence = tenant.rent_due_day if tenant.rent_due_day in ('Weekly', 'Bi-Weekly', 'Monthly', 'Daily') else None
    cadence = tenant_cadence
    if not cadence:
        rent_cycles = [payment for payment in payments if payment.payment_type == 'Rent Due' and payment.m_for in cadence_map]
        cadence = cadence_map[max(rent_cycles, key=lambda payment: (payment.paid_date, payment.paid_time or datetime.time.min, payment.id)).m_for] if rent_cycles else None
    if not cadence:
        try:
            cadence = 'Weekly' if tenant.property.financials.collect_rent == 'Weekly' else 'Monthly'
        except (FinancialBreakdown.DoesNotExist, AttributeError):
            cadence = 'Monthly'
    discounts = list(Discount.objects.filter(
        landload=tenant.landload, tenant=tenant, is_active=True,
    ))
    anchor = tenant.move_in_date or as_of
    step_days = {'Daily': 1, 'Weekly': 7, 'Bi-Weekly': 14, 'Monthly': 30}[cadence]

    def cycle_amount(cycle_start):
        cycle_end = cycle_start + datetime.timedelta(days=step_days)
        discount_amount = 0
        for discount in discounts:
            if discount.discount_type == 'Recurring' and discount.start_date and discount.end_date and discount.start_date < cycle_end and discount.end_date >= cycle_start:
                discount_amount += float(discount.amount)
            elif discount.discount_type == 'One time' and cycle_start <= discount.date < cycle_end:
                discount_amount += float(discount.amount)
        return max(float(tenant.rent) - discount_amount, 0)

    paid_by_cycle = {}
    for payment in sorted(payments, key=lambda item: (item.paid_date, item.paid_time or datetime.time.min, item.id)):
        if payment.payment_type in ('Rent Due', 'Rent') and payment.period_starts:
            starts = sorted({parse_date(value) for value in payment.period_starts if isinstance(value, str) and parse_date(value)})
            remaining_payment = float(payment.amount)
            for start in starts:
                capacity = max(cycle_amount(start) - paid_by_cycle.get(start, 0), 0)
                applied = min(remaining_payment, capacity)
                if applied > 0:
                    paid_by_cycle[start] = paid_by_cycle.get(start, 0) + applied
                    remaining_payment -= applied
                if remaining_payment <= 0.009:
                    break
        elif payment.payment_type in ('Rent Due', 'Rent') and payment.period_start:
            paid_by_cycle[payment.period_start] = paid_by_cycle.get(payment.period_start, 0) + payment.amount
        elif payment.m_for == 'Rent WS':
            legacy_cycle = tenant_rent_cycle_start(tenant, payment.paid_date, cadence)
            paid_by_cycle[legacy_cycle] = paid_by_cycle.get(legacy_cycle, 0) + payment.amount

    balance = 0
    oldest_due = None
    cycles_due = 0
    due_cycle_starts = []
    index = 0
    while index < 10000:
        cycle_start = anchor + datetime.timedelta(days=index * step_days)
        due_date = cycle_start + datetime.timedelta(days=step_days)
        if due_date > as_of:
            break
        cycle_due = cycle_amount(cycle_start)
        remaining = max(cycle_due - paid_by_cycle.get(cycle_start, 0), 0)
        balance += remaining
        if remaining > 0.009:
            cycles_due += 1
            due_cycle_starts.append(cycle_start)
            if oldest_due is None:
                oldest_due = due_date
        index += 1
    written_off = DuesWriteOff.objects.filter(
        landload=tenant.landload, tenant=tenant, is_active=True, date__lte=as_of,
    ).aggregate(total=Sum('amount'))['total'] or 0
    balance = round(max(balance - float(written_off), 0), 2)
    return {
        'balance': balance,
        'oldest_due': oldest_due if balance > 0.009 else None,
        'cycles_due': cycles_due if balance > 0.009 else 0,
        'due_cycle_starts': [cycle.isoformat() for cycle in due_cycle_starts] if balance > 0.009 else [],
    }


def tenant_due_balance(tenant, as_of):
    return tenant_due_summary(tenant, as_of)['balance']
    
def property_earning_report(request,year,pro_id):
    property_obj = get_object_or_404(Property, id=pro_id, landload=request.user)
    monthly_income = [0.0] * 12
    monthly_expense = [0.0] * 12
    income_rows = Payment.objects.filter(
        landload=request.user, property=property_obj, is_active=True, paid_date__year=year,
    ).annotate(month=ExtractMonth('paid_date')).values('month').annotate(total=Sum('amount'))
    expense_rows = Expenses.objects.filter(
        landload=request.user, property=property_obj, is_active=True, paid_date__year=year,
    ).annotate(month=ExtractMonth('paid_date')).values('month').annotate(total=Sum('amount'))
    for row in income_rows:
        monthly_income[row['month'] - 1] = float(row['total'] or 0)
    for row in expense_rows:
        monthly_expense[row['month'] - 1] = float(row['total'] or 0)

    monthly_loss = [max(monthly_expense[index] - monthly_income[index], 0) for index in range(12)]
    monthly_discount = [0.0] * 12
    for month_index in range(12):
        month_start = datetime.date(int(year), month_index + 1, 1)
        month_end = datetime.date(int(year), month_index + 1, calendar.monthrange(int(year), month_index + 1)[1])
        monthly_discount[month_index] = float(Discount.objects.filter(
            landload=request.user, property=property_obj, is_active=True,
        ).filter(
            Q(discount_type='One time', date__range=(month_start, month_end)) |
            Q(discount_type='Recurring', start_date__lte=month_end, end_date__gte=month_start)
        ).aggregate(total=Sum('amount'))['total'] or 0)
    monthly_profit = [
        monthly_income[index] - monthly_expense[index] - monthly_discount[index] - monthly_loss[index]
        for index in range(12)
    ]
    return JsonResponse({
        'data': [{'id': 1, 'chart_data': monthly_profit}],
        'earning': [{'id': 1, 'chart_data': monthly_income}],
        'expenses': [{'id': 1, 'chart_data': [-amount for amount in monthly_expense]}],
        'profit': [{'id': 1, 'chart_data': monthly_profit}],
        'loss': [{'id': 1, 'chart_data': monthly_loss}],
    })

def earning_report(request,year):
    monthly_income = [0.0] * 12
    monthly_expense = [0.0] * 12
    income_by_property_month = {}
    expense_by_property_month = {}
    payment_rows = Payment.objects.filter(
        landload=request.user, is_active=True, paid_date__year=year,
    ).annotate(month=ExtractMonth('paid_date')).values('property_id', 'month').annotate(total=Sum('amount'))
    expense_rows = Expenses.objects.filter(
        landload=request.user, is_active=True, paid_date__year=year,
    ).annotate(month=ExtractMonth('paid_date')).values('property_id', 'month').annotate(total=Sum('amount'))
    for row in payment_rows:
        month_index = row['month'] - 1
        amount = float(row['total'] or 0)
        monthly_income[month_index] += amount
        income_by_property_month[(row['property_id'], month_index)] = amount
    for row in expense_rows:
        month_index = row['month'] - 1
        amount = float(row['total'] or 0)
        monthly_expense[month_index] += amount
        expense_by_property_month[(row['property_id'], month_index)] = amount

    monthly_loss = [0.0] * 12
    for property_id, month_index in set(income_by_property_month) | set(expense_by_property_month):
        monthly_loss[month_index] += max(
            expense_by_property_month.get((property_id, month_index), 0)
            - income_by_property_month.get((property_id, month_index), 0), 0,
        )

    monthly_discount = [0.0] * 12
    for month_index in range(12):
        month_start = datetime.date(int(year), month_index + 1, 1)
        month_end = datetime.date(int(year), month_index + 1, calendar.monthrange(int(year), month_index + 1)[1])
        monthly_discount[month_index] = float(Discount.objects.filter(
            landload=request.user, is_active=True,
        ).filter(
            Q(discount_type='One time', date__range=(month_start, month_end)) |
            Q(discount_type='Recurring', start_date__lte=month_end, end_date__gte=month_start)
        ).aggregate(total=Sum('amount'))['total'] or 0)

    monthly_profit = [
        monthly_income[index] - monthly_expense[index] - monthly_discount[index] - monthly_loss[index]
        for index in range(12)
    ]
    return JsonResponse({
        'data': [{'id': 1, 'chart_data': monthly_profit}],
        'earning': [{'id': 1, 'chart_data': monthly_income}],
        'expenses': [{'id': 1, 'chart_data': [-amount for amount in monthly_expense]}],
        'profit': [{'id': 1, 'chart_data': monthly_profit}],
        'loss': [{'id': 1, 'chart_data': monthly_loss}],
    })

def monthly_profit_comparison_by_property(request):
    today = now().date()

    # Current month range
    this_month_start = today.replace(day=1)
    this_month_end = today

    # Last month range
    first_day_this_month = today.replace(day=1)
    last_month_end = first_day_this_month - datetime.timedelta(days=1)
    last_month_start = last_month_end.replace(day=1)

    properties_data = []
    properties_data_loss=[]

    # Get all properties for this landlord
    finance_property_ids = set(
        Payment.objects.filter(landload=request.user, is_active=True)
        .values_list('property_id', flat=True).distinct()
    ) | set(
        Expenses.objects.filter(landload=request.user, is_active=True)
        .values_list('property_id', flat=True).distinct()
    )
    properties = Property.objects.filter(landload=request.user, id__in=finance_property_ids)
    # print('properties',properties)
    for prop_id in properties:
        # This month totals
        this_month_payments = Payment.objects.filter(
            property_id=prop_id,
            landload=request.user,
            is_active=True,
            paid_date__range=[this_month_start, this_month_end]
        ).aggregate(total=Sum('amount'))['total'] or 0

        this_month_expenses = Expenses.objects.filter(
            property_id=prop_id,
            landload=request.user,
            is_active=True,
            paid_date__range=[this_month_start, this_month_end]
        ).aggregate(total=Sum('amount'))['total'] or 0

        this_month_profit = this_month_payments - this_month_expenses

        # Last month totals
        last_month_payments = Payment.objects.filter(
            property_id=prop_id,
            landload=request.user,
            is_active=True,
            paid_date__range=[last_month_start, last_month_end]
        ).aggregate(total=Sum('amount'))['total'] or 0

        last_month_expenses = Expenses.objects.filter(
            property_id=prop_id,
            landload=request.user,
            is_active=True,
            paid_date__range=[last_month_start, last_month_end]
        ).aggregate(total=Sum('amount'))['total'] or 0

        last_month_profit = last_month_payments - last_month_expenses
        # print('last_month_profit',last_month_profit)
        # Calculate percentage change
        change = None
        status = 'no-data'
        if last_month_profit > 0:
            raw = (this_month_profit - last_month_profit) / last_month_profit * 100
            change = round(raw, 2)
            if change > 0:
                status = 'increase'
            elif change < 0:
                status = 'decrease'
            else:
                status = 'no-change'
            properties_data.append({
            'property_name': prop_id.property_name,
            'last_month_profit': last_month_profit,
            'this_month_profit': this_month_profit,
            'percent_change': change,
            'change_status': status,
            })

        elif last_month_profit < 0:
            if this_month_profit < 0:
                # Both months losses → compare as % improvement in loss
                raw = (this_month_profit - last_month_profit) / abs(last_month_profit) * 100
                # print('loss ma ',raw)
                change = round(raw, 2)
                status = 'loss-change'
            elif this_month_profit >= 0:
                raw = (this_month_profit - last_month_profit) / abs(last_month_profit) * 100
                # print('loss ma ',raw)
                change = round(raw, 2)
                status = 'loss-to-profit'
            
            properties_data_loss.append({
            'property_name': prop_id.property_name,
            # 'property_name':prop_name,
            'last_month_profit': last_month_profit,
            'this_month_profit': this_month_profit,
            'percent_change': change,
            'change_status': status,
            })

        else:  # last_month_profit == 0
            if this_month_profit != 0:
                status = 'from-zero'
            else:
                status = 'no-change'

        
    return properties_data,properties_data_loss


def property_monthly_totals(landlord, month, year):
    start_date = datetime.date(year, month, 1)
    end_date = datetime.date(year, month, calendar.monthrange(year, month)[1])
    properties = Property.objects.filter(landload=landlord, is_active=True).order_by('property_name')
    income_by_property = dict(
        Payment.objects.filter(
            landload=landlord, is_active=True, paid_date__range=(start_date, end_date),
        ).values('property_id').annotate(total=Sum('amount')).values_list('property_id', 'total')
    )
    expense_by_property = dict(
        Expenses.objects.filter(
            landload=landlord, is_active=True, paid_date__range=(start_date, end_date),
        ).values('property_id').annotate(total=Sum('amount')).values_list('property_id', 'total')
    )
    performance = []
    for property_obj in properties:
        income = float(income_by_property.get(property_obj.id) or 0)
        expense = float(expense_by_property.get(property_obj.id) or 0)
        performance.append({
            'name': property_obj.property_name,
            'profit': income - expense,
            'loss': max(expense - income, 0),
        })
    profit_rows = sorted(
        (row for row in performance if row['profit'] > 0),
        key=lambda row: row['profit'], reverse=True,
    )[:10]
    highest_losses = sorted(
        (row for row in performance if row['loss'] > 0),
        key=lambda row: row['loss'], reverse=True,
    )[:10]
    loss_rows = sorted(highest_losses, key=lambda row: row['loss'])
    return profit_rows, loss_rows
# Create your views here.
@login_required(login_url='/')
def user_profile(request):
    active_tab = 'security' if request.GET.get('tab') == 'security' else 'account'
    if request.method == 'POST' and request.POST.get('action') == 'change_password':
        active_tab = 'security'
        password_form = PasswordChangeForm(request.user, request.POST)
        password_form.fields['new_password2'].label = 'Confirm password'
        profile_form = UserProfileForm(instance=request.user)
        for field_name, field in password_form.fields.items():
            field.widget.attrs.update({'class': 'form-control', 'autocomplete': 'current-password' if field_name == 'old_password' else 'new-password'})
        if password_form.is_valid():
            password_form.save()
            logout(request)
            return redirect('/')
    elif request.method == 'POST':
        active_tab = 'account'
        form = UserProfileForm(request.POST, request.FILES, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, 'Your profile details were updated.')
            return redirect('landload:user_profile')
        profile_form = form
        password_form = PasswordChangeForm(request.user)
    else:
        profile_form = UserProfileForm(instance=request.user)
        password_form = PasswordChangeForm(request.user)
    password_form.fields['new_password2'].label = 'Confirm password'
    for field_name, field in password_form.fields.items():
        field.widget.attrs.update({'class': 'form-control', 'autocomplete': 'current-password' if field_name == 'old_password' else 'new-password'})
    return render(request, 'landload/user_profile.html', {
        'form': profile_form,
        'password_form': password_form,
        'active_tab': active_tab,
        'is_profile': True,
    })


def index(request):
    data=LandlordProfile.objects.filter(landlord=request.user).first()
    today = localdate()
    try:
        selected_year = int(request.GET.get('year', today.year))
        selected_month = int(request.GET.get('month', today.month))
        if selected_month not in range(1, 13) or selected_year < 2022 or selected_year > today.year + 1:
            raise ValueError
    except (TypeError, ValueError):
        selected_month, selected_year = today.month, today.year
    def selected_card_period(month_key, year_key):
        try:
            month_value = int(request.GET.get(month_key, today.month))
            year_value = int(request.GET.get(year_key, today.year))
            if month_value not in range(1, 13) or year_value < 2022 or year_value > today.year + 1:
                raise ValueError
            return month_value, year_value
        except (TypeError, ValueError):
            return today.month, today.year

    profit_month, profit_year = selected_card_period('profit_month', 'profit_year')
    loss_month, loss_year = selected_card_period('loss_month', 'loss_year')
    profit_by_property, _ = property_monthly_totals(request.user, profit_month, profit_year)
    _, loss_by_property = property_monthly_totals(request.user, loss_month, loss_year)
    current_month_start = datetime.date(selected_year, selected_month, 1)
    current_month_end = datetime.date(
        selected_year, selected_month,
        calendar.monthrange(selected_year, selected_month)[1],
    )
    month_payments = Payment.objects.filter(
        landload=request.user, is_active=True,
        paid_date__range=(current_month_start, current_month_end),
    )
    month_expenses = Expenses.objects.filter(
        landload=request.user, is_active=True,
        paid_date__range=(current_month_start, current_month_end),
    )
    payments_by_property = dict(
        month_payments
        .values('property_id').annotate(total=Sum('amount'))
        .values_list('property_id', 'total')
    )
    expenses_by_property = dict(
        month_expenses
        .values('property_id').annotate(total=Sum('amount'))
        .values_list('property_id', 'total')
    )
    total_earnings = sum(payments_by_property.values())
    total_expenses = sum(expenses_by_property.values())
    profit = total_earnings - total_expenses
    property_ids = set(payments_by_property) | set(expenses_by_property)
    total_loss = sum(
        max(expenses_by_property.get(property_id, 0) - payments_by_property.get(property_id, 0), 0)
        for property_id in property_ids
    )
    month_discounts = Discount.objects.filter(
        landload=request.user, is_active=True,
    ).filter(
        Q(discount_type='One time', date__range=(current_month_start, current_month_end)) |
        Q(discount_type='Recurring', start_date__lte=current_month_end, end_date__gte=current_month_start)
    )
    total_discount = month_discounts.aggregate(total=Sum('amount'))['total'] or 0
    profit = total_earnings - total_expenses - float(total_discount) - total_loss
    listing=Property.objects.filter(landload=request.user)
    # Dashboard date range defaults to the full current calendar month.
    payment = month_payments.order_by('-paid_date', '-paid_time', '-id')[:10]
    expense = month_expenses.order_by('-paid_date', '-paid_time', '-id')[:10]
    dashboard_due_rows = []
    due_tenants = Tenant.objects.filter(
        landload=request.user, is_active=True, tenant_status='Active', property__is_active=True,
    ).select_related('user', 'property', 'room')
    for due_tenant in due_tenants:
        due_summary = tenant_due_summary(due_tenant, today)
        if due_summary['balance'] <= 0.009:
            continue
        tenant_name = (
            f'{due_tenant.user.first_name} {due_tenant.user.last_name}'.strip() or due_tenant.user.email
        ) if due_tenant.user else due_tenant.custom_id
        dashboard_due_rows.append({
            'name': tenant_name,
            'balance': due_summary['balance'],
            'due_since': due_summary['oldest_due'] or today,
        })
    total_dues = round(sum(row['balance'] for row in dashboard_due_rows), 2)
    due_count = len(dashboard_due_rows)
    longest_due = min(dashboard_due_rows, key=lambda row: row['due_since'], default=None)
    highest_due = max(dashboard_due_rows, key=lambda row: row['balance'], default=None)
    # print(request.user.country)
    try:
        symbol = get_symbol(data.currency)
    except:
        symbol=''
    # print('*'*100,symbol)
    is_locked=data.is_locked if data else True
    if is_locked:
        return redirect('landload:onboading')
    active_properties = Property.objects.filter(
        landload=request.user,
        is_active=True,
        property_status='Active',
    )
    multi_ownership_rooms = Rooms.objects.filter(
        property__in=active_properties.filter(rental_type='Multi Ownership')
    )
    single_ownership_properties = active_properties.filter(rental_type='Single Ownership')
    total_rooms = multi_ownership_rooms.count() + single_ownership_properties.count()
    occupied_multi_rooms = multi_ownership_rooms.filter(
        tenant__is_active=True,
        tenant__tenant_status='Active',
    ).distinct().count()
    occupied_single_properties = single_ownership_properties.filter(
        room_set__tenant__is_active=True,
        room_set__tenant__tenant_status='Active',
    ).distinct().count()
    occupied_rooms = occupied_multi_rooms + occupied_single_properties
    empty = max(total_rooms - occupied_rooms, 0)
    chart_data = {
        "values": [occupied_rooms, empty],
    }
    return render(request,'landload/index.html',{'is_dashboard':True,'total_earnings':total_earnings,'total_expenses':total_expenses,
                                                 'profit':profit,'total_loss':total_loss,'symbol':symbol,'listing':total_rooms,'occupied':occupied_rooms,
                                                 'total_discount': total_discount,
                                                 'total_dues':total_dues,'due_count':due_count,
                                                 'longest_due':longest_due,'highest_due':highest_due,
                                                 'empty':empty,"chart_data": json.dumps(chart_data),'payment':payment,'expense':expense,
                                                 'profit_by_property':profit_by_property,'loss_by_property':loss_by_property,
                                                 'current_month': selected_month, 'current_year': selected_year,
                                                 'filter_years': range(2022, today.year + 2),
                                                 'profit_month': profit_month, 'profit_year': profit_year,
                                                 'loss_month': loss_month, 'loss_year': loss_year,
                                                 'chart_period_years': range(2022, today.year + 2),
                                                 'month_choices': [
                                                     {'value': month, 'label': calendar.month_name[month][:3]}
                                                     for month in range(1, 13)
                                                 ],
                                                 'profit_property_chart': json.dumps({
                                                     'labels': [row['name'] for row in profit_by_property],
                                                     'values': [row['profit'] for row in profit_by_property],
                                                 }, cls=DjangoJSONEncoder),
                                                 'loss_property_chart': json.dumps({
                                                     'labels': [row['name'] for row in loss_by_property],
                                                     'values': [row['loss'] for row in loss_by_property],
                                                 }, cls=DjangoJSONEncoder)})

def onboad_step(request, step):
    if request.method == 'POST':
        profile, created  = LandlordProfile.objects.get_or_create(landlord=request.user)
        post_data = request.POST.copy()
        if step == '1':
            post_data['landlord']=request.user
            form1=LandlordProfileForm(post_data, instance=profile)
            if form1.is_valid():
                form1.save()
                return JsonResponse({'success': True,"formid":'formid'})
            else:
            # Return form errors if you want to handle invalid data client‑side
                return JsonResponse({'success': False, 'errors': form1.errors}, status=400)
        elif step =='2':
            try:
                first_name=request.POST.get('first_name')
                middle_name=request.POST.get('middle_name')
                last_name=request.POST.get('last_name')
                email=request.POST.get('email')
                phone_number=request.POST.get('phone_number')
                address=request.POST.get('address')
                billing_address=request.POST.get('billing_address')
                user=CustomUser.objects.get(id=request.user.id)
                user.first_name=first_name if first_name else request.user.first_name
                user.middle_name=middle_name if middle_name else request.user.middle_name
                user.last_name=last_name if last_name else request.user.last_name
                user.email=email if email else request.user.email
                user.phone_number=phone_number if phone_number else request.user.phone_number
                user.address=address if address else request.user.address

                user_data=user.save()
                profile.billing_address=billing_address if billing_address else None
                profile.save()
                return JsonResponse({'success': True,"formid":'formid'})
            except Exception as e:
                return JsonResponse({'success': False, 'errors': e.messages}, status=400)
        elif step =='3':
            try:
                files = request.FILES.getlist('id_proff')
                for file in files:
                    LandloadDoucment.objects.create(
                        landlord=profile,
                        upload_document=file
                    )
                return JsonResponse({'success': True,"formid":'formid'})
            except Exception as e:
                return JsonResponse({'success': False, 'errors': e.messages}, status=400)
            
        elif step =='4':
            selected_plan=request.POST.get('selected_plan')
            profile.subscription=selected_plan
            profile.save()
            return JsonResponse({'success': True,"formid":'formid'})
        elif step =='5':
            code=request.POST.get('payment_code')
            if code==profile.payment_code:
                profile.is_locked=False
                profile.save()
                return JsonResponse({'success': True,"formid":'formid'})
            else:
                return JsonResponse({'success': False, 'errors': 'Payment Code is not Valid'}, status=400)





def locationdetails(request):
    
    country_name = request.GET.get("country")
    try:
        country = Country.objects.get(id=country_name)
        tz_list = pytz.country_timezones.get(country.iso.upper(), ['UTC'])
        # print('time=====>>>>>>>>>>>>>>','name:',country.name,tz_list)
        return JsonResponse({
            "currency": country.currency,
            "timezone": [(tz, tz) for tz in tz_list],
        })
    except Country.DoesNotExist:
        return JsonResponse({"error": "Country not found"}, status=404)
    
def onboading(request):
    docland_image_urls=None
    data=LandlordProfile.objects.filter(landlord=request.user).first()
    is_locked=data.is_locked if data else True
    if is_locked==False:
        return redirect('landload:home')
    form1=LandlordProfileForm(instance=data) if data else LandlordProfileForm()
    idproffform=IdProffForm()
    doclandload=None
    if data:
        doclandload=LandloadDoucment.objects.filter(landlord=data)
        docland_image_urls = list(doclandload.values('id','upload_document'))
    
    return render(request,'landload/onboading.html',{'is_dashboard':True,'is_locked':is_locked,'form1':form1,'profile_data':request.user,
                                                     'idproffform':idproffform,'data':data,'doclandload':doclandload,
                                                     'docland_image_urls':docland_image_urls})



@login_required
def setup_location(request):
    if request.user.role != 'landload':
        return redirect('landload:home')
    if request.user.country:  
        return redirect('landload:home') 

    if request.method == 'POST':
        form = SetLocationForm(request.POST)
        if form.is_valid():
            request.user.country = form.cleaned_data['country']
            request.user.save()
            messages.success(request, f'Location Setup successfully!')
            return redirect('landload:home') 
        else:
            print(form.errors)
    else:
        form = SetLocationForm()
    
    return render(request, 'landload/location_setup.html', {'form': form})
@login_required(login_url='/')
def listing(request):
    data=LandlordProfile.objects.filter(landlord=request.user).first()
    symbol = get_symbol(data.currency)
    query = request.GET.get('q', '')
    property = Property.objects.filter(landload=request.user).order_by('display_order', 'id')
    # print('pro------------------------------------>',property)
    if query:
        property = property.filter(
            Q(property_name__icontains=query) |
            Q(custom_id__icontains=query) |
            Q(property_type__icontains=query) |
            Q(postcode__icontains=query)
        )
    today = localdate()
    start_year = today.year + 1
    return render(request,'landload/listing.html',{
        'property':property,
        'property_order':Property.objects.filter(landload=request.user).order_by('display_order', 'id'),
        'search_field':True,
        'is_listing':True,
        'current_month':today.month,
        'current_year':today.year,
        'filter_years':range(2022, start_year + 1),
        'symbol':symbol
    })

@login_required(login_url='/')
def listing_property_order(request):
    if request.method != 'POST':
        return redirect('landload:listing')

    properties = list(Property.objects.filter(landload=request.user).order_by('id'))
    submitted_ids = request.POST.getlist('property_id')
    expected_ids = {str(property_obj.id) for property_obj in properties}
    if len(submitted_ids) != len(expected_ids) or set(submitted_ids) != expected_ids:
        messages.error(request, 'The property list changed. Reopen Property View and try again.')
        return redirect('landload:listing')

    orders = []
    for property_id in submitted_ids:
        try:
            order = int(request.POST.get(f'order_{property_id}', ''))
        except (TypeError, ValueError):
            order = 0
        if order < 1:
            messages.error(request, 'Enter a positive order number for every property.')
            return redirect('landload:listing')
        orders.append((property_id, order))

    order_values = [order for _, order in orders]
    if len(order_values) != len(set(order_values)):
        messages.error(request, 'Each property must have a different order number.')
        return redirect('landload:listing')

    with transaction.atomic():
        for property_id, order in orders:
            Property.objects.filter(id=property_id, landload=request.user).update(display_order=order)

    messages.success(request, 'Property order saved.')
    return redirect('landload:listing')

@login_required(login_url='/')
def submit_step(request, step):
    if request.method == 'POST':
        post_data = request.POST.copy()
        post_data['landload']=str(request.user.pk)
        post_data['is_active']=True
        post_data['status']=True
        post_data_finance={}
        post_data_finance['tax'] = request.POST.get('tax')
        post_data_finance['monthly_rental'] =  request.POST.get('monthly_rental')
        post_data_finance['one_time_setup_cost'] =  request.POST.get('one_time_setup_cost')
        if step == '1':
            formidtemp=request.POST.get('formid1')
            form = PropertyForm(post_data)
            if formidtemp:
                prodata=Property.objects.filter(id=formidtemp, landload=request.user).first()
                if not prodata:
                    return JsonResponse({
                        'success': False,
                        'errors': {'formid1': ['The property could not be found. Refresh and try again.']},
                    }, status=404)
                # The edit wizard does not render custom_id as an input. Keep
                # the stable public ID so saving the form cannot generate a new one.
                post_data['custom_id'] = prodata.custom_id
                post_data['landload'] = str(prodata.landload_id or request.user.pk)
                # Existing listing rental type controls are disabled in the UI,
                # so browsers omit them from POST. Preserve the stored value.
                if not post_data.get('rental_type'):
                    post_data['rental_type'] = prodata.rental_type
                if not post_data.get('number_of_flat'):
                    post_data['number_of_flat']=prodata.number_of_flat
                # if not post_data.get('custom_id'):
                #     post_data.get['custom_id']=prodata.custom_id
                form = PropertyForm(post_data,instance=prodata)
                
                
                
        elif step == '2':
            formid = request.POST.get('formid')  
            room_ids = request.POST.getlist('room_id')  
            types = request.POST.getlist('type_of_room')
            ensuites = request.POST.getlist('ensuite')
            capacities = request.POST.getlist('total_capacity')
            rents = request.POST.getlist('rent')
            amounts = request.POST.getlist('rent_ammount')
            # print("------------->",rents)
            for room_id, type_, ensuite, capacity, rent, amount in zip(
                room_ids, types, ensuites, capacities, rents, amounts
            ):
                if room_id:
                    room = Rooms.objects.filter(id=room_id, property_id=formid).first()
                    if room:
                        room.type_of_room = type_
                        room.ensuite = ensuite
                        room.total_capacity = capacity
                        room.rent = rent
                        room.rent_ammount = amount
                        room.save()
                
            return JsonResponse({'success': True,"formid":formid})
           

            return JsonResponse({'success': False})

        elif step == '3':
            formid = request.POST.get('formid2')
            property_obj = get_object_or_404(Property, id=formid, landload=request.user)
            save_listing_photos(request, property_obj)
            photo_context = photo_upload_context(property_obj)
            return JsonResponse({
                'success': True,
                'formid': property_obj.id,
                'photo_rows': photo_context['photo_rows_json'],
            })

       

        if form.is_valid():
            temp=form.save()
            # A step-1 save may happen again while editing. Do not create a
            # second set of rooms when the property already has rooms.
            if not Rooms.objects.filter(property=temp).exists():
                if temp.number_of_flat:
                    for i in range(int(temp.number_of_flat)):
                        Rooms.objects.create(property=temp,room_count=f"{i+1:02}")
                else:
                    Rooms.objects.create(property=temp,room_count=f"01")
            existing_rooms = Rooms.objects.filter(property=temp).order_by('id')
            # print('temp id',temp.id,temp)
            financial_instance = FinancialBreakdown.objects.filter(
                                    property=temp
                                ).first()

            post_data_finance['property']=temp
            formfinacal = FinancialBreakdownform(post_data_finance, instance=financial_instance)
            if financial_instance:
                formfinacal = FinancialBreakdownform(post_data_finance,instance=financial_instance)
            if formfinacal.is_valid():
                financial_obj = formfinacal.save()
            return JsonResponse({'success': True,"formid":temp.id,'rooms': [
                    {
                        'id': room.id,
                        'room_count': room.room_count,
                        'type_of_room': room.type_of_room,
                        'ensuite': room.ensuite,
                        'total_capacity': room.total_capacity,
                        'rent': room.rent,
                        'room_code': room.room_code,
                        'rent_ammount': room.rent_ammount,
                    }
                    for room in existing_rooms
                ]})
        else:
            return JsonResponse({'success': False, 'errors': form.errors})
        
@login_required(login_url='/')      
def listing_add(request):
    data=LandlordProfile.objects.filter(landlord=request.user).first()
    video_form=''
    # print('*'*1000,request.method)
    next_display_order = (Property.objects.filter(landload=request.user)
                          .order_by('-display_order')
                          .values_list('display_order', flat=True)
                          .first() or 0) + 1
    form = PropertyForm(initial={'display_order': next_display_order})
    form2 =FinancialBreakdownform()
    form3 = MultiImageForm()
    symbol = get_symbol(data.currency)
    # print('+++++++++++++++++++++++++++++++++++++++++++++++++++',symbol)
    if request.method == "POST":
        formid = request.POST.get('formid2') 
        # print('form id',formid)
        property_obj=get_object_or_404(Property, id=formid, landload=request.user)
        form = MultiImageForm(request.POST, request.FILES)
            # property_instance = Property.objects.create(name="Sample Property")

        save_listing_photos(request, property_obj)
        save_listing_documents(request, property_obj)

        messages.success(request, 'Property documents saved successfully.')
        return redirect('landload:listing') 
        
        # post_data = request.POST.copy()
        # # print('post')
        # # print(request.POST)
        # post_data['landload']=request.user
        # post_data['is_active']=True
        # post_data['status']=True
        # form = PropertyForm(post_data,request.FILES)

        # if form.is_valid():
        #     # form['landload']=request.user
       
        #     property_obj=form.save()
        #     for i in range(int(property_obj.rooms)):
        #         Rooms.objects.create(property=property_obj)
        #     messages.success(request, f'Property has been Created successfully!')
        #     return redirect('landload:listing')
        # else:
        #     # print('errr',form.errors)
        #     error_messages = '<br>'.join(
        #         [f"{error}" for field_errors in form.errors.values() for error in field_errors]
        #     )
        #     messages.error(request, mark_safe(error_messages))
    return render(request,'landload/add_listing.html',{'form':form,'form2':form2,'video_form': video_form,'is_listing':True,'form3':form3,'symbol':symbol,'next_display_order': next_display_order,'photo_rooms_json': [],'photo_rows_json': {}})


def save_listing_photos(request, property_obj):
    for uploaded_file in request.FILES.getlist('photos_common'):
        PropertyImage.objects.create(
            property=property_obj,
            field_type='common_area',
            image=uploaded_file,
        )

    for key in request.FILES:
        if not key.startswith('photos_room_'):
            continue
        room_id = key.removeprefix('photos_room_')
        room = Rooms.objects.filter(id=room_id, property=property_obj).first()
        if room:
            for uploaded_file in request.FILES.getlist(key):
                PropertyImage.objects.create(
                    property=property_obj,
                    room=room,
                    field_type='common_area',
                    image=uploaded_file,
                )


def save_listing_documents(request, property_obj):
    deleted_ids = request.POST.getlist('delete_document_ids')
    if deleted_ids:
        PropertyDocument.objects.filter(property=property_obj, id__in=deleted_ids).delete()

    for key, document_id in zip(request.POST.getlist('document_key'), request.POST.getlist('document_id')):
        name = (request.POST.get(f'document_name_{key}') or '').strip()
        if not name:
            continue

        document = PropertyDocument.objects.filter(property=property_obj, id=document_id).first() if document_id else None
        uploaded_file = request.FILES.get(f'document_file_{key}')
        if not document and not uploaded_file:
            continue
        if not document:
            document = PropertyDocument(property=property_obj)

        document.name = name
        document.upload_date = parse_date(request.POST.get(f'document_upload_date_{key}') or '') or document.upload_date or localdate()
        document.expiry_date = parse_date(request.POST.get(f'document_expiry_{key}') or '')
        document.reminder_date = parse_date(request.POST.get(f'document_reminder_{key}') or '')
        if uploaded_file:
            document.upload_file = uploaded_file
        document.save()


def photo_upload_context(property_obj):
    rooms = Rooms.objects.filter(property=property_obj).order_by('id')
    rows = {'common': []}
    for room in rooms:
        rows[f'room_{room.id}'] = []
    for image in PropertyImage.objects.filter(property=property_obj, field_type='common_area').select_related('room'):
        row_key = f'room_{image.room_id}' if image.room_id else 'common'
        rows.setdefault(row_key, []).append(image.image.url)
    return {
        'photo_rooms_json': list(rooms.values('id', 'room_count')),
        'photo_rows_json': rows,
    }

@login_required(login_url='/')
def listing_view(request,id):
    form2=FinancialBreakdownReadOnlyform()
    property_obj = get_object_or_404(Property, custom_id=id)
    # property_obj2 = get_object_or_404(FinancialBreakdown, property=property_obj.id)
    property_obj2 = FinancialBreakdown.objects.filter(property__custom_id=id).first()
    property_obj3 = PropertyImage.objects.filter(property__custom_id=id).first()
    form3 = MultiImageReadOnlyForm()
    data=LandlordProfile.objects.filter(landlord=request.user).first()
    symbol = get_symbol(data.currency)
    # print('data',property_obj2,property_obj)
    if property_obj2:
        form2=FinancialBreakdownReadOnlyform(instance=property_obj2)
    form = PropertyReadOnlyForm(instance=property_obj)
    return render(request,'landload/add_listing.html',{'form':form,'form2':form2,'is_listing':True,
                                                       'property_id':property_obj.id,'property_obj':property_obj,'more_fun':True,
                                                       'property_obj2':property_obj2,'form3':form3,'symbol':symbol,
                                                       'property_documents': PropertyDocument.objects.filter(property=property_obj).order_by('id'),
                                                       'rooms_json': [
                                                           {
                                                               'id': room.id,
                                                               'room_count': room.room_count,
                                                               'type_of_room': room.type_of_room,
                                                               'ensuite': room.ensuite,
                                                               'total_capacity': room.total_capacity,
                                                               'rent': room.rent,
                                                               'rent_ammount': room.rent_ammount,
                                                           }
                                                           for room in Rooms.objects.filter(property=property_obj).order_by('id')
                                                       ],
                                                       **photo_upload_context(property_obj)})

@login_required(login_url='/')
def listing_dashboard(request,id):
    form2=FinancialBreakdownReadOnlyform()
    property_obj = get_object_or_404(Property, custom_id=id, landload=request.user)
    today = localdate()
    try:
        selected_year = int(request.GET.get('year', today.year))
        selected_month = int(request.GET.get('month', today.month))
        if selected_month not in range(1, 13) or selected_year < 2022 or selected_year > today.year + 1:
            raise ValueError
    except (TypeError, ValueError):
        selected_month, selected_year = today.month, today.year
    month_start = datetime.date(selected_year, selected_month, 1)
    month_end = datetime.date(selected_year, selected_month, calendar.monthrange(selected_year, selected_month)[1])

    rooms = Rooms.objects.filter(property=property_obj)
    all_rooms = rooms.count() if property_obj.rental_type == 'Multi Ownership' else 1
    occupied_multi_rooms = rooms.filter(
        tenant__is_active=True, tenant__tenant_status='Active',
    ).distinct().count()
    occupied_single = int(property_obj.rental_type != 'Multi Ownership' and rooms.filter(
        tenant__is_active=True, tenant__tenant_status='Active',
    ).exists())
    occupied_count = occupied_multi_rooms if property_obj.rental_type == 'Multi Ownership' else occupied_single
    empty_count = max(all_rooms - occupied_count, 0)
    # property_obj2 = get_object_or_404(FinancialBreakdown, property=property_obj.id)
    property_obj2 = FinancialBreakdown.objects.filter(property__custom_id=id).first()
    property_obj3 = PropertyImage.objects.filter(property__custom_id=id).first()
    form3 = MultiImageReadOnlyForm()

    # print('data',property_obj2,property_obj)
    if property_obj2:
        form2=FinancialBreakdownReadOnlyform(instance=property_obj2)
    form = PropertyReadOnlyForm(instance=property_obj)
    chart_data = {
        "values": [0, 0],
    }
    occupied_vs_advertised=[occupied_count,empty_count]
    month_payments = Payment.objects.filter(
        landload=request.user, property=property_obj, is_active=True, paid_date__range=(month_start, month_end),
    )
    month_expenses = Expenses.objects.filter(
        landload=request.user, property=property_obj, is_active=True, paid_date__range=(month_start, month_end),
    )
    payment = month_payments.order_by('-paid_date', '-paid_time', '-id')[:10]
    expense = month_expenses.order_by('-paid_date', '-paid_time', '-id')[:10]
    income = month_payments.aggregate(total=Sum('amount'))['total'] or 0
    total_expenses = month_expenses.aggregate(total=Sum('amount'))['total'] or 0
    total_discount = Discount.objects.filter(landload=request.user, property=property_obj, is_active=True).filter(
        Q(discount_type='One time', date__range=(month_start, month_end)) |
        Q(discount_type='Recurring', start_date__lte=month_end, end_date__gte=month_start)
    ).aggregate(total=Sum('amount'))['total'] or 0
    total_loss = max(float(total_expenses) - float(income), 0)
    net_profit = float(income) - float(total_expenses) - float(total_discount) - total_loss

    due_rows = []
    tenants_with_dues = Tenant.objects.filter(
        landload=request.user, property=property_obj, is_active=True, tenant_status='Active',
    ).select_related('user')
    for tenant in tenants_with_dues:
        due_summary = tenant_due_summary(tenant, today)
        if due_summary['balance'] <= 0.009:
            continue
        tenant_name = (f'{tenant.user.first_name} {tenant.user.last_name}'.strip() or tenant.user.email) if tenant.user else tenant.custom_id
        due_rows.append({'name': tenant_name, 'balance': due_summary['balance'], 'due_since': due_summary['oldest_due'] or today})
    total_dues = round(sum(row['balance'] for row in due_rows), 2)
    due_count = len(due_rows)
    longest_due = min(due_rows, key=lambda row: row['due_since'], default=None)
    highest_due = max(due_rows, key=lambda row: row['balance'], default=None)
    landlord_profile = LandlordProfile.objects.filter(landlord=request.user).first()
    try:
        symbol = get_symbol(landlord_profile.currency) if landlord_profile else ''
    except Exception:
        symbol = ''

    return render(request,'landload/view_listing_dashboad.html',{'form':form,'form2':form2,'is_listing':True,
                                                       'property_id':property_obj.id,"chart_data": json.dumps(chart_data),'property_obj':property_obj,'more_fun':True,
                                                       'property_obj2':property_obj2,'form3':form3,'occupied_vs_advertised':occupied_vs_advertised,
                                                       'total_room':all_rooms,'payment':payment,'expense':expense,
                                                       'income':income,'total_expenses':total_expenses,'net_profit':net_profit,'symbol':symbol,
                                                       'total_dues':total_dues,'longest_due':longest_due,'highest_due':highest_due,
                                                       'due_count':due_count,'total_discount':total_discount,'total_loss':total_loss,
                                                       'occupied_count':occupied_count,'empty_count':empty_count,
                                                       'current_month':selected_month,'current_year':selected_year,
                                                       'filter_years':range(2022,today.year + 2),
                                                       'report_years':range(2022,today.year + 2),'report_year':today.year,
                                                       'month_choices':[{'value':m,'label':calendar.month_name[m][:3]} for m in range(1,13)] })

@login_required(login_url='/')
def listing_update(request,id):
    property_obj = get_object_or_404(Property, pk=id, landload=request.user)
    outside_images = PropertyImage.objects.filter(property=property_obj, field_type='outside')
    parking_images = PropertyImage.objects.filter(property=property_obj, field_type='parking')
    garage_images = PropertyImage.objects.filter(property=property_obj, field_type='garage')
    garden_images = PropertyImage.objects.filter(property=property_obj, field_type='garden')
    common_area_images = PropertyImage.objects.filter(property=property_obj, field_type='common_area')
    residence_images = PropertyImage.objects.filter(property=property_obj, field_type='residence')
    outside_image_urls = list(outside_images.values('id','image'))
    parking_image_urls = list(parking_images.values('id','image'))
    garage_image_urls = list(garage_images.values('id','image'))
    garden_image_urls = list(garden_images.values('id','image'))
    common_area_image_urls = list(common_area_images.values('id','image'))
    residence_image_urls = list(residence_images.values('id','image'))
    data=LandlordProfile.objects.filter(landlord=request.user).first()
    symbol = get_symbol(data.currency)
    # print('+++++++++++++++++++++++++++++++++++++++++++++++++++',symbol)
    property_obj2 = FinancialBreakdown.objects.filter(property=id).first()
    form = PropertyForm(instance=property_obj)
    form2=FinancialBreakdownform()
    if property_obj2:
        form2=FinancialBreakdownform(instance=property_obj2)
    form3 = MultiImageForm()
    if request.method == 'POST':
        post_data = request.POST.copy()
        post_data['landload']=request.user
        post_data['is_active']=True
        post_data['status']=True
        form = PropertyForm(post_data, request.FILES, instance=property_obj)
        
        formid = request.POST.get('formid2') 
        # print('form id',formid)
        # property_obj=get_object_or_404(Property, id=formid)
        form3 = MultiImageForm(request.POST, request.FILES)
        # print('update form =========?')
        
            # property_instance = Property.objects.create(name="Sample Property")

        save_listing_photos(request, property_obj)
        save_listing_documents(request, property_obj)
   
            

        messages.success(request, f'Property has been updated successfully!')
        return redirect('landload:listing_view', id=property_obj.custom_id)
        # else:
        #     error_messages = '<br>'.join(
        #         [f"{error}" for field_errors in form.errors.values() for error in field_errors]
        #     )
        #     messages.error(request, mark_safe(error_messages))
  
        
    return render(request,'landload/add_listing.html',{'form':form,'form2':form2,'form3':form3
                                                       ,'property_id':id,'property_obj':property_obj,'is_listing':True,
                                                       'property_obj2':property_obj2,'outside_images': outside_images,
                                                        'parking_images': parking_images,
                                                        'garage_images': garage_images,
                                                        'garden_images': garden_images,
                                                        'common_area_images': common_area_images,
                                                        'residence_images': residence_images,
                                                        'outside_images_json': outside_image_urls,
                                                        'parking_images_json': parking_image_urls,
                                                        'garage_images_json': garage_image_urls,
                                                        'garden_images_json': garden_image_urls,
                                                        'common_area_images_json': common_area_image_urls,
                                                        'residence_images_json': residence_image_urls,
                                                        'symbol':symbol,
                                                        'property_documents': PropertyDocument.objects.filter(property=property_obj).order_by('id'),
                                                        'rooms_json': [
                                                            {
                                                                'id': room.id,
                                                                'room_count': room.room_count,
                                                                'type_of_room': room.type_of_room,
                                                                'ensuite': room.ensuite,
                                                                'total_capacity': room.total_capacity,
                                                                'rent': room.rent,
                                                                'rent_ammount': room.rent_ammount,
                                                            }
                                                            for room in Rooms.objects.filter(property=property_obj).order_by('id')
                                                        ],
                                                        **photo_upload_context(property_obj)})


@csrf_exempt  # but ideally use csrf_protect with valid CSRF!
def delete_property_image(request, image_id):
    if request.method == 'POST':
        try:
            image = PropertyImage.objects.get(id=image_id)
            image.delete()
            return JsonResponse({'success': True})
        except PropertyImage.DoesNotExist:
            return JsonResponse({'success': False, 'error': 'Image not found'}, status=404)
    return JsonResponse({'success': False, 'error': 'Invalid request'}, status=400)

@login_required(login_url='/')
def room(request,id):
    # property_obj = get_object_or_404(Property, pk=id)
    # existing_rooms = Rooms.objects.filter(property=property_obj).order_by('id')

    # if request.method == 'POST':
    #     room_ids = request.POST.getlist('room_id')
    #     types = request.POST.getlist('type_of_room')
    #     ensuites = request.POST.getlist('ensuite')
    #     capacities = request.POST.getlist('total_capacity')
    #     rents = request.POST.getlist('rent')

    #     for room_id, type_, ensuite, capacity, rent in zip(room_ids, types, ensuites, capacities, rents):
    #         room = Rooms.objects.get(id=room_id)
    #         room.type_of_room = type_
    #         room.ensuite = ensuite
    #         room.total_capacity = capacity
    #         room.rent = rent
    #         room.save()

    #     return redirect('property_view', pk=id)


        
    # return render(request,'landload/room.html',{'property_id':id,'property_obj':range(property_obj.rooms),'property_obj_data': property_obj,})

    property_obj = get_object_or_404(Property, pk=id)
    existing_rooms = Rooms.objects.filter(property=property_obj).order_by('id')
    data=LandlordProfile.objects.filter(landlord=request.user).first()
    symbol = get_symbol(data.currency)

    if request.method == 'POST':
        room_ids = request.POST.getlist('room_id')  
        types = request.POST.getlist('type_of_room')
        ensuites = request.POST.getlist('ensuite')
        capacities = request.POST.getlist('total_capacity')
        rents = request.POST.getlist('rent')
        amounts = request.POST.getlist('rent_ammount')
        # print(rents)
        for  room_ids,type_, ensuite, capacity,amount in zip(room_ids, types, ensuites, capacities,amounts):
            if room_ids:  
                room = Rooms.objects.filter(id=room_ids).first()
                # print('rooom',room)
                if room:
                    room.type_of_room = type_
                    room.ensuite = ensuite
                    room.total_capacity = capacity
                    room.rent_ammount = amount
                    room.save()
                # rent_value = request.POST.get(f'rent_{room_ids}') or request.POST.get(f'collect_rent_{room_ids}')
                # if rent_value:
                #     room.rent = float(rent_value) if rent_value.isdigit() else rent_value 
                # room.rent = float(rent)
                
        messages.success(request, f'Rooms has been updated successfully!')
        return redirect('landload:room', id=property_obj.id)

    context = {
        'property_obj': property_obj,
        'rooms': existing_rooms,
        # 'extra_rooms_needed': int(property_obj.rooms) - existing_rooms.count(),
        'room_range':range(int(property_obj.number_of_flat)),
        'is_listing':True,
        'symbol':symbol
    }
    return render(request,'landload/room.html',context)

@login_required(login_url='/')
def deactivate_property(request,pk):
    obj=get_object_or_404(Property, id=pk, landload=request.user)
    obj.is_active=False
    obj.property_status='Inactive'
    obj.save()
    return JsonResponse(True,safe=False)

@login_required(login_url='/')
def tenant(request):
    query = request.GET.get('q', '')
    tenant = Tenant.objects.filter(landload=request.user)
   
    if query:
        tenant = tenant.filter(
            Q(user__first_name__icontains=query) |
            Q(custom_id__icontains=query) |
            Q(property__short_name__icontains=query) 
        )
    properties = Property.objects.filter(landload=request.user, is_active=True).order_by('property_name')
    selected_property_id = (request.GET.get('property_id') or '').strip()
    if not selected_property_id.isdigit() or not properties.filter(id=int(selected_property_id)).exists():
        selected_property_id = ''
    landlord_profile = LandlordProfile.objects.filter(landlord=request.user).first()
    currency_symbol = get_symbol(landlord_profile.currency) if landlord_profile and landlord_profile.currency else ''
    today = localdate()
    return render(request,'landload/tenant_list.html',{
        'tenant': tenant,
        'properties': properties,
        'selected_property_id': str(selected_property_id),
        'symbol': currency_symbol,
        'search_field': True,
        'is_tenant': True,
        'current_month': today.month,
        'current_year': today.year,
        'filter_years': range(2022, today.year + 2),
    })

@login_required(login_url='/')
def listing_list(request):
    today = localdate()
    try:
        year = int(request.GET.get('year', today.year))
        month = int(request.GET.get('month', today.month))
        # print('month--------------->',month)
    except (TypeError, ValueError):
        year, month = today.year, today.month
    if year < 2022 or year > today.year + 1 or not 1 <= month <= 12:
        year, month = today.year, today.month

    data = []
    tenant_qs  = Property.objects.filter(landload=request.user).order_by('display_order', 'id')
    payment_totals = dict(
        Payment.objects.filter(
            landload=request.user, is_active=True,
            paid_date__year=year, paid_date__month=month,
        ).values('property_id').annotate(total=Sum('amount')).values_list('property_id', 'total')
    )
    expense_totals = dict(
        Expenses.objects.filter(
            landload=request.user, is_active=True,
            paid_date__year=year, paid_date__month=month,
        ).values('property_id').annotate(total=Sum('amount')).values_list('property_id', 'total')
    )
    for i, obj in enumerate(tenant_qs, start=1):
        earning = float(payment_totals.get(obj.id) or 0)
        expenses = float(expense_totals.get(obj.id) or 0)
        data.append({
            'responsive_id':"",
            'sr':i,
            'id':obj.custom_id,
            'postcode':obj.postcode,
            'name':obj.property_name,
            'earning':round(earning, 2),
            'expenses':round(expenses, 2),
            'profit':round(earning - expenses, 2),
            'dues': "0.0",
            'loss': "0.0",
            'property_status': obj.property_status,
        })

    return JsonResponse({'data': data}) 

@login_required(login_url='/')
def payment_list(request):
    data = []
    payments = Payment.objects.filter(
        landload=request.user, is_active=True
    )
    start_date = parse_date(request.GET.get('start_date', ''))
    end_date = parse_date(request.GET.get('end_date', ''))
    if start_date:
        payments = payments.filter(paid_date__gte=start_date)
    if end_date:
        payments = payments.filter(paid_date__lte=end_date)
    property_ids = [value for value in request.GET.get('properties', '').split(',') if value.isdigit()]
    room_ids = [value for value in request.GET.get('rooms', '').split(',') if value.isdigit()]
    tenant_names = [value for value in request.GET.get('tenants', '').split('|') if value]
    if property_ids:
        payments = payments.filter(property_id__in=property_ids)
    if room_ids:
        payments = payments.filter(room_id__in=room_ids)
    if tenant_names:
        payments = payments.filter(tenant_name__in=tenant_names)
    total_amount = payments.aggregate(total=Sum('amount'))['total'] or 0
    total_count = payments.count()
    payments = payments.select_related('property', 'room').order_by('-paid_date', '-paid_time', '-id')
    tenant_emails = {}
    for tenant in Tenant.objects.filter(landload=request.user).select_related('user'):
        if tenant.user:
            tenant_emails[(tenant.property_id, tenant.user.get_full_name().strip().casefold())] = tenant.user.email
    for i, obj in enumerate(payments, start=1):
        try:
            proof_url = obj.proof.url if obj.proof else ''
        except ValueError:
            proof_url = ''
        if obj.payment_type == 'Rent Due':
            cycle_dates = obj.period_starts or ([obj.period_start.isoformat()] if obj.period_start else [])
            for_label = f"Rent Due · {', '.join(cycle_dates)}" if cycle_dates else 'Rent Due'
        elif obj.payment_type in ('Penalty', 'Custom'):
            for_label = f'{obj.payment_type}: {obj.for_description}' if obj.for_description else obj.payment_type
        else:
            for_label = obj.payment_type or obj.m_for
        data.append({
            'sr': i,
            'id': obj.custom_id,
            'pk': obj.pk,
            'date': obj.paid_date.isoformat(),
            'time': obj.paid_time.strftime('%H:%M:%S') if obj.paid_time else '',
            'tenant_name': obj.tenant_name,
            'room': obj.room.room_count if obj.room else '',
            'property': obj.property.property_name,
            'amount': obj.amount,
            'for': for_label,
            'tenant_email': tenant_emails.get((obj.property_id, obj.tenant_name.strip().casefold()), ''),
            'proof_url': proof_url,
            'comment_reference': obj.comment_reference,
        })

    return JsonResponse({'data': data, 'total_amount': round(float(total_amount), 2), 'total_count': total_count}) 

@login_required(login_url='/')
def tenant_list(request):
    data = []
    today = localdate()
    try:
        year = int(request.GET.get('year', today.year))
        month = int(request.GET.get('month', today.month))
    except (TypeError, ValueError):
        year, month = today.year, today.month
    if year < 2022 or year > today.year + 1 or not 1 <= month <= 12:
        year, month = today.year, today.month
    as_of = datetime.date(year, month, calendar.monthrange(year, month)[1])
    tenant = Tenant.objects.filter(landload=request.user).select_related('user', 'property', 'room')
    rent_payments = Payment.objects.filter(
        landload=request.user,
        is_active=True,
    ).filter(Q(m_for='Rent WS') | Q(payment_type='Rent Due')).filter(
        paid_date__lte=as_of,
    ).values('property_id', 'tenant_name', 'paid_date', 'amount')
    payments_by_tenant = {}
    for payment in rent_payments:
        key = (payment['property_id'], (payment['tenant_name'] or '').strip().casefold())
        payments_by_tenant.setdefault(key, []).append((payment['paid_date'], payment['amount']))

    for obj in tenant:
        full_name = f'{obj.user.first_name} {obj.user.last_name}'.strip() if obj.user else ''
        payment_name = full_name.casefold()
        tenant_payments = payments_by_tenant.get((obj.property_id, payment_name), [])
        latest_payment = max(tenant_payments, key=lambda payment: payment[0], default=None)
        total_dues = tenant_due_balance(obj, as_of) if obj.tenant_status == 'Active' and obj.property else 0
        rent_due = total_dues > 0.009

        data.append({
            'id':obj.id,
            'custom_id': obj.custom_id,
            'sr': len(data) + 1,
            'full_name': full_name,
            'room': obj.room.room_count if obj.room else '',
            'property': obj.property.property_name if obj.property else '',
            'property_id': obj.property_id,
            'rent': obj.rent,
            'total_dues': total_dues,
            'last_payment': latest_payment[1] if latest_payment else '',
            'move_in_date': obj.move_in_date.strftime('%d %b %Y') if obj.move_in_date else '',
            'rent_due': rent_due,
            'tenant_status': obj.tenant_status,
            
        })

    return JsonResponse({'data': data}) 

@login_required(login_url='/')
def tenant_add(request):
    form = ManagerTenantForm(request.POST or None, landlord=request.user)
    if request.method == 'POST' and form.is_valid():
        data = form.cleaned_data
        user = CustomUser.objects.filter(email__iexact=data['email']).first()
        if user and user.role not in (None, '', 'tenant'):
            form.add_error('email', 'This email address belongs to an account with a different role.')
        elif user and Tenant.objects.filter(user=user, landload=request.user, is_active=True).exists():
            form.add_error('email', 'This tenant is already listed under your account.')
        else:
            with transaction.atomic():
                if user is None:
                    user = CustomUser(email=data['email'], token=get_random_string(16), description='', role='tenant', is_verify=True)
                    user.set_unusable_password()
                    user.save()
                user.first_name = data['first_name']
                user.last_name = data['last_name']
                user.phone_number = data['phone_number']
                user.role = 'tenant'
                user.is_verify = True
                user.save()
                tenant_obj = Tenant.objects.create(
                    user=user, landload=request.user, property=data['property'], room=data['room'],
                    move_in_date=data['move_in_date'], term_agreed=data['term_agreed'],
                    rent=data['rent'], discount=data.get('discount') or 0,
                    rent_due_day=data['rent_due_day'], deposit=data['deposit'], residence_status='Citizen',
                    address_proof='Passport', tenant_status=data.get('tenant_status', 'Active'),
                    is_active=data.get('tenant_status', 'Active') == 'Active',
                )
            return redirect('landload:tenant_documents', tenant_id=tenant_obj.id)

    return render(request, 'landload/tenant_wizard.html', {'form': form, 'step': 1, 'is_tenant': True})


@login_required(login_url='/')
def tenant_documents(request, tenant_id):
    tenant_obj = get_object_or_404(Tenant, pk=tenant_id, landload=request.user, is_active=True)
    legacy_fields = {'id_proof': 'ID proof', 'photo': 'Photo', 'bank_statement': 'Bank statement'}
    for field_name, label in legacy_fields.items():
        saved_file = getattr(tenant_obj, field_name)
        if saved_file and not TenantDocument.objects.filter(tenant=tenant_obj, legacy_field=field_name).exists():
            TenantDocument.objects.create(
                tenant=tenant_obj,
                name=label,
                legacy_field=field_name,
                upload_file=saved_file.name,
            )

    form = ManagerTenantDocumentsForm(request.POST or None, request.FILES or None, instance=tenant_obj)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            form.save()
            save_tenant_documents(request, tenant_obj)
        if request.POST.get('action') == 'finish':
            messages.success(request, 'Tenant added successfully.')
            return redirect('landload:tenant')
        messages.success(request, 'Documents saved successfully.')
        return redirect('landload:tenant_documents', tenant_id=tenant_obj.id)

    tenant_documents_list = list(TenantDocument.objects.filter(tenant=tenant_obj).order_by('id'))
    for document in tenant_documents_list:
        document.file_url = reverse(
            'landload:tenant_document_file',
            kwargs={'tenant_id': tenant_obj.id, 'field_name': f'document-{document.id}'},
        )

    return render(request, 'landload/tenant_wizard.html', {
        'form': form, 'tenant_obj': tenant_obj, 'step': 2, 'is_tenant': True,
        'tenant_documents': tenant_documents_list,
    })


def save_tenant_documents(request, tenant_obj):
    legacy_names = {'id proof': 'id_proof', 'photo': 'photo', 'bank statement': 'bank_statement'}

    deleted_ids = request.POST.getlist('delete_document_ids')
    for document in TenantDocument.objects.filter(tenant=tenant_obj, id__in=deleted_ids):
        if document.legacy_field:
            setattr(tenant_obj, document.legacy_field, None)
            tenant_obj.save(update_fields=[document.legacy_field])
        document.delete()

    keys = request.POST.getlist('document_key')
    document_ids = request.POST.getlist('document_id')
    for key, document_id in zip(keys, document_ids):
        name = (request.POST.get(f'document_name_{key}') or '').strip()
        if not name:
            continue
        document = TenantDocument.objects.filter(tenant=tenant_obj, id=document_id).first() if document_id else None
        uploaded_file = request.FILES.get(f'document_file_{key}')
        if not document and not uploaded_file:
            continue
        if not document:
            document = TenantDocument(tenant=tenant_obj)
            document.legacy_field = legacy_names.get(name.casefold(), '')

        document.name = name
        document.upload_date = parse_date(request.POST.get(f'document_upload_date_{key}') or '') or document.upload_date or localdate()
        document.expiry_date = parse_date(request.POST.get(f'document_expiry_{key}') or '')
        document.reminder_date = parse_date(request.POST.get(f'document_reminder_{key}') or '')
        if uploaded_file:
            document.upload_file = uploaded_file
        document.save()

        if document.legacy_field:
            setattr(tenant_obj, document.legacy_field, document.upload_file.name)
            tenant_obj.save(update_fields=[document.legacy_field])


@login_required(login_url='/')
def tenant_document_file(request, tenant_id, field_name):
    tenant_obj = get_object_or_404(Tenant, pk=tenant_id, landload=request.user)
    if field_name.startswith('document-'):
        try:
            document_record_id = int(field_name.removeprefix('document-'))
        except ValueError:
            raise Http404
        document_record = get_object_or_404(TenantDocument, pk=document_record_id, tenant=tenant_obj)
        document = document_record.upload_file
    elif field_name in {'id_proof', 'photo', 'bank_statement'}:
        document = getattr(tenant_obj, field_name)
    else:
        raise Http404
    if not document:
        raise Http404
    try:
        document.open('rb')
    except (FileNotFoundError, OSError):
        raise Http404
    content_type = mimetypes.guess_type(document.name)[0] or 'application/octet-stream'
    return FileResponse(document, as_attachment=request.GET.get('download') == '1', content_type=content_type)


@login_required(login_url='/')
def tenant_available_rooms(request):
    property_obj = get_object_or_404(Property, pk=request.GET.get('property_id'), landload=request.user, is_active=True)
    rooms = Rooms.objects.filter(property=property_obj).exclude(tenant__is_active=True).order_by('room_count')
    tenant_id = request.GET.get('tenant_id')
    if tenant_id and tenant_id.isdigit():
        tenant_obj = get_object_or_404(Tenant, pk=tenant_id, landload=request.user)
        if tenant_obj.property_id == property_obj.id and tenant_obj.room_id:
            rooms = (rooms | Rooms.objects.filter(pk=tenant_obj.room_id, property=property_obj)).distinct().order_by('room_count')
    return JsonResponse({'rooms': [{'id': room.id, 'label': room.room_count} for room in rooms]})


@login_required(login_url='/')
def get_room(request):
    category_id = request.GET.get('category_id')
    existing_rooms = Rooms.objects.filter(property_id=category_id, property__landload=request.user,
                                          property__is_active=True).values('id', 'room_count')
    # symbole = Country.objects.get(code=category_id)
    return JsonResponse({'existing_rooms': list(existing_rooms)})


@login_required(login_url='/')
def payment_tenants(request):
    property_id = request.GET.get('property_id')
    room_id = request.GET.get('room_id')
    property_obj = get_object_or_404(
        Property, pk=property_id, landload=request.user, is_active=True
    )
    room = get_object_or_404(Rooms, pk=room_id, property=property_obj)
    tenants = list(Tenant.objects.filter(
        landload=request.user, property=property_obj, room=room,
        is_active=True, tenant_status='Active'
    ).select_related('user').order_by('user__first_name', 'user__last_name'))
    current_name = (request.GET.get('tenant_name') or '').strip().casefold()
    if current_name and not any(
        item.user and (f'{item.user.first_name} {item.user.last_name}'.strip() or item.user.email).strip().casefold() == current_name
        for item in tenants
    ):
        archived = Tenant.objects.filter(landload=request.user, property=property_obj, room=room).select_related('user')
        tenants.extend(item for item in archived if item.user and (f'{item.user.first_name} {item.user.last_name}'.strip() or item.user.email).strip().casefold() == current_name)
    return JsonResponse({'tenants': [
        {'name': (f'{tenant.user.first_name} {tenant.user.last_name}'.strip() or tenant.user.email),
         'move_in_date': tenant.move_in_date.isoformat() if tenant.move_in_date else localdate().isoformat(),
         'rent': tenant.rent, 'rent_due_day': tenant.rent_due_day}
        for tenant in tenants if tenant.user
    ]})


@login_required(login_url='/')
def deposit_tenants(request):
    property_obj = get_object_or_404(
        Property, pk=request.GET.get('property_id'), landload=request.user, is_active=True
    )
    room = get_object_or_404(Rooms, pk=request.GET.get('room_id'), property=property_obj)
    tenants = Tenant.objects.filter(
        landload=request.user, property=property_obj, room=room,
        is_active=True, tenant_status='Active'
    ).select_related('user').order_by('user__first_name', 'user__last_name')
    return JsonResponse({'tenants': [
        {
            'id': tenant.id,
            'name': (f'{tenant.user.first_name} {tenant.user.last_name}'.strip() or tenant.user.email)
            if tenant.user else tenant.custom_id,
        }
        for tenant in tenants
    ]})


@login_required(login_url='/')
def discount_tenants(request):
    property_obj = get_object_or_404(
        Property, pk=request.GET.get('property_id'), landload=request.user, is_active=True
    )
    room = get_object_or_404(Rooms, pk=request.GET.get('room_id'), property=property_obj)
    tenants = Tenant.objects.filter(
        landload=request.user, property=property_obj, room=room,
        is_active=True, tenant_status='Active'
    ).select_related('user').order_by('user__first_name', 'user__last_name')
    return JsonResponse({'tenants': [
        {'id': tenant.id,
         'name': (f'{tenant.user.first_name} {tenant.user.last_name}'.strip() or tenant.user.email)
         if tenant.user else tenant.custom_id}
        for tenant in tenants
    ]})

@login_required(login_url='/')
def tenant_view(request,id):
    tenant_obj = get_object_or_404(Tenant.objects.select_related('user', 'property', 'room'), pk=id, landload=request.user)
    user = tenant_obj.user
    initial = {
        'first_name': user.first_name if user else '',
        'last_name': user.last_name if user else '',
        'email': user.email if user else '',
        'phone_number': user.phone_number if user else '',
        'property': tenant_obj.property_id, 'room': tenant_obj.room_id,
        'move_in_date': tenant_obj.move_in_date, 'term_agreed': tenant_obj.term_agreed,
        'rent': tenant_obj.rent, 'discount': tenant_obj.discount, 'deposit': tenant_obj.deposit,
        'rent_due_day': tenant_obj.rent_due_day, 'tenant_status': tenant_obj.tenant_status,
    }
    form = ManagerTenantForm(landlord=request.user, tenant_instance=tenant_obj, initial=initial)
    for field in form.fields.values():
        field.disabled = True
    tenant_documents = list(TenantDocument.objects.filter(tenant=tenant_obj).order_by('id'))
    for document in tenant_documents:
        document.file_url = reverse('landload:tenant_document_file', kwargs={
            'tenant_id': tenant_obj.id, 'field_name': f'document-{document.id}',
        })
    return render(request, 'landload/tenant_wizard.html', {
        'form': form, 'tenant_id': id, 'tenant_obj': tenant_obj, 'step': 1,
        'is_tenant': True, 'is_view': True, 'is_readonly': True,
        'selected_room_id': tenant_obj.room_id,
        'is_record_flow': True,
        'tenant_documents': tenant_documents,
    })

@login_required(login_url='/')
def tenant_dashboard(request,id):
    property = Property.objects.filter(landload=request.user,is_active=True)
    tenant_obj = get_object_or_404(Tenant.objects.select_related('user', 'property', 'room'), pk=id, landload=request.user)
    form = TenantReadOnlyForm(instance=tenant_obj)
    tenant_name = (f'{tenant_obj.user.first_name} {tenant_obj.user.last_name}'.strip() or tenant_obj.user.email) if tenant_obj.user else ''
    tenant_payments = Payment.objects.filter(landload=request.user, property=tenant_obj.property, tenant_name__iexact=tenant_name, is_active=True)
    total_paid = float(tenant_payments.aggregate(total=Sum('amount'))['total'] or 0)
    tenant_payment_rows = tenant_payments.order_by('-paid_date', '-paid_time', '-id')
    due_summary = tenant_due_summary(tenant_obj, localdate())
    pending_dues = float(due_summary['balance'])
    total_dues = total_paid + pending_dues
    late_payment_count = due_summary['cycles_due']
    today = localdate()
    tenant_rows = []
    for payment in tenant_payments:
        tenant_rows.append({'due_date': payment.period_start or payment.paid_date, 'rent_due': payment.m_for or 'Rent', 'amount': payment.amount, 'status': 'Paid', 'date': payment.paid_date, 'to': payment.tenant_name, 'mode': payment.method, 'payment_id': payment.custom_id, 'payment_pk': payment.pk})
    for cycle_date in due_summary['due_cycle_starts']:
        cycle = parse_date(cycle_date)
        if cycle:
            tenant_rows.append({'due_date': cycle, 'rent_due': 'Rent', 'amount': max(float(tenant_obj.rent) - float(tenant_obj.discount or 0), 0), 'status': 'Overdue' if cycle < today else 'Due', 'date': cycle, 'to': tenant_name, 'mode': '—', 'payment_id': None})
    cadence_days = {'Weekly': 7, 'Bi-Weekly': 14, 'Monthly': 30, 'Daily': 1}.get(tenant_obj.rent_due_day, 30)
    if tenant_obj.move_in_date and tenant_obj.rent and tenant_obj.rent_due_day:
        next_due = tenant_rent_cycle_start(tenant_obj, today, tenant_obj.rent_due_day) + datetime.timedelta(days=cadence_days)
        if next_due > today:
            tenant_rows.append({'due_date': next_due, 'rent_due': 'Rent', 'amount': max(float(tenant_obj.rent) - float(tenant_obj.discount or 0), 0), 'status': 'Upcoming', 'date': next_due, 'to': tenant_name, 'mode': '—', 'payment_id': None})
    for writeoff in DuesWriteOff.objects.filter(tenant=tenant_obj, landload=request.user, is_active=True):
        tenant_rows.append({'due_date': writeoff.date, 'rent_due': writeoff.reason or 'Dues write-off', 'amount': writeoff.amount, 'status': 'Loss', 'date': writeoff.date, 'to': tenant_name, 'mode': '—', 'payment_id': None})
    tenant_rows.sort(key=lambda row: (row['due_date'], row['status'] != 'Upcoming'))
    profile = LandlordProfile.objects.filter(landlord=request.user).first()
    currency_symbol = get_symbol(profile.currency) if profile and profile.currency else ''
    return render(request,'landload/view_tenant_dashboad.html',{'form':form,'tenant_id':id,'tenant_obj':tenant_obj,'more_fun':True,
                                                      'saved_model_id': tenant_obj.room.id if tenant_obj.room else None,
    'saved_property_id': tenant_obj.property.id if tenant_obj.property else None,'property':property,'is_tenant':True,
    'total_paid':total_paid, 'pending_dues':pending_dues, 'total_dues':total_dues,
    'late_payment_count':late_payment_count, 'currency_symbol':currency_symbol,
    'tenant_payments':tenant_payment_rows, 'tenant_rows':tenant_rows})

@login_required(login_url='/')
def tenant_move_out(request, id):
    tenant_obj = get_object_or_404(
        Tenant.objects.select_related('user', 'property', 'room'),
        pk=id, landload=request.user,
    )
    today = localdate()
    payments = Payment.objects.filter(
        landload=request.user, property=tenant_obj.property, is_active=True,
        tenant_name__iexact=f'{tenant_obj.user.first_name} {tenant_obj.user.last_name}'.strip(),
    ) if tenant_obj.property and tenant_obj.user else Payment.objects.none()
    latest_payment = payments.order_by('-paid_date', '-paid_time', '-id').first()

    # Match the tenant list's cycle-specific rent balance calculation.
    balance_due = 0
    if tenant_obj.tenant_status == 'Active' and tenant_obj.rent > 0 and tenant_obj.property and (not tenant_obj.move_in_date or tenant_obj.move_in_date <= today):
        balance_due = tenant_due_balance(tenant_obj, today)

    if request.method == 'POST':
        move_out_date = parse_date(request.POST.get('move_out_date', ''))
        notice_accepted = request.POST.get('notice_accepted')
        if not move_out_date:
            messages.error(request, 'Enter a valid move-out date.')
        elif move_out_date < (tenant_obj.move_in_date or move_out_date):
            messages.error(request, 'Move-out date cannot be before the move-in date.')
        elif notice_accepted not in ('yes', 'no'):
            messages.error(request, 'Choose whether the notice period is accepted.')
        else:
            tenant_obj.move_out_date = move_out_date
            tenant_obj.move_out_notice_accepted = notice_accepted == 'yes'
            tenant_obj.tenant_status = 'Moved out'
            tenant_obj.is_active = False
            tenant_obj.save(update_fields=['move_out_date', 'move_out_notice_accepted', 'tenant_status', 'is_active'])
            messages.success(request, 'Tenant move-out has been recorded.')
            return redirect('landload:tenant')

    landlord_profile = LandlordProfile.objects.filter(landlord=request.user).first()
    symbol = get_symbol(landlord_profile.currency) if landlord_profile and landlord_profile.currency else ''
    return render(request, 'landload/tenant_move_out.html', {
        'tenant_obj': tenant_obj, 'balance_due': balance_due, 'latest_payment': latest_payment,
        'symbol': symbol, 'today': today,
    })

@login_required(login_url='/')
def tenant_update(request,id):
    tenant_obj = get_object_or_404(
        Tenant.objects.select_related('user', 'property', 'room'), pk=id, landload=request.user,
    )
    user = tenant_obj.user
    initial = {
        'first_name': user.first_name if user else '',
        'last_name': user.last_name if user else '',
        'email': user.email if user else '',
        'phone_number': user.phone_number if user else '',
        'property': tenant_obj.property_id, 'room': tenant_obj.room_id,
        'move_in_date': tenant_obj.move_in_date, 'term_agreed': tenant_obj.term_agreed,
        'rent': tenant_obj.rent, 'discount': tenant_obj.discount, 'deposit': tenant_obj.deposit,
        'rent_due_day': tenant_obj.rent_due_day, 'tenant_status': tenant_obj.tenant_status,
    }
    if request.method == 'POST':
        form = ManagerTenantForm(
            request.POST, landlord=request.user, tenant_instance=tenant_obj,
        )
        if form.is_valid():
            data = form.cleaned_data
            with transaction.atomic():
                user = tenant_obj.user
                if user is None:
                    user = CustomUser(
                        email=data['email'], token=get_random_string(16),
                        description='', role='tenant', is_verify=True,
                    )
                    user.set_unusable_password()
                user.first_name = data['first_name']
                user.last_name = data['last_name']
                user.phone_number = data['phone_number']
                user.email = data['email']
                user.save()
                tenant_obj.user = user
                tenant_obj.property = data['property']
                tenant_obj.room = data['room']
                tenant_obj.move_in_date = data['move_in_date']
                tenant_obj.term_agreed = data['term_agreed']
                tenant_obj.rent = data['rent']
                tenant_obj.discount = data.get('discount') or 0
                tenant_obj.deposit = data['deposit']
                tenant_obj.rent_due_day = data['rent_due_day']
                tenant_obj.tenant_status = data['tenant_status']
                tenant_obj.is_active = data['tenant_status'] == 'Active'
                tenant_obj.save()
            messages.success(request, f'Tenant has been updated successfully!')
            return redirect('landload:tenant_view', id=tenant_obj.id)
        else:
            error_messages = '<br>'.join(
                [f"{error}" for field_errors in form.errors.values() for error in field_errors]
            )
            messages.error(request, mark_safe(error_messages))
    else:
        form = ManagerTenantForm(landlord=request.user, tenant_instance=tenant_obj, initial=initial)
    selected_room_id = form.data.get('room') if form.is_bound else tenant_obj.room_id
    tenant_documents = list(TenantDocument.objects.filter(tenant=tenant_obj).order_by('id'))
    for document in tenant_documents:
        document.file_url = reverse('landload:tenant_document_file', kwargs={
            'tenant_id': tenant_obj.id, 'field_name': f'document-{document.id}',
        })
    return render(request, 'landload/tenant_wizard.html', {
        'form': form, 'tenant_id': id, 'tenant_obj': tenant_obj, 'step': 1,
        'is_tenant': True, 'is_update': True, 'is_record_flow': True,
        'selected_room_id': selected_room_id,
        'tenant_documents': tenant_documents,
    })

@login_required(login_url='/')
def deactivate_tenant(request,pk):
    obj=get_object_or_404(Tenant, id=pk, landload=request.user)
    obj.is_active=False
    obj.tenant_status='Inactive'
    obj.save()
    return JsonResponse(True,safe=False)

@login_required(login_url='/')
def tenant_invite_add(request):
    property = Property.objects.filter(landload=request.user,is_active=True)
    form=TenantInviteForm()
    if request.method == "POST":
        post_data = request.POST.copy()
        post_data['is_active']=True
        form = TenantInviteForm(post_data,request.FILES)
        if form.is_valid():
            email = form.cleaned_data['email']
            # if CustomUser.objects.filter(email=email).exists():
            #    messages.error(request, f'Email already exixts')
            #    return redirect('landload:tenant')
            user , created = CustomUser.objects.get_or_create(email=email,defaults={
                                    'password': 'Root@123', 
                                    'role': 'tenant'
                                })
            if created:
                
                user.set_password('Root@123')
                user.is_verify=True
                user.save()
            tenant = form.save(commit=False)
            tenant.user = user
            tenant.landload = request.user
            tenant.save()
            token = get_random_string(16)
            TenentProfileVerify(tenant=tenant, link=token).save()
            temp_url=redirect('tenant:tenantverify', id=token)
            token = 'http://'+str(get_current_site(request).domain)+str(temp_url.url)
            tenant_invitation_email(user.first_name if user.first_name else ''+' '+user.last_name if user.last_name else "",
            user.email,request.user,token,tenant,landload_id=request.user.id)
            messages.success(request, f'Tenant has been Created successfully!')
            return redirect('landload:tenant')
        else:
            error_messages = '<br>'.join(
                [f"{error}" for field_errors in form.errors.values() for error in field_errors]
            )
            messages.error(request, mark_safe(error_messages))

    return render(request,'landload/add_invite_tenant.html',{'form':form,'property':property,'is_tenant':True})

@login_required(login_url='/')
def dues(request):
    today = localdate()
    tenants = Tenant.objects.filter(
        landload=request.user, is_active=True, tenant_status='Active', property__is_active=True,
    ).select_related('user', 'property', 'room').order_by('user__first_name', 'user__last_name')
    property_ids = [value for value in request.GET.get('properties', '').split(',') if value.isdigit()]
    room_ids = [value for value in request.GET.get('rooms', '').split(',') if value.isdigit()]
    tenant_ids = [value for value in request.GET.get('tenants', '').split(',') if value.isdigit()]
    if property_ids:
        tenants = tenants.filter(property_id__in=property_ids)
    if room_ids:
        tenants = tenants.filter(room_id__in=room_ids)
    if tenant_ids:
        tenants = tenants.filter(id__in=tenant_ids)

    rows = []
    for tenant in tenants:
        due_summary = tenant_due_summary(tenant, today)
        balance = due_summary['balance']
        if balance <= 0.009:
            continue
        full_name = (f'{tenant.user.first_name} {tenant.user.last_name}'.strip() or tenant.user.email) if tenant.user else tenant.custom_id
        latest_rent_payment = Payment.objects.filter(
            landload=request.user, property=tenant.property, tenant_name__iexact=full_name,
            is_active=True, payment_type='Rent Due', m_for__in=['Weekly Rent', 'Bi-Weekly Rent', 'Monthly Rent', 'Daily Rent'],
        ).order_by('-paid_date', '-paid_time', '-id').first()
        frequency = latest_rent_payment.m_for if latest_rent_payment else ''
        if not frequency:
            try:
                frequency = 'Weekly Rent' if tenant.property.financials.collect_rent == 'Weekly' else 'Monthly Rent'
            except (FinancialBreakdown.DoesNotExist, AttributeError):
                frequency = 'Monthly Rent'
        cycle_count = due_summary['cycles_due']
        due_since = due_summary['oldest_due'] or today
        rows.append({
            'tenant': tenant, 'name': full_name, 'balance': balance, 'frequency': frequency,
            'cycle_count': cycle_count, 'due_since': due_since,
            'days_due': max((today - due_since).days, 0),
        })
    rows.sort(key=lambda row: row['balance'], reverse=True)
    total_dues = round(sum(row['balance'] for row in rows), 2)
    highest_due = rows[0] if rows else None
    longest_due = max(rows, key=lambda row: (row['days_due'], row['balance']), default=None)
    properties = Property.objects.filter(landload=request.user, is_active=True).order_by('property_name')
    rooms = Rooms.objects.filter(property__landload=request.user).select_related('property').order_by('room_count')
    filter_tenants = Tenant.objects.filter(
        landload=request.user, is_active=True, tenant_status='Active', property__is_active=True,
    ).select_related('user').order_by('user__first_name', 'user__last_name')
    profile = LandlordProfile.objects.filter(landlord=request.user).first()
    return render(request, 'landload/dues.html', {
        'rows': rows, 'total_dues': total_dues, 'tenant_count': len(rows),
        'highest_due': highest_due, 'longest_due': longest_due,
        'properties': properties, 'rooms': rooms, 'dues_tenants': filter_tenants,
        'symbol': get_symbol(profile.currency) if profile and profile.currency else '',
        'is_dues': True,
    })


@login_required(login_url='/')
def dues_send_message(request, tenant_id):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)
    tenant = get_object_or_404(Tenant.objects.select_related('user', 'property'), pk=tenant_id, landload=request.user, is_active=True)
    if not tenant.user or not tenant.user.email:
        return JsonResponse({'error': 'The tenant does not have an email address on their account.'}, status=400)
    message_body = (request.POST.get('message') or '').strip()
    if not message_body:
        return JsonResponse({'error': 'Enter a message before sending.'}, status=400)
    tenant_name = tenant.user.get_full_name().strip() or tenant.user.email
    try:
        send_mail(
            f'Rent dues reminder - {tenant.property.property_name}',
            f'Hello {tenant_name},\n\n{message_body}', None, [tenant.user.email], fail_silently=False,
        )
    except Exception:
        return JsonResponse({'error': 'The message could not be sent. Check the email configuration and try again.'}, status=500)
    return JsonResponse({'success': True, 'message': f'Message sent to {tenant.user.email}.'})


@login_required(login_url='/')
@transaction.atomic
def dues_mark_loss(request, tenant_id):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)
    tenant = get_object_or_404(Tenant.objects.select_for_update().select_related('user'), pk=tenant_id, landload=request.user, is_active=True, tenant_status='Active')
    amount = tenant_due_balance(tenant, localdate())
    if amount <= 0:
        return JsonResponse({'error': 'This tenant has no outstanding dues to mark as a loss.'}, status=400)
    DuesWriteOff.objects.create(
        tenant=tenant, amount=amount, landload=request.user,
        reason=(request.POST.get('reason') or 'Marked as loss').strip()[:255],
    )
    return JsonResponse({'success': True, 'message': f'{get_symbol((LandlordProfile.objects.filter(landlord=request.user).values_list("currency", flat=True).first() or ""))}{amount:,.2f} marked as loss.'})


@login_required(login_url='/')
def payment(request):
    query = request.GET.get('q', '')
    dues = Payment.objects.filter(landload=request.user,is_active=True)
    if query:
        dues = dues.filter(
            Q(tenant_name__icontains=query) |
            Q(custom_id__icontains=query) |
            Q(property__landlord_name__icontains=query) |
            Q(property__property_name__icontains=query)
        )
    landlord_profile = LandlordProfile.objects.filter(landlord=request.user).first()
    currency_symbol = get_symbol(landlord_profile.currency) if landlord_profile and landlord_profile.currency else ''
    properties = Property.objects.filter(landload=request.user, is_active=True).order_by('property_name')
    rooms = Rooms.objects.filter(property__landload=request.user).select_related('property').order_by('room_count')
    payment_tenants = list(Payment.objects.filter(landload=request.user, is_active=True)
                          .values_list('tenant_name', flat=True).distinct().order_by('tenant_name'))
    return render(request,'landload/payment.html',{
        'dues':dues,'search_field':True,'is_payment':True, 'symbol':currency_symbol,
        'properties': properties, 'rooms': rooms, 'payment_tenants': payment_tenants,
    })


@login_required(login_url='/')
def payment_send_message(request, pk):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)
    payment_obj = get_object_or_404(Payment.objects.select_related('property'), pk=pk, landload=request.user, is_active=True)
    tenant = next((candidate for candidate in Tenant.objects.filter(
        landload=request.user, property=payment_obj.property,
    ).select_related('user') if candidate.user and
        candidate.user.get_full_name().strip().casefold() == payment_obj.tenant_name.strip().casefold()), None)
    if not tenant or not tenant.user or not tenant.user.email:
        return JsonResponse({'error': 'The tenant does not have an email address on their account.'}, status=400)
    message_body = (request.POST.get('message') or '').strip()
    if not message_body:
        return JsonResponse({'error': 'Enter a message before sending.'}, status=400)
    tenant_name = tenant.user.get_full_name().strip() or tenant.user.email
    try:
        send_mail(
            f'Message about payment {payment_obj.custom_id}',
            f'Hello {tenant_name},\n\n{message_body}\n\nRegarding payment {payment_obj.custom_id}.',
            None, [tenant.user.email], fail_silently=False,
        )
    except Exception:
        return JsonResponse({'error': 'The message could not be sent. Check the email configuration and try again.'}, status=500)
    return JsonResponse({'success': True, 'message': f'Message sent to {tenant.user.email}.'})


@login_required(login_url='/')
def payment_comment_reference(request, pk):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)
    payment_obj = get_object_or_404(Payment, pk=pk, landload=request.user, is_active=True)
    payment_obj.comment_reference = (request.POST.get('comment_reference') or '').strip()
    payment_obj.save(update_fields=['comment_reference'])
    return JsonResponse({'success': True, 'message': 'Comment/reference saved.'})

@login_required(login_url='/')
def payment_add(request):
    property = Property.objects.filter(landload=request.user,is_active=True)
    initial = {}
    preselected_tenant = None
    preselected_cycles = []
    if request.method == 'GET' and request.GET.get('tenant_id', '').isdigit():
        preselected_tenant = Tenant.objects.filter(
            pk=request.GET['tenant_id'], landload=request.user, is_active=True, tenant_status='Active',
        ).select_related('user', 'property', 'room').first()
        if preselected_tenant:
            tenant_name = (f'{preselected_tenant.user.first_name} {preselected_tenant.user.last_name}'.strip() or preselected_tenant.user.email) if preselected_tenant.user else preselected_tenant.custom_id
            due_summary = tenant_due_summary(preselected_tenant, localdate())
            preselected_cycles = due_summary['due_cycle_starts']
            frequency_map = {'Weekly': 'Weekly Rent', 'Bi-Weekly': 'Bi-Weekly Rent', 'Monthly': 'Monthly Rent', 'Daily': 'Daily Rent'}
            initial = {
                'property': preselected_tenant.property_id, 'room': preselected_tenant.room_id,
                'tenant_name': tenant_name, 'payment_type': 'Rent Due',
                'm_for': frequency_map.get(preselected_tenant.rent_due_day, 'Monthly Rent'),
            }
    form = PaymentForm(landlord=request.user, initial=initial)
    if request.method == "POST":
        post_data = request.POST.copy()
        form = PaymentForm(post_data, request.FILES, landlord=request.user)
        if form.is_valid():
            property_obj = form.save(commit=False)
            property_obj.period_starts = form.cleaned_data.get('period_starts', [])
            if property_obj.payment_type != 'Rent Due':
                property_obj.m_for = property_obj.payment_type
                property_obj.period_start = None
            property_obj.landload = request.user
            property_obj.is_active = True
            property_obj.save()
            messages.success(request, f'Record has been Created successfully!')
            return redirect('landload:dues' if request.GET.get('return_to') == 'dues' else 'landload:payment')
        else:
            # print('errr',form.errors)
            error_messages = '<br>'.join(
                [f"{error}" for field_errors in form.errors.values() for error in field_errors]
            )
            messages.error(request, mark_safe(error_messages))
    selected_property_id = form.data.get('property') if form.is_bound else (preselected_tenant.property_id if preselected_tenant else None)
    if not selected_property_id:
        selected_property_id = None
    try:
        selected_property_id = int(selected_property_id) if selected_property_id else None
    except (TypeError, ValueError):
        selected_property_id = None
    selected_room_id = form.data.get('room') if form.is_bound else (preselected_tenant.room_id if preselected_tenant else None)
    try:
        selected_room_id = int(selected_room_id) if selected_room_id else None
    except (TypeError, ValueError):
        selected_room_id = None
    rooms = Rooms.objects.filter(property_id=selected_property_id, property__landload=request.user) if selected_property_id else Rooms.objects.none()
    return render(request,'landload/add_payment.html',{
        'form':form, 'property':property, 'rooms':rooms, 'is_payment':True,
        'selected_property_id':selected_property_id, 'selected_room_id':selected_room_id,
        'selected_tenant_name':form.data.get('tenant_name', '') if form.is_bound else (initial.get('tenant_name', '')),
        'selected_period_start':form.data.get('period_start', '') if form.is_bound else (preselected_cycles[0] if preselected_cycles else ''),
        'selected_period_starts_json':form.data.get('period_starts', '[]') if form.is_bound else json.dumps(preselected_cycles),
        'has_preselected_tenant':bool(preselected_tenant),
    })

@login_required(login_url='/')
def payment_view(request,id):
    property = Property.objects.filter(landload=request.user,is_active=True)
    property_obj = get_object_or_404(Payment, custom_id=id)
    form = PaymentReadOnlyForm(instance=property_obj, landlord=request.user)
    rooms=Rooms.objects.filter(property=property_obj.property)
    return render(request,'landload/add_payment.html',{
        'form':form, 'property_id':id, 'property_obj':property_obj, 'more_fun':True,
        'property':property, 'rooms':rooms, 'is_payment':True,
        'selected_property_id':property_obj.property_id, 'selected_room_id':property_obj.room_id,
        'selected_tenant_name':property_obj.tenant_name,
        'selected_period_start':property_obj.period_start.isoformat() if property_obj.period_start else '',
        'selected_period_starts_json':json.dumps(property_obj.period_starts or ([property_obj.period_start.isoformat()] if property_obj.period_start else [])),
        'is_existing_payment':True, 'has_saved_proof':bool(property_obj.proof),
        'has_saved_description':bool(property_obj.for_description), 'has_saved_reference':bool(property_obj.comment_reference),
    })

@login_required(login_url='/')
def payment_update(request,id):
    property = Property.objects.filter(landload=request.user,is_active=True)
    property_obj = get_object_or_404(Payment, pk=id)
    if request.method == 'POST':
        post_data = request.POST.copy()
        form = PaymentForm(post_data, request.FILES, instance=property_obj, landlord=request.user)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.period_starts = form.cleaned_data.get('period_starts', [])
            if obj.payment_type != 'Rent Due':
                obj.m_for = obj.payment_type
                obj.period_start = None
            obj.landload = request.user
            obj.is_active = True
            obj.save()
            

            messages.success(request, f'Record has been updated successfully!')
            return redirect('landload:payment')
        else:
            error_messages = '<br>'.join(
                [f"{error}" for field_errors in form.errors.values() for error in field_errors]
            )
            messages.error(request, mark_safe(error_messages))
    else:
        form = PaymentForm(instance=property_obj, landlord=request.user)
    selected_property_id = form.data.get('property') if form.is_bound else property_obj.property_id
    selected_room_id = form.data.get('room') if form.is_bound else property_obj.room_id
    try:
        selected_property_id = int(selected_property_id) if selected_property_id else None
    except (TypeError, ValueError):
        selected_property_id = None
    try:
        selected_room_id = int(selected_room_id) if selected_room_id else None
    except (TypeError, ValueError):
        selected_room_id = None
    rooms = Rooms.objects.filter(property_id=selected_property_id, property__landload=request.user) if selected_property_id else Rooms.objects.none()
    return render(request,'landload/add_payment.html',{
        'form':form, 'property_id':id, 'property_obj':property_obj, 'property':property,
        'rooms':rooms, 'is_payment':True, 'selected_property_id':selected_property_id,
        'selected_room_id':selected_room_id,
        'selected_tenant_name':form.data.get('tenant_name', property_obj.tenant_name) if form.is_bound else property_obj.tenant_name,
        'selected_period_start':form.data.get('period_start', '') if form.is_bound else (property_obj.period_start.isoformat() if property_obj.period_start else ''),
        'selected_period_starts_json':form.data.get('period_starts', '[]') if form.is_bound else json.dumps(property_obj.period_starts or ([property_obj.period_start.isoformat()] if property_obj.period_start else [])),
        'is_existing_payment':True, 'has_saved_proof':bool(property_obj.proof),
        'has_saved_description':bool(property_obj.for_description), 'has_saved_reference':bool(property_obj.comment_reference),
    })


@login_required(login_url='/')
def deactivate_payment(request,id):
    obj=Payment.objects.get(custom_id=id)
    obj.is_active=False
    obj.save()
    return JsonResponse(True,safe=False)

@login_required(login_url='/')
def expense(request):
    query = request.GET.get('q', '')
    # print('*'*1000)
    # print(query)
    dues = Expenses.objects.filter(landload=request.user,is_active=True)
    if query:
        dues = dues.filter(
            Q(tenant_name__icontains=query) |
            Q(custom_id__icontains=query) |
            Q(property__property_name__icontains=query) |
            Q(property__landlord_name__icontains=query)
        )
    landlord_profile = LandlordProfile.objects.filter(landlord=request.user).first()
    currency_symbol = get_symbol(landlord_profile.currency) if landlord_profile and landlord_profile.currency else ''
    properties = Property.objects.filter(landload=request.user, is_active=True).order_by('property_name')
    rooms = Rooms.objects.filter(property__landload=request.user).select_related('property').order_by('room_count')
    expense_tenants = list(Expenses.objects.filter(landload=request.user, is_active=True)
                           .values_list('tenant_name', flat=True).distinct().order_by('tenant_name'))
    return render(request,'landload/expense.html',{
        'dues':dues, 'search_field':True, 'is_expence':True, 'symbol':currency_symbol,
        'properties':properties, 'rooms':rooms, 'expense_tenants':expense_tenants,
    })

@login_required(login_url='/')
def expense_add(request):
    property = Property.objects.filter(landload=request.user,is_active=True)
    form = ExpensesForm(landlord=request.user)
    if request.method == "POST":
        form = ExpensesForm(request.POST, request.FILES, landlord=request.user)
        if form.is_valid():
            expense_obj = form.save(commit=False)
            expense_obj.landload = request.user
            expense_obj.is_active = True
            expense_obj.save()
            messages.success(request, f'Expense has been Created successfully!')
            return redirect('landload:expense')
        else:
            # print('errr',form.errors)
            error_messages = '<br>'.join(
                [f"{error}" for field_errors in form.errors.values() for error in field_errors]
            )
            messages.error(request, mark_safe(error_messages))
    selected_property_id = form.data.get('property') if form.is_bound else None
    try:
        selected_property_id = int(selected_property_id) if selected_property_id else None
    except (TypeError, ValueError):
        selected_property_id = None
    selected_room_id = form.data.get('room') if form.is_bound else None
    try:
        selected_room_id = int(selected_room_id) if selected_room_id else None
    except (TypeError, ValueError):
        selected_room_id = None
    rooms = Rooms.objects.filter(property_id=selected_property_id, property__landload=request.user) if selected_property_id else Rooms.objects.none()
    return render(request, 'landload/add_expense.html', {
        'form': form, 'property': property, 'rooms': rooms, 'is_expence': True,
        'selected_property_id': selected_property_id, 'selected_room_id': selected_room_id,
        'selected_tenant_name': form.data.get('tenant_name', '') if form.is_bound else '',
        'selected_period_start': form.data.get('period_start', '') if form.is_bound else '',
    })

@login_required(login_url='/')
def expense_view(request,id):
    property = Property.objects.filter(landload=request.user,is_active=True)
    property_obj = get_object_or_404(Expenses, custom_id=id, landload=request.user)
    form = ExpensesReadOnlyForm(instance=property_obj, landlord=request.user)
    rooms=Rooms.objects.filter(property=property_obj.property)
    return render(request, 'landload/add_expense.html', {
        'form': form, 'property_id': id, 'property_obj': property_obj, 'more_fun': True,
        'property': property, 'rooms': rooms, 'is_expence': True,
        'selected_property_id': property_obj.property_id, 'selected_room_id': property_obj.room_id,
        'selected_tenant_name': property_obj.tenant_name,
        'selected_period_start': property_obj.period_start.isoformat() if property_obj.period_start else '',
    })

@login_required(login_url='/')
def expense_update(request,id):
    property = Property.objects.filter(landload=request.user,is_active=True)
    property_obj = get_object_or_404(Expenses, pk=id, landload=request.user)
    if request.method == 'POST':
        form = ExpensesForm(request.POST, request.FILES, instance=property_obj, landlord=request.user)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.landload = request.user
            obj.is_active = True
            obj.save()

            messages.success(request, f'Expenses has been updated successfully!')
            return redirect('landload:expense')
        else:
            error_messages = '<br>'.join(
                [f"{error}" for field_errors in form.errors.values() for error in field_errors]
            )
            messages.error(request, mark_safe(error_messages))
    else:
        form = ExpensesForm(instance=property_obj, landlord=request.user)
    selected_property_id = form.data.get('property') if form.is_bound else property_obj.property_id
    selected_room_id = form.data.get('room') if form.is_bound else property_obj.room_id
    try:
        selected_property_id = int(selected_property_id) if selected_property_id else None
    except (TypeError, ValueError):
        selected_property_id = None
    try:
        selected_room_id = int(selected_room_id) if selected_room_id else None
    except (TypeError, ValueError):
        selected_room_id = None
    rooms = Rooms.objects.filter(property_id=selected_property_id, property__landload=request.user) if selected_property_id else Rooms.objects.none()
    return render(request, 'landload/add_expense.html', {
        'form': form, 'property_id': id, 'property_obj': property_obj, 'property': property,
        'rooms': rooms, 'is_expence': True, 'selected_property_id': selected_property_id,
        'selected_room_id': selected_room_id,
        'selected_tenant_name': form.data.get('tenant_name', property_obj.tenant_name) if form.is_bound else property_obj.tenant_name,
        'selected_period_start': form.data.get('period_start', '') if form.is_bound else (property_obj.period_start.isoformat() if property_obj.period_start else ''),
    })


@login_required(login_url='/')
def deactivate_expense(request,id):
    obj=get_object_or_404(Expenses, custom_id=id, landload=request.user)
    obj.is_active=False
    obj.save()
    return JsonResponse(True,safe=False)

@login_required(login_url='/')
def expenses_list(request):
    data = []
    expenses = Expenses.objects.filter(
        landload=request.user, is_active=True
    )
    start_date = parse_date(request.GET.get('start_date', ''))
    end_date = parse_date(request.GET.get('end_date', ''))
    if start_date:
        expenses = expenses.filter(paid_date__gte=start_date)
    if end_date:
        expenses = expenses.filter(paid_date__lte=end_date)
    property_ids = [value for value in request.GET.get('properties', '').split(',') if value.isdigit()]
    room_ids = [value for value in request.GET.get('rooms', '').split(',') if value.isdigit()]
    tenant_names = [value for value in request.GET.get('tenants', '').split('|') if value]
    if property_ids:
        expenses = expenses.filter(property_id__in=property_ids)
    if room_ids:
        expenses = expenses.filter(room_id__in=room_ids)
    if tenant_names:
        expenses = expenses.filter(tenant_name__in=tenant_names)
    total_amount = expenses.aggregate(total=Sum('amount'))['total'] or 0
    total_count = expenses.count()
    expenses = expenses.select_related('property', 'room').order_by('-paid_date', '-paid_time', '-id')
    for i, obj in enumerate(expenses, start=1):
        data.append({
            'sr': i,
            'id': obj.custom_id,
            'pk': obj.pk,
            'date': obj.paid_date.isoformat(),
            'time': obj.paid_time.strftime('%H:%M:%S') if obj.paid_time else '',
            'tenant_name': obj.tenant_name,
            'room': obj.room.room_count if obj.room else '',
            'property': obj.property.property_name,
            'amount': obj.amount,
            'for': obj.other_type if obj.payment_type == 'Others' and obj.other_type else obj.payment_type,
        })

    return JsonResponse({'data': data, 'total_amount': round(float(total_amount), 2), 'total_count': total_count})


@login_required(login_url='/')
def deposit(request):
    deposits = Deposit.objects.filter(landload=request.user, is_active=True).select_related(
        'tenant__user', 'property', 'room'
    ).order_by('-payment_date', '-id')
    properties = Property.objects.filter(landload=request.user, is_active=True).order_by('property_name')
    rooms = Rooms.objects.filter(property__landload=request.user).select_related('property').order_by('room_count')
    tenants = Tenant.objects.filter(
        landload=request.user, deposit_records__is_active=True
    ).select_related('user').distinct().order_by('user__first_name', 'user__last_name')
    landlord_profile = LandlordProfile.objects.filter(landlord=request.user).first()
    currency_symbol = get_symbol(landlord_profile.currency) if landlord_profile and landlord_profile.currency else ''
    return render(request, 'landload/deposit.html', {
        'deposits': deposits, 'properties': properties, 'rooms': rooms,
        'deposit_tenants': tenants, 'is_deposit': True, 'symbol': currency_symbol,
    })


@login_required(login_url='/')
def deposit_add(request):
    form = DepositForm(request.POST or None, request.FILES or None, landlord=request.user)
    if request.method == 'POST' and form.is_valid():
        obj = form.save(commit=False)
        obj.landload = request.user
        obj.is_active = True
        obj.save()
        messages.success(request, 'Deposit recorded successfully.')
        return redirect('landload:deposit')
    property_id = form.data.get('property') if form.is_bound else None
    room_id = form.data.get('room') if form.is_bound else None
    try:
        property_id = int(property_id) if property_id else None
    except (TypeError, ValueError):
        property_id = None
    try:
        room_id = int(room_id) if room_id else None
    except (TypeError, ValueError):
        room_id = None
    tenant_id = form.data.get('tenant') if form.is_bound else None
    properties = Property.objects.filter(landload=request.user, is_active=True)
    rooms = form.fields['room'].queryset
    return render(request, 'landload/add_deposit.html', {
        'form': form, 'property': properties, 'rooms': rooms, 'is_deposit': True,
        'selected_property_id': property_id, 'selected_room_id': room_id,
        'selected_tenant_id': tenant_id,
    })


@login_required(login_url='/')
def deposit_view(request, pk):
    obj = get_object_or_404(Deposit, pk=pk, landload=request.user, is_active=True)
    form = DepositReadOnlyForm(instance=obj, landlord=request.user)
    return render(request, 'landload/add_deposit.html', {
        'form': form, 'property': Property.objects.filter(landload=request.user, is_active=True),
        'rooms': form.fields['room'].queryset, 'deposit_obj': obj,
        'selected_property_id': obj.property_id, 'selected_room_id': obj.room_id,
        'selected_tenant_id': obj.tenant_id,
        'more_fun': True, 'is_deposit': True,
    })


@login_required(login_url='/')
def deposit_update(request, pk):
    obj = get_object_or_404(Deposit, pk=pk, landload=request.user, is_active=True)
    form = DepositForm(request.POST or None, request.FILES or None, instance=obj, landlord=request.user)
    if request.method == 'POST' and form.is_valid():
        updated = form.save(commit=False)
        updated.landload = request.user
        updated.save()
        messages.success(request, 'Deposit updated successfully.')
        return redirect('landload:deposit')
    property_id = form.data.get('property') if form.is_bound else obj.property_id
    room_id = form.data.get('room') if form.is_bound else obj.room_id
    try:
        property_id = int(property_id) if property_id else None
    except (TypeError, ValueError):
        property_id = None
    try:
        room_id = int(room_id) if room_id else None
    except (TypeError, ValueError):
        room_id = None
    tenant_id = form.data.get('tenant') if form.is_bound else obj.tenant_id
    return render(request, 'landload/add_deposit.html', {
        'form': form, 'property': Property.objects.filter(landload=request.user, is_active=True),
        'rooms': form.fields['room'].queryset, 'deposit_obj': obj,
        'selected_property_id': property_id, 'selected_room_id': room_id,
        'selected_tenant_id': tenant_id,
        'is_deposit': True,
    })


@login_required(login_url='/')
def deposit_delete(request, pk):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)
    obj = get_object_or_404(Deposit, pk=pk, landload=request.user, is_active=True)
    obj.is_active = False
    obj.save(update_fields=['is_active'])
    messages.success(request, 'Deposit record deleted.')
    return redirect('landload:deposit')


@login_required(login_url='/')
def deposit_mark_closed(request, pk):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)
    obj = get_object_or_404(Deposit, pk=pk, landload=request.user, is_active=True)
    if obj.status != 'Closed':
        obj.status = 'Closed'
        obj.save(update_fields=['status'])
        messages.success(request, f'Deposit {obj.custom_id} marked closed.')
    return redirect('landload:deposit')


@login_required(login_url='/')
def deposit_mark_open(request, pk):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)
    obj = get_object_or_404(Deposit, pk=pk, landload=request.user, is_active=True)
    if obj.status != 'Open':
        obj.status = 'Open'
        obj.save(update_fields=['status'])
        messages.success(request, f'Deposit {obj.custom_id} marked open.')
    return redirect('landload:deposit')


@login_required(login_url='/')
def deposit_send_message(request, pk):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)
    obj = get_object_or_404(
        Deposit.objects.select_related('tenant__user'), pk=pk,
        landload=request.user, is_active=True
    )
    message_body = (request.POST.get('message') or '').strip()
    if not message_body:
        messages.error(request, 'Enter a message before sending.')
    elif not obj.tenant.user or not obj.tenant.user.email:
        messages.error(request, 'This tenant does not have an email address on their account.')
    else:
        tenant_name = obj.tenant.user.get_full_name().strip() or obj.tenant.user.email
        subject = f'Message regarding deposit {obj.custom_id}'
        body = f'Hello {tenant_name},\n\n{message_body}\n\nRegarding deposit {obj.custom_id}.'
        try:
            send_mail(subject, body, None, [obj.tenant.user.email], fail_silently=False)
            messages.success(request, f'Message sent to {obj.tenant.user.email}.')
        except Exception:
            messages.error(request, 'The message could not be sent. Please check your email configuration and try again.')
    return redirect('landload:deposit')


@login_required(login_url='/')
def discount(request):
    discounts = Discount.objects.filter(landload=request.user, is_active=True).select_related(
        'tenant__user', 'property', 'room'
    ).order_by('-date', '-id')
    properties = Property.objects.filter(landload=request.user, is_active=True).order_by('property_name')
    rooms = Rooms.objects.filter(property__landload=request.user).select_related('property').order_by('room_count')
    tenants = Tenant.objects.filter(
        landload=request.user, discount_records__is_active=True
    ).select_related('user').distinct().order_by('user__first_name', 'user__last_name')
    landlord_profile = LandlordProfile.objects.filter(landlord=request.user).first()
    currency_symbol = get_symbol(landlord_profile.currency) if landlord_profile and landlord_profile.currency else ''
    return render(request, 'landload/discount.html', {
        'discounts': discounts, 'properties': properties, 'rooms': rooms,
        'discount_tenants': tenants, 'is_discount': True, 'symbol': currency_symbol,
    })


@login_required(login_url='/')
def discount_add(request):
    initial = {}
    if request.method == 'GET':
        for field in ('property', 'room', 'tenant'):
            value = request.GET.get(field)
            if value and value.isdigit():
                initial[field] = int(value)
    form = DiscountForm(request.POST if request.method == 'POST' else None, initial=initial, landlord=request.user)
    if request.method == 'POST' and form.is_valid():
        obj = form.save(commit=False)
        obj.landload = request.user
        obj.is_active = True
        obj.save()
        messages.success(request, 'Discount applied successfully.')
        return redirect('landload:discount')
    return render(request, 'landload/add_discount.html', {
        'form': form, 'is_discount': True,
        'selected_property_id': form.data.get('property') if form.is_bound else initial.get('property', ''),
        'selected_room_id': form.data.get('room') if form.is_bound else initial.get('room', ''),
        'selected_tenant_id': form.data.get('tenant') if form.is_bound else initial.get('tenant', ''),
    })


@login_required(login_url='/')
def discount_update(request, pk):
    obj = get_object_or_404(Discount, pk=pk, landload=request.user, is_active=True)
    form = DiscountForm(request.POST or None, instance=obj, landlord=request.user)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Discount updated successfully.')
        return redirect('landload:discount')
    return render(request, 'landload/add_discount.html', {
        'form': form, 'discount_obj': obj, 'is_discount': True,
        'selected_property_id': form.data.get('property') if form.is_bound else obj.property_id,
        'selected_room_id': form.data.get('room') if form.is_bound else obj.room_id,
        'selected_tenant_id': form.data.get('tenant') if form.is_bound else obj.tenant_id,
    })


@login_required(login_url='/')
def discount_delete(request, pk):
    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)
    obj = get_object_or_404(Discount, pk=pk, landload=request.user, is_active=True)
    obj.is_active = False
    obj.save(update_fields=['is_active'])
    messages.success(request, 'Discount deleted.')
    return redirect('landload:discount')

def email_settings_view(request):
    email_settings, created = EmailSettings.objects.get_or_create(landlord=request.user)

    if request.method == 'POST':
        form = EmailSettingsForm(request.POST, instance=email_settings)
        if form.is_valid():
            form.save()
            return redirect('landload:email_setting') 
    else:
        form = EmailSettingsForm(instance=email_settings)

    return render(request, 'landload/email_settings.html', {'form': form})


