(() => {
  const room = document.getElementById('meetingRoom');
  if (!room) return;

  const localVideo = document.getElementById('localVideo');
  const placeholder = document.getElementById('videoPlaceholder');
  const cameraBtn = document.getElementById('cameraBtn');
  const micBtn = document.getElementById('micBtn');
  const screenBtn = document.getElementById('screenBtn');
  const copyBtn = document.getElementById('copyBtn');
  const copyCodeBtn = document.getElementById('copyCodeBtn');
  const chatForm = document.getElementById('chatForm');
  const chatList = document.getElementById('chatList');
  const notesForm = document.getElementById('notesForm');
  const noteStatus = document.getElementById('noteStatus');
  const participantList = document.getElementById('participantList');
  const participantCount = document.getElementById('participantCount');

  let mediaStream = null;
  let displayStream = null;
  let lastMessageId = 0;

  const initialMessages = chatList.querySelectorAll('[data-message-id]');
  if (initialMessages.length) {
    lastMessageId = Number(initialMessages[initialMessages.length - 1].dataset.messageId || 0);
    chatList.scrollTop = chatList.scrollHeight;
  }

  async function ensureMedia() {
    if (mediaStream) return mediaStream;
    try {
      mediaStream = await navigator.mediaDevices.getUserMedia({ video: true, audio: true });
      localVideo.srcObject = mediaStream;
      localVideo.style.display = 'block';
      placeholder.style.display = 'none';
      cameraBtn.classList.add('active');
      micBtn.classList.add('active');
      return mediaStream;
    } catch (err) {
      alert('Camera/microphone permission was not granted. You can still use chat and notes.');
      return null;
    }
  }

  cameraBtn?.addEventListener('click', async () => {
    const stream = await ensureMedia();
    if (!stream) return;
    const track = stream.getVideoTracks()[0];
    if (!track) return;
    track.enabled = !track.enabled;
    cameraBtn.classList.toggle('active', track.enabled);
    localVideo.style.display = track.enabled ? 'block' : 'none';
    placeholder.style.display = track.enabled ? 'none' : 'grid';
  });

  micBtn?.addEventListener('click', async () => {
    const stream = await ensureMedia();
    if (!stream) return;
    const track = stream.getAudioTracks()[0];
    if (!track) return;
    track.enabled = !track.enabled;
    micBtn.classList.toggle('active', track.enabled);
  });

  screenBtn?.addEventListener('click', async () => {
    if (displayStream) {
      displayStream.getTracks().forEach(track => track.stop());
      displayStream = null;
      room.querySelector('.video-stage').classList.remove('screen-sharing');
      if (mediaStream) localVideo.srcObject = mediaStream;
      screenBtn.classList.remove('active');
      return;
    }
    try {
      displayStream = await navigator.mediaDevices.getDisplayMedia({ video: true });
      localVideo.srcObject = displayStream;
      localVideo.style.display = 'block';
      placeholder.style.display = 'none';
      room.querySelector('.video-stage').classList.add('screen-sharing');
      screenBtn.classList.add('active');
      displayStream.getVideoTracks()[0].addEventListener('ended', () => {
        displayStream = null;
        room.querySelector('.video-stage').classList.remove('screen-sharing');
        screenBtn.classList.remove('active');
        if (mediaStream) localVideo.srcObject = mediaStream;
        else {
          localVideo.style.display = 'none';
          placeholder.style.display = 'grid';
        }
      });
    } catch (_) {}
  });

  async function copyInvite() {
    const code = document.getElementById('meetingCode')?.textContent?.trim() || '';
    const text = `Join my MeetConnect meeting\nCode: ${code}\n${window.location.href}`;
    try {
      await navigator.clipboard.writeText(text);
      const button = document.activeElement;
      if (button) {
        const old = button.textContent;
        button.textContent = 'Copied!';
        setTimeout(() => button.textContent = old, 1200);
      }
    } catch (_) {
      window.prompt('Copy this meeting invite:', text);
    }
  }

  copyBtn?.addEventListener('click', copyInvite);
  copyCodeBtn?.addEventListener('click', copyInvite);

  function escapeHtml(value) {
    const div = document.createElement('div');
    div.textContent = value;
    return div.innerHTML;
  }

  function appendMessage(message) {
    if (chatList.querySelector(`[data-message-id="${message.id}"]`)) return;
    document.getElementById('chatEmpty')?.remove();
    const item = document.createElement('div');
    item.className = `chat-message${message.mine ? ' mine' : ''}`;
    item.dataset.messageId = message.id;
    item.innerHTML = `<div><strong>${escapeHtml(message.sender)}</strong><time>${escapeHtml(message.timestamp)}</time></div><p>${escapeHtml(message.text)}</p>`;
    chatList.appendChild(item);
    lastMessageId = Math.max(lastMessageId, Number(message.id));
    chatList.scrollTop = chatList.scrollHeight;
  }

  chatForm?.addEventListener('submit', async (event) => {
    event.preventDefault();
    const input = chatForm.querySelector('input[name="message"]');
    if (!input.value.trim()) return;
    const data = new FormData(chatForm);
    try {
      const response = await fetch(room.dataset.sendUrl, {
        method: 'POST', body: data, headers: {'X-Requested-With': 'XMLHttpRequest'}
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.error || 'Unable to send message.');
      appendMessage(payload.message);
      input.value = '';
      input.focus();
    } catch (err) {
      alert(err.message || 'Unable to send message.');
    }
  });

  async function pollChat() {
    try {
      const response = await fetch(`${room.dataset.chatUrl}?since=${lastMessageId}`, {headers: {'Accept': 'application/json'}});
      if (!response.ok) return;
      const payload = await response.json();
      payload.messages.forEach(appendMessage);
      if (payload.active === false) window.location.reload();
    } catch (_) {}
  }

  async function pollParticipants() {
    try {
      const response = await fetch(room.dataset.participantsUrl, {headers: {'Accept': 'application/json'}});
      if (!response.ok) return;
      const payload = await response.json();
      participantCount.textContent = payload.count;
      participantList.innerHTML = payload.participants.map(user => `
        <div class="participant-row">
          <span class="avatar-sm">${escapeHtml(user.username.slice(0, 1).toUpperCase())}</span>
          <span>${escapeHtml(user.username)}</span>
          ${user.is_host ? '<small>Host</small>' : ''}
        </div>`).join('');
      if (payload.active === false) window.location.reload();
    } catch (_) {}
  }

  notesForm?.addEventListener('submit', async (event) => {
    event.preventDefault();
    noteStatus.textContent = 'Saving…';
    try {
      const response = await fetch(room.dataset.noteUrl, {
        method: 'POST', body: new FormData(notesForm), headers: {'X-Requested-With': 'XMLHttpRequest'}
      });
      if (!response.ok) throw new Error();
      noteStatus.textContent = 'Saved just now';
    } catch (_) {
      noteStatus.textContent = 'Save failed — try again';
    }
  });

  setInterval(pollChat, 3000);
  setInterval(pollParticipants, 5000);
  pollParticipants();

  window.addEventListener('beforeunload', () => {
    mediaStream?.getTracks().forEach(track => track.stop());
    displayStream?.getTracks().forEach(track => track.stop());
  });
})();
