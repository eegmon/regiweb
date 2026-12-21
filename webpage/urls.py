from django.urls import path
from . import views
from . import operations_views

urlpatterns = [
    path('manage/', operations_views.operations_dashboard, name='operations_dashboard'),
    path('notices/<int:notice_id>/image/', operations_views.popup_notice_image, name='popup_notice_image'),
    path('manage/members/', operations_views.operations_members, name='operations_members'),
    path('manage/members/<int:user_id>/action/', operations_views.operations_member_action, name='operations_member_action'),
    path('manage/<str:kind>/', operations_views.operations_content_list, name='operations_content_list'),
    path('manage/<str:kind>/new/', operations_views.operations_content_form, name='operations_content_create'),
    path('manage/<str:kind>/<int:object_id>/edit/', operations_views.operations_content_form, name='operations_content_edit'),
    path('manage/<str:kind>/<int:object_id>/delete/', operations_views.operations_content_delete, name='operations_content_delete'),
    path('reservations/', views.reservation_programs, name='reservation_programs'),
    path('reservations/mine/', views.my_reservations, name='my_reservations'),
    path('reservations/book/<int:slot_id>/', views.make_reservation, name='make_reservation'),
    path('reservations/cancel/<int:reservation_id>/', views.cancel_my_reservation, name='cancel_my_reservation'),
    path('reservations/qr/<int:reservation_id>.png', views.reservation_qr, name='reservation_qr'),
    path('reservations/manage/', views.reservation_dashboard, name='reservation_dashboard'),
    path('reservations/manage/status/<int:reservation_id>/', views.manage_reservation_status, name='manage_reservation_status'),
    path('reservations/verify/<uuid:token>/', views.reservation_verify, name='reservation_verify'),
    path('privacy-policy/', views.privacy_policy_view, name='privacy_policy'),
    path('introduce/', views.introduce_view, name='introduce'),
    path('calendar/', views.calendar_view, name='calendar'),
    path('events/', views.event_list, name='event_list'),
    path('api/meals/', views.meal_api, name='meal_api'),
    path('add/', views.add_event, name='add_event'),
    path('minigame/', views.minigame_view, name='minigame'), # 주소는 /webpage/minigame/ 이 됩니다.
    path('', views.main_view, name='main'), # 메인 페이지 주소는 /webpage/ 입니다.
]