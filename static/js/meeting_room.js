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
  const notesArea = document.getElementById('notesArea');
  const noteStatus = document.getElementById('noteStatus');
  const speechNotesBtn = document.getElementById('speechNotesBtn');
  const speechHint = document.getElementById('speechHint');
  const participantList = document.getElementById('participantList');
  const participantCount = document.getElementById('participantCount');
  const generateSummaryBtn = document.getElementById('generateSummaryBtn');
  const copySummaryBtn = document.getElementById('copySummaryBtn');
  const addSummaryToNotesBtn = document.getElementById('addSummaryToNotesBtn');
  const summaryOutput = document.getElementById('summaryOutput');
  const summaryStatus = document.getElementById('summaryStatus');

  let mediaStream = null;
  let displayStream = null;
  let lastMessageId = 0;
  let noteSaveTimer = null;
  let noteSaving = false;
  let noteDirty = false;
  let recognition = null;
  let speechActive = false;

  const initialMessages = chatList?.querySelectorAll('[data-message-id]') || [];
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
    if (!chatList || chatList.querySelector(`[data-message-id="${message.id}"]`)) return;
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

  async function saveNotes({silent = false} = {}) {
    if (!notesForm || !notesArea || noteSaving) return true;
    noteSaving = true;
    if (!silent) noteStatus.textContent = 'Saving…';
    try {
      const response = await fetch(room.dataset.noteUrl, {
        method: 'POST', body: new FormData(notesForm), headers: {'X-Requested-With': 'XMLHttpRequest'}
      });
      if (!response.ok) throw new Error();
      noteDirty = false;
      noteStatus.textContent = 'Auto-saved just now';
      return true;
    } catch (_) {
      noteStatus.textContent = 'Auto-save failed — click Save now';
      return false;
    } finally {
      noteSaving = false;
    }
  }

  notesForm?.addEventListener('submit', async (event) => {
    event.preventDefault();
    await saveNotes();
  });

  notesArea?.addEventListener('input', () => {
    noteDirty = true;
    noteStatus.textContent = 'Unsaved changes…';
    clearTimeout(noteSaveTimer);
    noteSaveTimer = setTimeout(() => saveNotes(), 1200);
  });

  function appendSpeechText(text) {
    if (!notesArea || !text.trim()) return;
    const separator = notesArea.value.trim() ? '\n' : '';
    notesArea.value = `${notesArea.value}${separator}${text.trim()}`.slice(0, 20000);
    notesArea.dispatchEvent(new Event('input', {bubbles: true}));
    notesArea.scrollTop = notesArea.scrollHeight;
  }

  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (SpeechRecognition && speechNotesBtn) {
    recognition = new SpeechRecognition();
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.lang = navigator.language || 'en-IN';

    recognition.onresult = (event) => {
      let finalText = '';
      let interimText = '';
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        const text = event.results[i][0].transcript;
        if (event.results[i].isFinal) finalText += text;
        else interimText += text;
      }
      if (finalText.trim()) appendSpeechText(finalText);
      if (interimText.trim()) noteStatus.textContent = `Listening: ${interimText.trim().slice(0, 70)}…`;
    };

    recognition.onerror = (event) => {
      if (event.error === 'not-allowed' || event.error === 'service-not-allowed') {
        speechActive = false;
        speechNotesBtn.textContent = '🎙 Start auto notes';
        speechNotesBtn.classList.remove('active');
        speechHint.textContent = 'Microphone/speech permission was blocked. Allow it in the browser to use speech notes.';
      }
    };

    recognition.onend = () => {
      if (speechActive) {
        try { recognition.start(); } catch (_) {}
      }
    };

    speechNotesBtn.addEventListener('click', () => {
      if (!speechActive) {
        speechActive = true;
        speechNotesBtn.textContent = '⏹ Stop auto notes';
        speechNotesBtn.classList.add('active');
        speechHint.textContent = 'Listening… final recognized phrases are appended to your private notes and auto-saved.';
        try { recognition.start(); } catch (_) {}
      } else {
        speechActive = false;
        speechNotesBtn.textContent = '🎙 Start auto notes';
        speechNotesBtn.classList.remove('active');
        speechHint.textContent = 'Speech notes stopped.';
        try { recognition.stop(); } catch (_) {}
      }
    });
  } else if (speechNotesBtn) {
    speechNotesBtn.disabled = true;
    speechNotesBtn.textContent = 'Speech notes unavailable';
    speechHint.textContent = 'This browser does not support the Web Speech recognition API. Try current Chrome or Edge.';
  }

  async function generateSummary() {
    if (!generateSummaryBtn) return;
    if (noteDirty) await saveNotes({silent: true});

    generateSummaryBtn.disabled = true;
    generateSummaryBtn.textContent = 'Generating…';
    summaryStatus.textContent = 'Reading your notes and meeting chat…';

    const data = new FormData();
    const csrf = notesForm?.querySelector('input[name="csrfmiddlewaretoken"]')?.value;
    if (csrf) data.append('csrfmiddlewaretoken', csrf);

    try {
      const response = await fetch(room.dataset.summaryUrl, {
        method: 'POST', body: data, headers: {'X-Requested-With': 'XMLHttpRequest'}
      });
      const payload = await response.json();
      if (!response.ok || !payload.ok) throw new Error(payload.error || 'Unable to generate summary.');

      summaryOutput.textContent = payload.summary;
      summaryOutput.classList.remove('empty');
      summaryStatus.textContent = `Generated ${payload.updated_at} · ${payload.source.toUpperCase()}${payload.warning ? ` · ${payload.warning}` : ''}`;
      copySummaryBtn.disabled = false;
      addSummaryToNotesBtn.disabled = false;
    } catch (err) {
      summaryStatus.textContent = err.message || 'Unable to generate summary.';
    } finally {
      generateSummaryBtn.disabled = false;
      generateSummaryBtn.textContent = '✨ Generate AI summary';
    }
  }

  generateSummaryBtn?.addEventListener('click', generateSummary);

  copySummaryBtn?.addEventListener('click', async () => {
    const text = summaryOutput?.textContent?.trim();
    if (!text || summaryOutput.classList.contains('empty')) return;
    try {
      await navigator.clipboard.writeText(text);
      const old = copySummaryBtn.textContent;
      copySummaryBtn.textContent = 'Copied!';
      setTimeout(() => copySummaryBtn.textContent = old, 1200);
    } catch (_) {}
  });

  addSummaryToNotesBtn?.addEventListener('click', () => {
    const text = summaryOutput?.textContent?.trim();
    if (!text || !notesArea || summaryOutput.classList.contains('empty')) return;
    const marker = '\n\n===== AI SUMMARY =====\n';
    notesArea.value = `${notesArea.value.trim()}${marker}${text}`.slice(0, 20000);
    notesArea.dispatchEvent(new Event('input', {bubbles: true}));
    notesArea.focus();
  });

  setInterval(pollChat, 3000);
  setInterval(pollParticipants, 5000);
  pollParticipants();

  window.addEventListener('beforeunload', () => {
    if (noteDirty && notesForm && navigator.sendBeacon) {
      try { navigator.sendBeacon(room.dataset.noteUrl, new FormData(notesForm)); } catch (_) {}
    }
    speechActive = false;
    try { recognition?.stop(); } catch (_) {}
    mediaStream?.getTracks().forEach(track => track.stop());
    displayStream?.getTracks().forEach(track => track.stop());
  });
})();
