from django.contrib import admin
from .models import Attendance, ChatMessage, Meeting, MeetingNote, MeetingSummary


@admin.register(Meeting)
class MeetingAdmin(admin.ModelAdmin):
    list_display = ('title', 'meeting_code', 'host', 'scheduled_at', 'is_active', 'created_at')
    list_filter = ('is_active', 'created_at')
    search_fields = ('title', 'meeting_code', 'host__username')


admin.site.register(Attendance)
admin.site.register(MeetingNote)
admin.site.register(ChatMessage)

admin.site.register(MeetingSummary)
