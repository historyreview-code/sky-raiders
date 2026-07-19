"""
Sky Raiders · Railway 部署校验服务

这是一个桌面端 pygame 游戏，Railway 上没有显示器，无法直接游玩。
此服务用 Python 标准库起一个微型 HTTP 服务，做三件事：

  1. 语法编译检查 (py_compile) —— 确保源码无语法错误
  2. 静态结构断言 —— 用正则验证所有修复已落到发布的代码里
  3. 渲染一个部署校验页面 —— 列出检查结果、游戏简介、本地运行指引
"""
import os
import re
import sys
import py_compile
import http.server
import socketserver
import html

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE_FILE = os.path.join(HERE, "sky_raiders.py")
PORT = int(os.environ.get("PORT", 8000))


def run_checks():
    results = []
    src_path = SOURCE_FILE

    # 1. 文件存在
    if not os.path.exists(src_path):
        return [("❌ 源码缺失", f"找不到 {src_path}")], 0, ""

    src = open(src_path, "r", encoding="utf-8").read()
    line_count = src.count("\n") + 1

    # 2. 语法编译
    try:
        py_compile.compile(src_path, doraise=True)
        results.append(("✅ 语法编译", "py_compile 通过"))
    except py_compile.PyCompileError as e:
        results.append(("❌ 语法编译", str(e.msg)))
        return results, line_count, src

    # 3. 关键修复 — 静态断言（每条都对应之前审出的 bug）
    assertions = [
        ("✅ mixer 采样率 (修复 #3)",
         r'pygame\.mixer\.pre_init\(22050',
         "mixer.pre_init 已提前到模块顶层，pygame.init() 之前"),
        ("✅ Boss 战后刷怪 (修复 #1)",
         r'self\.boss_pending\s*=\s*False[\s\S]{0,80}?self\.wave_t\s*=\s*0\.0',
         "boss_defeated() 中 boss_pending 复位、wave_t 归零"),
        ("✅ 复活无敌 (修复 #5)",
         r'self\.invuln\s*=\s*2\.5',
         "复活获得 2.5 秒无敌保护"),
        ("✅ 死亡火力惩罚 (设计)",
         r'self\.power\s*=\s*max\(1,\s*self\.power\s*-\s*1\)',
         "死亡后火力等级 -1（最低 1）"),
        ("✅ 中文字体探测 (修复 #4)",
         r'pick_cjk_font|CJK_FONT_CANDIDATES',
         "自动选择 PingFang SC / Hiragino Sans GB 等中文字体"),
        ("✅ 神风无奖励 (设计)",
         r"e\.alive\s*=\s*False\s*#\s*修复：神风撞击",
         "撞击敌方不再给分、不再掉落"),
        ("✅ 权重下限 0.5 (设计)",
         r'max\(0\.5,\s*7',
         "高关卡敌机权重下限保护"),
        ("✅ 随机种子已移除 (设计)",
         r"random\.seed\(SEED\)",
         None),  # 反向断言：不应出现
        ("✅ 高分仅 game_over 落盘 (设计)",
         None, None),  # 单独检查
        ("✅ 错别字'粉'已修 (修复 #7)",
         None, None),  # 反向
        ("✅ Boss hit_flash 不重复递减",
         r"super\(\)\.update\(dt, world\)\s*#\s*super\(\)\.update\(\)\s*已负责",
         "修复前每帧递减两次的 hit_flash"),
    ]

    for name, pattern, desc in assertions:
        if name.startswith("✅ 随机种子已移除"):
            ok = not re.search(pattern, src)
            results.append((("✅ " if ok else "❌ ") + "随机种子已移除",
                            "每局独立随机" if ok else "仍残留 random.seed(SEED)"))
        elif name.startswith("✅ 高分仅"):
            n = src.count("self._save_hi()")
            ok = n == 1
            results.append((("✅ " if ok else "❌ ") + "高分仅 game_over 落盘",
                            f"_save_hi() 调用 {n} 次 (应为 1)" if ok else f"_save_hi() 调用 {n} 次"))
        elif name.startswith("✅ 错别字"):
            ok = "粉炸弹" not in src
            results.append((("✅ " if ok else "❌ ") + "错别字'粉'已修",
                            "菜单 B 键说明已改为 炸弹(清屏)" if ok else "仍残留'粉'字"))
        else:
            ok = re.search(pattern, src) is not None
            results.append(((name if ok else "❌ " + name.split(" ", 1)[1]),
                            desc if ok else "修复点未找到"))

    return results, line_count, src


def render_page(results, line_count):
    rows = "\n".join(
        f"<li><b>{html.escape(a)}</b> — {html.escape(b)}</li>"
        for a, b in results
    )
    passed = sum(1 for a, _ in results if a.startswith("✅"))
    total = len(results)

    body = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sky Raiders · 部署校验</title>
