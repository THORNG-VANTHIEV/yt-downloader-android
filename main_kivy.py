# ============================================================
# YouTube Video Downloader - Kivy/Android Version
# Copyright (c) 2026 vannthiev  |  All rights reserved.
# ============================================================

import os, sys, threading, re
from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.button import Button
from kivy.uix.progressbar import ProgressBar
from kivy.uix.spinner import Spinner
from kivy.uix.image import AsyncImage
from kivy.uix.widget import Widget
from kivy.uix.screenmanager import ScreenManager, Screen
from kivy.graphics import Color, Rectangle, RoundedRectangle, Line
from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.core.window import Window
from kivy.utils import get_color_from_hex

import yt_dlp

# ── Colors ──────────────────────────────────────────────────
BG       = get_color_from_hex('#1a1a2e')
BG_DARK  = get_color_from_hex('#12122a')
BG_CARD  = get_color_from_hex('#16213e')
ACCENT   = get_color_from_hex('#e94560')
CYAN     = get_color_from_hex('#00d2d3')
BORDER   = get_color_from_hex('#0f3460')
MUTED    = get_color_from_hex('#bdc3c7')
WHITE    = (1, 1, 1, 1)
DISABLED = get_color_from_hex('#4a4e69')
RED      = get_color_from_hex('#c0392b')

ANSI = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')

def get_download_dir():
    if os.path.exists('/sdcard/Download'):
        return '/sdcard/Download'
    d = os.path.expanduser('~/Downloads')
    os.makedirs(d, exist_ok=True)
    return d

# ── Custom Widgets ───────────────────────────────────────────

class RoundedButton(Button):
    def __init__(self, bg=None, **kw):
        self._bg = list(bg or ACCENT)
        super().__init__(**kw)
        self.background_normal = ''
        self.background_down = ''
        self.background_disabled_normal = ''
        self.color = WHITE
        self.font_size = sp(15)
        self.bold = True
        with self.canvas.before:
            self._ci = Color(*self._bg)
            self._rr = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(12)])
        self.bind(pos=self._upd, size=self._upd, state=self._upd, disabled=self._upd)

    def _upd(self, *a):
        if self.disabled:
            self._ci.rgba = list(DISABLED)
        elif self.state == 'down':
            self._ci.rgba = [min(1, x*1.15) for x in self._bg[:3]] + [1]
        else:
            self._ci.rgba = self._bg
        self._rr.pos = self.pos
        self._rr.size = self.size
        self._rr.radius = [dp(12)]


class Card(BoxLayout):
    def __init__(self, **kw):
        super().__init__(**kw)
        with self.canvas.before:
            Color(*BG_CARD)
            self._r = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(14)])
            Color(*BORDER)
            self._b = Line(rounded_rectangle=(self.x, self.y, self.width, self.height, dp(14)), width=1)
        self.bind(pos=self._upd, size=self._upd)

    def _upd(self, *a):
        self._r.pos, self._r.size = self.pos, self.size
        self._b.rounded_rectangle = (self.x, self.y, self.width, self.height, dp(14))


class DarkLabel(Label):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.bind(width=lambda i, v: setattr(i, 'text_size', (v, None)))


class Header(BoxLayout):
    def __init__(self, title, subtitle='', **kw):
        kw.setdefault('size_hint_y', None)
        kw.setdefault('height', dp(75))
        kw.setdefault('orientation', 'vertical')
        kw.setdefault('padding', [dp(15), dp(8)])
        super().__init__(**kw)
        with self.canvas.before:
            Color(*BG_DARK)
            self._bg = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=lambda i,v: setattr(self._bg,'pos',v),
                  size=lambda i,v: setattr(self._bg,'size',v))
        self.add_widget(Label(text=title, font_size=sp(20), bold=True, color=ACCENT,
                               size_hint_y=None, height=dp(36)))
        if subtitle:
            self.add_widget(Label(text=subtitle, font_size=sp(11),
                                   color=get_color_from_hex('#4a4e69'),
                                   size_hint_y=None, height=dp(20)))


def set_bg(widget):
    with widget.canvas.before:
        c = Color(*BG)
        r = Rectangle(pos=widget.pos, size=widget.size)
    widget.bind(pos=lambda i,v: setattr(r,'pos',v),
                size=lambda i,v: setattr(r,'size',v))


# ── Download Screen ──────────────────────────────────────────

