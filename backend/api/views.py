"""
视图 — 实现新豆瓣所有核心业务 API
"""
from django.db.models import Avg, Count, Q
from django.db import transaction
from rest_framework import generics, status, viewsets
from rest_framework.decorators import api_view, permission_classes, action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny, IsAuthenticatedOrReadOnly

from .models import (
    User, Work, Tag, WorkTag, Review,
    UserStatus, Like, Follow, List, ListBook,
)
from .serializers import (
    UserRegisterSerializer, UserSerializer,
    WorkListSerializer, WorkDetailSerializer,
    ReviewSerializer, UserStatusSerializer,
    LikeSerializer, FollowSerializer,
    ListSerializer, ListBookSerializer,
)


# ==================================================================
# 用户认证
# ==================================================================
class RegisterView(generics.CreateAPIView):
    """用户注册  POST /api/auth/register/"""
    queryset = User.objects.all()
    serializer_class = UserRegisterSerializer
    permission_classes = [AllowAny]


class LoginView(generics.GenericAPIView):
    """用户登录  POST /api/auth/login/"""
    permission_classes = [AllowAny]

    def post(self, request):
        from django.contrib.auth import authenticate, login
        username = request.data.get('username')
        password = request.data.get('password')
        user = authenticate(username=username, password=password)
        if user is not None:
            login(request, user)
            return Response({'message': '登录成功', 'user': UserSerializer(user).data})
        return Response({'error': '用户名或密码错误'}, status=status.HTTP_401_UNAUTHORIZED)


class LogoutView(generics.GenericAPIView):
    """退出登录  POST /api/auth/logout/"""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        from django.contrib.auth import logout
        logout(request)
        return Response({'message': '已退出登录'})


class UserProfileView(generics.RetrieveAPIView):
    """查看个人记录  GET /api/auth/profile/"""
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return self.request.user

    def retrieve(self, request, *args, **kwargs):
        user = self.get_object()
        return Response({
            'user': UserSerializer(user).data,
            'reviews': Review.objects.filter(user=user).select_related('work')
                        .values('id', 'rating', 'content', 'created_at',
                                'work__id', 'work__title'),
            'statuses': UserStatus.objects.filter(user=user).select_related('work')
                        .values('id', 'status', 'work__id', 'work__title'),
            'lists': List.objects.filter(user=user)
                        .values('id', 'name', 'description', 'created_at'),
        })


# ==================================================================
# 作品浏览与检索
# ==================================================================
class WorkListView(generics.ListAPIView):
    """
    作品列表  GET /api/works/
    支持: ?keyword=xxx  按名称搜索
          ?tag=xxx      按标签筛选
          ?category=xxx 按分类筛选
          ?ordering=-avg_rating  按平均分排序
    """
    serializer_class = WorkListSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        queryset = Work.objects.prefetch_related('work_tags__tag').all()

        keyword = self.request.query_params.get('keyword')
        if keyword:
            queryset = queryset.filter(title__icontains=keyword)

        tag = self.request.query_params.get('tag')
        if tag:
            queryset = queryset.filter(work_tags__tag__name=tag)

        category = self.request.query_params.get('category')
        if category:
            queryset = queryset.filter(category=category)

        ordering = self.request.query_params.get('ordering')
        if ordering:
            queryset = queryset.order_by(ordering)

        return queryset


class WorkDetailView(generics.RetrieveAPIView):
    """
    作品详情  GET /api/works/<id>/
    返回: 基本信息 + 标签 + 平均分/评分人数 + 所有短评
    """
    serializer_class = WorkDetailSerializer
    permission_classes = [AllowAny]
    queryset = Work.objects.prefetch_related('work_tags__tag').all()

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        data = WorkDetailSerializer(instance).data
        # 附带短评列表
        reviews = Review.objects.filter(work=instance).select_related('user')
        data['reviews'] = ReviewSerializer(reviews, many=True).data
        return Response(data)


