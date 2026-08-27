from django.urls import path
from . import views

urlpatterns = [
    path('dashboard/', views.dashboard, name='dashboard'),
    path('meeting/create/', views.create_meeting, name='create_meeting'),
    path('meeting/join/', views.join_meeting, name='join_meeting'),
    path('meeting/<str:code>/', views.meeting_room, name='meeting_room'),
    path('meeting/<str:code>/leave/', views.leave_meeting, name='leave_meeting'),
    path('meeting/<str:code>/end/', views.end_meeting, name='end_meeting'),
    path('meeting/<str:code>/note/', views.save_note, name='save_note'),
    path('meeting/<str:code>/chat/', views.send_chat, name='send_chat'),
    path('meeting/<str:code>/chat/messages/', views.chat_messages, name='chat_messages'),
    path('meeting/<str:code>/participants/', views.participants_status, name='participants_status'),
    path('meeting/<str:code>/attendance.pdf', views.attendance_pdf, name='attendance_pdf'),
    path('meeting/<str:code>/notes.pdf', views.notes_pdf, name='notes_pdf'),
    path('meeting/<str:code>/summary/generate/', views.generate_summary, name='generate_summary'),
]
