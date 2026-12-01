from django.contrib import admin

from .models import Division, Entry, Session


class LockedAfterScheduling:
    def has_change_permission(self, request, obj=None):
        return super().has_change_permission(request, obj) and not (
            obj and obj.sessions.filter(matches__isnull=False).exists()
        )

    def has_delete_permission(self, request, obj=None):
        return super().has_delete_permission(request, obj) and not (
            obj and obj.sessions.filter(matches__isnull=False).exists()
        )


class EntryInline(admin.TabularInline):
    model = Entry
    readonly_fields = ('claim_code',)
    extra = 1


class SessionInline(admin.StackedInline):
    model = Session
    extra = 1


@admin.register(Division)
class DivisionAdmin(LockedAfterScheduling, admin.ModelAdmin):
    list_display = ('name', 'level', 'format', 'roster_size')
    readonly_fields = ('join_code', 'spectator_code')
    inlines = (EntryInline, SessionInline)
    search_fields = ('name',)
