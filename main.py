from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.button import Button
from kivy.uix.spinner import Spinner
from kivy.uix.progressbar import ProgressBar
from kivy.uix.scrollview import ScrollView
from kivy.clock import Clock
from kivy.utils import platform

import threading
import os
import sys
import faulthandler
import traceback
import subprocess
import yt_dlp


def find_native(libname, which_name):
    """Localiza um executável empacotado como lib nativa (Android) ou no PATH."""
    if platform == 'android':
        try:
            from jnius import autoclass
            PythonActivity = autoclass('org.kivy.android.PythonActivity')
            libdir = PythonActivity.mActivity.getApplicationInfo().nativeLibraryDir
            path = os.path.join(libdir, libname)
            if os.path.exists(path):
                return path
        except Exception:
            pass
        return None
    import shutil
    return shutil.which(which_name)


def find_ffmpeg():
    return find_native('libffmpeg.so', 'ffmpeg')


def find_qjs():
    return find_native('libqjs.so', 'qjs')


def test_qjs(path):
    """qjs --help sai com código 1; basta imprimir a versão."""
    try:
        r = subprocess.run([path, '--help'], capture_output=True, text=True, timeout=20)
        out = ((r.stdout or '') + (r.stderr or '')).strip().splitlines()
        if out and 'QuickJS' in out[0]:
            return True, out[0]
        return False, f'código {r.returncode}; saída={out[:1]!r}'
    except Exception as e:
        return False, repr(e)


def test_ffmpeg(path):
    """Executa 'ffmpeg -version'. Retorna (ok, texto)."""
    try:
        r = subprocess.run([path, '-version'], capture_output=True,
                           text=True, timeout=20)
        out = (r.stdout or r.stderr or '').strip().splitlines()
        if r.returncode == 0 and out:
            return True, out[0]
        return False, (f'código {r.returncode} (negativo = sinal); '
                       f'stdout={(r.stdout or "")[:100]!r}; '
                       f'stderr={(r.stderr or "")[:200]!r}')
    except Exception as e:
        return False, repr(e)


class YDLLogger:
    """Encaminha as mensagens do yt-dlp para o log do app."""
    def __init__(self, cb):
        self.cb = cb

    def debug(self, m):
        if m.startswith('[debug]'):
            return
        if m.startswith('[download]') and '%' in m:
            return
        self.cb(m)

    def info(self, m):
        pass

    def warning(self, m):
        self.cb('⚠ ' + m)

    def error(self, m):
        self.cb('✗ ' + m)


