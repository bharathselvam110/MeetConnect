# MeetConnect Improved

A polished Django meeting starter with local camera/microphone controls, screen sharing preview, meeting codes, participant attendance, auto-refresh chat, private notes, and PDF exports.

## Improvements in this version

- Safer Django production settings and environment variables
- Better registration/login validation
- Responsive professional UI
- Host/participant permissions
- Host-only end meeting action
- Host-only attendance PDF export
- Personal meeting notes PDF export
- AJAX chat refresh every 3 seconds
- Participant status refresh every 5 seconds
- Safer POST-only leave/logout/end actions
- Render deployment files included
- Duplicate static settings removed

## Important limitation

The browser camera, microphone and screen-share controls are local previews. True multi-user video requires WebRTC peer signaling plus STUN/TURN infrastructure (or a video provider). Chat/notes/attendance work through Django.

## Windows PowerShell setup

```powershell
cd MeetConnect-Improved
python -m venv venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open: `http://127.0.0.1:8000/`

## Render

Build command:

```text
./build.sh
```

Start command:

```text
python manage.py migrate && gunicorn meetconnect.wsgi:application
```

Environment variables:

- `SECRET_KEY`: long random value
- `DEBUG`: `False`
- `DATABASE_URL`: your PostgreSQL connection string (recommended so data persists)
- `ALLOWED_HOSTS`: optional; Render hostname is automatically detected

A `render.yaml` is included. When using it, provide `DATABASE_URL` in Render.

## Updating your GitHub repository

After copying these files into your repository folder:

```powershell
git add .
git commit -m "Improve MeetConnect"
git push origin main
```