class DownloadScreen(Screen):
    def __init__(self, **kw):
        super().__init__(**kw)
        self._info = None
        self._fmt_map = {}
        self._stop = False
        self._build()

    def _build(self):
        root = BoxLayout(orientation='vertical')
        set_bg(root)
        root.add_widget(Header('YouTube Downloader', '© vannthiev@2026'))

        sv = ScrollView()
        c = BoxLayout(orientation='vertical', padding=dp(14), spacing=dp(10),
                      size_hint_y=None)
        c.bind(minimum_height=c.setter('height'))

        # URL row
        row = BoxLayout(size_hint_y=None, height=dp(50), spacing=dp(8))
        self.url_in = TextInput(hint_text='Paste YouTube URL...', multiline=False,
                                background_color=BG_CARD, foreground_color=WHITE,
                                cursor_color=ACCENT, font_size=sp(14),
                                padding=[dp(12), dp(12)], size_hint_x=0.75)
        fetch = RoundedButton(text='Fetch', size_hint_x=0.25, bg=list(CYAN),
                               color=BG_DARK)
        fetch.bind(on_press=lambda x: self.fetch())
        row.add_widget(self.url_in)
        row.add_widget(fetch)
        c.add_widget(row)

        # Status
        self.status = DarkLabel(text='Paste a URL and tap Fetch', font_size=sp(13),
                                 color=MUTED, size_hint_y=None, height=dp(24), halign='center')
        c.add_widget(self.status)

        # Info card
        self.card = Card(orientation='vertical', size_hint_y=None, height=dp(1),
                          padding=dp(12), spacing=dp(6))
        self.card.opacity = 0
        self.thumb = AsyncImage(size_hint_y=None, height=dp(160), allow_stretch=True,
                                 keep_ratio=True)
        self.vid_title = DarkLabel(text='', font_size=sp(14), bold=True, color=WHITE,
                                    size_hint_y=None, height=dp(45), halign='left', valign='top')
        self.vid_ch = DarkLabel(text='', font_size=sp(12), color=CYAN,
                                 size_hint_y=None, height=dp(22), halign='left')
        self.card.add_widget(self.thumb)
        self.card.add_widget(self.vid_title)
        self.card.add_widget(self.vid_ch)
        c.add_widget(self.card)

        # Spinner
        self.spinner = Spinner(text='Select quality...', values=[],
                                size_hint_y=None, height=dp(48), font_size=sp(14),
                                background_normal='', background_color=BORDER,
                                color=WHITE)
        self.spinner.opacity = 0
        c.add_widget(self.spinner)

        # Progress
        self.pbar = ProgressBar(max=100, value=0, size_hint_y=None, height=dp(10))
        self.pbar.opacity = 0
        self.pstat = DarkLabel(text='', font_size=sp(12), color=MUTED,
                                size_hint_y=None, height=dp(22), halign='center')
        c.add_widget(self.pbar)
        c.add_widget(self.pstat)

        # Buttons
        self.dl_btn = RoundedButton(text='⬇  Download', size_hint_y=None, height=dp(54))
        self.dl_btn.opacity = 0
        self.dl_btn.disabled = True
        self.dl_btn.bind(on_press=lambda x: self.start_dl())
        c.add_widget(self.dl_btn)

        self.stop_btn = RoundedButton(text='⏹  Stop', size_hint_y=None, height=dp(48), bg=list(RED))
        self.stop_btn.opacity = 0
        self.stop_btn.disabled = True
        self.stop_btn.bind(on_press=lambda x: self.stop_dl())
        c.add_widget(self.stop_btn)

        sv.add_widget(c)
        root.add_widget(sv)
        self.add_widget(root)

    # ── Fetch
    def fetch(self):
        url = self.url_in.text.strip()
        if not url:
            self._st('⚠ Paste a YouTube URL first', ACCENT)
            return
        self._st('⏳ Fetching...', CYAN)
        threading.Thread(target=self._fetch_worker, args=(url,), daemon=True).start()

    def _fetch_worker(self, url):
        try:
            with yt_dlp.YoutubeDL({'quiet': True, 'no_warnings': True}) as ydl:
                info = ydl.extract_info(url, download=False)
            Clock.schedule_once(lambda dt: self._fetch_done(info))
        except Exception as e:
            Clock.schedule_once(lambda dt: self._st(f'❌ {e}', ACCENT))

    def _fetch_done(self, info):
        self._info = info
        title = info.get('title', 'Unknown')
        channel = info.get('uploader', '?')
        dur = info.get('duration', 0)
        m, s = divmod(int(dur), 60)
        thumb = info.get('thumbnail', '')

        self.vid_title.text = title[:80]
        self.vid_ch.text = f'{channel}  •  {m}:{s:02d}'
        if thumb:
            self.thumb.source = thumb

        # Build format list (single-file only — no FFmpeg needed on Android)
        fmts = info.get('formats', [])
        choices = []
        self._fmt_map = {}

        # Progressive (video+audio in 1 file)
        prog = [f for f in fmts if f.get('acodec') != 'none' and f.get('vcodec') != 'none']
        prog.sort(key=lambda f: f.get('height', 0) or 0, reverse=True)
        seen_h = set()
        for f in prog:
            h = f.get('height', 0) or 0
            if h and h not in seen_h:
                kb = (f.get('filesize') or f.get('filesize_approx') or 0) // 1024
                sz = f'  ({kb//1024:.1f} MB)' if kb > 1024 else ''
                lbl = f'[Video] {h}p  {f.get("ext","?").upper()}{sz}'
                choices.append(lbl)
                self._fmt_map[lbl] = f['format_id']
                seen_h.add(h)

        # Audio only
        aud = [f for f in fmts if f.get('vcodec') == 'none' and f.get('acodec') != 'none']
        aud.sort(key=lambda f: f.get('abr', 0) or 0, reverse=True)
        seen_a = set()
        for f in aud[:3]:
            abr = int(f.get('abr', 0) or 0)
            if abr and abr not in seen_a:
                lbl = f'[Audio] {abr}kbps  {f.get("ext","?").upper()}'
                choices.append(lbl)
                self._fmt_map[lbl] = f['format_id']
                seen_a.add(abr)

        if not choices:
            choices = ['Best available']
            self._fmt_map['Best available'] = 'best'

        self.spinner.values = choices
        self.spinner.text = choices[0]
        self.card.height = dp(250)
        self.card.opacity = 1
        self.spinner.opacity = 1
        self.dl_btn.opacity = 1
        self.dl_btn.disabled = False
        self._st('✅ Ready! Choose quality and download.', CYAN)

    # ── Download
    def start_dl(self):
        if not self._info:
            return
        fmt_id = self._fmt_map.get(self.spinner.text, 'best')
        self._stop = False
        self.dl_btn.disabled = True
        self.stop_btn.opacity = 1
        self.stop_btn.disabled = False
        self.pbar.opacity = 1
        self.pbar.value = 0
        self._st('⬇ Downloading...', CYAN)
        url = (self._info.get('original_url') or
               self._info.get('webpage_url') or
               self.url_in.text.strip())
        threading.Thread(target=self._dl_worker, args=(url, fmt_id, get_download_dir()),
                          daemon=True).start()

    def _dl_worker(self, url, fmt_id, save_dir):
        def hook(d):
            if self._stop:
                raise Exception('__STOPPED__')
            if d['status'] == 'downloading':
                try:
                    pct = float(ANSI.sub('', d.get('_percent_str','0%')).strip().replace('%',''))
                    spd = ANSI.sub('', d.get('_speed_str', 'N/A'))
                    eta = ANSI.sub('', d.get('_eta_str', 'N/A'))
                    Clock.schedule_once(lambda dt: self._upd_prog(pct, spd, eta))
                except:
                    pass
            elif d['status'] == 'finished':
                Clock.schedule_once(lambda dt: self._upd_prog(100, '', ''))

        opts = {
            'format': fmt_id,
            'outtmpl': os.path.join(save_dir, '%(title)s.%(ext)s'),
            'progress_hooks': [hook],
            'quiet': True, 'noprogress': True, 'noplaylist': True,
        }
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.download([url])
            Clock.schedule_once(lambda dt: self._done(save_dir))
        except Exception as e:
            err = str(e)
            if '__STOPPED__' in err:
                Clock.schedule_once(lambda dt: self._stopped())
            else:
                Clock.schedule_once(lambda dt: self._err(err))

    def _upd_prog(self, pct, spd, eta):
        self.pbar.value = pct
        txt = f'{pct:.1f}%'
        if spd: txt += f'  •  {spd}'
        if eta:  txt += f'  •  ETA {eta}'
        self.pstat.text = txt

    def _done(self, d):
        self.pbar.value = 100
        self.pstat.text = 'Download complete!'
        self._st(f'✅ Saved to: {d}', CYAN)
        self.dl_btn.disabled = False
        self.stop_btn.disabled = True

    def _stopped(self):
        self.pbar.value = 0
        self.pstat.text = ''
        self._st('⏹ Download stopped', MUTED)
        self.dl_btn.disabled = False
        self.stop_btn.disabled = True

    def _err(self, e):
        self._st(f'❌ {e[:100]}', ACCENT)
        self.dl_btn.disabled = False
        self.stop_btn.disabled = True

    def stop_dl(self):
        self._stop = True

    def _st(self, msg, color=None):
        self.status.text = msg
        if color:
            self.status.color = color


