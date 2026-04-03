[app]
title = YT Downloader
package.name = ytdownloader
package.domain = org.vannthiev

source.dir = .
source.include_exts = py,png,jpg,ico,kv
source.main_script = main.py

version = 1.0.0

requirements = python3,kivy==2.3.0,yt-dlp,requests,certifi,charset-normalizer,idna,urllib3

orientation = portrait
fullscreen = 0

# Icon (make sure youtube.png exists and is 512x512 ideally)
icon.filename = %(source.dir)s/youtube.png

# Android settings
android.permissions = INTERNET,WRITE_EXTERNAL_STORAGE,READ_EXTERNAL_STORAGE,MANAGE_EXTERNAL_STORAGE
android.api = 33
android.minapi = 21
android.ndk = 25b
android.sdk = 33
android.accept_sdk_license = True
android.archs = arm64-v8a, armeabi-v7a
android.allow_backup = True

# Python for Android
p4a.branch = master

[buildozer]
log_level = 2
warn_on_root = 1