class HighRatingListView(generics.ListAPIView):
    """
    高分榜单  GET /api/works/high_rating/
    按平均分降序排列
    """
    serializer_class = WorkListSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        return Work.objects.filter(
            ratings_count__gt=0
        ).order_by('-avg_rating', '-ratings_count')[:50]


class RatingDistributionView(generics.GenericAPIView):
    """
    评分星级分布  GET /api/works/<id>/rating_distribution/
    返回每个星级 (1~5) 的评分人数
    """
    permission_classes = [AllowAny]

    def get(self, request, pk):
        try:
            work = Work.objects.get(pk=pk)
        except Work.DoesNotExist:
            return Response({'error': '作品不存在'}, status=status.HTTP_404_NOT_FOUND)

        distribution = []
        for star in range(1, 6):
            count = Review.objects.filter(work=work, rating=star).count()
            distribution.append({'star': star, 'count': count})

        return Response({
            'work_id': work.id,
            'title': work.title,
            'avg_rating': work.avg_rating,
            'ratings_count': work.ratings_count,
            'distribution': distribution,
        })


# ==================================================================
# 评分短评 CRUD
# ==================================================================
class ReviewViewSet(viewsets.ModelViewSet):
    """
    评分短评 CRUD
    POST   /api/reviews/           创建评分短评
    GET    /api/reviews/           查看所有短评
    GET    /api/reviews/<id>/      查看单条
    PUT    /api/reviews/<id>/      修改（仅作者）
    DELETE /api/reviews/<id>/      删除（仅作者）
    """
    serializer_class = ReviewSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ['get', 'post', 'put', 'patch', 'delete']

    def get_queryset(self):
        queryset = Review.objects.select_related('user', 'work')
        # 按作品筛选
        work_id = self.request.query_params.get('work')
        if work_id:
            queryset = queryset.filter(work_id=work_id)
        return queryset

    def perform_create(self, serializer):
        with transaction.atomic():
            review = serializer.save(user=self.request.user)
            # 同步更新作品统计
            self._update_work_stats(review.work)

    def perform_update(self, serializer):
        with transaction.atomic():
            review = serializer.save()
            self._update_work_stats(review.work)

    def perform_destroy(self, instance):
        with transaction.atomic():
            work = instance.work
            instance.delete()
            self._update_work_stats(work)

    @staticmethod
    def _update_work_stats(work):
        """重新计算作品的平均分和评分人数"""
        result = Review.objects.filter(work=work).aggregate(
            avg=Avg('rating'),
            count=Count('id'),
        )
        work.avg_rating = round(result['avg'], 2) if result['avg'] else 0.0
        work.ratings_count = result['count'] or 0
        work.save(update_fields=['avg_rating', 'ratings_count', 'updated_at'])


# ==================================================================
# 用户状态标记
# ==================================================================
class UserStatusViewSet(viewsets.ModelViewSet):
    """
    用户作品状态标记 CRUD
    POST /api/statuses/            标记状态
    GET  /api/statuses/            查看状态
    PUT  /api/statuses/<id>/       修改状态
    DELETE /api/statuses/<id>/     删除状态
    """
    serializer_class = UserStatusSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return UserStatus.objects.filter(user=self.request.user).select_related('work')

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


# ==================================================================
# 短评点赞
# ==================================================================
class LikeViewSet(viewsets.ModelViewSet):
    """
    短评点赞
    POST   /api/likes/            点赞
    DELETE /api/likes/<id>/       取消点赞
    """
    serializer_class = LikeSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ['get', 'post', 'delete']

    def get_queryset(self):
        return Like.objects.filter(user=self.request.user).select_related('review')

    def perform_create(self, serializer):
        with transaction.atomic():
            like = serializer.save(user=self.request.user)
            # 更新短评点赞数
            Review.objects.filter(pk=like.review_id).update(
                likes_count=like.review.likes_count + 1
            )

    def perform_destroy(self, instance):
        with transaction.atomic():
            review = instance.review
            instance.delete()
            # 减少点赞数（不低于 0）
            new_count = max(review.likes_count - 1, 0)
            Review.objects.filter(pk=review.id).update(likes_count=new_count)


