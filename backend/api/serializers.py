"""
序列化器 — 控制 API 输入输出字段
"""
from rest_framework import serializers
from .models import (
    User, Work, Tag, WorkTag, Review,
    UserStatus, Like, Follow, List, ListBook,
)


# ------------------------------------------------------------------
# 用户
# ------------------------------------------------------------------
class UserRegisterSerializer(serializers.ModelSerializer):
    """用户注册"""
    password = serializers.CharField(write_only=True, min_length=6)
    password2 = serializers.CharField(write_only=True, style={'input_type': 'password'})

    class Meta:
        model = User
        fields = ['username', 'password', 'password2', 'nickname', 'email']

    def validate(self, attrs):
        if attrs['password'] != attrs['password2']:
            raise serializers.ValidationError({'password': '两次密码输入不一致'})
        return attrs

    def create(self, validated_data):
        validated_data.pop('password2')
        password = validated_data.pop('password')
        user = User(**validated_data)
        user.set_password(password)
        user.save()
        return user


class UserSerializer(serializers.ModelSerializer):
    """用户公开信息"""
    class Meta:
        model = User
        fields = ['id', 'username', 'nickname', 'date_joined']


# ------------------------------------------------------------------
# 作品
# ------------------------------------------------------------------
class TagSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tag
        fields = ['id', 'name']


class WorkListSerializer(serializers.ModelSerializer):
    """作品列表（精简版）"""
    tags = serializers.SerializerMethodField()

    class Meta:
        model = Work
        fields = ['id', 'title', 'year', 'director', 'category',
                  'avg_rating', 'ratings_count', 'tags']

    def get_tags(self, obj):
        tags = obj.work_tags.select_related('tag').all()
        return [t.tag.name for t in tags]


class WorkDetailSerializer(serializers.ModelSerializer):
    """作品详情（完整版）"""
    tags = serializers.SerializerMethodField()

    class Meta:
        model = Work
        fields = ['id', 'title', 'year', 'director', 'summary', 'category',
                  'avg_rating', 'ratings_count', 'tags', 'created_at']

    def get_tags(self, obj):
        tags = obj.work_tags.select_related('tag').all()
        return TagSerializer([t.tag for t in tags], many=True).data


# ------------------------------------------------------------------
# 评分短评
# ------------------------------------------------------------------
class ReviewSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    work = WorkListSerializer(read_only=True)

    class Meta:
        model = Review
        fields = ['id', 'user', 'work', 'rating', 'content',
                  'likes_count', 'created_at', 'updated_at']
        read_only_fields = ['likes_count']


# ------------------------------------------------------------------
# 用户状态
# ------------------------------------------------------------------
class UserStatusSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    work = WorkListSerializer(read_only=True)

    class Meta:
        model = UserStatus
        fields = ['id', 'user', 'work', 'status', 'updated_at']


# ------------------------------------------------------------------
# 点赞
# ------------------------------------------------------------------
class LikeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Like
        fields = ['id', 'user', 'review', 'created_at']
        read_only_fields = ['user']


# ------------------------------------------------------------------
# 关注
# ------------------------------------------------------------------
class FollowSerializer(serializers.ModelSerializer):
    follower = UserSerializer(read_only=True)
    following = UserSerializer(read_only=True)

    class Meta:
        model = Follow
        fields = ['id', 'follower', 'following', 'created_at']


# ------------------------------------------------------------------
# 片单
# ------------------------------------------------------------------
class ListBookSerializer(serializers.ModelSerializer):
    work = WorkListSerializer(read_only=True)

    class Meta:
        model = ListBook
        fields = ['id', 'work', 'recommendation', 'sort_order', 'added_at']


class ListSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    list_books = ListBookSerializer(many=True, read_only=True)

    class Meta:
        model = List
        fields = ['id', 'user', 'name', 'description', 'cover_work',
                  'is_public', 'list_books', 'created_at', 'updated_at']


# ------------------------------------------------------------------
# 统计
# ------------------------------------------------------------------
class RatingDistributionSerializer(serializers.Serializer):
    """评分星级分布"""
    star = serializers.IntegerField(help_text='星级 1~5')
    count = serializers.IntegerField(help_text='该星级的评分人数')