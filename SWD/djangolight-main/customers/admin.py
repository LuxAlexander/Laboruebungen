from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Customer

@admin.register(Customer)
class CustomerAdmin(UserAdmin):
    list_display = ("username", "first_name", "last_name", "email", "is_staff", "is_active", "date_joined")
    list_filter = ("is_staff", "is_active", "groups")
