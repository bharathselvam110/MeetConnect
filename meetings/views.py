from io import BytesIO

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from .forms import MeetingForm
from .models import Attendance, ChatMessage, Meeting, MeetingNote, MeetingSummary


def _meeting_or_404(code):
    return get_object_or_404(Meeting.objects.select_related('host'), meeting_code=code.upper())


def _is_participant(meeting, user):
    if meeting.host_id == user.id:
        return True
    return Attendance.objects.filter(meeting=meeting, user=user).exists()


def _close_open_attendance(meeting, user):
    Attendance.objects.filter(
        meeting=meeting,
        user=user,
        left_at__isnull=True,
    ).update(left_at=timezone.now())


@login_required
def dashboard(request):
    hosted = Meeting.objects.filter(host=request.user)
    joined = (
        Meeting.objects.filter(attendance__user=request.user)
        .exclude(host=request.user)
        .distinct()
        .order_by('-created_at')
    )
    recent = list(hosted.order_by('-created_at')[:6])
    recent += [m for m in joined[:6] if m.pk not in {x.pk for x in recent}]
    recent = sorted(recent, key=lambda m: m.created_at, reverse=True)[:8]

    context = {
        'meetings': recent,
        'hosted_count': hosted.count(),
        'joined_count': joined.count(),
        'active_count': Meeting.objects.filter(
            Q(host=request.user) | Q(attendance__user=request.user),
            is_active=True,
        ).distinct().count(),
    }
    return render(request, 'meetings/dashboard.html', context)


@login_required
def create_meeting(request):
    form = MeetingForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        meeting = form.save(commit=False)
        meeting.host = request.user
        meeting.save()
        messages.success(request, f'Meeting created. Code: {meeting.meeting_code}')
        return redirect('meeting_room', code=meeting.meeting_code)
    return render(request, 'meetings/create_meeting.html', {'form': form})


@login_required
def join_meeting(request):
    error = None
    if request.method == 'POST':
        code = request.POST.get('meeting_code', '').strip().upper().replace('-', '')
        meeting = Meeting.objects.filter(meeting_code=code, is_active=True).first()
        if meeting:
            return redirect('meeting_room', code=meeting.meeting_code)
        error = 'Meeting not found or it has already ended.'
    return render(request, 'meetings/join_meeting.html', {'error': error})


@login_required
def meeting_room(request, code):
    meeting = _meeting_or_404(code)
    if not meeting.is_active:
        messages.info(request, 'This meeting has ended.')
        return redirect('dashboard')

    open_attendance = Attendance.objects.filter(
        meeting=meeting,
        user=request.user,
        left_at__isnull=True,
    ).first()
    if not open_attendance:
        Attendance.objects.create(meeting=meeting, user=request.user)

    note, _ = MeetingNote.objects.get_or_create(meeting=meeting, user=request.user)
    summary, _ = MeetingSummary.objects.get_or_create(meeting=meeting, user=request.user)
    chat = list(meeting.messages.select_related('sender').order_by('-id')[:50])
    chat.reverse()

    active_rows = (
        Attendance.objects.filter(meeting=meeting, left_at__isnull=True)
        .select_related('user')
        .order_by('joined_at')
    )
    seen = set()
    participants = []
    for row in active_rows:
        if row.user_id not in seen:
            participants.append(row)
            seen.add(row.user_id)

    return render(request, 'meetings/meeting_room.html', {
        'meeting': meeting,
        'note': note,
        'summary': summary,
        'chat_messages': chat,
        'participants': participants,
        'is_host': meeting.host_id == request.user.id,
    })


@login_required
@require_POST
def leave_meeting(request, code):
    meeting = _meeting_or_404(code)
    _close_open_attendance(meeting, request.user)
    messages.info(request, 'You left the meeting.')
    return redirect('dashboard')


@login_required
@require_POST
def end_meeting(request, code):
    meeting = _meeting_or_404(code)
    if meeting.host_id != request.user.id:
        raise PermissionDenied('Only the host can end this meeting.')

    if meeting.is_active:
        meeting.is_active = False
        meeting.ended_at = timezone.now()
        meeting.save(update_fields=['is_active', 'ended_at'])
        Attendance.objects.filter(meeting=meeting, left_at__isnull=True).update(left_at=timezone.now())
    messages.success(request, 'Meeting ended.')
    return redirect('dashboard')


@login_required
@require_POST
def save_note(request, code):
    meeting = _meeting_or_404(code)
    if not _is_participant(meeting, request.user):
        raise PermissionDenied

    note, _ = MeetingNote.objects.get_or_create(meeting=meeting, user=request.user)
    note.content = request.POST.get('content', '')[:20000]
    note.save()

    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return JsonResponse({'ok': True, 'updated_at': note.updated_at.isoformat()})
    messages.success(request, 'Notes saved.')
    return redirect('meeting_room', code=meeting.meeting_code)


