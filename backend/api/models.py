"""
新豆瓣系统 - 数据库模型设计

表关系总览:
  User ──1:N──> Review ──N:1──> Work
  User ──M:N──> Work  (通过 Review 中间表, 也通过 UserStatus 关联)
  User ──M:N──> Tag    (通过 WorkTag 关联到 Work)
  User ──1:N──> List (豆列)
  List ──M:N──> Work  (通过 ListBook 关联)
  Review ──1:N──> Like (短评点赞)
  User ──M:N──> User  (通过 Follow 自关联)

约束设计要点:
  - Review: (user_id, work_id) UNIQUE   — 同一用户同一作品只能打分一次
  - Review: rating 字段 CHECK 1~5       — 评分必须在1~5之间
  - Like: (user_id, review_id) UNIQUE   — 同一用户对同一短评只能点赞一次
  - Follow: (follower_id, following_id) UNIQUE — 不能重复关注
  - UserStatus: (user_id, work_id) UNIQUE — 同一用户对同一作品只能标记一次状态
  - ListBook: (list_id, work_id) UNIQUE  — 同一作品中在同一列表中只能出现一次
"""

from django.db import models
from django.contrib.auth.models import AbstractUser
from django.core.validators import MinValueValidator, MaxValueValidator


# =============================================================================
# 用户表 (扩展 Django 内置 User)
# =============================================================================
class User(AbstractUser):
    """
    继承 AbstractUser，增加昵称字段。
    username (唯一), password, email 等字段由 AbstractUser 提供。
    date_joined 字段记录注册时间。
    """
    nickname = models.CharField(
        '昵称',
        max_length=50,
        blank=True,
        default='',
        help_text='用户昵称，显示在公开场合',
    )

    class Meta:
        db_table = 'users'
        verbose_name = '用户'
        verbose_name_plural = '用户'


# =============================================================================
# 作品表 (电影/图书等通用)
# =============================================================================
class Work(models.Model):
    """
    作品主表 — 存储电影、图书等作品的公开信息。
    冗余字段: avg_rating (平均分), ratings_count (评分人数)
    通过 save() / 信号保持与 Review 聚合数据的同步。
    """
    CATEGORY_CHOICES = [
        ('movie', '电影'),
        ('book', '图书'),
        ('tv', '电视剧'),
        ('music', '音乐'),
    ]

    title = models.CharField('作品名称', max_length=200, db_index=True)
    year = models.CharField('年代', max_length=20, blank=True, default='')
    director = models.CharField('导演/作者', max_length=200, blank=True, default='')
    summary = models.TextField('简介', blank=True, default='')
    category = models.CharField(
        '分类',
        max_length=20,
        choices=CATEGORY_CHOICES,
        default='movie',
        db_index=True,
    )

    # ---- 冗余统计字段 ----
    avg_rating = models.FloatField(
        '平均分',
        default=0.0,
        help_text='由所有评分计算的平均分，范围 1.0~5.0',
    )
    ratings_count = models.PositiveIntegerField(
        '评分人数',
        default=0,
        help_text='当前有效评分总数',
    )

    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        db_table = 'works'
        verbose_name = '作品'
        verbose_name_plural = '作品'
        indexes = [
            models.Index(fields=['title'], name='idx_work_title'),
            models.Index(fields=['category'], name='idx_work_category'),
            models.Index(fields=['avg_rating'], name='idx_work_avg_rating'),
        ]
        ordering = ['-created_at']

    def __str__(self):
        return self.title


# =============================================================================
# 标签表
# =============================================================================
class Tag(models.Model):
    """
    标签表 — 用于作品分类筛选。
    一个作品可以有多个标签 (M:N 通过 WorkTag)。
    """
    name = models.CharField(
        '标签名',
        max_length=50,
        unique=True,
        db_index=True,
    )

    class Meta:
        db_table = 'tags'
        verbose_name = '标签'
        verbose_name_plural = '标签'
        ordering = ['name']

    def __str__(self):
        return self.name


