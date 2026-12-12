# Safari と同じエンジン（WebKit）で開いて、とまっていないかを見る（ゲームには入らない）
# iPad・iPhone・App Store のアプリは WebKit。Chrome では出ないエラー（読む順番のちがいなど）を見つける（12/7：部屋と人が出なかった件）
# 入れるもの（はじめの1回）: apt-get install -y gir1.2-webkit2-4.1 python3-gi python3-gi-cairo
# 使い方: [OTOMO_WK_SIZE=956x440] xvfb-run -a /usr/bin/python3.12 tools/check/check_webkit.py [?char=ch02] [写真.png]
#   出す：コンソールのエラー・舞台が出たか（painted）・焼けていない層・写真
import sys, threading, http.server, functools, os
import gi
gi.require_version("Gtk", "3.0"); gi.require_version("WebKit2", "4.1")
from gi.repository import Gtk, WebKit2, GLib

root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
q = sys.argv[1] if len(sys.argv) > 1 else ""
out = sys.argv[2] if len(sys.argv) > 2 else "/tmp/otomo-webkit.png"
http.server.SimpleHTTPRequestHandler.log_message = lambda *a: None
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(http.server.SimpleHTTPRequestHandler, directory=root))
threading.Thread(target=srv.serve_forever, daemon=True).start()

W, H = map(int, os.environ.get("OTOMO_WK_SIZE", "1180x820").split("x"))  # 12/12 大きさを変えられるように（例 956x440＝iPhone 6.9インチの横・1376x1032＝iPad 13インチの横）
win = Gtk.OffscreenWindow(); win.set_default_size(W, H)  # はじめは iPad の横くらい
st = WebKit2.Settings(); st.set_enable_write_console_messages_to_stdout(True); st.set_enable_webgl(True)
wv = WebKit2.WebView.new_with_settings(st)
win.add(wv); win.show_all()
wv.load_uri(f"http://127.0.0.1:{srv.server_address[1]}/index.html{q}")
PROBE = """(() => { try { const B = OT.debug.st.bake;
  const left = B.items.filter(i => !i.lazy && i.day && !i.baked).map(i => (i.src0 || '').split('/').pop());
  return 'painted ' + !!B.painted + ' ・ 焼けていない層 ' + (left.join(', ') || 'なし'); } catch (e) { return 'ERR ' + e.message; } })()"""

def done(*a):
    def got(o, r):
        try: print(wv.evaluate_javascript_finish(r).to_string())
        except Exception as e: print("ERR", e)
        def shot(o2, r2):
            try: wv.get_snapshot_finish(r2).write_to_png(out); print("写真", out)
            except Exception as e: print("写真なし", e)
            Gtk.main_quit()
        wv.get_snapshot(WebKit2.SnapshotRegion.VISIBLE, WebKit2.SnapshotOptions.NONE, None, shot)
    wv.evaluate_javascript(PROBE, -1, None, None, None, got)
    return False

GLib.timeout_add(14000, done)
GLib.timeout_add(45000, lambda: (print("時間切れ"), Gtk.main_quit()))
Gtk.main()