# ── Settings Screen ──────────────────────────────────────────

class SettingsScreen(Screen):
    def __init__(self, **kw):
        super().__init__(**kw)
        root = BoxLayout(orientation='vertical')
        set_bg(root)
        root.add_widget(Header('Settings'))
        c = BoxLayout(orientation='vertical', padding=dp(20), spacing=dp(14))

        card = Card(orientation='vertical', size_hint_y=None, height=dp(110),
                     padding=dp(15), spacing=dp(6))
        card.add_widget(DarkLabel(text='Download Folder', font_size=sp(13),
                                   color=MUTED, size_hint_y=None, height=dp(24), halign='left'))
        card.add_widget(DarkLabel(text=get_download_dir(), font_size=sp(13),
                                   color=CYAN, size_hint_y=None, height=dp(24), halign='left'))
        card.add_widget(DarkLabel(text='Android: /sdcard/Download   |   PC: ~/Downloads',
                                   font_size=sp(11), color=MUTED,
                                   size_hint_y=None, height=dp(20), halign='left'))
        c.add_widget(card)

        card2 = Card(orientation='vertical', size_hint_y=None, height=dp(100),
                      padding=dp(15), spacing=dp(6))
        card2.add_widget(DarkLabel(text='App Info', font_size=sp(14), bold=True,
                                    color=WHITE, size_hint_y=None, height=dp(28), halign='left'))
        card2.add_widget(DarkLabel(text='YouTube Downloader  v1.0.0', font_size=sp(13),
                                    color=CYAN, size_hint_y=None, height=dp(24), halign='left'))
        card2.add_widget(DarkLabel(text='© vannthiev@2026', font_size=sp(12),
                                    color=MUTED, size_hint_y=None, height=dp(22), halign='left'))
        c.add_widget(card2)
        c.add_widget(Widget())
        root.add_widget(c)
        self.add_widget(root)


