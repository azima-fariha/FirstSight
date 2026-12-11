// FirstLight front end (Alpine.js, no build step, works offline).
// Screens follow the UX prototype: home -> safety -> (unsafe) -> pick -> guide -> handoff.
// The guide screen renders whatever POST /ask returns (question | choice | procedure | end).

const IC = {
  hand: ['M18 11V6a2 2 0 0 0-4 0v5', 'M14 10V4a2 2 0 0 0-4 0v6', 'M10 10.5V6a2 2 0 0 0-4 0v8', 'M18 8a2 2 0 1 1 4 0v6a8 8 0 0 1-8 8h-2c-2.8 0-4.5-.86-6-2.34l-3.6-3.6a2 2 0 0 1 2.83-2.82L7 15'],
  wind: ['M17.7 7.7a2.5 2.5 0 1 1 1.8 4.3H2', 'M9.6 4.6A2 2 0 1 1 11 8H2', 'M12.6 19.4A2 2 0 1 0 14 16H2'],
  heart: ['M19 14c1.5-1.5 3-3.2 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.8 0-3 .5-4.5 2-1.5-1.5-2.7-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4 3 5.5l7 7Z'],
  drop: ['M12 2.7s-6 6.4-6 11a6 6 0 0 0 12 0c0-4.6-6-11-6-11z'],
  flame: ['M8.5 14.5A2.5 2.5 0 0 0 11 12c0-1.4-.5-2-1-3-1.1-2.1-.2-4 2-6 .5 2.5 2 4.9 4 6.5 2 1.6 3 3.5 3 5.5a7 7 0 1 1-14 0c0-1.2.4-2.3 1-3.3.3 1.6 1.2 2.8 2.5 2.8z'],
  bone: ['M17 10c.7-.7 1.7 0 2.5 0a2.5 2.5 0 1 0 0-5 .5.5 0 0 1-.5-.5 2.5 2.5 0 1 0-5 0c0 .8.7 1.8 0 2.5l-7 7c-.7.7-1.7 0-2.5 0a2.5 2.5 0 0 0 0 5c.3 0 .5.2.5.5a2.5 2.5 0 1 0 5 0c0-.8-.7-1.8 0-2.5Z'],
  question: ['M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20z', 'M9.1 9a3 3 0 0 1 5.8 1c0 2-3 3-3 3', 'M12 17h.01'],
  shield: ['M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z'],
  alert: ['M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z', 'M12 9v4', 'M12 17h.01'],
  user: ['M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2', 'M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z'],
  zap: ['M13 2 3 14h9l-1 8 10-12h-9l1-8z'],
  bolt: ['M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20z', 'M12 8v4', 'M12 16h.01'],
  voiceOn: ['M11 5 6 9H2v6h4l5 4V5z', 'M15.5 8.5a5 5 0 0 1 0 7', 'M19 5a10 10 0 0 1 0 14'],
  voiceOff: ['M11 5 6 9H2v6h4l5 4V5z', 'M22 9l-6 6', 'M16 9l6 6'],
  back: ['m15 18-6-6 6-6'],
  x: ['M18 6 6 18', 'M6 6l12 12'],
};
function svg(name, size = 24, sw = 2.2) {
  const paths = (IC[name] || IC.question).map(d => `<path d="${d}"></path>`).join('');
  return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths}</svg>`;
}

// Scenario cards: the text is sent to /ask; the backend picks the protocol.
// Cards whose text matches a red flag (not breathing, seizure) skip the model entirely.
const CARDS = [
  { label: 'Bleeding', color: '#FF375F', icon: 'drop', text: 'Someone is bleeding badly from a wound', self: 'I am bleeding badly from a wound' },
  { label: 'Not breathing', color: '#FFD60A', icon: 'heart', text: 'They are not breathing', self: 'Someone near me is not breathing', selfWho: 'other' },
  { label: 'Choking', color: '#0A84FF', icon: 'wind', text: 'My friend is choking', self: 'I am choking' },
  { label: 'Burn', color: '#FF9F0A', icon: 'flame', text: 'They got a burn', self: 'I got a burn' },
  { label: 'Broken bone', color: '#BF5AF2', icon: 'bone', text: 'I think they broke a bone', self: 'I think I broke a bone' },
  { label: 'Seizure', color: '#32D7E6', icon: 'zap', text: 'They are having a seizure', self: 'Someone near me is having a seizure', selfWho: 'other' },
  { label: 'Allergic reaction', color: '#A3F33A', icon: 'alert', text: 'They are having an allergic reaction', self: 'I am having an allergic reaction' },
  { label: 'Not sure', color: '#8E8E93', icon: 'question', text: "Someone is hurt and I don't know what's wrong", self: "I am hurt and I don't know what's wrong" },
];
const ACCENT = { 'severe-bleeding': '#FF375F', cpr: '#FFD60A', 'unresponsive-breathing': '#FFD60A', choking: '#0A84FF',
  burns: '#FF9F0A', 'fracture-sprain': '#BF5AF2', seizure: '#32D7E6', anaphylaxis: '#A3F33A', 'assess-scene': '#32D7E6',
  drowning: '#0A84FF', 'head-spine-injury': '#BF5AF2', 'heat-stroke': '#FF9F0A', hypothermia: '#32D7E6', stroke: '#FF375F',
  'chest-pain': '#FF375F', asthma: '#0A84FF', poisoning: '#A3F33A', 'snake-bite': '#A3F33A', shock: '#FF375F' };
const ICON = { 'severe-bleeding': 'drop', cpr: 'heart', choking: 'wind', burns: 'flame', 'fracture-sprain': 'bone',
  seizure: 'zap', anaphylaxis: 'alert', lightning: 'zap' };
const CHECKIN_MS = 180000;
const DEFAULT_PROFILE = [
  { k: 'Name', v: '' }, { k: 'Allergies', v: '' }, { k: 'Conditions', v: '' }, { k: 'Medication', v: '' }, { k: 'Emergency contact', v: '' },
];

function fl() {
  return {
    svg, cards: CARDS,
    screen: 'home', sid: '', r: null, step: 0, stepStart: Date.now(), now: Date.now(),
    loading: false, error: '', voice: localStorage.getItem('fl_voice') !== '0',
    sheet: null, reassessAt: 0, log: [], emStart: Date.now(), sceneSafe: false, lastStatus: 'Monitoring',
    text: '', profile: JSON.parse(localStorage.getItem('fl_profile') || 'null') || DEFAULT_PROFILE,
    audio: null,
    notice: '', lastSaid: '',
    who: null, // 'self' | 'other' | null (server detects from the first message)

    init() {
      setInterval(() => {
        this.now = Date.now();
        if (this.screen === 'guide' && !this.sheet && this.reassessAt && this.now >= this.reassessAt && this.r && this.r.type !== 'end') {
          this.sheet = 'q1'; this.say('Check-in. ' + this.checkinQ);
        }
      }, 250);
      setInterval(() => { if (this.screen === 'guide' && this.isCpr && this.voice && !this.sheet) this.click(); }, 545);
    },

    // ---------- helpers ----------
    clock(ms) { const d = new Date(ms); return String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0'); },
    fmt(sec) { sec = Math.max(0, Math.ceil(sec)); return Math.floor(sec / 60) + ':' + String(sec % 60).padStart(2, '0'); },
    addLog(text, c) { this.log.push({ t: this.clock(Date.now()), text, c: c || '#AEAEB2' }); },
    unlock() {
      try { if (!this.audio) this.audio = new (window.AudioContext || window.webkitAudioContext)(); if (this.audio.state === 'suspended') this.audio.resume(); } catch (e) {}
    },
    click() {
      try { const a = this.audio; if (!a) return; const o = a.createOscillator(), g = a.createGain();
        o.frequency.value = 1200; g.gain.setValueAtTime(0.25, a.currentTime); g.gain.exponentialRampToValueAtTime(0.001, a.currentTime + 0.05);
        o.connect(g); g.connect(a.destination); o.start(); o.stop(a.currentTime + 0.06); } catch (e) {}
    },
    say(t) {
      if (!this.voice || !t) return;
      try { speechSynthesis.cancel(); const u = new SpeechSynthesisUtterance(t); u.lang = 'en-US'; u.rate = 0.95; speechSynthesis.speak(u); } catch (e) {}
    },
    toggleVoice() { this.unlock(); this.voice = !this.voice; localStorage.setItem('fl_voice', this.voice ? '1' : '0'); if (!this.voice) try { speechSynthesis.cancel(); } catch (e) {} },
    saveProfile() { localStorage.setItem('fl_profile', JSON.stringify(this.profile)); this.screen = 'home'; },
    filledProfile() { return this.profile.filter(p => (p.v || '').trim()); },

    // ---------- derived ----------
    get accent() { return (this.r && ACCENT[this.r.protocol.id]) || '#32D7E6'; },
    get pIcon() { return (this.r && ICON[this.r.protocol.id]) || 'hand'; },
    get steps() { return (this.r && this.r.steps) || []; },
    get cur() { return this.steps[this.step] || {}; },
    get elapsed() { return (this.now - this.stepStart) / 1000; },
    get hasTimer() { return this.r && this.r.type === 'procedure' && !!this.cur.timer_seconds; },
    get isCpr() { return this.r && this.r.type === 'procedure' && /cpr/.test(this.r.protocol.id) && /push|compress/i.test(this.cur.do || ''); },
    get timerText() { const t = this.cur.timer_seconds || 1; return this.elapsed >= t ? 'Done' : this.fmt(t - this.elapsed); },
    get ringOffset() { const t = this.cur.timer_seconds || 1; return (427.3 * Math.min(1, this.elapsed / t)).toFixed(1); },
    get beatNo() { return (Math.floor(this.elapsed / 0.545) % 30) + 1; },
    get reassessText() { return this.fmt((this.reassessAt - this.now) / 1000); },
    get nextLabel() { return this.step < this.steps.length - 1 ? 'Next' : 'Done'; },

    // ---------- API ----------
    async post(path, body) {
      const res = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
      if (!res.ok) throw new Error('Server error ' + res.status);
      return res.json();
    },
    async ask(text, logText) {
      if (!text || this.loading) return;
      this.loading = true; this.error = '';
      try {
        const r = await this.post('ask', { session_id: this.sid, text, who: this.who });
        if (logText) this.addLog(logText, '#fff');
        this.show(r);
        // The prototype already asked "is the scene safe?"; don't ask twice.
        if (this.sceneSafe && r.node_id === 'q_safe' && (r.options || []).some(o => o.key === 'yes')) {
          this.loading = false; return this.ask('yes');
        }
      } catch (e) {
        this.error = "Couldn't reach the on-device assistant. Is the app server running? (" + e.message + ')';
      } finally { this.loading = false; }
    },
    show(r) {
      if (r.type === 'off_topic') {  // not a first-aid message: stay on the picker and say so
        this.r = null; this.screen = 'pick'; this.notice = r.say; this.addLog('Not a first-aid request', '#8E8E93'); this.say(r.say); return;
      }
      this.notice = '';
      const prevProto = this.r && this.r.protocol.id;
      this.r = r; if (r.who) this.who = r.who; this.step = 0; this.stepStart = Date.now(); this.screen = 'guide'; this.sheet = null;
      if (!this.reassessAt) this.reassessAt = Date.now() + CHECKIN_MS;
      if (r.escalate && !this.log.some(l => l.esc)) { this.log.push({ t: this.clock(Date.now()), text: 'Red flag: ' + (r.red_flag || 'emergency'), c: '#FF375F', esc: true }); }
      if (r.protocol.id && r.protocol.id !== prevProto) this.addLog('Protocol: ' + r.protocol.title, this.accent);
      if (r.type === 'procedure') { this.addLog(r.title || 'Steps', this.accent); this.speakStep(); }
      else if (r.type === 'end') { this.addLog('Finished: ' + (r.say || r.protocol.title), '#A3F33A'); this.lastStatus = 'Steps complete'; this.say(r.say); }
      else { this.say([r.handoff_say, r.ask].filter(Boolean).join('. ')); }
    },
    speakStep() { const s = this.cur; this.say([this.step === 0 ? this.r.handoff_say : '', s.helper ? 'Ask someone nearby to do this' : '', s.do, s.improvise].filter(Boolean).join('. ')); },
    tap(o) { this.unlock(); this.lastSaid = ''; this.addLog((this.r.ask || '') + ' → ' + o.label, '#32D7E6'); this.ask(o.key); },
    // Keep what was typed: it stays in the box while the model thinks, then shows as "You said"
    // above the answer. It is only cleared from the box once the answer has arrived.
    async sendText() {
      const t = this.text.trim(); if (!t || this.loading) return;
      this.unlock();
      await this.ask(t, this.r ? 'Said: ' + t : 'Described: ' + t);
      if (!this.error && this.screen === 'guide') { this.lastSaid = t; this.text = ''; }
    },
    next() {
      this.unlock();
      if (this.step < this.steps.length - 1) { this.step++; this.stepStart = Date.now(); this.speakStep(); }
      else { this.ask('done'); }
    },
    prev() { if (this.step > 0) { this.step--; this.stepStart = Date.now(); this.speakStep(); } },

    // ---------- flow ----------
    async startEmergency() {
      this.unlock();
      this.sid = Math.random().toString(36).slice(2) + Date.now().toString(36);
      this.r = null; this.log = []; this.sheet = null; this.reassessAt = 0; this.sceneSafe = false; this.error = ''; this.lastSaid = '';
      this.emStart = Date.now(); this.lastStatus = 'Monitoring';
      this.addLog('Emergency mode started', '#FF375F');
      this.screen = 'safety';
      this.say('Is the scene safe? Look around for traffic, fire, wires or water.');
    },
    markSafe() { this.sceneSafe = true; this.addLog('Scene marked safe', '#A3F33A'); this.screen = 'pick'; this.say('What happened? Tap the closest match.'); },
    markUnsafe() { this.addLog('Scene not safe · moving to safety', '#FF375F'); this.screen = 'unsafe'; this.say('Get to safety first.'); },
    nowSafe() { this.sceneSafe = true; this.addLog('Now in a safe place', '#A3F33A'); this.screen = 'pick'; this.say('What happened? Tap the closest match.'); },
    pick(c) {
      this.unlock();
      const self = this.who === 'self';
      if (self && c.selfWho) this.who = c.selfWho;  // e.g. "not breathing": someone else needs the steps
      this.ask(self ? c.self : c.text, 'Scenario: ' + c.label);
    },
    setWho(w) { this.who = w; this.addLog(w === 'self' ? 'Helping: myself' : 'Helping: someone else', '#AEAEB2'); },
    get isSelf() { return this.who === 'self'; },
    get checkinQ() { return this.isSelf ? 'Are you feeling OK?' : 'Are they still breathing?'; },
    back() { this.screen = { safety: 'home', unsafe: 'safety', pick: 'safety', setup: 'home' }[this.screen] || 'home'; },
    async newCase() {
      try { await this.post('reset', { session_id: this.sid }); } catch (e) {}
      this.r = null; this.screen = 'pick';
    },
    // Check-in sheet
    openCheckin() { this.unlock(); this.sheet = 'q1'; this.say(this.checkinQ); },
    breathingYes() {
      this.sheet = 'care'; this.reassessAt = Date.now() + CHECKIN_MS; this.lastStatus = 'Breathing';
      this.addLog('Check-in: still breathing', '#32D7E6');
      this.say(this.isSelf ? 'While you wait: keep warm, stay still, and if you feel faint, lie down and shout for help.' : 'While you wait: keep them warm, no food or drink, keep them still, and watch for shock.');
    },
    async breathingNo() {
      // Start a fresh case so the red-flag rule jumps straight to CPR.
      this.sheet = null; this.lastStatus = 'Not breathing · CPR started'; this.reassessAt = Date.now() + 120000;
      if (this.isSelf) {  // "No, I feel worse": get someone else involved
        this.lastStatus = 'Feeling worse'; this.addLog('Check-in: feeling worse', '#FF375F');
        this.say('Shout for help now. If anyone is nearby, show them this screen. If you feel faint, lie down.');
        return;
      }
      this.addLog('Check-in: not breathing → CPR', '#FF375F');
      try { await this.post('reset', { session_id: this.sid }); } catch (e) {}
      this.ask('They are not breathing');
    },
    helpHere() { this.sheet = null; this.addLog('Help arrived · handoff', '#fff'); this.screen = 'handoff'; },
    openHandoff() { this.addLog('Handoff summary opened', '#fff'); this.screen = 'handoff'; },
    // X / End: leave the session completely. Clears server state, check-in timer, step timers,
    // CPR metronome (it only runs on the guide screen), read-aloud and the who-is-hurt choice.
    async endSession() {
      try { speechSynthesis.cancel(); } catch (e) {}
      const old = this.sid;
      Object.assign(this, { screen: 'home', r: null, sheet: null, log: [], reassessAt: 0, step: 0, stepStart: Date.now(),
        sceneSafe: false, who: null, text: '', error: '', notice: '', lastSaid: '', loading: false, lastStatus: 'Monitoring', emStart: Date.now(),
        sid: Math.random().toString(36).slice(2) + Date.now().toString(36) });
      if (old) { try { await this.post('reset', { session_id: old }); } catch (e) {} }
    },
  };
}
