# ============================================================
# YouTube Video Downloader
# Copyright (c) 2026 vannthiev
# All rights reserved.
# ============================================================
import sys
import os
import shutil
import urllib.request
import zipfile
import platform
import requests
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                             QHBoxLayout, QLineEdit, QPushButton, QLabel,
                             QComboBox, QProgressBar, QFileDialog, QMessageBox,
                             QGraphicsDropShadowEffect, QGraphicsOpacityEffect,
                             QFrame, QDialog, QTabWidget, QTextEdit,
                             QScrollArea, QCheckBox)
from PyQt5.QtCore import (Qt, QThread, pyqtSignal, QPropertyAnimation,
                          QEasingCurve, QParallelAnimationGroup, QTimer,
                          QAbstractAnimation)
from PyQt5.QtGui import QPixmap, QFont, QIcon, QColor

import yt_dlp

def resource_path(relative_path):
    """Get absolute path to resource — works for dev and PyInstaller .exe."""
    import sys, os
    if getattr(sys, '_MEIPASS', None):
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.abspath('.'), relative_path)

def get_ffmpeg_dir():
    """Returns the custom ffmpeg folder if it exists."""
    if os.path.exists(os.path.join("ffmpeg_bin", "ffmpeg.exe")):
        return os.path.abspath("ffmpeg_bin")
    return None

def has_ffmpeg():
    """Checks if ffmpeg is available either in system PATH or local folder."""
    if shutil.which("ffmpeg"):
        return True
    if get_ffmpeg_dir():
        return True
    return False


class FFmpegDownloaderThread(QThread):
    progress_updated = pyqtSignal(int, str)
    finished_success = pyqtSignal()
    error_occurred = pyqtSignal(str)

    def run(self):
        try:
            self.progress_updated.emit(0, "Starting FFmpeg download...")
            
            # Use BtbN FFmpeg Windows Build
            url = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"
            zip_path = "ffmpeg_temp.zip"
            
            def reporthook(blocknum, blocksize, totalsize):
                readsofar = blocknum * blocksize
                if totalsize > 0:
                    percent = int(readsofar * 100 / totalsize)
                    self.progress_updated.emit(min(percent, 100), f"Downloading FFmpeg... {percent}%")

            urllib.request.urlretrieve(url, zip_path, reporthook)
            
            self.progress_updated.emit(100, "Extracting files...")
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                zip_ref.extractall("ffmpeg_temp_dir")
            
            # Find the bin folder inside the extracted dir
            extracted_base = os.listdir("ffmpeg_temp_dir")[0] 
            bin_dir = os.path.join("ffmpeg_temp_dir", extracted_base, "bin")
            
            if not os.path.exists("ffmpeg_bin"):
                os.makedirs("ffmpeg_bin")
                
            shutil.copy(os.path.join(bin_dir, "ffmpeg.exe"), os.path.join("ffmpeg_bin", "ffmpeg.exe"))
            shutil.copy(os.path.join(bin_dir, "ffprobe.exe"), os.path.join("ffmpeg_bin", "ffprobe.exe"))
            
            # Clean up temp files
            self.progress_updated.emit(100, "Cleaning up temporary files...")
            os.remove(zip_path)
            shutil.rmtree("ffmpeg_temp_dir")
            
            self.finished_success.emit()
            
        except Exception as e:
            self.error_occurred.emit(str(e))


class FFmpegDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Downloading FFmpeg Required...")
        self.setFixedSize(400, 150)
        self.setWindowFlags(Qt.Dialog | Qt.CustomizeWindowHint | Qt.WindowTitleHint)
        self.setStyleSheet("""
            QDialog {
                background-color: #1a1a2e;
                color: white;
            }
            QLabel {
                font-family: 'Segoe UI';
                font-size: 14px;
                color: #ffffff;
            }
            QProgressBar {
                background-color: #16213e;
                border: 1px solid #0f3460;
                border-radius: 7px;
                color: transparent;
                height: 15px;
            }
            QProgressBar::chunk {
                background-color: #e94560;
                border-radius: 6px;
            }
        """)
        
        layout = QVBoxLayout(self)
        self.status_label = QLabel("FFmpeg is required to merge Video & Audio.\nDownloading automatically...")
        self.status_label.setWordWrap(True)
        self.status_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.status_label)
        
        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        layout.addWidget(self.progress_bar)
        
        self.detail_label = QLabel("Starting...")
        self.detail_label.setAlignment(Qt.AlignCenter)
        self.detail_label.setStyleSheet("color: #00d2d3; font-size: 12px;")
        layout.addWidget(self.detail_label)
        
        self.downloader = FFmpegDownloaderThread()
        self.downloader.progress_updated.connect(self.update_progress)
        self.downloader.finished_success.connect(self.on_success)
        self.downloader.error_occurred.connect(self.on_error)
        self.downloader.start()
        
    def update_progress(self, percent, text):
        self.progress_bar.setValue(percent)
        self.detail_label.setText(text)
        
    def on_success(self):
        self.accept()
        
    def on_error(self, err):
        QMessageBox.critical(self, "Failed to download FFmpeg", f"Error: {err}\nYou might need to install FFmpeg manually.")
        self.reject()


