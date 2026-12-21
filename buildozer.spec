[app]
title = YouTube Downloader
package.name = ytdownloader
package.domain = com.nattec
source.dir = .
source.include_exts = py,png,jpg,kv,atlas
version = 1.0
requirements = python3==3.11.5,hostpython3==3.11.5,kivy==2.3.0,yt-dlp,certifi,openssl,pyjnius,android
orientation = portrait
fullscreen = 0

android.permissions = INTERNET,WRITE_EXTERNAL_STORAGE,READ_EXTERNAL_STORAGE,FOREGROUND_SERVICE
android.api = 33
android.minapi = 24
android.ndk = 25b
android.archs = armeabi-v7a
android.accept_sdk_license = True
android.allow_backup = True
# FFmpeg estático (renomeado libffmpeg.so) executado a partir de nativeLibraryDir
android.add_libs_armeabi_v7a = libs/armeabi-v7a/libffmpeg.so

p4a.branch = v2024.01.21

[buildozer]
log_level = 2
warn_on_root = 1