class MainLayout(BoxLayout):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.orientation = 'vertical'
        self.padding = 12
        self.spacing = 10
        self.is_downloading = False
        self._init_logging()
        self.qjs = None
        qpath = find_qjs()
        if not qpath:
            self.qjs_msg = '⚠ QuickJS não encontrado'
        else:
            ok, msg = test_qjs(qpath)
            if ok:
                self.qjs = qpath
                self.qjs_msg = '✓ ' + msg
            else:
                self.qjs_msg = '⚠ QuickJS não executa: ' + msg
        self.ffmpeg = None
        path = find_ffmpeg()
        if not path:
            self.ffmpeg_msg = '⚠ FFmpeg não encontrado (modo sem mesclagem)'
        else:
            ok, msg = test_ffmpeg(path)
            if ok:
                self.ffmpeg = path
                self.ffmpeg_msg = '✓ ' + msg
            else:
                self.ffmpeg_msg = '⚠ FFmpeg não executa: ' + msg

        # Título
        self.add_widget(Label(
            text='[b]YouTube Downloader[/b]', markup=True,
            font_size='22sp', size_hint_y=None, height=40,
        ))

        # Campo URL
        self.url_input = TextInput(
            hint_text='Cole a URL do vídeo ou playlist',
            multiline=False, size_hint_y=None, height=52,
        )
        self.add_widget(self.url_input)

        # Seletor de formato
        self.format_spinner = Spinner(
            text='Vídeo 1080p',
            values=[
                'Vídeo 1080p',
                'Melhor qualidade (até 4K)',
                'Vídeo 720p',
                'Vídeo 480p',
                'Áudio (M4A)',
                'Áudio (MP3)',
            ],
            size_hint_y=None, height=52,
        )
        self.add_widget(self.format_spinner)

        # Botão
        self.download_btn = Button(
            text='⬇  Baixar', size_hint_y=None, height=56,
            background_color=(0.2, 0.55, 1, 1),
        )
        self.download_btn.bind(on_release=self.start_download)
        self.add_widget(self.download_btn)

        # Progresso
        self.progress = ProgressBar(max=100, size_hint_y=None, height=24)
        self.add_widget(self.progress)

        # Status
        self.status = Label(text='Pronto.', size_hint_y=None, height=30)
        self.add_widget(self.status)

        # Log
        scroll = ScrollView()
        self.log_label = Label(
            text='', size_hint_y=None, halign='left', valign='top',
        )
        self.log_label.bind(
            width=lambda *x: setattr(
                self.log_label, 'text_size', (self.log_label.width, None)
            ),
            texture_size=lambda *x: setattr(
                self.log_label, 'height', self.log_label.texture_size[1]
            ),
        )
        scroll.add_widget(self.log_label)
        self.add_widget(scroll)
        for line in self._prev:
            self.log(line)
        self.log(self._ffmpeg_info())
        self.log(self.qjs_msg)
        self.log(f'📁 Salvando em: {self.get_output_dir()}')

    # ---------- utilidades ----------
    def _ffmpeg_info(self):
        return self.ffmpeg_msg

    def _init_logging(self):
        base = App.get_running_app().user_data_dir
        os.makedirs(base, exist_ok=True)
        self.log_path = os.path.join(base, 'app.log')
        self.crash_path = os.path.join(base, 'crash.log')
        self._prev = []
        try:
            if os.path.exists(self.log_path):
                lines = open(self.log_path, encoding='utf-8',
                             errors='replace').read().splitlines()
                if lines and not lines[-1].startswith('--- fim normal'):
                    self._prev += ['⚠ Sessão anterior terminou de forma inesperada. Últimas linhas:']
                    self._prev += lines[-12:]
            if os.path.exists(self.crash_path):
                c = open(self.crash_path, encoding='utf-8',
                         errors='replace').read().strip()
                if c:
                    self._prev += ['⚠ crash.log:', c[-800:]]
        except Exception:
            pass
        try:
            open(self.log_path, 'w', encoding='utf-8').write('--- sessão iniciada ---\n')
            self._crash_file = open(self.crash_path, 'w')
            faulthandler.enable(file=self._crash_file, all_threads=True)
        except Exception:
            pass

        def _thread_hook(args):
            self.log('✗ Exceção em thread: ' + ''.join(
                traceback.format_exception(args.exc_type, args.exc_value,
                                           args.exc_traceback))[-600:])
        threading.excepthook = _thread_hook

    def log_clean_exit(self):
        try:
            with open(self.log_path, 'a', encoding='utf-8') as f:
                f.write('--- fim normal ---\n')
        except Exception:
            pass

    def get_output_dir(self):
        if getattr(self, '_outdir', None):
            return self._outdir
        cands = []
        if platform == 'android':
            try:
                from android.storage import primary_external_storage_path
                cands.append(os.path.join(primary_external_storage_path(),
                                          'Download', 'YouTubeDownloader'))
            except Exception:
                pass
            try:
                from jnius import autoclass
                act = autoclass('org.kivy.android.PythonActivity').mActivity
                d = act.getExternalFilesDir(None)
                if d is not None:
                    cands.append(os.path.join(d.getAbsolutePath(), 'Download'))
            except Exception:
                pass
            cands.append(os.path.join(App.get_running_app().user_data_dir, 'Download'))
        else:
            cands.append(os.path.join(os.path.expanduser('~'), 'Downloads',
                                      'YouTubeDownloader'))
        for path in cands:
            try:
                os.makedirs(path, exist_ok=True)
                t = os.path.join(path, '.w')
                open(t, 'w').close()
                os.remove(t)
                self._outdir = path
                return path
            except Exception:
                continue
        self._outdir = App.get_running_app().user_data_dir
        return self._outdir

    def log(self, msg):
        try:
            with open(self.log_path, 'a', encoding='utf-8') as f:
                f.write(msg + '\n')
                f.flush()
                os.fsync(f.fileno())
        except Exception:
            pass
        Clock.schedule_once(lambda dt: self._append_log(msg))

    def _append_log(self, msg):
        cur = self.log_label.text
        self.log_label.text = (cur + '\n' + msg) if cur else msg

    def set_status(self, text):
        Clock.schedule_once(lambda dt: setattr(self.status, 'text', text))

    def set_progress(self, value):
        Clock.schedule_once(lambda dt: setattr(self.progress, 'value', value))

    # ---------- download ----------
    def start_download(self, *args):
        if self.is_downloading:
            return
        url = self.url_input.text.strip()
        if not url:
            self.set_status('⚠ Insira uma URL')
            return

        self.is_downloading = True
        self.download_btn.disabled = True
        self.progress.value = 0
        self.log_label.text = ''
        self.set_status('Iniciando...')

        threading.Thread(
            target=self._download_worker, args=(url,), daemon=True
        ).start()

    def _build_opts(self, client=None):
        fmt = self.format_spinner.text
        outdir = self.get_output_dir()

        opts = {
            'outtmpl': os.path.join(outdir, '%(title)s.%(ext)s'),
            'progress_hooks': [self._progress_hook],
            'logger': YDLLogger(self.log),
            'no_warnings': False,
            'noplaylist': False,
            'retries': 10,
            'fragment_retries': 10,
            'extractor_retries': 3,
            'socket_timeout': 30,
            'http_chunk_size': 10 * 1024 * 1024,
            'continuedl': True,
        }
        # Interpretador de JavaScript exigido pelo YouTube (desafios n/sig)
        if self.qjs:
            opts['js_runtimes'] = {'quickjs': {'path': self.qjs}}
        if client:
            opts['extractor_args'] = {'youtube': {'player_client': client}}

        def vid(h):
            return (f'bestvideo[height<={h}][vcodec^=avc1]+bestaudio[ext=m4a]/'
                    f'bestvideo[height<={h}]+bestaudio/best[height<={h}]/best')

        def prog(h):
            return f'best[height<={h}][ext=mp4]/best[height<={h}]/best'

        heights = {'Vídeo 1080p': 1080, 'Vídeo 720p': 720, 'Vídeo 480p': 480}
        if self.ffmpeg:
            opts['ffmpeg_location'] = self.ffmpeg
            opts['merge_output_format'] = 'mp4'
            if fmt in heights:
                opts['format'] = vid(heights[fmt])
            elif fmt.startswith('Melhor'):
                opts['format'] = 'bestvideo+bestaudio/best'
            elif fmt == 'Áudio (M4A)':
                opts['format'] = 'bestaudio[ext=m4a]/bestaudio/best'
                opts['postprocessors'] = [{
                    'key': 'FFmpegExtractAudio', 'preferredcodec': 'm4a'}]
            elif fmt == 'Áudio (MP3)':
                opts['format'] = 'bestaudio/best'
                opts['postprocessors'] = [{
                    'key': 'FFmpegExtractAudio', 'preferredcodec': 'mp3',
                    'preferredquality': '192'}]
        else:
            # Sem FFmpeg: só formatos que já vêm prontos.
            if fmt in heights:
                opts['format'] = prog(heights[fmt])
            elif fmt.startswith('Melhor'):
                opts['format'] = 'best[ext=mp4]/best'
            else:
                opts['format'] = 'bestaudio[ext=m4a]/bestaudio/best'

        return opts

    def _progress_hook(self, d):
        if d['status'] == 'downloading':
            total = d.get('total_bytes') or d.get('total_bytes_estimate')
            done = d.get('downloaded_bytes', 0)
            if total:
                pct = (done / total) * 100
                self.set_progress(pct)
                self.set_status(f'Baixando... {pct:.1f}%')
            else:
                mb = done / (1024 * 1024)
                self.set_status(f'Baixando... {mb:.1f} MB')
        elif d['status'] == 'finished':
            self.set_progress(100)
            self.set_status('Finalizando...')

    def _download_worker(self, url):
        clients = [None, ['android_vr'], ['mweb']]
        try:
            self.log(f'▶ URL: {url}')
            for i, client in enumerate(clients):
                try:
                    opts = self._build_opts(client)
                    with yt_dlp.YoutubeDL(opts) as ydl:
                        info = ydl.extract_info(url, download=False)
                        self.log(f'🎬 {info.get("title", "Desconhecido")}')
                        ydl.download([url])
                    break
                except yt_dlp.utils.DownloadError as e:
                    msg = str(e)
                    if i < len(clients) - 1 and ('403' in msg or 'Forbidden' in msg):
                        self.log(f'↻ Erro 403, tentando outro método ({i + 2}/{len(clients)})...')
                        self.set_status('Tentando outro método...')
                        continue
                    raise
            Clock.schedule_once(lambda dt: self._on_success())
        except BaseException as e:
            tb = traceback.format_exc()[-500:]
            self.log(tb)
            Clock.schedule_once(lambda dt, m=str(e): self._on_error(m))

    def _on_success(self):
        self.is_downloading = False
        self.download_btn.disabled = False
        self.progress.value = 100
        self.status.text = '✓ Concluído!'
        self.log('✓ Download finalizado.')
        self.log(f'📁 {self.get_output_dir()}')

    def _on_error(self, error):
        self.is_downloading = False
        self.download_btn.disabled = False
        self.status.text = '✗ Erro'
        self.log(f'✗ Erro: {error}')


class YouTubeDownloaderApp(App):
    def build(self):
        self.title = 'YouTube Downloader'
        if platform == 'android':
            try:
                from android.permissions import request_permissions, Permission
                request_permissions([
                    Permission.WRITE_EXTERNAL_STORAGE,
                    Permission.READ_EXTERNAL_STORAGE,
                ])
            except Exception:
                pass
        return MainLayout()

    def on_pause(self):
        return True

    def on_resume(self):
        pass

    def on_stop(self):
        try:
            self.root.log_clean_exit()
        except Exception:
            pass


if __name__ == '__main__':
    YouTubeDownloaderApp().run()