@login_required
@require_POST
def send_chat(request, code):
    meeting = _meeting_or_404(code)
    if not meeting.is_active or not _is_participant(meeting, request.user):
        raise PermissionDenied

    text = request.POST.get('message', '').strip()[:1000]
    if not text:
        return JsonResponse({'ok': False, 'error': 'Message is empty.'}, status=400)

    message = ChatMessage.objects.create(meeting=meeting, sender=request.user, message=text)
    payload = {
        'ok': True,
        'message': {
            'id': message.id,
            'sender': request.user.username,
            'text': message.message,
            'timestamp': timezone.localtime(message.timestamp).strftime('%I:%M %p'),
            'mine': True,
        },
    }
    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return JsonResponse(payload)
    return redirect('meeting_room', code=meeting.meeting_code)


@login_required
@require_GET
def chat_messages(request, code):
    meeting = _meeting_or_404(code)
    if not _is_participant(meeting, request.user):
        raise PermissionDenied

    try:
        since_id = max(int(request.GET.get('since', 0)), 0)
    except ValueError:
        since_id = 0

    rows = meeting.messages.filter(id__gt=since_id).select_related('sender').order_by('id')[:100]
    data = [{
        'id': row.id,
        'sender': row.sender.username,
        'text': row.message,
        'timestamp': timezone.localtime(row.timestamp).strftime('%I:%M %p'),
        'mine': row.sender_id == request.user.id,
    } for row in rows]
    return JsonResponse({'messages': data, 'active': meeting.is_active})


@login_required
@require_GET
def participants_status(request, code):
    meeting = _meeting_or_404(code)
    if not _is_participant(meeting, request.user):
        raise PermissionDenied

    rows = Attendance.objects.filter(
        meeting=meeting,
        left_at__isnull=True,
    ).select_related('user').order_by('joined_at')
    users = []
    seen = set()
    for row in rows:
        if row.user_id not in seen:
            users.append({'username': row.user.username, 'is_host': row.user_id == meeting.host_id})
            seen.add(row.user_id)
    return JsonResponse({'participants': users, 'count': len(users), 'active': meeting.is_active})