# ── Help Screen ──────────────────────────────────────────────

class HelpScreen(Screen):
    def __init__(self, **kw):
        super().__init__(**kw)
        root = BoxLayout(orientation='vertical')
        set_bg(root)
        root.add_widget(Header('How to Use'))
        sv = ScrollView()
        c = BoxLayout(orientation='vertical', padding=dp(14), spacing=dp(10),
                       size_hint_y=None)
        c.bind(minimum_height=c.setter('height'))

        steps = [
            ('1. Paste URL', 'Go to Download tab.\nPaste any YouTube video URL.'),
            ('2. Tap Fetch', 'App loads title, thumbnail, and all available formats.'),
            ('3. Choose Quality', '[Video] — Video file (no merge needed)\n[Audio] — Audio only (M4A)'),
            ('4. Download', 'Tap Download button.\nProgress is shown in real time.'),
            ('5. Stop', 'Tap Stop anytime to cancel the download.'),
            ('Note', 'No FFmpeg needed on Android!\nAll formats shown work without merging.'),
        ]
        for t, b in steps:
            card = Card(orientation='vertical', size_hint_y=None, padding=dp(14), spacing=dp(4))
            tl = DarkLabel(text=t, font_size=sp(14), bold=True, color=ACCENT,
                            size_hint_y=None, height=dp(28), halign='left')
            bl = Label(text=b, font_size=sp(13), color=MUTED,
                        size_hint_y=None, halign='left', valign='top',
                        text_size=(Window.width - dp(60), None))
            bl.bind(texture_size=bl.setter('size'))
            card.add_widget(tl)
            card.add_widget(bl)
            card.bind(minimum_height=card.setter('height'))
            c.add_widget(card)

        sv.add_widget(c)
        root.add_widget(sv)
        self.add_widget(root)


# ── Bottom Navigation ────────────────────────────────────────

class BottomNav(BoxLayout):
    def __init__(self, sm, **kw):
        super().__init__(orientation='horizontal', size_hint_y=None,
                          height=dp(60), **kw)
        self.sm = sm
        with self.canvas.before:
            Color(*BG_DARK)
            self._bg = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=lambda i,v: setattr(self._bg,'pos',v),
                  size=lambda i,v: setattr(self._bg,'size',v))
        self._tabs = {}
        for label, emoji, name in [('Download','⬇','download'),
                                    ('Settings','⚙','settings'),
                                    ('Help','❓','help')]:
            b = Button(text=f'{emoji}\n{label}', font_size=sp(11), halign='center',
                        background_normal='', background_color=(0,0,0,0),
                        color=MUTED, bold=True)
            b.bind(on_press=lambda x, n=name: self.go(n))
            self._tabs[name] = b
            self.add_widget(b)
        self.go('download')

    def go(self, name):
        self.sm.current = name
        for k, b in self._tabs.items():
            b.color = ACCENT if k == name else MUTED


# ── App Entry ────────────────────────────────────────────────

class YTDownloaderApp(App):
    def build(self):
        self.title = 'YT Downloader'
        Window.clearcolor = BG
        sm = ScreenManager()
        sm.add_widget(DownloadScreen(name='download'))
        sm.add_widget(SettingsScreen(name='settings'))
        sm.add_widget(HelpScreen(name='help'))
        nav = BottomNav(sm)
        root = BoxLayout(orientation='vertical')
        root.add_widget(sm)
        root.add_widget(nav)
        return root


if __name__ == '__main__':
    YTDownloaderApp().run()