# ==================================================================
# 用户关注
# ==================================================================
class FollowViewSet(viewsets.ModelViewSet):
    """
    用户关注
    POST   /api/follows/            关注用户
    DELETE /api/follows/<id>/       取消关注
    """
    serializer_class = FollowSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ['get', 'post', 'delete']

    def get_queryset(self):
        return Follow.objects.all().select_related('follower', 'following')

    def perform_create(self, serializer):
        following_id = self.request.data.get('following')
        if not following_id:
            from rest_framework.exceptions import ValidationError
            raise ValidationError({'following': '必须指定被关注用户 ID'})

        follower = self.request.user
        try:
            following = User.objects.get(pk=following_id)
        except User.DoesNotExist:
            from rest_framework.exceptions import ValidationError
            raise ValidationError({'following': '用户不存在'})

        # 不能关注自己
        if follower == following:
            from rest_framework.exceptions import ValidationError
            raise ValidationError({'error': '不能关注自己'})

        # 不能重复关注
        if Follow.objects.filter(follower=follower, following=following).exists():
            from rest_framework.exceptions import ValidationError
            raise ValidationError({'error': '已经关注了该用户'})

        serializer.save(follower=follower, following=following)

    def perform_destroy(self, instance):
        # 只能取消自己的关注
        if instance.follower != self.request.user:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('只能取消自己的关注')
        instance.delete()


class UserFeedView(generics.ListAPIView):
    """
    关注动态  GET /api/feed/
    返回所关注用户最近发表的评分与短评
    """
    serializer_class = ReviewSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        following_ids = Follow.objects.filter(
            follower=self.request.user
        ).values_list('following_id', flat=True)

        return Review.objects.filter(
            user_id__in=following_ids
        ).select_related('user', 'work').order_by('-created_at')


# ==================================================================
# 片单 / 豆列
# ==================================================================
class ListViewSet(viewsets.ModelViewSet):
    """
    片单 CRUD
    POST   /api/lists/            创建片单
    GET    /api/lists/            查看片单列表
    GET    /api/lists/<id>/       查看片单详情
    PUT    /api/lists/<id>/       修改片单
    DELETE /api/lists/<id>/       删除片单
    """
    serializer_class = ListSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = List.objects.select_related('user').prefetch_related(
            'list_books__work'
        )
        # 公开列表所有人都能看；私有列表只有自己能看
        user = self.request.user
        if user.is_authenticated:
            queryset = queryset.filter(
                Q(is_public=True) | Q(user=user)
            )
        else:
            queryset = queryset.filter(is_public=True)
        return queryset

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    def perform_update(self, serializer):
        # 只允许作者修改
        if serializer.instance.user != self.request.user:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('只能修改自己的片单')
        serializer.save()

    def perform_destroy(self, instance):
        if instance.user != self.request.user:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('只能删除自己的片单')
        instance.delete()


class ListBookViewSet(viewsets.ModelViewSet):
    """
    片单作品管理
    POST   /api/list_books/            添加作品到片单
    DELETE /api/list_books/<id>/       从片单移除作品
    """
    serializer_class = ListBookSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ['get', 'post', 'delete']

    def get_queryset(self):
        return ListBook.objects.all().select_related('list', 'work')

    def perform_create(self, serializer):
        list_id = self.request.data.get('list')
        try:
            lst = List.objects.get(pk=list_id)
        except List.DoesNotExist:
            from rest_framework.exceptions import ValidationError
            raise ValidationError({'list': '片单不存在'})

        if lst.user != self.request.user:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('只能编辑自己的片单')

        serializer.save(list=lst)