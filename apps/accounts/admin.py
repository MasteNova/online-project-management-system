from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import LoginHistory, Role_, User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    ordering = ["username"]
    list_display = ["username", "full_name", "primary_role", "status", "is_active"]
    list_filter = ["primary_role", "status", "is_active"]
    search_fields = ["username", "full_name", "email"]
    readonly_fields = ["id", "created_at", "updated_at", "last_login", "password_changed_at"]
    fieldsets = (
        (None, {"fields": ("username", "password")}),
        ("Identity", {"fields": ("full_name", "first_name", "last_name", "email", "phone")}),
        ("Role & status", {"fields": ("primary_role", "status", "deactivated_reason")}),
        ("Security", {"fields": ("must_change_password", "failed_login_count", "locked_until")}),
        ("Flags", {"fields": ("is_active", "is_staff", "is_superuser")}),
        ("Audit", {"fields": ("id", "created_at", "updated_at", "last_login")}),
    )
    add_fieldsets = (
        (None, {"fields": ("username", "email", "full_name", "primary_role", "password1", "password2")}),
    )


@admin.register(Role_)
class RoleAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "is_system"]


@admin.register(LoginHistory)
class LoginHistoryAdmin(admin.ModelAdmin):
    list_display = ["occurred_at", "attempted_username", "outcome", "ip_address"]
    list_filter = ["outcome"]
    search_fields = ["attempted_username"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
