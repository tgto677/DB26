from django.contrib import admin
from .models import (
    User, Work, Tag, WorkTag, Review,
    UserStatus, Like, Follow, List, ListBook,
)

admin.site.register(User)
admin.site.register(Work)
admin.site.register(Tag)
admin.site.register(WorkTag)
admin.site.register(Review)
admin.site.register(UserStatus)
admin.site.register(Like)
admin.site.register(Follow)
admin.site.register(List)
admin.site.register(ListBook)