def _pdf_response(buffer, filename):
    buffer.seek(0)
    response = HttpResponse(buffer.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


def _safe_pdf_text(text):
    return str(text).encode('latin-1', errors='replace').decode('latin-1')


@login_required
@require_GET
def attendance_pdf(request, code):
    meeting = _meeting_or_404(code)
    if meeting.host_id != request.user.id:
        raise PermissionDenied('Only the host can download attendance.')

    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4

    def header():
        pdf.setFont('Helvetica-Bold', 18)
        pdf.drawString(48, height - 52, 'MeetConnect Attendance Report')
        pdf.setFont('Helvetica', 10)
        pdf.drawString(48, height - 72, _safe_pdf_text(f'Meeting: {meeting.title}'))
        pdf.drawString(48, height - 88, f'Code: {meeting.meeting_code}')
        pdf.drawString(48, height - 104, _safe_pdf_text(f'Host: {meeting.host.username}'))
        return height - 138

    y = header()
    pdf.setFont('Helvetica-Bold', 9)
    pdf.drawString(48, y, 'Participant')
    pdf.drawString(190, y, 'Joined')
    pdf.drawString(330, y, 'Left')
    y -= 16
    pdf.setFont('Helvetica', 9)

    for row in meeting.attendance.select_related('user').order_by('joined_at'):
        if y < 56:
            pdf.showPage()
            y = header()
        joined = timezone.localtime(row.joined_at).strftime('%d-%m-%Y %I:%M %p')
        left = timezone.localtime(row.left_at).strftime('%d-%m-%Y %I:%M %p') if row.left_at else '-'
        pdf.drawString(48, y, _safe_pdf_text(row.user.username[:24]))
        pdf.drawString(190, y, joined)
        pdf.drawString(330, y, left)
        y -= 15

    pdf.save()
    return _pdf_response(buffer, f'{meeting.meeting_code}_attendance.pdf')


@login_required
@require_GET
def notes_pdf(request, code):
    meeting = _meeting_or_404(code)
    if not _is_participant(meeting, request.user):
        raise PermissionDenied

    note, _ = MeetingNote.objects.get_or_create(meeting=meeting, user=request.user)
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    y = height - 52

    pdf.setFont('Helvetica-Bold', 18)
    pdf.drawString(48, y, 'MeetConnect Meeting Notes')
    y -= 24
    pdf.setFont('Helvetica', 10)
    pdf.drawString(48, y, _safe_pdf_text(f'Meeting: {meeting.title}'))
    y -= 16
    pdf.drawString(48, y, f'Code: {meeting.meeting_code}')
    y -= 16
    pdf.drawString(48, y, _safe_pdf_text(f'User: {request.user.username}'))
    y -= 28

    pdf.setFont('Helvetica', 10)
    text_obj = pdf.beginText(48, y)
    text_obj.setLeading(14)
    content = note.content or 'No notes saved.'
    for paragraph in content.splitlines() or ['']:
        words = paragraph.split(' ')
        line = ''
        for word in words:
            candidate = (line + ' ' + word).strip()
            if len(candidate) > 88:
                text_obj.textLine(_safe_pdf_text(line))
                line = word
                if text_obj.getY() < 56:
                    pdf.drawText(text_obj)
                    pdf.showPage()
                    text_obj = pdf.beginText(48, height - 52)
                    text_obj.setLeading(14)
            else:
                line = candidate
        text_obj.textLine(_safe_pdf_text(line))
        if text_obj.getY() < 56:
            pdf.drawText(text_obj)
            pdf.showPage()
            text_obj = pdf.beginText(48, height - 52)
            text_obj.setLeading(14)
    pdf.drawText(text_obj)
    pdf.save()
    return _pdf_response(buffer, f'{meeting.meeting_code}_notes.pdf')


def _local_meeting_summary(meeting, note_text, chat_rows):
    """Small dependency-free fallback when no OpenAI key is configured."""
    messages_text = [f'{row.sender.username}: {row.message}' for row in chat_rows]
    combined = '\n'.join([note_text.strip(), *messages_text]).strip()
    if not combined:
        return (
            '## Meeting summary\n'
            'No notes or chat messages are available yet.\n\n'
            '## Key points\n- Add notes or chat messages, then generate the summary again.\n\n'
            '## Action items\n- None captured yet.'
        )

    chunks = []
    seen = set()
    for raw in combined.replace('\r', '').split('\n'):
        line = ' '.join(raw.split()).strip(' -•\t')
        if len(line) < 8:
            continue
        key = line.lower()
        if key not in seen:
            chunks.append(line[:240])
            seen.add(key)
        if len(chunks) >= 8:
            break

    key_points = chunks[:5] or ['Meeting content was captured.']
    action_words = ('todo', 'action', 'follow up', 'follow-up', 'need to', 'will ', 'should ', 'must ', 'deadline', 'assign')
    action_items = [line for line in chunks if any(word in line.lower() for word in action_words)][:5]

    lines = [
        '## Meeting summary',
        f'{meeting.title}: ' + (key_points[0][:180] if key_points else 'Meeting notes captured.'),
        '',
        '## Key points',
        *[f'- {item}' for item in key_points],
        '',
        '## Action items',
        *([f'- {item}' for item in action_items] if action_items else ['- No explicit action items detected.']),
    ]
    return '\n'.join(lines)[:12000]


def _openai_meeting_summary(meeting, note_text, chat_rows):
    from openai import OpenAI

    chat_text = '\n'.join(
        f'[{timezone.localtime(row.timestamp).strftime("%H:%M")}] {row.sender.username}: {row.message}'
        for row in chat_rows
    )
    source = (
        f'Meeting title: {meeting.title}\n'
        f'Agenda/description: {meeting.description or "Not provided"}\n\n'
        f'Private notes:\n{note_text or "No private notes."}\n\n'
        f'Meeting chat:\n{chat_text or "No chat messages."}'
    )[:24000]

    client = OpenAI(api_key=settings.OPENAI_API_KEY)
    response = client.responses.create(
        model=settings.OPENAI_MODEL,
        instructions=(
            'You summarize meeting content. Use only the supplied notes and chat. '
            'Do not invent decisions, owners, dates, or facts. Return concise Markdown with exactly these sections: '
            '## Meeting summary, ## Key points, ## Decisions, ## Action items, ## Follow-ups. '
            'Use bullets where helpful. If a section has no evidence, write "- None captured."'
        ),
        input=source,
        max_output_tokens=900,
    )
    return (response.output_text or '').strip()[:12000]


@login_required
@require_POST
def generate_summary(request, code):
    meeting = _meeting_or_404(code)
    if not _is_participant(meeting, request.user):
        raise PermissionDenied

    note, _ = MeetingNote.objects.get_or_create(meeting=meeting, user=request.user)
    chat_rows = list(
        meeting.messages.select_related('sender').order_by('-id')[:120]
    )
    chat_rows.reverse()

    source = 'local'
    warning = ''
    if settings.OPENAI_API_KEY:
        try:
            content = _openai_meeting_summary(meeting, note.content, chat_rows)
            if not content:
                raise ValueError('Empty summary returned by provider.')
            source = 'openai'
        except Exception:
            content = _local_meeting_summary(meeting, note.content, chat_rows)
            warning = 'OpenAI summary was unavailable, so a local fallback summary was generated.'
    else:
        content = _local_meeting_summary(meeting, note.content, chat_rows)
        warning = 'Add OPENAI_API_KEY to your environment to enable the OpenAI-powered summary.'

    summary, _ = MeetingSummary.objects.get_or_create(meeting=meeting, user=request.user)
    summary.content = content
    summary.source = source
    summary.save()

    return JsonResponse({
        'ok': True,
        'summary': summary.content,
        'source': summary.source,
        'updated_at': timezone.localtime(summary.updated_at).strftime('%I:%M %p'),
        'warning': warning,
    })
