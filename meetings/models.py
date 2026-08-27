import secrets

from django.conf import settings
from django.db import models


class Meeting(models.Model):
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, max_length=1000)
    host = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='hosted_meetings',
    )
    meeting_code = models.CharField(max_length=12, unique=True, editable=False, db_index=True)
    scheduled_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ['-created_at']

    def save(self, *args, **kwargs):
        if not self.meeting_code:
            while True:
                candidate = secrets.token_hex(4).upper()
                if not Meeting.objects.filter(meeting_code=candidate).exists():
                    self.meeting_code = candidate
                    break
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.title} ({self.meeting_code})'


class Attendance(models.Model):
    meeting = models.ForeignKey(Meeting, on_delete=models.CASCADE, related_name='attendance')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    joined_at = models.DateTimeField(auto_now_add=True)
    left_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-joined_at']
        indexes = [models.Index(fields=['meeting', 'user', 'left_at'])]

    def __str__(self):
        return f'{self.user} in {self.meeting.meeting_code}'


class MeetingNote(models.Model):
    meeting = models.ForeignKey(Meeting, on_delete=models.CASCADE, related_name='notes')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    content = models.TextField(blank=True, max_length=20000)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['meeting', 'user'], name='unique_meeting_note_per_user')
        ]


class ChatMessage(models.Model):
    meeting = models.ForeignKey(Meeting, on_delete=models.CASCADE, related_name='messages')
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    message = models.CharField(max_length=1000)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['timestamp']
        indexes = [models.Index(fields=['meeting', 'timestamp'])]


class MeetingSummary(models.Model):
    meeting = models.ForeignKey(Meeting, on_delete=models.CASCADE, related_name='summaries')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    content = models.TextField(blank=True, max_length=12000)
    source = models.CharField(max_length=20, default='local')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['meeting', 'user'], name='unique_meeting_summary_per_user')
        ]

    def __str__(self):
        return f'Summary for {self.user} - {self.meeting.meeting_code}'
