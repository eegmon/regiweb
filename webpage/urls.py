from django.urls import path
from . import views

urlpatterns = [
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
    path('add/', views.add_event, name='add_event'),
    path('minigame/', views.minigame_view, name='minigame'), # 주소는 /webpage/minigame/ 이 됩니다.
    path('', views.main_view, name='main'), # 메인 페이지 주소는 /webpage/ 입니다.
]