class ThumbnailThread(QThread):
    """Load a thumbnail image in a background thread to avoid freezing the UI."""
    image_ready = pyqtSignal(bytes)
    error_occurred = pyqtSignal()

    def __init__(self, url):
        super().__init__()
        self.url = url

    def run(self):
        try:
            response = requests.get(self.url, timeout=8)
            response.raise_for_status()
            self.image_ready.emit(response.content)
        except Exception:
            self.error_occurred.emit()


class FetchInfoThread(QThread):
    info_ready = pyqtSignal(dict)
    error_occurred = pyqtSignal(str)

    def __init__(self, url):
        super().__init__()
        self.url = url

    def run(self):
        try:
            ydl_opts = {
                'quiet': True,
                'no_warnings': True,
                'extract_flat': False
            }
            
            ffmpeg_path = get_ffmpeg_dir()
            if ffmpeg_path:
                ydl_opts['ffmpeg_location'] = ffmpeg_path
                
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(self.url, download=False)
                self.info_ready.emit(info)
        except Exception as e:
            self.error_occurred.emit(str(e))

# ───────────────────────── Animated Tab Widget ───────────────────────────
class AnimatedTabWidget(QTabWidget):
    """QTabWidget with a smooth opacity fade-in on every tab switch."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.currentChanged.connect(self._on_tab_changed)
        self._tab_anim = None

    def _on_tab_changed(self, index):
        # Only animate when the window is already fully visible (not during init)
        if not self.isVisible():
            return
        widget = self.widget(index)
        if not widget:
            return
        effect = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(effect)
        self._tab_anim = QPropertyAnimation(effect, b"opacity")
        self._tab_anim.setDuration(280)
        self._tab_anim.setStartValue(0.0)
        self._tab_anim.setEndValue(1.0)
        self._tab_anim.setEasingCurve(QEasingCurve.OutCubic)
        self._tab_anim.start(QAbstractAnimation.DeleteWhenStopped)


class DownloadThread(QThread):
    progress_updated = pyqtSignal(float, str, str)  # percentage, speed, eta
    download_finished = pyqtSignal(str)
    error_occurred = pyqtSignal(str)
    stopped = pyqtSignal()

    def __init__(self, url, format_id, output_dir, is_audio_only=False):
        super().__init__()
        self.url = url
        self.format_id = format_id
        self.output_dir = output_dir
        self.is_audio_only = is_audio_only
        self._pause_event = __import__('threading').Event()
        self._pause_event.set()  # not paused by default
        self._stop_flag = False

    def pause(self):
        self._pause_event.clear()

    def resume(self):
        self._pause_event.set()

    def stop(self):
        self._stop_flag = True
        self._pause_event.set()  # unblock if paused

    def progress_hook(self, d):
        # Check stop first
        if self._stop_flag:
            raise Exception('__STOPPED__')

        # Block here while paused
        self._pause_event.wait()

        # Check stop again after resume
        if self._stop_flag:
            raise Exception('__STOPPED__')

        if d['status'] == 'downloading':
            try:
                import re
                ansi_escape = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
                percent_str = ansi_escape.sub('', d.get('_percent_str', '0%').strip())
                percent = float(percent_str.replace('%', ''))
                speed = ansi_escape.sub('', d.get('_speed_str', 'N/A'))
                eta   = ansi_escape.sub('', d.get('_eta_str', 'N/A'))
                self.progress_updated.emit(percent, speed, eta)
            except Exception:
                pass
        elif d['status'] == 'finished':
            self.progress_updated.emit(100.0, '0 KiB/s', '00:00')

    def run(self):
        try:
            if self.is_audio_only:
                # Audio-only → extract and convert to MP3
                ydl_opts = {
                    'format': self.format_id,
                    'outtmpl': os.path.join(self.output_dir, '%(title)s.%(ext)s'),
                    'postprocessors': [{
                        'key': 'FFmpegExtractAudio',
                        'preferredcodec': 'mp3',
                        'preferredquality': '192',
                    }],
                    'progress_hooks': [self.progress_hook],
                    'quiet': True,
                    'noprogress': True
                }
            else:
                # Video → force mp4 container
                ydl_opts = {
                    'format': self.format_id,
                    'outtmpl': os.path.join(self.output_dir, '%(title)s.%(ext)s'),
                    'merge_output_format': 'mp4',
                    'postprocessors': [{
                        'key': 'FFmpegVideoConvertor',
                        'preferedformat': 'mp4',
                    }],
                    'progress_hooks': [self.progress_hook],
                    'quiet': True,
                    'noprogress': True
                }
            ffmpeg_path = get_ffmpeg_dir()
            if ffmpeg_path:
                ydl_opts['ffmpeg_location'] = ffmpeg_path
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(self.url, download=True)
                filename = ydl.prepare_filename(info)
                self.download_finished.emit(filename)
        except Exception as e:
            err = str(e)
            if '__STOPPED__' in err:
                self.stopped.emit()
            else:
                self.error_occurred.emit(err)


class YouTubeDownloaderApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Premium YouTube Downloader")
        # Set window icon
        icon_path = resource_path('youtube.ico')
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))
        self.setMinimumSize(900, 700)
        self.current_video_info = None
        self._is_paused = False
        # Default save folder: C:\Users\<username>\Videos
        _videos = os.path.join("C:\\", "Users", os.getlogin(), "Videos")
        self.default_save_dir = _videos if os.path.isdir(_videos) else os.path.expanduser("~/Videos")

        self.init_ui()
        self.apply_styles()

        if platform.system() == 'Windows' and not has_ffmpeg():
            self.prompt_ffmpeg_download()

    def prompt_ffmpeg_download(self):
        # Using QTimer to show dialog immediately after main window appears
        from PyQt5.QtCore import QTimer
        QTimer.singleShot(500, self.run_ffmpeg_dialog)
        
    def run_ffmpeg_dialog(self):
        dialog = FFmpegDialog(self)
        dialog.exec_()

    def init_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        root_layout = QVBoxLayout(central_widget)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # ── Header ──────────────────────────────────────────────
        header = QWidget()
        header.setObjectName("appHeader")
        header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(30, 20, 30, 15)
        header_layout.setSpacing(4)

        title_label = QLabel("YouTube Video Downloader")
        title_label.setObjectName("appTitle")
        title_label.setAlignment(Qt.AlignCenter)
        header_layout.addWidget(title_label)

        subtitle = QLabel("Download videos easily in premium quality")
        subtitle.setObjectName("appSubtitle")
        subtitle.setAlignment(Qt.AlignCenter)
        header_layout.addWidget(subtitle)

        copyright_label = QLabel("\u00a9 vannthiev@2026")
        copyright_label.setObjectName("copyrightLabel")
        copyright_label.setAlignment(Qt.AlignCenter)
        header_layout.addWidget(copyright_label)

        root_layout.addWidget(header)

        # ── Tab Widget ───────────────────────────────────────────
        self.tab_widget = AnimatedTabWidget()   # animated version
        self.tab_widget.setObjectName("mainTabs")
        root_layout.addWidget(self.tab_widget)

        self.build_download_tab()
        self.build_settings_tab()
        self.build_help_tab()

    # ─────────────────────────── TAB 1: Download ────────────────────────────
    def build_download_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(30, 25, 30, 25)
        layout.setSpacing(18)

        # URL input row
        input_layout = QHBoxLayout()
        input_layout.setSpacing(12)

        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("Paste YouTube URL here...")
        self.url_input.setMinimumHeight(50)
        # Note: no QGraphicsEffect on url_input — avoid parent/child effect conflict

        self.fetch_btn = QPushButton("Fetch Video")
        self.fetch_btn.setMinimumHeight(50)
        self.fetch_btn.setCursor(Qt.PointingHandCursor)
        self.fetch_btn.clicked.connect(self.fetch_video_info)

        input_layout.addWidget(self.url_input, stretch=4)
        input_layout.addWidget(self.fetch_btn, stretch=1)
        layout.addLayout(input_layout)

        # Video info card
        self.card_frame = QFrame()
        self.card_frame.setObjectName("videoCard")
        self.card_frame.setVisible(False)
        card_layout = QHBoxLayout(self.card_frame)
        card_layout.setContentsMargins(20, 20, 20, 20)
        card_layout.setSpacing(25)

        self.thumbnail_preview = QLabel()
        self.thumbnail_preview.setFixedSize(300, 170)
        self.thumbnail_preview.setAlignment(Qt.AlignCenter)
        self.thumbnail_preview.setStyleSheet(
            "background-color: #0f3460; border-radius: 12px;"
            " qproperty-scaledContents: false;"
        )

        ts = QGraphicsDropShadowEffect()
        ts.setBlurRadius(15); ts.setColor(Qt.black); ts.setOffset(0, 4)
        self.thumbnail_preview.setGraphicsEffect(ts)
        card_layout.addWidget(self.thumbnail_preview)

        details_layout = QVBoxLayout()
        details_layout.setSpacing(8)

        self.video_title = QLabel("Video Title")
        self.video_title.setObjectName("videoTitle")
        self.video_title.setWordWrap(True)

        self.video_channel = QLabel("Channel Name - Duration")
        self.video_channel.setObjectName("videoChannel")

        details_layout.addWidget(self.video_title)
        details_layout.addWidget(self.video_channel)
        details_layout.addStretch()

        format_label = QLabel("Quality & Format:")
        format_label.setObjectName("formatLabel")
        details_layout.addWidget(format_label)

        self.format_combo = QComboBox()
        self.format_combo.setMinimumHeight(45)
        self.format_combo.setCursor(Qt.PointingHandCursor)
        details_layout.addWidget(self.format_combo)

        card_layout.addLayout(details_layout)
        layout.addWidget(self.card_frame)

        # Progress area
        self.progress_container = QWidget()
        prog_layout = QVBoxLayout(self.progress_container)
        prog_layout.setContentsMargins(0, 0, 0, 0)
        prog_layout.setSpacing(8)

        self.status_label = QLabel("...")
        self.status_label.setObjectName("statusLabel")
        self.status_label.setAlignment(Qt.AlignCenter)

        self.progress_bar = QProgressBar()
        self.progress_bar.setMinimumHeight(15)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setValue(0)

        self.stats_label = QLabel("")
        self.stats_label.setObjectName("statsLabel")
        self.stats_label.setAlignment(Qt.AlignCenter)

        prog_layout.addWidget(self.status_label)
        prog_layout.addWidget(self.progress_bar)
        prog_layout.addWidget(self.stats_label)
        self.progress_container.setVisible(False)
        layout.addWidget(self.progress_container)

        # Download button
        self.download_btn = QPushButton("Download Video")
        self.download_btn.setObjectName("downloadBtn")
        self.download_btn.setMinimumHeight(58)
        self.download_btn.setCursor(Qt.PointingHandCursor)
        self.download_btn.setVisible(False)
        self.download_btn.clicked.connect(self.start_download)
        layout.addWidget(self.download_btn)

        # Pause / Stop buttons
        self.ctrl_container = QWidget()
        ctrl_layout = QHBoxLayout(self.ctrl_container)
        ctrl_layout.setContentsMargins(0, 0, 0, 0)
        ctrl_layout.setSpacing(15)

        self.pause_btn = QPushButton("Pause")
        self.pause_btn.setObjectName("pauseBtn")
        self.pause_btn.setMinimumHeight(48)
        self.pause_btn.setCursor(Qt.PointingHandCursor)
        self.pause_btn.clicked.connect(self.toggle_pause)

        self.stop_btn = QPushButton("Stop")
        self.stop_btn.setObjectName("stopBtn")
        self.stop_btn.setMinimumHeight(48)
        self.stop_btn.setCursor(Qt.PointingHandCursor)
        self.stop_btn.clicked.connect(self.stop_download)

        ctrl_layout.addWidget(self.pause_btn)
        ctrl_layout.addWidget(self.stop_btn)
        self.ctrl_container.setVisible(False)
        layout.addWidget(self.ctrl_container)

        layout.addStretch()
        self.tab_widget.addTab(tab, "  Download  ")

    # ─────────────────────────── TAB 2: Settings ────────────────────────────
    def build_settings_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(40, 35, 40, 35)
        layout.setSpacing(24)

        # Section title
        sec_title = QLabel("Download Settings")
        sec_title.setObjectName("sectionTitle")
        layout.addWidget(sec_title)

        # Save folder row
        folder_label = QLabel("Default Save Folder")
        folder_label.setObjectName("settingLabel")
        layout.addWidget(folder_label)

        folder_row = QHBoxLayout()
        folder_row.setSpacing(12)

        self.folder_input = QLineEdit()
        self.folder_input.setMinimumHeight(46)
        self.folder_input.setReadOnly(True)
        self.folder_input.setText(self.default_save_dir)
        self.folder_input.setObjectName("folderInput")

        browse_btn = QPushButton("Browse")
        browse_btn.setObjectName("browseBtn")
        browse_btn.setMinimumHeight(46)
        browse_btn.setFixedWidth(120)
        browse_btn.setCursor(Qt.PointingHandCursor)
        browse_btn.clicked.connect(self.browse_save_folder)

        folder_row.addWidget(self.folder_input, stretch=1)
        folder_row.addWidget(browse_btn)
        layout.addLayout(folder_row)

        # Ask before download checkbox
        self.ask_dir_checkbox = QCheckBox("Always ask for save location before downloading")
        self.ask_dir_checkbox.setObjectName("settingCheck")
        self.ask_dir_checkbox.setChecked(False)  # Default: auto-save to C:\Users\...\Videos
        layout.addWidget(self.ask_dir_checkbox)

        # Divider
        divider = QFrame()
        divider.setFrameShape(QFrame.HLine)
        divider.setObjectName("divider")
        layout.addWidget(divider)

        # Save button
        save_btn = QPushButton("Save Settings")
        save_btn.setObjectName("saveBtn")
        save_btn.setMinimumHeight(50)
        save_btn.setFixedWidth(200)
        save_btn.setCursor(Qt.PointingHandCursor)
        save_btn.clicked.connect(self.save_settings)
        layout.addWidget(save_btn, alignment=Qt.AlignLeft)

        layout.addStretch()
        self.tab_widget.addTab(tab, "  Settings  ")

    # ─────────────────────────── TAB 3: Help ────────────────────────────────
    def build_help_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(40, 30, 40, 30)
        layout.setSpacing(16)

        sec_title = QLabel("How to Use")
        sec_title.setObjectName("sectionTitle")
        layout.addWidget(sec_title)

        help_text = QTextEdit()
        help_text.setObjectName("helpText")
        help_text.setReadOnly(True)
        help_text.setHtml("""
