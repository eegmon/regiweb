from django.urls import path
from . import views
from django.contrib.auth import views as auth_views

urlpatterns = [
    path('signup/', views.signup_view, name='signup'), # 주소는 /accounts/signup/ 이 됩니다.
    path('profile/', views.profile_view, name='profile'),
    path('logout/', auth_views.LogoutView.as_view(next_page='main'), name='logout'),
    path('login/', auth_views.LoginView.as_view(template_name='register/login.html'), name='login'),
    path('profile/', views.profile_view, name='profile'),
    path('logout/', auth_views.LogoutView.as_view(next_page='main'), name='logout'),
]