# =============================================================================
# 作品-标签关联表 (多对多中间表)
# =============================================================================
class WorkTag(models.Model):
    """
    作品与标签的多对多关联表。
    使用独立中间表而非 Django 的 ManyToManyField，
    以便在表上附加额外字段（如标签来源、权重等）并更清晰地展示关系。
    """
    work = models.ForeignKey(
        Work,
        on_delete=models.CASCADE,
        related_name='work_tags',
        verbose_name='作品',
    )
    tag = models.ForeignKey(
        Tag,
        on_delete=models.CASCADE,
        related_name='work_tags',
        verbose_name='标签',
    )

    class Meta:
        db_table = 'work_tags'
        verbose_name = '作品标签'
        verbose_name_plural = '作品标签'
        unique_together = [('work', 'tag')]  # 同一作品同一标签不重复
        indexes = [
            models.Index(fields=['work', 'tag'], name='idx_worktag_wt'),
        ]

    def __str__(self):
        return f'{self.work.title} - {self.tag.name}'


# =============================================================================
# 评分短评表
# =============================================================================
class Review(models.Model):
    """
    评分短评表 — 核心业务表。
    每个用户对每个作品只能有一条评分记录。
    约束:
      - UNIQUE(user, work): 同一用户对同一作品只能评分一次
      - rating 字段 1~5 整数: 通过 validators + CHECK 约束双重保证
    """
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='reviews',
        verbose_name='用户',
    )
    work = models.ForeignKey(
        Work,
        on_delete=models.CASCADE,
        related_name='reviews',
        verbose_name='作品',
    )
    rating = models.PositiveSmallIntegerField(
        '评分',
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        help_text='1~5 星整数',
    )
    content = models.TextField(
        '短评内容',
        blank=True,
        default='',
        help_text='用户短评，可为空',
    )
    likes_count = models.PositiveIntegerField(
        '点赞数',
        default=0,
        help_text='该短评被点赞的总数（冗余字段，通过 Like 同步）',
    )
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        db_table = 'reviews'
        verbose_name = '评分短评'
        verbose_name_plural = '评分短评'
        unique_together = [('user', 'work')]  # 同一用户同一作品只能打分一次
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'work'], name='idx_review_user_work'),
            models.Index(fields=['work'], name='idx_review_work'),
            models.Index(fields=['-created_at'], name='idx_review_created'),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(rating__gte=1) & models.Q(rating__lte=5),
                name='chk_review_rating_range',
            ),
        ]

    def __str__(self):
        return f'{self.user.username} -> {self.work.title}: {self.rating}星'


# =============================================================================
# 用户作品状态表 (想看/在看/看过)
# =============================================================================
class UserStatus(models.Model):
    """
    用户对作品的状态标记 (想看/在看/看过)。
    每个用户对每个作品只能有一个状态。
    """
    STATUS_CHOICES = [
        ('wish', '想看'),
        ('doing', '在看'),
        ('done', '看过'),
    ]

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='statuses',
        verbose_name='用户',
    )
    work = models.ForeignKey(
        Work,
        on_delete=models.CASCADE,
        related_name='statuses',
        verbose_name='作品',
    )
    status = models.CharField(
        '状态',
        max_length=10,
        choices=STATUS_CHOICES,
        default='wish',
    )
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        db_table = 'user_statuses'
        verbose_name = '用户作品状态'
        verbose_name_plural = '用户作品状态'
        unique_together = [('user', 'work')]  # 同一用户对同一作品只能标记一次
        ordering = ['-updated_at']

    def __str__(self):
        return f'{self.user.username} - {self.work.title}: {self.get_status_display()}'