<style>
  body  { color: #e0e0e0; font-family: 'Segoe UI', sans-serif; font-size: 14px; }
  h2    { color: #00d2d3; margin-top: 16px; margin-bottom: 6px; }
  p, li { line-height: 1.7; margin: 4px 0; }
  .step { color: #e94560; font-weight: bold; }
  .note { color: #f0a500; }
  ul    { margin-left: 20px; }
</style>

<h2>Step 1 — Paste YouTube URL</h2>
<p>Go to <b>Download</b> tab, paste any YouTube video URL into the input box.</p>
<p>Example: <code>https://www.youtube.com/watch?v=xxxxxxxx</code></p>

<h2>Step 2 — Fetch Video</h2>
<p>Click the <span class="step">Fetch Video</span> button. The app will load:</p>
<ul>
  <li>Video thumbnail</li>
  <li>Title and channel name</li>
  <li>All available quality options with estimated file size</li>
</ul>

<h2>Step 3 — Choose Quality</h2>
<p>Select your preferred quality from the dropdown list:</p>
<ul>
  <li><b>[Best]</b> — Highest available quality (video + audio merged)</li>
  <li><b>[Video] 1080p / 720p / ...</b> — Specific resolution (+ audio)</li>
  <li><b>[Audio]</b> — Audio only (MP3/M4A), smallest file size</li>
</ul>

<h2>Step 4 — Download</h2>
<p>Click <span class="step">Download Video</span>. If <i>"Always ask for save location"</i> is enabled
(Settings tab), a folder picker will appear. Otherwise it saves to your default folder.</p>

<h2>Step 5 — Pause / Resume / Stop</h2>
<p>While downloading you can:</p>
<ul>
  <li><b>Pause</b> — temporarily suspend the download</li>
  <li><b>Resume</b> — continue from where it stopped</li>
  <li><b>Stop</b> — cancel the download entirely</li>
</ul>

<h2 class="note">Notes</h2>
<ul>
  <li>FFmpeg is required to merge video and audio streams. The app will download it automatically on first run.</li>
  <li>File size shown is an estimate; actual size may vary slightly.</li>
  <li>Some videos may not be available due to regional restrictions.</li>
</ul>
""")
        layout.addWidget(help_text)
        self.tab_widget.addTab(tab, "  Help  ")

    def apply_styles(self):
        style = """
        QMainWindow {
            background-color: #1a1a2e;
        }
        QWidget {
            font-family: 'Segoe UI', 'Roboto', sans-serif;
            color: #ffffff;
            background-color: #1a1a2e;
        }
        QWidget#appHeader {
            background-color: #12122a;
            border-bottom: 1px solid #0f3460;
        }
        QTabWidget#mainTabs::pane {
            border: none;
            background-color: #1a1a2e;
        }
        QTabWidget#mainTabs > QTabBar::tab {
            background-color: #12122a;
            color: #8892a4;
            padding: 12px 24px;
            font-size: 14px;
            font-weight: bold;
            border: none;
            border-bottom: 3px solid transparent;
            min-width: 100px;
        }
        QTabWidget#mainTabs > QTabBar::tab:selected {
            color: #00d2d3;
            border-bottom: 3px solid #00d2d3;
            background-color: #1a1a2e;
        }
        QTabWidget#mainTabs > QTabBar::tab:hover:!selected {
            color: #ffffff;
            background-color: #16213e;
        }
        QLabel#appTitle {
            font-size: 30px;
            font-weight: bold;
            color: #e94560;
            background-color: transparent;
        }
        QLabel#appSubtitle {
            font-size: 13px;
            color: #bdc3c7;
            background-color: transparent;
        }
        QLabel#copyrightLabel {
            font-size: 11px;
            color: #4a4e69;
            background-color: transparent;
            letter-spacing: 1px;
        }
        QLabel#sectionTitle {
            font-size: 20px;
            font-weight: bold;
            color: #e94560;
            background-color: transparent;
        }
        QLabel#settingLabel {
            font-size: 13px;
            color: #bdc3c7;
            font-weight: bold;
            background-color: transparent;
        }
        QCheckBox#settingCheck {
            font-size: 13px;
            color: #bdc3c7;
            background-color: transparent;
            spacing: 8px;
        }
        QCheckBox#settingCheck::indicator {
            width: 18px; height: 18px;
            border: 2px solid #2980b9;
            border-radius: 4px;
            background: #16213e;
        }
        QCheckBox#settingCheck::indicator:checked {
            background: #00d2d3;
            border-color: #00d2d3;
        }
        QFrame#divider {
            background-color: #0f3460;
            border: none;
            max-height: 1px;
        }
        QPushButton#browseBtn {
            background-color: #0f3460;
            border: 1px solid #2980b9;
            font-size: 14px;
        }
        QPushButton#browseBtn:hover {
            background-color: #16213e;
        }
        QPushButton#saveBtn {
            background-color: #00d2d3;
            color: #1a1a2e;
            font-size: 15px;
        }
        QPushButton#saveBtn:hover {
            background-color: #00e5e5;
        }
        QLineEdit#folderInput {
            background-color: #0f3460;
            border: 1px solid #2980b9;
            border-radius: 8px;
            color: #bdc3c7;
        }
        QTextEdit#helpText {
            background-color: #12122a;
            border: 1px solid #0f3460;
            border-radius: 10px;
            color: #e0e0e0;
            font-size: 13px;
            padding: 10px;
        }
        QLineEdit {
            background-color: #16213e;
            border: 2px solid #0f3460;
            border-radius: 12px;
            padding: 10px 20px;
            font-size: 16px;
            color: #ffffff;
        }
        QLineEdit:focus {
            border: 2px solid #e94560;
            background-color: #1a1a2e;
        }
        QPushButton {
            background-color: #e94560;
            color: white;
            border: none;
            border-radius: 12px;
            font-size: 16px;
            font-weight: bold;
        }
        QPushButton:hover {
            background-color: #ff5c77;
        }
        QPushButton:pressed {
            background-color: #d1304b;
        }
        QPushButton:disabled {
            background-color: #4a4e69;
            color: #8d99ae;
        }
        QFrame#videoCard {
            background-color: #16213e;
            border-radius: 16px;
            border: 1px solid #0f3460;
        }
        QLabel#videoTitle {
            font-size: 20px;
            font-weight: bold;
            color: #ffffff;
        }
        QLabel#videoChannel {
            font-size: 14px;
            color: #00d2d3;
        }
        QLabel#formatLabel {
            font-size: 13px;
            color: #bdc3c7;
            font-weight: bold;
        }
        QComboBox {
            background-color: #0f3460;
            border: 1px solid #2980b9;
            border-radius: 8px;
            padding: 10px 15px;
            font-size: 14px;
            color: white;
        }
        QComboBox::drop-down {
            border: none;
            padding-right: 15px;
        }
        QComboBox QAbstractItemView {
            background-color: #0f3460;
            border: 1px solid #2980b9;
            border-radius: 8px;
            color: white;
            selection-background-color: #00d2d3;
            selection-color: #1a1a2e;
            outline: none;
            padding: 4px;
        }
        QComboBox QAbstractItemView::item {
            padding: 8px 14px;
            min-height: 30px;
            border-radius: 4px;
        }
        QComboBox QAbstractItemView::item:hover {
            background-color: #16213e;
            color: #00d2d3;
        }
        QProgressBar {
            background-color: #16213e;
            border: 1px solid #0f3460;
            border-radius: 7px;
        }
        QProgressBar::chunk {
            background-color: qlineargradient(x1: 0, y1: 0, x2: 1, y2: 0,
                                              stop: 0 #00d2d3, stop: 1 #e94560);
            border-radius: 6px;
        }
        QLabel#statusLabel {
            font-size: 15px;
            font-weight: bold;
            color: #00d2d3;
        }
        QLabel#statsLabel {
            font-size: 13px;
            color: #bdc3c7;
        }
        QPushButton#downloadBtn {
            font-size: 18px;
            background-color: #00d2d3;
            color: #1a1a2e;
        }
        QPushButton#downloadBtn:hover {
            background-color: #00e5e5;
        }
        QPushButton#downloadBtn:pressed {
            background-color: #00baba;
        }
        QPushButton#pauseBtn {
            background-color: #f0a500;
            color: #1a1a2e;
            font-size: 15px;
        }
        QPushButton#pauseBtn:hover {
            background-color: #f5bc40;
        }
        QPushButton#pauseBtn:pressed {
            background-color: #c98a00;
        }
        QPushButton#stopBtn {
            background-color: #e94560;
            color: white;
            font-size: 15px;
        }
        QPushButton#stopBtn:hover {
            background-color: #ff5c77;
        }
        QPushButton#stopBtn:pressed {
            background-color: #c0392b;
        }
        """
        self.setStyleSheet(style)

    def fetch_video_info(self):
        url = self.url_input.text().strip()
        if not url:
            QMessageBox.warning(self, "Invalid Input", "Please enter a valid YouTube URL.")
            return

        self.set_ui_state(fetching=True)
        
        self.info_thread = FetchInfoThread(url)
        self.info_thread.info_ready.connect(self.on_info_received)
        self.info_thread.error_occurred.connect(self.on_info_error)
        self.info_thread.start()

    # ── Animation helpers ─────────────────────────────────────────────────
    def _fade_in(self, widget, duration=320):
        """Fade a widget from invisible to fully visible, then clear the effect."""
        widget.setVisible(True)
        effect = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(effect)
        # Keep reference so GC doesn't destroy anim before it finishes
        anim = QPropertyAnimation(effect, b"opacity")
        anim.setDuration(duration)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.finished.connect(lambda: widget.setGraphicsEffect(None))
        anim.start(QAbstractAnimation.DeleteWhenStopped)
        self._active_anims = getattr(self, '_active_anims', [])
        self._active_anims.append(anim)
        anim.finished.connect(lambda: self._active_anims.remove(anim) if anim in self._active_anims else None)
        return anim

    # ── Fetch-button pulse during loading ─────────────────────────────────
    def _start_fetch_pulse(self):
        self._pulse_step = 0
        self._pulse_timer = QTimer(self)
        self._pulse_timer.timeout.connect(self._do_pulse_step)
        self._pulse_timer.start(350)

    def _stop_fetch_pulse(self):
        if hasattr(self, '_pulse_timer'):
            self._pulse_timer.stop()
        self.fetch_btn.setStyleSheet("")  # reset to global style

    _PULSE_STYLES = [
        "background-color: #e94560;",
        "background-color: #ff8c42;",
        "background-color: #e94560;",
        "background-color: #c0392b;",
    ]

    def _do_pulse_step(self):
        style = self._PULSE_STYLES[self._pulse_step % len(self._PULSE_STYLES)]
        self.fetch_btn.setStyleSheet(
            "QPushButton { " + style + " color: white; border-radius: 12px;"
            " font-size:16px; font-weight:bold; }"
        )
        self._pulse_step += 1

    def set_ui_state(self, fetching=False):
        if fetching:
            self.fetch_btn.setText("Fetching...")
            self.fetch_btn.setEnabled(False)
            self.url_input.setEnabled(False)
            self.status_label.setText("Extracting video metadata...")
            self.stats_label.setText("")
            self.progress_bar.setRange(0, 0)
            self.progress_container.setVisible(True)
            self.card_frame.setVisible(False)
            self.download_btn.setVisible(False)
            self._start_fetch_pulse()
        else:
            self._stop_fetch_pulse()
            self.fetch_btn.setText("Fetch Video")
            self.fetch_btn.setEnabled(True)
            self.url_input.setEnabled(True)
            self.progress_bar.setRange(0, 100)
            self.progress_container.setVisible(False)

    def on_info_received(self, info):
        self.current_video_info = info
        self.set_ui_state(fetching=False)

        # Update text details
        title = info.get('title', 'Unknown Title')
        uploader = info.get('uploader', 'Unknown Channel')
        duration = info.get('duration', 0)
        minutes, seconds = divmod(duration, 60)
        
        self.video_title.setText(title)
        self.video_channel.setText(f"👤 {uploader}  |  ⏱️ {minutes:02d}:{seconds:02d}")

        # Fetch and load thumbnail
        thumb_url = info.get('thumbnail')
        if thumb_url:
            self.load_thumbnail(thumb_url)

        # Helper to format file size
        def fmt_size(size_bytes):
            if size_bytes:
                mb = size_bytes / (1024 * 1024)
                if mb >= 1024:
                    return f"{mb/1024:.2f} GB"
                return f"{mb:.1f} MB"
            return "? MB"

        # Populate format combobox
        self.format_combo.clear()

        formats = info.get('formats', [])

        # Estimate size for "Best" = best video + best audio
        best_video = next((f for f in reversed(formats) if f.get('vcodec') != 'none' and f.get('acodec') == 'none'), None)
        best_audio  = next((f for f in reversed(formats) if f.get('acodec') != 'none' and f.get('vcodec') == 'none'), None)
        best_size = 0
        if best_video:
            best_size += best_video.get('filesize') or best_video.get('filesize_approx') or 0
        if best_audio:
            best_size += best_audio.get('filesize') or best_audio.get('filesize_approx') or 0
        best_size_str = f" ~ {fmt_size(best_size)}" if best_size else ""
        self.format_combo.addItem(
            f"[Best] Auto Quality (Video + Audio){best_size_str}",
            "bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/best"
        )

        added_res = set()
        video_formats = [f for f in formats if f.get('vcodec') != 'none' and f.get('height')]
        # Sort by resolution and fps descending
        video_formats.sort(key=lambda x: (x.get('height', 0), x.get('fps', 0) if x.get('fps') else 0), reverse=True)

        # Group formats by quality_key to pick the best size info
        quality_map = {}
        for f in video_formats:
            res = f.get('height')
            fps = f.get('fps')
            fps_str = str(int(fps)) if fps and fps > 30 else ""
            quality_key = f"{res}p{fps_str}"
            if quality_key not in quality_map:
                quality_map[quality_key] = {'fps': fps, 'res': res, 'format': f}

        for quality_key, data in quality_map.items():
            res  = data['res']
            fps  = data['fps']
            f    = data['format']

            # Video size + best audio size estimate
            v_size = f.get('filesize') or f.get('filesize_approx') or 0
            a_size = 0
            if best_audio:
                a_size = best_audio.get('filesize') or best_audio.get('filesize_approx') or 0
            total_size = v_size + a_size
            size_str = f" ~ {fmt_size(total_size)}" if total_size else ""

            display_text = f"[Video] {quality_key}{size_str}"

            if fps and fps > 30:
                format_code = (
                    f"bestvideo[ext=mp4][height={res}][fps>30]+bestaudio[ext=m4a]"
                    f"/bestvideo[height={res}][fps>30]+bestaudio"
                    f"/bestvideo[height<={res}]+bestaudio/best"
                )
            else:
                format_code = (
                    f"bestvideo[ext=mp4][height={res}][fps<=30]+bestaudio[ext=m4a]"
                    f"/bestvideo[height={res}]+bestaudio"
                    f"/bestvideo[height<={res}]+bestaudio/best"
                )

            self.format_combo.addItem(display_text, format_code)
            added_res.add(quality_key)

        # Audio only
        audio_size = 0
        if best_audio:
            audio_size = best_audio.get('filesize') or best_audio.get('filesize_approx') or 0
        audio_size_str = f" ~ {fmt_size(audio_size)}" if audio_size else ""
        self.format_combo.addItem(
            f"[Audio] Audio Only (MP3){audio_size_str}",
            "bestaudio[ext=m4a]/bestaudio/best"
        )

        self._fade_in(self.card_frame, duration=300)
        self._fade_in(self.download_btn, duration=400)

    def load_thumbnail(self, url):
        """Start background thread to fetch thumbnail without blocking UI."""
        self.thumbnail_preview.setText("Loading...")
        self.thumbnail_preview.setPixmap(QPixmap())  # clear any old image
        self._thumb_thread = ThumbnailThread(url)
        self._thumb_thread.image_ready.connect(self._apply_thumbnail)
        self._thumb_thread.error_occurred.connect(
            lambda: self.thumbnail_preview.setText("Image unavailable")
        )
        self._thumb_thread.start()

    def _apply_thumbnail(self, data: bytes):
        pixmap = QPixmap()
        if pixmap.loadFromData(data):
            # Scale to fill the label keeping aspect ratio, then crop-center
            label_w = self.thumbnail_preview.width()  or 300
            label_h = self.thumbnail_preview.height() or 170
            pixmap = pixmap.scaled(
                label_w, label_h,
                Qt.KeepAspectRatioByExpanding,
                Qt.SmoothTransformation
            )
            # Crop to label size
            x_off = (pixmap.width()  - label_w) // 2
            y_off = (pixmap.height() - label_h) // 2
            pixmap = pixmap.copy(x_off, y_off, label_w, label_h)
            self.thumbnail_preview.setStyleSheet("border-radius: 12px;")  # remove bg so image shows
            self.thumbnail_preview.setPixmap(pixmap)
        else:
            self.thumbnail_preview.setText("Image unavailable")

    def on_info_error(self, error):
        self.set_ui_state(fetching=False)
        QMessageBox.critical(self, "Error", f"Failed to fetch video information.\nMake sure the URL is correct.\n\nDetails: {error}")

    def start_download(self):
        if not self.current_video_info:
            return

        # Determine save folder based on settings
        if self.ask_dir_checkbox.isChecked():
            save_dir = QFileDialog.getExistingDirectory(
                self, "Select Download Folder", self.default_save_dir
            )
            if not save_dir:
                return
        else:
            save_dir = self.default_save_dir
            if not os.path.isdir(save_dir):
                QMessageBox.warning(self, "Folder Not Found",
                    f"Default save folder does not exist:\n{save_dir}\n\nPlease update it in Settings.")
                return

        url = self.current_video_info['webpage_url']
        format_id = self.format_combo.currentData()
        is_audio_only = format_id.startswith('bestaudio')

        # Disable UI
        self.download_btn.setEnabled(False)
        self.fetch_btn.setEnabled(False)
        self.format_combo.setEnabled(False)
        self.url_input.setEnabled(False)

        self.progress_container.setVisible(True)
        self.progress_bar.setValue(0)
        self.status_label.setText("Starting Download...")
        self.stats_label.setText("Initializing...")

        # Show pause/stop controls
        self._is_paused = False
        self.pause_btn.setText("Pause")
        self.ctrl_container.setVisible(True)

        self.dl_thread = DownloadThread(url, format_id, save_dir, is_audio_only=is_audio_only)
        self.dl_thread.progress_updated.connect(self.update_dl_progress)
        self.dl_thread.download_finished.connect(self.on_download_success)
        self.dl_thread.error_occurred.connect(self.on_download_error)
        self.dl_thread.stopped.connect(self.on_download_stopped)
        self.dl_thread.start()

    def update_dl_progress(self, percent, speed, eta):
        self.progress_bar.setValue(int(percent))
        if self._is_paused:
            self.status_label.setText("Paused")
        else:
            self.status_label.setText("Downloading...")
        self.stats_label.setText(f"{percent:.1f}%  |  Speed: {speed}  |  ETA: {eta}")

    def toggle_pause(self):
        if not hasattr(self, 'dl_thread') or not self.dl_thread.isRunning():
            return
        if self._is_paused:
            # Resume
            self._is_paused = False
            self.dl_thread.resume()
            self.pause_btn.setText("Pause")
            self.status_label.setText("Downloading...")
        else:
            # Pause
            self._is_paused = True
            self.dl_thread.pause()
            self.pause_btn.setText("Resume")
            self.status_label.setText("Paused")

    def stop_download(self):
        if not hasattr(self, 'dl_thread') or not self.dl_thread.isRunning():
            return
        reply = QMessageBox.question(
            self, "Stop Download",
            "Are you sure you want to stop the download?",
            QMessageBox.Yes | QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            self.dl_thread.stop()
            self.status_label.setText("Stopping...")
            self.pause_btn.setEnabled(False)
            self.stop_btn.setEnabled(False)

    def on_download_stopped(self):
        self.reset_dl_state()
        self.ctrl_container.setVisible(False)
        self.status_label.setText("Download Stopped")
        self.stats_label.setText("Download was cancelled.")
        self.progress_bar.setValue(0)

    def on_download_success(self, filename):
        self.reset_dl_state()
        self.ctrl_container.setVisible(False)
        self.progress_bar.setValue(100)
        self.status_label.setText("Download Complete!")
        self.stats_label.setText("File saved successfully.")
        QMessageBox.information(self, "Success", f"Video has been downloaded!\nSaved as: {os.path.basename(filename)}")

    def on_download_error(self, error):
        self.reset_dl_state()
        self.ctrl_container.setVisible(False)
        self.status_label.setText("Download Failed")
        self.stats_label.setText("")
        QMessageBox.critical(self, "Download Error", f"An error occurred during download:\n{error}")

    def reset_dl_state(self):
        self.download_btn.setEnabled(True)
        self.fetch_btn.setEnabled(True)
        self.format_combo.setEnabled(True)
        self.url_input.setEnabled(True)
        self.pause_btn.setEnabled(True)
        self.stop_btn.setEnabled(True)
        self._is_paused = False

    def browse_save_folder(self):
        folder = QFileDialog.getExistingDirectory(
            self, "Select Default Save Folder", self.default_save_dir
        )
        if folder:
            self.default_save_dir = folder
            self.folder_input.setText(folder)

    def save_settings(self):
        self.default_save_dir = self.folder_input.text()
        QMessageBox.information(
            self, "Settings Saved",
            f"Settings saved successfully!\n\nDefault folder: {self.default_save_dir}\n"
            f"Always ask: {'Yes' if self.ask_dir_checkbox.isChecked() else 'No'}"
        )

if __name__ == '__main__':
    app = QApplication(sys.argv)
    # Set taskbar / app icon
    icon_path = resource_path('youtube.ico')
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))
    window = YouTubeDownloaderApp()
    window.show()
    sys.exit(app.exec_())
