"""
URL 路由配置
"""
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register(r'reviews', views.ReviewViewSet, basename='review')
router.register(r'statuses', views.UserStatusViewSet, basename='status')
router.register(r'likes', views.LikeViewSet, basename='like')
router.register(r'follows', views.FollowViewSet, basename='follow')
router.register(r'lists', views.ListViewSet, basename='list')
router.register(r'list_books', views.ListBookViewSet, basename='listbook')

urlpatterns = [
    # ---- 用户认证 ----
    path('auth/register/', views.RegisterView.as_view(), name='register'),
    path('auth/login/', views.LoginView.as_view(), name='login'),
    path('auth/logout/', views.LogoutView.as_view(), name='logout'),
    path('auth/profile/', views.UserProfileView.as_view(), name='profile'),

    # ---- 作品浏览 ----
    path('works/', views.WorkListView.as_view(), name='work-list'),
    path('works/<int:pk>/', views.WorkDetailView.as_view(), name='work-detail'),
    path('works/high_rating/', views.HighRatingListView.as_view(), name='high-rating'),
    path('works/<int:pk>/rating_distribution/',
         views.RatingDistributionView.as_view(), name='rating-distribution'),

    # ---- 关注动态 ----
    path('feed/', views.UserFeedView.as_view(), name='feed'),

    # ---- Router (reviews, statuses, likes, follows, lists, list_books) ----
    path('', include(router.urls)),
]