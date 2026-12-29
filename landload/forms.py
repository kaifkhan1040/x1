from django import forms
from users.models import CustomUser
from django.forms import EmailInput
from django.forms import ModelForm, TextInput, EmailInput, CharField, PasswordInput, ChoiceField, BooleanField, \
    NumberInput, DateInput
from .models import Property,Rooms,Tenant,Payment,FinancialBreakdown,Expenses,Deposit,Discount,AddressHistory,EmailSettings,LandlordProfile
from django.forms.widgets import FileInput
from django.core.validators import FileExtensionValidator
from django.core.exceptions import ValidationError
from django.utils.dateparse import parse_date
import json
import calendar

class PropertyForm(ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['property_name'].widget.attrs.update({'class': 'form-control valid'})
        self.fields['landlord_name'].widget.attrs.update({'class': 'form-control valid'})
        self.fields['address_1'].widget.attrs.update({'class': 'form-control valid'})
        self.fields['address_2'].widget.attrs.update({'class': 'form-control valid'})
        self.fields['city'].widget.attrs.update({'class': 'form-control valid'})
        self.fields['postcode'].widget.attrs.update({'class': 'form-control valid'})
        self.fields['property_type'].widget.attrs.update({'class': 'form-select valid'})
        self.fields['property_status'].widget.attrs.update({'class': 'form-select valid'})
        self.fields['number_of_flat'].widget.attrs.update({'class': 'form-select valid','required':True})
        self.fields['created_at'].widget.attrs.update({'class': 'form-select valid','required':False})
        self.fields['display_order'].widget.attrs.update({'class': 'form-control valid', 'min': 1, 'step': 1})
        self.fields['cost'].widget.attrs.update({'class': 'form-control valid'})
        self.fields['start_date'].widget.attrs.update({'class': 'form-control valid'})
        self.fields['property_description'].widget.attrs.update({'class': 'form-control valid','rows': 5})
        self.fields['end_date'].widget.attrs.update({'class': 'form-control valid'})
        self.fields['prop_thumbnail'].widget.attrs.update({'class': 'form-control valid'})
        
        self.fields['rental_type'].choices = [
    choice for choice in self.fields['rental_type'].choices if choice[0] != ''
]
        # self.fields['rental_type'].widget.attrs.update({'class': 'form-control valid'})

    def clean_property_name(self):
        return self.cleaned_data['property_name'].strip().title()

    def clean_postcode(self):
        postcode = self.cleaned_data['postcode']
        return ''.join(postcode.split()).upper()

    def clean_property_status(self):
        return self.cleaned_data.get('property_status') or getattr(self.instance, 'property_status', 'Active')

    def clean_display_order(self):
        display_order = self.cleaned_data.get('display_order')
        if not display_order or display_order < 1:
            raise ValidationError('Enter a positive display order.')
        existing = Property.objects.filter(display_order=display_order)
        if self.instance.pk:
            existing = existing.exclude(pk=self.instance.pk)
        if existing.exists():
            raise ValidationError('This display order is already used by another property.')
        return display_order

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.is_active = instance.property_status == 'Active'
        if commit:
            instance.save()
            self.save_m2m()
        return instance
        
        
    class Meta:
            model = Property
            fields = "__all__"
            widgets = {
            'start_date':DateInput(attrs={
                'type': 'date',
                'class': "form-control mb-2",}),
             'end_date':DateInput(attrs={
                'type': 'date',
                'class': "form-control mb-2",
                'placeholder':"date hai"}),
                'rental_type': forms.RadioSelect(attrs={'class': 'form-check-input'}),
                }
            
class PropertyReadOnlyForm(PropertyForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['readonly'] = True
            field.widget.attrs['disabled'] = True



class FinancialBreakdownform(ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = 'form-control valid'
        self.fields['other'].widget.attrs.update({'class': 'custom-control-input',"id":'customCheck1'})
        self.fields['collect_rent'].choices = [
            choice for choice in self.fields['collect_rent'].choices if choice[0] != ''
            ]
        self.fields['collect_rent'].widget.attrs.update({'class': 'form-check-input'})

    class Meta:
            model = FinancialBreakdown
            fields = "__all__"
            widgets = {
                'collect_rent': forms.RadioSelect(attrs={'class': 'form-check-input'}),
                }
            
class FinancialBreakdownReadOnlyform(FinancialBreakdownform):
     def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['readonly'] = True
            field.widget.attrs['disabled'] = True

class MultiImageInput(FileInput):
    allow_multiple_selected = True

class MultiImageForm(forms.Form):
    outside = forms.FileField(widget=MultiImageInput(attrs={'multiple': True,'class':'form-control','hidden':True}), required=False)
    parking = forms.FileField(widget=MultiImageInput(attrs={'multiple': True,'class':'form-control','hidden':True}), required=False)
    garage = forms.FileField(widget=MultiImageInput(attrs={'multiple': True,'class':'form-control','hidden':True}), required=False)
    garden = forms.FileField(widget=MultiImageInput(attrs={'multiple': True,'class':'form-control','hidden':True}), required=False)
    common_area = forms.FileField(widget=MultiImageInput(attrs={'multiple': True,'class':'form-control','hidden':True}), required=False)
    residence = forms.FileField(widget=MultiImageInput(attrs={'multiple': True,'class':'form-control','hidden':True}), required=False)

class MultiImageReadOnlyForm(MultiImageForm):
     def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['readonly'] = True
            field.widget.attrs['disabled'] = True

class RoomsForm(ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # self.fields['property'].widget.attrs.update({'class': 'form-control valid'})
        self.fields['type_of_room'].widget.attrs.update({'class': 'form-control valid'})
        self.fields['ensuite'].widget.attrs.update({'class': 'form-control valid'})
        self.fields['total_capacity'].widget.attrs.update({'class': 'form-control valid'})
        self.fields['rent'].widget.attrs.update({'class': 'form-control valid'})
        self.fields['rent_ammount'].widget.attrs.update({'class': 'form-control valid'})
        # self.fields['rent'].choices = [
        #     choice for choice in self.fields['rental_type'].choices if choice[0] != ''
        # ]
       
        
    class Meta:
            model = Rooms
            fields = "__all__"
            # widgets = {
            #      'rent': forms.RadioSelect(attrs={'class': 'form-check-input'}),
            # }

class PaymentEntryFormMixin:
    def __init__(self, *args, **kwargs):
        self.landlord = kwargs.pop('landlord', None)
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = 'form-control'
        self.fields['m_for'].widget.attrs.update({'class': 'form-select valid'})
        is_payment_form = self._meta.model is Payment
        self.fields['m_for'].choices = ([
            ('', 'Select rent frequency'), ('Weekly Rent', 'Weekly'), ('Bi-Weekly Rent', 'Bi-Weekly'),
            ('Monthly Rent', 'Monthly'), ('Daily Rent', 'Daily'),
        ] if is_payment_form else [('', 'Select rent frequency'), ('Weekly Rent', 'Weekly Rent'), ('Monthly Rent', 'Monthly Rent')])
        if is_payment_form and self.instance.pk and self.instance.m_for == 'Rent WS':
            try:
                legacy_frequency = self.instance.property.financials.collect_rent
            except (FinancialBreakdown.DoesNotExist, AttributeError):
                legacy_frequency = 'Monthly'
            self.initial['m_for'] = 'Weekly Rent' if legacy_frequency == 'Weekly' else 'Monthly Rent'
        elif is_payment_form and self.instance.pk and self.instance.m_for in dict(self.fields['m_for'].choices):
            # Explicitly carry the persisted rent frequency into the view/edit select.
            self.initial['m_for'] = self.instance.m_for
        if is_payment_form and self.instance.pk and self.instance.payment_type == 'Rent':
            self.initial['payment_type'] = 'Rent Due'
        if self.instance.pk and self.instance.m_for and self.instance.m_for not in dict(self.fields['m_for'].choices):
            self.fields['m_for'].choices.append((self.instance.m_for, self.instance.m_for))
        if is_payment_form:
            self.fields['payment_type'].choices = [
                ('', 'Select payment purpose'), ('Rent Due', 'Rent Due'), ('Deposit', 'Deposit'),
                ('Penalty', 'Penalty'), ('Custom', 'Custom'),
            ]
            if self.instance.pk and self.instance.payment_type == 'Rent':
                self.initial['payment_type'] = 'Rent Due'
            elif self.instance.pk and self.instance.payment_type not in dict(self.fields['payment_type'].choices):
                self.fields['payment_type'].choices.append((self.instance.payment_type, self.instance.payment_type))
        self.fields['method'].widget.attrs.update({'class': 'form-select valid'})
        self.fields['payment_type'].widget.attrs.update({'class': 'form-select'})
        self.fields['paid_date'].widget.attrs.update({'type': 'date'})
        self.fields['paid_time'].widget.attrs.update({'type': 'time'})
        self.fields['period_start'].widget.attrs.update({'type': 'date'})
        if is_payment_form:
            self.fields['for_description'].label = 'Why / For'
            self.fields['for_description'].widget.attrs.update({'class': 'form-control', 'maxlength': 255, 'placeholder': 'Enter a reason'})
            self.fields['amount'].widget.attrs.update({'min': '0.01', 'step': '0.01'})
        self.fields['tenant_name'].widget.attrs.update({'class': 'form-control' if is_payment_form else 'form-select select', 'id': 'tenant_id'})
        property_id = self.data.get('property') or self.initial.get('property') or getattr(self.instance, 'property_id', None)
        room_id = self.data.get('room') or self.initial.get('room') or getattr(self.instance, 'room_id', None)
        if not is_payment_form:
            self.fields['tenant_name'].choices = [
                ('', 'Select tenant' if property_id and room_id else 'Select a room first')
            ]
        if not property_id or not room_id:
            self.fields['tenant_name'].widget.attrs['disabled'] = 'disabled'
        if not is_payment_form and self.landlord and property_id and room_id:
            tenants = Tenant.objects.filter(
                landload=self.landlord, property_id=property_id, room_id=room_id,
                is_active=True, tenant_status='Active'
            ).select_related('user').order_by('user__first_name', 'user__last_name')
            self.fields['tenant_name'].choices += [
                (f'{t.user.first_name} {t.user.last_name}'.strip() or t.user.email,
                 f'{t.user.first_name} {t.user.last_name}'.strip() or t.user.email)
                for t in tenants if t.user
            ]
        if not is_payment_form:
            self.fields['tenant_name'].widget.attrs['class'] = 'form-select select'

    def clean(self):
        cleaned_data = super().clean()
        property_obj = cleaned_data.get('property')
        room = cleaned_data.get('room')
        payment_type = cleaned_data.get('payment_type')
        cadence = cleaned_data.get('m_for')
        period_start = cleaned_data.get('period_start')
        tenant_name = cleaned_data.get('tenant_name')
        if self._meta.model is Payment and cleaned_data.get('amount') is not None and cleaned_data['amount'] <= 0:
            self.add_error('amount', 'Payment amount must be greater than zero.')
        if property_obj and room and room.property_id != property_obj.id:
            self.add_error('room', 'Choose a room in the selected property.')
        if self.landlord and property_obj and property_obj.landload_id != self.landlord.id:
            self.add_error('property', 'Choose one of your properties.')
        tenant = None
        if self.landlord and property_obj and room and tenant_name:
            room_tenants = Tenant.objects.filter(
                landload=self.landlord, property=property_obj, room=room,
            ).select_related('user')
            tenant = next((item for item in room_tenants.filter(
                is_active=True, tenant_status='Active'
            ) if item.user and
                ((f'{item.user.first_name} {item.user.last_name}'.strip() or item.user.email).strip().casefold() == tenant_name.strip().casefold())), None)
            if not tenant and self.instance.pk and tenant_name.strip().casefold() == self.instance.tenant_name.strip().casefold():
                tenant = next((item for item in room_tenants if item.user and
                    ((f'{item.user.first_name} {item.user.last_name}'.strip() or item.user.email).strip().casefold() == tenant_name.strip().casefold())), None)
            retained_existing_name = self.instance.pk and tenant_name.strip().casefold() == self.instance.tenant_name.strip().casefold()
            if not tenant and not retained_existing_name:
                self.add_error('tenant_name', 'Choose a tenant allocated to this room.')
            elif tenant:
                cleaned_data['tenant_name'] = (f'{tenant.user.first_name} {tenant.user.last_name}'.strip() or tenant.user.email)
        if self._meta.model is not Payment:
            if payment_type == 'Rent':
                if cadence not in ('Weekly Rent', 'Monthly Rent'):
                    self.add_error('m_for', 'Choose weekly or monthly rent.')
                if cadence in ('Weekly Rent', 'Monthly Rent') and not period_start:
                    self.add_error('period_start', 'Choose the rent week or month.')
        elif payment_type != 'Rent Due':
            cleaned_data['period_starts'] = []
        elif payment_type == 'Rent Due':
            starts = []
            try:
                starts = [parse_date(value) for value in json.loads(self.data.get('period_starts') or '[]')]
                if not starts or any(value is None for value in starts):
                    raise ValueError
            except (TypeError, ValueError, json.JSONDecodeError):
                self.add_error('period_starts', 'Select at least one rent cycle.')
            if not cadence:
                self.add_error('m_for', 'Choose the tenant rent cycle.')
            if tenant and starts:
                tenant_cadence = {
                    'Weekly': 'Weekly Rent', 'Bi-Weekly': 'Bi-Weekly Rent',
                    'Monthly': 'Monthly Rent', 'Daily': 'Daily Rent',
                }.get(tenant.rent_due_day)
                is_saved_frequency = self.instance.pk and cadence == self.instance.m_for
                if tenant_cadence and cadence != tenant_cadence and not is_saved_frequency:
                    self.add_error('m_for', 'Choose the rent frequency set for this tenant.')
                if tenant.move_in_date and any(value < tenant.move_in_date for value in starts):
                    self.add_error('period_starts', 'A rent cycle cannot be before the tenant move-in date.')
                anchor = tenant.move_in_date or min(starts)
                for value in starts:
                    offset = (value - anchor).days
                    aligned = (
                        (cadence == 'Weekly Rent' and offset >= 0 and offset % 7 == 0) or
                        (cadence == 'Bi-Weekly Rent' and offset >= 0 and offset % 14 == 0) or
                        (cadence == 'Daily Rent' and offset >= 0) or
                        (cadence == 'Monthly Rent' and offset >= 0 and offset % 30 == 0)
                    )
                    if not aligned:
                        self.add_error('period_starts', 'Choose rent cycles that match the tenant due schedule.')
                        break
                if len(set(starts)) != len(starts):
                    self.add_error('period_starts', 'A rent cycle can only be selected once.')
                starts.sort()
                cleaned_data['period_starts'] = [value.isoformat() for value in starts]
                cleaned_data['period_start'] = starts[0]
        elif payment_type in ('Penalty', 'Custom') and not (cleaned_data.get('for_description') or '').strip():
            self.add_error('for_description', 'Enter what this payment is for.')
        return cleaned_data

class PaymentForm(PaymentEntryFormMixin, ModelForm):
    period_starts = forms.CharField(required=False, widget=forms.HiddenInput())
    tenant_name = forms.CharField(
        required=True, max_length=255,
        widget=forms.TextInput(attrs={
            'class': 'form-control', 'id': 'tenant_id', 'list': 'tenant-options', 'autocomplete': 'on',
            'placeholder': 'Type tenant full name',
        }),
    )

    class Meta:
        model = Payment
        exclude = ('landload', 'is_active')

class PaymentReadOnlyForm(PaymentForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['readonly'] = True
            field.widget.attrs['disabled'] = True

class ExpensesForm(ModelForm):
    tenant_name = forms.ChoiceField(choices=(), required=False, widget=forms.Select(attrs={'class': 'form-select', 'id': 'tenant_id'}))
    other_type = forms.CharField(required=False, max_length=100, widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Enter expense type'}))

    class Meta:
        model = Expenses
        exclude = ('landload', 'is_active', 'm_for', 'period_start')
        widgets = {
            'paid_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'paid_time': forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}),
            'property': forms.Select(attrs={'class': 'form-select'}),
            'room': forms.Select(attrs={'class': 'form-select'}),
            'payment_type': forms.Select(attrs={'class': 'form-select'}),
            'amount': forms.NumberInput(attrs={'class': 'form-control', 'min': '0', 'step': '0.01'}),
            'method': forms.Select(attrs={'class': 'form-select'}),
            'paid_to': forms.TextInput(attrs={'class': 'form-control'}),
            'paid_by': forms.TextInput(attrs={'class': 'form-control'}),
            'note': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
        }

    def __init__(self, *args, landlord=None, **kwargs):
        self.landlord = landlord
        super().__init__(*args, **kwargs)
        self.fields['room'].required = False
        self.fields['property'].queryset = Property.objects.filter(is_active=True) if landlord else Property.objects.none()
        if self.instance.pk and self.instance.payment_type not in dict(self.fields['payment_type'].choices):
            self.fields['payment_type'].choices = list(self.fields['payment_type'].choices) + [(self.instance.payment_type, self.instance.payment_type)]
        self.fields['tenant_name'].choices = [('', 'Select tenant (optional)')]
        property_id = self.data.get('property') or getattr(self.instance, 'property_id', None)
        room_id = self.data.get('room') or getattr(self.instance, 'room_id', None)
        self.fields['room'].queryset = Rooms.objects.filter(property_id=property_id, property__landload=landlord) if landlord and property_id else Rooms.objects.none()
        tenants = Tenant.objects.filter(landload=landlord, is_active=True, tenant_status='Active')
        if property_id:
            tenants = tenants.filter(property_id=property_id)
        if room_id:
            tenants = tenants.filter(room_id=room_id)
        self.fields['tenant_name'].choices += [((f'{t.user.first_name} {t.user.last_name}'.strip() or t.user.email), (f'{t.user.first_name} {t.user.last_name}'.strip() or t.user.email)) for t in tenants.select_related('user') if t.user]

    def clean(self):
        cleaned = super().clean()
        prop, room = cleaned.get('property'), cleaned.get('room')
        if prop and self.landlord and prop.landload_id != self.landlord.id:
            self.add_error('property', 'Choose one of your properties.')
        if room and prop and room.property_id != prop.id:
            self.add_error('room', 'Choose a room in the selected property.')
        if cleaned.get('payment_type') == 'Others' and not (cleaned.get('other_type') or '').strip():
            self.add_error('other_type', 'Enter the expense type.')
        return cleaned

class ExpensesReadOnlyForm(ExpensesForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['readonly'] = True
            field.widget.attrs['disabled'] = True


class DepositForm(ModelForm):
    def __init__(self, *args, **kwargs):
        self.landlord = kwargs.pop('landlord', None)
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = 'form-control'

        self.fields['property'].widget.attrs['class'] = 'form-select select'
        self.fields['room'].widget.attrs['class'] = 'form-select'
        self.fields['tenant'].widget.attrs.update({'class': 'form-select select', 'id': 'deposit-tenant'})
        self.fields['payment_mode'].widget.attrs['class'] = 'form-select'
        self.fields['adjustment_status'].widget.attrs['class'] = 'form-select'
        self.fields['payment_date'].widget.input_type = 'date'
        self.fields['refunded_on'].widget.attrs['type'] = 'date'
        self.fields['reminder_date'].widget.input_type = 'date'
        self.fields['reminder_date'].widget.attrs['aria-label'] = 'Set reminder date'
        self.fields['amount'].widget.attrs.update({'min': '0.01', 'step': '0.01'})
        self.fields['property'].queryset = Property.objects.filter(
             is_active=True
        ) if self.landlord else Property.objects.none()

        property_id = self.data.get('property') or getattr(self.instance, 'property_id', None)
        room_id = self.data.get('room') or getattr(self.instance, 'room_id', None)
        self.fields['room'].queryset = Rooms.objects.filter(
            property_id=property_id, property__is_active=True
        ).order_by('room_code') if self.landlord and property_id else Rooms.objects.none()
        self.fields['room'].label_from_instance = lambda room: room.room_code
        self.fields['tenant'].queryset = Tenant.objects.filter(
            property_id=property_id, room_id=room_id,
            is_active=True, tenant_status='Active'
        ).select_related('user').order_by('user__first_name', 'user__last_name') if self.landlord and property_id and room_id else Tenant.objects.none()
        self.fields['tenant'].label_from_instance = lambda tenant: (
            f'{tenant.user.first_name} {tenant.user.last_name}'.strip() or tenant.user.email
        ) if tenant.user else str(tenant.custom_id)
        if not property_id:
            self.fields['room'].widget.attrs['disabled'] = 'disabled'
        if not property_id or not room_id:
            self.fields['tenant'].widget.attrs['disabled'] = 'disabled'

    def clean(self):
        cleaned_data = super().clean()
        property_obj = cleaned_data.get('property')
        room = cleaned_data.get('room')
        tenant = cleaned_data.get('tenant')
        if property_obj and room and room.property_id != property_obj.id:
            self.add_error('room', 'Choose a room in the selected property.')
        if tenant and (not property_obj or not room or tenant.property_id != property_obj.id or tenant.room_id != room.id):
            self.add_error('tenant', 'Choose a tenant allocated to the selected room.')
        if cleaned_data.get('adjustment_status') == 'Refunded':
            if not cleaned_data.get('refunded_on'):
                self.add_error('refunded_on', 'Enter the refund date.')
            if not cleaned_data.get('refunded_by'):
                self.add_error('refunded_by', 'Enter who issued the refund.')
        return cleaned_data

    class Meta:
        model = Deposit
        exclude = ('custom_id', 'landload', 'is_active', 'status')
        labels = {
            'payment_date': 'Payment Date',
            'tenant': 'Tenant Name',
            'payment_mode': 'Payment Mode',
            'adjustment_status': 'Adjusted/Refunded',
            'refunded_on': 'Refunded On',
            'refunded_by': 'Refunded By',
            'reminder_date': 'Set Reminder',
            'evidence': 'Evidence',
        }


class DepositReadOnlyForm(DepositForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['readonly'] = True
            field.widget.attrs['disabled'] = True


class DiscountForm(ModelForm):
    def __init__(self, *args, **kwargs):
        self.landlord = kwargs.pop('landlord', None)
        super().__init__(*args, **kwargs)
        self.fields['property'].widget.attrs.update({'class': 'form-select select'})
        self.fields['room'].widget.attrs.update({'class': 'form-select'})
        self.fields['tenant'].widget.attrs.update({'class': 'form-select', 'id': 'discount-tenant'})
        self.fields['discount_type'].widget.attrs.update({'class': 'form-select'})
        for name in ('date', 'start_date', 'end_date'):
            self.fields[name].widget.attrs.update({'class': 'form-control', 'type': 'date'})
        self.fields['amount'].widget.attrs.update({'class': 'form-control', 'min': '0.01', 'step': '0.01'})
        property_id = self.data.get('property') or self.initial.get('property') or getattr(self.instance, 'property_id', None)
        room_id = self.data.get('room') or self.initial.get('room') or getattr(self.instance, 'room_id', None)
        self.fields['property'].queryset = Property.objects.filter(
            is_active=True
        ) if self.landlord else Property.objects.none()
        self.fields['room'].queryset = Rooms.objects.filter(
            property_id=property_id, property__landload=self.landlord, property__is_active=True
        ).order_by('room_code') if self.landlord and property_id else Rooms.objects.none()
        self.fields['room'].label_from_instance = lambda room: room.room_code
        self.fields['tenant'].queryset = Tenant.objects.filter(
            landload=self.landlord, property_id=property_id, room_id=room_id,
            is_active=True, tenant_status='Active'
        ).select_related('user').order_by('user__first_name', 'user__last_name') if self.landlord and property_id and room_id else Tenant.objects.none()
        self.fields['tenant'].label_from_instance = lambda tenant: (
            f'{tenant.user.first_name} {tenant.user.last_name}'.strip() or tenant.user.email
        ) if tenant.user else tenant.custom_id
        if not property_id:
            self.fields['room'].widget.attrs['disabled'] = 'disabled'
        if not property_id or not room_id or not self.fields['tenant'].queryset.exists():
            self.fields['tenant'].widget.attrs['disabled'] = 'disabled'

    def clean(self):
        cleaned_data = super().clean()
        property_obj = cleaned_data.get('property')
        room = cleaned_data.get('room')
        tenant = cleaned_data.get('tenant')
        discount_type = cleaned_data.get('discount_type')
        amount = cleaned_data.get('amount')
        start_date = cleaned_data.get('start_date')
        end_date = cleaned_data.get('end_date')
        if property_obj and self.landlord and property_obj.landload_id != self.landlord.id:
            self.add_error('property', 'Choose one of your properties.')
        if property_obj and room and room.property_id != property_obj.id:
            self.add_error('room', 'Choose a room in the selected property.')
        if tenant and (not property_obj or not room or tenant.property_id != property_obj.id or tenant.room_id != room.id):
            self.add_error('tenant', 'Choose the active tenant allocated to this room.')
        if amount is not None and amount <= 0:
            self.add_error('amount', 'Discount amount must be greater than zero.')
        if discount_type == 'Recurring':
            if not start_date:
                self.add_error('start_date', 'Enter the recurring discount start date.')
            if not end_date:
                self.add_error('end_date', 'Enter the recurring discount end date.')
            if start_date and end_date and end_date < start_date:
                self.add_error('end_date', 'End date must be on or after the start date.')
        elif discount_type == 'One time':
            cleaned_data['start_date'] = None
            cleaned_data['end_date'] = None
        return cleaned_data

    class Meta:
        model = Discount
        exclude = ('custom_id', 'landload', 'is_active')
        labels = {'property': 'Select Property', 'room': 'Select Room', 'tenant': 'Select Tenant',
                  'discount_type': 'Discount Type', 'amount': 'Discount Amount'}


class TenantForm(ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = 'form-control'
        self.fields['tenant_status'].widget.attrs.update({'class': 'form-select'})

    def clean_tenant_status(self):
        return self.cleaned_data.get('tenant_status') or getattr(self.instance, 'tenant_status', 'Active')

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.is_active = instance.tenant_status == 'Active'
        if commit:
            instance.save()
            self.save_m2m()
        return instance

    class Meta:
            model = Tenant
            fields = "__all__"


class ManagerTenantForm(forms.Form):
    first_name = forms.CharField(max_length=150, widget=forms.TextInput(attrs={'class': 'form-control', 'autocomplete': 'given-name'}))
    last_name = forms.CharField(max_length=150, widget=forms.TextInput(attrs={'class': 'form-control', 'autocomplete': 'family-name'}))
    email = forms.EmailField(widget=forms.EmailInput(attrs={'class': 'form-control', 'autocomplete': 'email'}))
    phone_number = forms.CharField(max_length=10, widget=forms.TextInput(attrs={'class': 'form-control', 'inputmode': 'tel', 'autocomplete': 'tel'}))
    property = forms.ModelChoiceField(queryset=Property.objects.none(), widget=forms.Select(attrs={'class': 'form-select'}))
    room = forms.ModelChoiceField(queryset=Rooms.objects.none(), required=False, widget=forms.Select(attrs={'class': 'form-select'}))
    move_in_date = forms.DateField(widget=forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}))
    term_agreed = forms.CharField(max_length=100, widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g. 12 months'}))
    rent = forms.DecimalField(min_value=0, max_digits=10, decimal_places=2, widget=forms.NumberInput(attrs={'class': 'form-control', 'min': '0', 'step': '0.01'}))
    discount = forms.DecimalField(required=False, min_value=0, max_digits=10, decimal_places=2, initial=0, widget=forms.NumberInput(attrs={'class': 'form-control', 'min': '0', 'step': '0.01'}))
    deposit = forms.DecimalField(min_value=0, max_digits=10, decimal_places=2, widget=forms.NumberInput(attrs={'class': 'form-control', 'min': '0', 'step': '0.01'}))
    rent_due_day = forms.ChoiceField(choices=Tenant.RENT_DUE_DAY_CHOICES, initial='Monthly', widget=forms.Select(attrs={'class': 'form-select'}), label='Rent Due Day')
    tenant_status = forms.ChoiceField(choices=Tenant.TENANT_STATUS_CHOICES, initial='Active', widget=forms.Select(attrs={'class': 'form-select'}), label='Tenant Status')

    def __init__(self, *args, landlord, **kwargs):
        self.tenant_instance = kwargs.pop('tenant_instance', None)
        super().__init__(*args, **kwargs)
        self.landlord = landlord
        property_queryset = Property.objects.filter(is_active=True)
        if self.tenant_instance and self.tenant_instance.property_id:
            property_queryset = property_queryset | Property.objects.filter(pk=self.tenant_instance.property_id)
        self.fields['property'].queryset = property_queryset.order_by('property_name')
        property_id = self.data.get('property') or self.initial.get('property')
        available_rooms = Rooms.objects.filter(property__landload=landlord, property__is_active=True).exclude(tenant__is_active=True)
        if property_id:
            available_rooms = available_rooms.filter(property_id=property_id)
        else:
            available_rooms = available_rooms.none()
        if self.tenant_instance and self.tenant_instance.room_id:
            available_rooms = available_rooms | Rooms.objects.filter(pk=self.tenant_instance.room_id, property__landload=landlord)
        self.fields['room'].queryset = available_rooms.order_by('room_count')
        self.fields['room'].label_from_instance = lambda room: room.room_count

    def clean(self):
        cleaned_data = super().clean()
        property_obj = cleaned_data.get('property')
        room = cleaned_data.get('room')
        if room and property_obj and room.property_id != property_obj.id:
            self.add_error('room', 'Choose a room in the selected property.')
        if self.tenant_instance and cleaned_data.get('email'):
            duplicate_email = CustomUser.objects.filter(email__iexact=cleaned_data['email']).exclude(pk=self.tenant_instance.user_id)
            if duplicate_email.exists():
                self.add_error('email', 'This email address is already used by another account.')
        return cleaned_data

    def clean(self):
        cleaned_data = super().clean()
        property_obj = cleaned_data.get('property')
        room = cleaned_data.get('room')
        if room and property_obj and room.property_id != property_obj.id:
            self.add_error('room', 'Choose a room in the selected property.')
        return cleaned_data


class ManagerTenantDocumentsForm(forms.ModelForm):
    right_to_rent_code = forms.CharField(max_length=100, required=False, widget=forms.TextInput(attrs={'class': 'form-control', 'autocomplete': 'off'}))
    id_proof = forms.FileField(required=False, validators=[FileExtensionValidator(['pdf', 'png', 'jpg', 'jpeg', 'webp'])], widget=forms.FileInput(attrs={'class': 'form-control', 'accept': '.pdf,image/*'}))
    bank_statement = forms.FileField(required=False, validators=[FileExtensionValidator(['pdf', 'png', 'jpg', 'jpeg', 'webp'])], widget=forms.FileInput(attrs={'class': 'form-control', 'accept': '.pdf,image/*'}))

    class Meta:
        model = Tenant
        fields = ['id_proof', 'right_to_rent_code', 'photo', 'bank_statement']
        widgets = {
            'photo': forms.FileInput(attrs={'class': 'form-control', 'accept': 'image/*'}),
        }

class TenantReadOnlyForm(TenantForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['readonly'] = True
            field.widget.attrs['disabled'] = True

class TenantInviteForm(ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = 'form-control'
        self.fields['tenant_status'].widget.attrs.update({'class': 'form-select'})

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.is_active = instance.tenant_status == 'Active'
        if commit:
            instance.save()
            self.save_m2m()
        return instance
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'Enter tenant email'})
    )
    class Meta:
            model = Tenant
            fields = ['property','room','rent','deposit','email','tenant_status']


class TenantInviteReadOnlyForm(TenantForm):
    first_name = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'First Name'})
    )
    middle_name = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Middle Name'})
    )
    last_name = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'last Name'})
    )
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'Enter tenant email'})
    )
    phone_number = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Phone Number'})
    )

    class Meta:
        model = Tenant
        fields = ['property', 'room', 'rent', 'deposit', 'first_name', 'middle_name', 'email','phone_number',
                  'photo','id_proof','address_proof','visa_proof','bank_statement']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.user:
            self.fields['first_name'].initial = self.instance.user.first_name
            self.fields['middle_name'].initial = self.instance.user.middle_name
            self.fields['last_name'].initial = self.instance.user.last_name
            self.fields['email'].initial = self.instance.user.email
            self.fields['phone_number'].initial = self.instance.user.phone_number

        for name, field in self.fields.items():
            value = self.initial.get(name) or getattr(self.instance, name, None)

            if value:  
                field.widget.attrs['readonly'] = True
                field.widget.attrs['disabled'] = True