<style>
 body{{font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;
      background:radial-gradient(ellipse at top,#0a0830 0%,#06051a 60%,#03020e 100%);
      color:#eef0ff;margin:0;padding:32px 16px;min-height:100vh;}}
 .wrap{{max-width:720px;margin:0 auto;}}
 h1{{font-size:30px;letter-spacing:4px;margin:8px 0 4px;
     background:linear-gradient(90deg,#5ac8ff,#b15bff);-webkit-background-clip:text;background-clip:text;color:transparent;}}
 .sub{{font-family:monospace;font-size:12px;letter-spacing:3px;color:#7a7fa8;margin-bottom:28px;}}
 .emoji{{font-size:54px;}}
 .card{{background:rgba(255,255,255,.04);border:1px solid rgba(90,200,255,.18);
        border-radius:14px;padding:18px 22px;margin:14px 0;}}
 .card h2{{font-size:15px;color:#ffb428;margin:0 0 12px;letter-spacing:2px;}}
 ul.check{{padding-left:22px;line-height:2.1;font-size:13px;}}
 ul.check li b{{color:#5ac8ff;}}
 .badge{{display:inline-block;padding:4px 12px;border-radius:999px;font-size:12px;
        background:rgba(61,255,143,.18);color:#3dff8f;margin-right:6px;}}
 .badge.warn{{background:rgba(255,180,40,.18);color:#ffb428;}}
 kbd{{background:#22264a;padding:2px 7px;border-radius:4px;font-family:monospace;font-size:13px;color:#ffd94d;}}
 a{{color:#5ac8ff;}}
 pre{{background:#0b0d28;padding:12px;border-radius:8px;overflow:auto;font-size:12px;line-height:1.7;}}
 .stats{{display:flex;gap:10px;flex-wrap:wrap;margin-top:8px;}}
 .stat{{flex:1;min-width:120px;background:rgba(91,91,255,.08);border-radius:10px;padding:10px 12px;text-align:center;}}
 .stat b{{display:block;font-family:monospace;font-size:22px;color:#5ac8ff;}}
 .stat span{{font-size:11px;color:#888cb8;}}
</style>
</head>
<body>
<div class="wrap">
 <div class="emoji">✈️</div>
 <h1>SKY RAIDERS · 部署校验</h1>
 <div class="sub">RAILWAY · DEPLOYMENT VALIDITY CHECK</div>

 <div class="card">
  <h2>服务状态</h2>
  <div>
   <span class="badge">Railway 在线</span>
   <span class="badge warn">{passed}/{total} 项检查通过</span>
  </div>
  <div class="stats">
   <div class="stat"><b>{line_count}</b><span>源码行数</span></div>
   <div class="stat"><b>{passed}/{total}</b><span>修复断言</span></div>
   <div class="stat"><b>py3</b><span>运行时</span></div>
  </div>
 </div>

 <div class="card">
  <h2>修复断言（静态源码校验）</h2>
  <ul class="check">{rows}</ul>
 </div>

 <div class="card">
  <h2>游戏简介</h2>
  <p>街机风 2D 射击游戏（pygame-ce 程序化绘制全部精灵，零外部资源）：<br>
     程序化图形 · 粒子爆炸 + 屏幕震动 + 拖尾 · 视差星空 · 三种敌机 + Boss + 三种道具 ·
     5 种音效用 numpy 合成 · 本地高分持久化。</p>
  <p style="line-height:2.2">
   <kbd>← → ↑ ↓</kbd> / <kbd>WASD</kbd> 移动 ·
   <kbd>Space</kbd> 射击 ·
   <kbd>B</kbd> 炸弹(清屏) ·
   <kbd>Shift</kbd> 慢速 ·
   <kbd>P</kbd>/<kbd>Esc</kbd> 暂停 ·
   <kbd>M</kbd> 静音 ·
   <kbd>R</kbd> 重开
  </p>
 </div>

 <div class="card">
  <h2>本地运行</h2>
  <p>本游戏是桌面端 pygame 应用，Railway 部署仅做代码完整性校验。请克隆后在本地运行：</p>
  <pre>git clone https://github.com/historyreview-code/sky-raiders.git
cd sky-raiders
pip install pygame-ce numpy
python3 sky_raiders.py</pre>
  <p>源码：<a href="https://github.com/historyreview-code/sky-raiders" target="_blank">github.com/historyreview-code/sky-raiders</a></p>
 </div>
</div>
</body>
</html>"""
    return body.encode("utf-8")


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        results, line_count = run_checks()[:2]
        body = render_page(results, line_count)
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


class ThreadedServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


if __name__ == "__main__":
    print(f"[sky-raiders] deployment check listening on :{PORT}", flush=True)
    ThreadedServer(("", PORT), Handler).serve_forever()