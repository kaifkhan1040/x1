from django.urls import path
from . import views
urlpatterns = [
    path('',views.index,name='home'),
    path('user-profile/', views.user_profile, name='user_profile'),
    path('listing',views.listing,name='listing'),
    path('listing-property-order', views.listing_property_order, name='listing_property_order'),
    path('listing_list',views.listing_list,name='listing_list'),
    path('payment_list',views.payment_list,name='payment_list'),
    path('listing-add',views.listing_add,name='listing_add'),
    path('listing-view/<str:id>/',views.listing_view,name='listing_view'),
    path('listing-dashboard/<str:id>/',views.listing_dashboard,name='listing_dashboard'),
    path('listing-update/<int:id>/',views.listing_update,name='listing_update'),
    path('room/<int:id>/',views.room,name='room'),
    path('deactivate_property/<int:pk>/',views.deactivate_property,name='deactivate_property'),
    path('deactivate_tenant/<int:pk>/',views.deactivate_tenant,name='deactivate_tenant'),

    path('earning_report/<int:year>/',views.earning_report,name='earning_report'),
    path('property_earning_report/<int:year>/<int:pro_id>/',views.property_earning_report,name='property_earning_report'),
    path('tenant',views.tenant,name='tenant'),
    path('tenant_list',views.tenant_list,name='tenant_list'),
    path('tenant-add',views.tenant_add,name='tenant_add'),
    path('tenant-add/<int:tenant_id>/documents/', views.tenant_documents, name='tenant_documents'),
    path('tenant-add/<int:tenant_id>/documents/<str:field_name>/', views.tenant_document_file, name='tenant_document_file'),
    path('tenant-available-rooms/', views.tenant_available_rooms, name='tenant_available_rooms'),
    path('tenant-invite-add',views.tenant_invite_add,name='tenant_invite_add'),
    path('tenant-view/<int:id>/',views.tenant_view,name='tenant_view'),
    path('tenant-dashboard/<int:id>/',views.tenant_dashboard,name='tenant_dashboard'),
    path('tenant-update/<int:id>/',views.tenant_update,name='tenant_update'),
    path('tenant-move-out/<int:id>/', views.tenant_move_out, name='tenant_move_out'),
    
    path('payment', views.payment, name='payment'),
    path('dues', views.dues, name='dues'),
    path('dues-message/<int:tenant_id>/', views.dues_send_message, name='dues_send_message'),
    path('dues-mark-loss/<int:tenant_id>/', views.dues_mark_loss, name='dues_mark_loss'),
    path('payment-add', views.payment_add, name='payment_add'),
    path('payment-view/<str:id>/', views.payment_view, name='payment_view'),
    path('payment-update/<int:id>/', views.payment_update, name='payment_update'),
    path('payment-message/<int:pk>/', views.payment_send_message, name='payment_send_message'),
    path('payment-comment/<int:pk>/', views.payment_comment_reference, name='payment_comment_reference'),
    path('payment-delete/<str:id>/', views.deactivate_payment, name='deactivate_payment'),

    path('expense',views.expense,name='expense'),
    path('email_setting',views.email_settings_view,name='email_setting'),
    path('expense-add',views.expense_add,name='expense_add'),
    path('expense-view/<str:id>/',views.expense_view,name='expense_view'),
    path('expense-update/<int:id>/',views.expense_update,name='expense_update'),
    path('expense-delete/<str:id>/',views.deactivate_expense,name='deactivate_expense'),
    path('expenses_list',views.expenses_list,name='expenses_list'),

    path('deposits', views.deposit, name='deposit'),
    path('deposit-add', views.deposit_add, name='deposit_add'),
    path('deposit-view/<int:pk>/', views.deposit_view, name='deposit_view'),
    path('deposit-update/<int:pk>/', views.deposit_update, name='deposit_update'),
    path('deposit-delete/<int:pk>/', views.deposit_delete, name='deposit_delete'),
    path('deposit-tenants/', views.deposit_tenants, name='deposit_tenants'),
    path('deposit-close/<int:pk>/', views.deposit_mark_closed, name='deposit_mark_closed'),
    path('deposit-open/<int:pk>/', views.deposit_mark_open, name='deposit_mark_open'),
    path('deposit-message/<int:pk>/', views.deposit_send_message, name='deposit_send_message'),

    path('discounts', views.discount, name='discount'),
    path('discount-add', views.discount_add, name='discount_add'),
    path('discount-update/<int:pk>/', views.discount_update, name='discount_update'),
    path('discount-delete/<int:pk>/', views.discount_delete, name='discount_delete'),
    path('discount-tenants/', views.discount_tenants, name='discount_tenants'),


    path('get_room',views.get_room,name='get_room'),
    path('payment-tenants/', views.payment_tenants, name='payment_tenants'),
    path('setup-location/', views.setup_location, name='setup_location'),
    path('submit-step/<str:step>/', views.submit_step, name='submit_step'),
    path('delete-image/<int:image_id>/', views.delete_property_image, name='delete_property_image'),

    path('onboading',views.onboading,name='onboading'),
    path('locationdetails',views.locationdetails,name='locationdetails'),
    path('onboad-step/<str:step>/', views.onboad_step, name='onboad_step'),

   

    

]