class LocationForm(forms.Form):
    location = forms.CharField(label='Your Location', max_length=255)


class TenantStep1Form(forms.ModelForm):
    class Meta:
        model = Tenant
        fields = ['residence_status', 'visa_type', 'visa_from', 'visa_to', 'evisa_code', 'right_to_rent_code']
        widgets = {
            'visa_from': forms.DateInput(attrs={'type': 'date'}),
            'visa_to': forms.DateInput(attrs={'type': 'date'}),
        }
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = 'form-control'
        self.fields['residence_status'].widget.attrs.update({'class': 'form-select valid'})


class TenantProfessionForm(forms.ModelForm):
    class Meta:
        model = Tenant
        fields = ['employer_name', 'employer_address', 'employment_From', 'employment_to', 'salary']
        widgets = {
            'employment_From': forms.DateInput(attrs={'type': 'date'}),
            'employment_to': forms.DateInput(attrs={'type': 'date'}),
        }
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = 'form-control'

class TenantDocumentsForm(forms.ModelForm):
    class Meta:
        model = Tenant
        fields = ['address_proof', 'self_photo', 'visa_letter', 'bank_statement', 'pay_slips','other']
        
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = 'form-control'
        self.fields['address_proof'].widget.attrs.update({'class': 'form-select'})
        self.fields['other'].widget.attrs.update({'class': 'form-check-input',"id":'customCheck001'})

class TenantBankForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = 'form-control'
            field.widget.attrs['required'] = True
        self.fields['account_type'].choices = [
                choice for choice in self.fields['account_type'].choices if choice[0] != ''
            ]
        self.fields['account_type'].widget.attrs.update({'class': 'form-check-input'})
    class Meta:
        model = Tenant
        fields = ['bank_name', 'account_type', 'sort_code', 'account_number']
        widgets = {
            'account_type': forms.RadioSelect(attrs={'class': 'form-check-input'}),
        }

class LandlordProfileForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['country'].widget.attrs.update({'class': 'select2 form-control customtext-change'})
        self.fields['time_zone'].widget.attrs.update({'class': 'select2 form-control customtext-change'})
        self.fields['user_data_hosting_location'].widget.attrs.update({'class': 'select2 form-control customtext-change'})
        self.fields['currency'].widget.attrs.update({'class': 'form-control','readonly':True})

    class Meta:
        model = LandlordProfile
        fields=['country','time_zone','user_data_hosting_location','currency']

class IdProffForm(forms.Form):
    id_proff = forms.FileField(widget=MultiImageInput(attrs={'multiple': True,'class':'form-control','hidden':True}), required=False)

class EmailSettingsForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = 'form-control'
        self.fields['use_tls'].widget.attrs.update({'class': 'form-check-input'})

    class Meta:
        model = EmailSettings
        fields = ['email_host', 'email_port', 'email_host_user', 'email_host_password', 'use_tls','from_email']
        widgets = {
            'email_host_password': forms.PasswordInput(),
        }

class AddressHistoryForm(forms.ModelForm):
    class Meta:
        model = AddressHistory
        exclude = ['user']
        widgets = {
            'from_date': forms.DateInput(attrs={'type': 'date'}),
            'to_date': forms.DateInput(attrs={'type': 'date'}),
        }
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['landlord_name'].widget.attrs.update({'class': 'form-control valid'})
        self.fields['landlord_name'].widget.attrs.update({'class': 'form-control valid'})
        self.fields['landlord_name'].widget.attrs.update({'class': 'form-control valid'})
        self.fields['landlord_name'].widget.attrs.update({'class': 'form-control valid'})
        self.fields['landlord_name'].widget.attrs.update({'class': 'form-control valid'})
        self.fields['landlord_name'].widget.attrs.update({'class': 'form-control valid'})