# =============================================================================
# 短评点赞表
# =============================================================================
class Like(models.Model):
    """
    用户对短评的点赞（"有用"）。
    约束:
      - UNIQUE(user, review): 同一用户对同一条短评只能点赞一次
    """
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='likes',
        verbose_name='用户',
    )
    review = models.ForeignKey(
        Review,
        on_delete=models.CASCADE,
        related_name='likes',
        verbose_name='短评',
    )
    created_at = models.DateTimeField('点赞时间', auto_now_add=True)

    class Meta:
        db_table = 'likes'
        verbose_name = '点赞'
        verbose_name_plural = '点赞'
        unique_together = [('user', 'review')]  # 同一用户对同一短评只能点赞一次
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'review'], name='idx_like_user_review'),
            models.Index(fields=['review'], name='idx_like_review'),
        ]

    def __str__(self):
        return f'{self.user.username} 赞了 #{self.review.id}'


# =============================================================================
# 用户关注表 (自关联 M:N)
# =============================================================================
class Follow(models.Model):
    """
    用户关注关系 — 自关联多对多。
    约束:
      - UNIQUE(follower, following): 不能重复关注同一用户
      - follower != following: 不能关注自己 (在 save() 中校验)
    """
    follower = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='following_list',  # 我关注的人
        verbose_name='关注者',
    )
    following = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='followers_list',  # 关注我的粉丝
        verbose_name='被关注者',
    )
    created_at = models.DateTimeField('关注时间', auto_now_add=True)

    class Meta:
        db_table = 'follows'
        verbose_name = '关注'
        verbose_name_plural = '关注'
        unique_together = [('follower', 'following')]  # 不能重复关注
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['follower', 'following'], name='idx_follow_pair'),
            models.Index(fields=['following'], name='idx_follow_following'),
        ]
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(follower=models.F('following')),
                name='chk_follow_no_self',
            ),
        ]

    def __str__(self):
        return f'{self.follower.username} 关注了 {self.following.username}'


# =============================================================================
# 片单/豆列表
# =============================================================================
class List(models.Model):
    """
    用户创建的自定义列表（片单/豆列/书单）。
    """
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='lists',
        verbose_name='创建者',
    )
    name = models.CharField('列表名称', max_length=200)
    description = models.TextField('简介', blank=True, default='')
    cover_work = models.ForeignKey(
        Work,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='list_covers',
        verbose_name='封面作品',
        help_text='用作列表封面的代表作品',
    )
    is_public = models.BooleanField(
        '是否公开',
        default=True,
        help_text='公开列表对所有用户可见',
    )
    created_at = models.DateTimeField('创建时间', auto_now_add=True)
    updated_at = models.DateTimeField('更新时间', auto_now=True)

    class Meta:
        db_table = 'lists'
        verbose_name = '片单'
        verbose_name_plural = '片单'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'name'], name='idx_list_user_name'),
        ]

    def __str__(self):
        return f'{self.user.username} 的 "{self.name}"'


# =============================================================================
# 片单-作品关联表
# =============================================================================
class ListBook(models.Model):
    """
    片单与作品的多对多关联表。
    支持用户在将作品加入列表时填写推荐语。
    """
    list = models.ForeignKey(
        List,
        on_delete=models.CASCADE,
        related_name='list_books',
        verbose_name='片单',
    )
    work = models.ForeignKey(
        Work,
        on_delete=models.CASCADE,
        related_name='list_books',
        verbose_name='作品',
    )
    recommendation = models.TextField(
        '推荐语',
        blank=True,
        default='',
        help_text='用户推荐该作品的理由',
    )
    sort_order = models.PositiveIntegerField(
        '排序',
        default=0,
        help_text='列表中的排列顺序（越小越靠前）',
    )
    added_at = models.DateTimeField('加入时间', auto_now_add=True)

    class Meta:
        db_table = 'list_books'
        verbose_name = '片单作品'
        verbose_name_plural = '片单作品'
        unique_together = [('list', 'work')]  # 同一作品中在同一列表中只能出现一次
        ordering = ['sort_order', '-added_at']
        indexes = [
            models.Index(fields=['list', 'work'], name='idx_listbook_lw'),
            models.Index(fields=['work'], name='idx_listbook_work'),
        ]

    def __str__(self):
        return f'{self.list.name} <- {self.work.title}'