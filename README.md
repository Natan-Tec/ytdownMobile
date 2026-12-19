# YouTube Downloader (mobile)

App Kivy + yt-dlp + FFmpeg para Android. O APK é compilado pelo GitHub Actions
(aba Actions → Build APK → artifact `YouTubeDownloader-apk`).

O FFmpeg estático arm64 é baixado no workflow e empacotado como `libffmpeg.so`,
executado a partir da pasta de bibliotecas nativas do app.
