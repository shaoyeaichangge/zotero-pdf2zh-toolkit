#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""zotero-pdf2zh 一键自检 (doctor).

只做检查和一次极小成本的接口探测，不改任何配置、不写任何文件。

检查项:
  1. Server 目录定位
  2. 宿主 Python 及 Server 依赖 (flask / pypdf / toml)
  3. Server 是否在监听、版本号
  4. 翻译虚拟环境里 pdf2zh_next 的版本
  5. Zotero 插件里配置的 Server 地址 / 端口是否一致
  6. 插件里配置的每个翻译引擎实测: 可用 / 余额不足 / 鉴权失败 / 网络不可达

用法:
  python doctor.py
  python doctor.py --server "D:\\zotero-pdf2zh\\server" --port 8890
  python doctor.py --no-engine-test      # 跳过联网探测
"""

from __future__ import annotations

import argparse
import json
import os
import re
import socket
import ssl
import subprocess
import sys
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

OK, WARN, FAIL, SKIP = "OK", "WARN", "FAIL", "SKIP"
MARK = {OK: "[OK]  ", WARN: "[WARN]", FAIL: "[FAIL]", SKIP: "[SKIP]"}

results = []  # (检查项, 级别, 说明, 建议)
engine_table = []  # 引擎明细表格（在结论前统一打印）


def add(item: str, level: str, detail: str, hint: str = "") -> None:
    results.append((item, level, detail, hint))


def enc_safe() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def dwidth(text: str) -> int:
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def pad(text: str, width: int) -> str:
    return text + " " * max(0, width - dwidth(text))


# --------------------------------------------------------------------------
# 1. 定位 Server 目录
# --------------------------------------------------------------------------
def resolve_server_dir(cli_value: str | None) -> Path | None:
    candidates = []
    if cli_value:
        candidates.append(Path(cli_value))
    env_dir = os.environ.get("PDF2ZH_SERVER_DIR")
    if env_dir:
        candidates.append(Path(env_dir))
    here = Path(__file__).resolve().parent.parent
    candidates += [
        here / "server",  # 工具包直接放在 zotero-pdf2zh 根目录时
        here.parent / "server",
    ]
    for drive in "CDEF":
        candidates += [
            Path(f"{drive}:/zotero-pdf2zh/server"),
            Path(f"{drive}:/Zotero-pdf2zh/server"),
        ]
        candidates += sorted(Path(f"{drive}:/").glob("*/zotero-pdf2zh/server"))
    for cand in candidates:
        try:
            if (cand / "server.py").is_file():
                return cand
        except OSError:
            continue
    return None


# --------------------------------------------------------------------------
# 2. 宿主 Python 依赖
# --------------------------------------------------------------------------
DEP_NAMES = ("flask", "pypdf", "toml")


def check_host_python() -> None:
    exe = sys.executable
    ver = "%d.%d.%d" % sys.version_info[:3]
    missing = []
    for mod in DEP_NAMES:
        try:
            __import__(mod)
        except Exception:
            missing.append(mod)
    if sys.version_info[:2] < (3, 8):
        add("宿主 Python", FAIL, f"{ver} 版本过低 ({exe})", "需要 Python 3.8+")
    elif missing:
        add(
            "宿主 Python",
            FAIL,
            f"{ver} 缺少依赖: {', '.join(missing)}",
            f'在 {exe} 里执行: "{exe}" -m pip install '
            + " ".join(missing),
        )
    else:
        add("宿主 Python", OK, f"{ver} · 依赖齐全 ({exe})")


# --------------------------------------------------------------------------
# 3. Server 运行状态
# --------------------------------------------------------------------------
def http_get(url: str, timeout: float = 3.0) -> tuple[int, str]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return resp.status, resp.read(4000).decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, ""
    except Exception:
        return 0, ""


def port_open(port: int, host: str = "127.0.0.1", timeout: float = 1.5) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(timeout)
        return sock.connect_ex((host, port)) == 0


def check_server(port: int) -> None:
    if not port_open(port):
        add("Server 状态", FAIL, f"127.0.0.1:{port} 无监听",
            "先双击 bin/启动PDF2zh.bat；插件里的地址须与端口一致")
        return
    code, body = http_get(f"http://127.0.0.1:{port}/health")
    if code == 200:
        version = ""
        try:
            version = json.loads(body).get("version", "")
        except Exception:
            pass
        add("Server 状态", OK, f"运行中 · 端口 {port} · v{version or '?'}")
    else:
        add("Server 状态", WARN, f"端口 {port} 已监听，但 /health 无响应",
            "可能是别的程序占用了该端口")


# --------------------------------------------------------------------------
# 4. 翻译虚拟环境
# --------------------------------------------------------------------------
def conda_env_roots() -> list[Path]:
    roots: list[Path] = []
    for key in ("CONDA_ENVS_PATH", "CONDA_ENVS_DIRS"):
        for piece in (os.environ.get(key) or "").split(os.pathsep):
            if piece.strip():
                roots.append(Path(piece.strip()))
    home = Path.home()
    roots += [
        home / "anaconda3" / "envs",
        home / "miniconda3" / "envs",
        home / "Anaconda3" / "envs",
        Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "anaconda3" / "envs",
        Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "miniconda3" / "envs",
    ]
    for drive in "CDEF":
        base = Path(f"{drive}:/")
        for pattern in ("*conda*/envs", "*/*conda*/envs", "*conda*3/envs"):
            try:
                roots += [p for p in base.glob(pattern) if p.is_dir()]
            except OSError:
                continue
    seen, uniq = set(), []
    for root in roots:
        key = str(root).lower()
        if key not in seen and root.is_dir():
            seen.add(key)
            uniq.append(root)
    return uniq


def find_env_dir(env_name: str) -> Path | None:
    for root in conda_env_roots():
        cand = root / env_name
        if cand.is_dir():
            return cand
    return None


def env_python(env_dir: Path) -> Path | None:
    for rel in ("python.exe", "Scripts/python.exe", "bin/python"):
        cand = env_dir / rel
        if cand.is_file():
            return cand
    return None


PDF2ZH_NEXT_CODE = (
    "import importlib.metadata as m\n"
    "for name in ('pdf2zh-next','pdf2zh_next'):\n"
    "    try:\n"
    "        print(name + '==' + m.version(name)); break\n"
    "    except Exception:\n"
    "        pass\n"
)


def check_venv(server_dir: Path | None) -> None:
    if server_dir is None:
        add("翻译环境", SKIP, "未定位到 Server 目录，跳过")
        return
    env_dir = find_env_dir("zotero-pdf2zh-next-venv")
    if env_dir is None:
        add("翻译环境", WARN, "未找到 zotero-pdf2zh-next-venv",
            "Server 首次翻译时会自动创建；也可启动 Server 观察其提示")
        return
    py = env_python(env_dir)
    if py is None:
        add("翻译环境", FAIL, f"环境存在但缺少解释器: {env_dir}", "删除该环境让 Server 重建")
        return
    try:
        proc = subprocess.run(
            [str(py), "-c", PDF2ZH_NEXT_CODE],
            capture_output=True, text=True, timeout=40,
        )
        info = (proc.stdout or "").strip().splitlines()
        version = info[-1] if info else ""
    except Exception as exc:
        add("翻译环境", FAIL, f"无法调用环境内 Python: {exc}", str(env_dir))
        return
    if not version:
        add("翻译环境", FAIL, "环境内没有 pdf2zh_next",
            "删除 config/venv.json 中的 pdf2zh_next 段落让 Server 重装，或用 uv/conda 重装")
        return
    num = version.split("==")[-1]
    try:
        major, minor = (int(x) for x in num.split(".")[:2])
    except ValueError:
        major, minor = 0, 0
    if (major, minor) < (2, 9):
        add("翻译环境", WARN, f"{version} 偏低（建议 >= 2.9.0）", "新版才支持 DeepSeek V4 等新模型")
    else:
        add("翻译环境", OK, f"{version} · {env_dir}")


# --------------------------------------------------------------------------
# 5/6. Zotero 插件配置 + 引擎实测
# --------------------------------------------------------------------------
PREF_RE = re.compile(r'user_pref\("([^"]+)",\s*("(?:[^"\\]|\\.)*"|[^;]*)\);')


def find_prefs() -> Path | None:
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return None
    base = Path(appdata) / "Zotero"
    if not base.is_dir():
        return None
    found = sorted(base.rglob("prefs.js"), key=lambda p: p.stat().st_mtime, reverse=True)
    return found[0] if found else None


def read_pdf2zh_prefs() -> dict:
    prefs_file = find_prefs()
    if prefs_file is None:
        return {}
    data = {}
    try:
        text = prefs_file.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}
    for key, raw in PREF_RE.findall(text):
        if "pdf2zh" not in key:
            continue
        raw = raw.strip()
        value: object = raw
        if raw.startswith('"'):
            try:
                value = json.loads(raw)
            except Exception:
                value = raw.strip('"')
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except Exception:
                pass
        data[key.split("pdf2zh.", 1)[-1]] = value
    return data


def mask(secret: str) -> str:
    secret = str(secret or "")
    if len(secret) <= 8:
        return "*" * len(secret)
    return f"{secret[:4]}***{secret[-2:]}"


def check_plugin_port(prefs: dict, port: int) -> None:
    ip = str(prefs.get("new_serverip") or "").strip()
    if not ip:
        add("插件 Server 地址", WARN, "未读到插件里的 Server 地址", "确认 Zotero 已安装并配置 pdf2zh 插件")
        return
    m = re.search(r":(\d+)", ip)
    ip_port = int(m.group(1)) if m else None
    if ip_port == port:
        add("插件 Server 地址", OK, f"{ip} 与 Server 端口一致")
    else:
        add("插件 Server 地址", FAIL, f"{ip} 与 Server 端口 {port} 不一致",
            f"把插件设置里的地址改成 http://127.0.0.1:{port}")


MSG_HINT = {
    401: "鉴权失败：API Key 无效或已过期",
    403: "无权限：账号可能未开通该模型",
    402: "余额不足：账户欠费",
    429: "触发限流或免费额度已用尽",
    404: "模型名或接口路径不存在",
    400: "请求被拒：模型名/参数不匹配",
}


def probe_engine(api_url: str, api_key: str, model: str, timeout: float = 10.0):
    base = api_url.rstrip("/")
    endpoint = base + "/chat/completions"
    payload = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": "ping"}],
        "max_tokens": 4,
        "stream": False,
    }).encode("utf-8")
    req = urllib.request.Request(
        endpoint, data=payload, method="POST",
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {api_key}"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            resp.read(200)
            return OK, "HTTP 200 · 可用", ""
    except urllib.error.HTTPError as exc:
        raw = exc.read(400).decode("utf-8", "replace")
        try:
            msg = json.loads(raw).get("message") or json.loads(raw).get("error", {})
            msg = json.dumps(msg, ensure_ascii=False)[:90] if isinstance(msg, dict) else str(msg)[:90]
        except Exception:
            msg = raw[:90].replace("\n", " ")
        return FAIL, f"HTTP {exc.code} · {MSG_HINT.get(exc.code, msg)}", msg
    except (socket.timeout, TimeoutError):
        return FAIL, f"连接超时（>{timeout:.0f}s）· 网络不可达", "该域名需代理/VPN，或换国内可直连的引擎"
    except ssl.SSLError as exc:
        return FAIL, "TLS 握手被中断 · 连接被干扰", "多为网络干扰或代理未生效；挂代理后重跑，或换国内可直连的引擎"
    except urllib.error.URLError as exc:
        reason = getattr(exc, "reason", exc)
        if isinstance(reason, ssl.SSLError):
            return FAIL, "TLS 握手被中断 · 连接被干扰", "多为网络干扰或代理未生效；挂代理后重跑，或换国内可直连的引擎"
        return FAIL, f"无法连接 · {str(reason)[:70]}", "检查 DNS / 代理 / 域名是否有效"
    except Exception as exc:
        return FAIL, f"探测异常 · {exc.__class__.__name__}", ""


def check_engines(prefs: dict, do_test: bool, timeout: float) -> None:
    active = str(prefs.get("next_service") or "").strip()
    apis = prefs.get("llmApis")
    rows = []
    if isinstance(apis, list) and apis:
        for idx, api in enumerate(apis):
            if not isinstance(api, dict):
                continue
            rows.append({
                "service": str(api.get("service") or "?"),
                "model": str(api.get("model") or "-"),
                "url": str(api.get("apiUrl") or ""),
                "key": str(api.get("apiKey") or ""),
                "active": bool(api.get("activate")) or str(api.get("service")) == active,
            })
    if not rows:
        add("翻译引擎", SKIP, "未读到插件里的引擎配置", "在插件面板里至少配置一个引擎")
        return

    if not any(row["active"] for row in rows) and active:
        for row in rows:
            row["active"] = row["service"] == active

    table = []
    bad_active = None
    usable = []
    for row in rows:
        level, state, extra = SKIP, "未测试", ""
        if do_test and row["url"] and row["key"]:
            level, state, extra = probe_engine(row["url"], row["key"], row["model"], timeout)
        elif not row["url"]:
            state = "无接口地址"
        elif not row["key"]:
            state = "无 API Key"
        if state.startswith("HTTP 200"):
            usable.append(row["service"])
        table.append(("*" if row["active"] else "",
                      row["service"], row["model"], mask(row["key"]), state))
        if row["active"] and do_test and level == FAIL:
            bad_active = (row["service"], state, extra)

    names = [r["service"] for r in rows]
    if active and active not in names:
        add("翻译引擎", WARN, f"插件指定引擎 {active} 未在列表中", "在插件面板重新选择引擎")
    elif bad_active:
        service, state, extra = bad_active
        hint = extra or "改用一个可用的引擎"
        if usable:
            hint = f"在插件面板把引擎改为 {usable[0]}（已实测可用）"
        add("当前引擎", FAIL, f"{service} → {state}", hint)
    elif do_test:
        if usable:
            add("当前引擎", OK, f"可用引擎: {', '.join(usable)}")
        else:
            add("当前引擎", FAIL, "没有任何引擎探测通过", "至少配置并充值一个可直连的引擎")

    header = ("", "引擎", "模型", "Key", "探测结果")
    widths = [max(dwidth(r[i]) for r in [header] + table) + 2 for i in range(5)]
    engine_table.append("=== 引擎明细（* 为当前激活）===")
    engine_table.append("  " + "".join(pad(v, widths[i]) for i, v in enumerate(header)).rstrip())
    engine_table.append("  " + "".join("-" * widths[i] for i in range(5)))
    for row in table:
        engine_table.append("  " + "".join(pad(v, widths[i]) for i, v in enumerate(row)).rstrip())


# --------------------------------------------------------------------------
# 输出
# --------------------------------------------------------------------------
def report() -> int:
    order = {FAIL: 0, WARN: 1, OK: 2, SKIP: 3}
    worst = min((order[r[1]] for r in results), default=2)
    print("\n=== zotero-pdf2zh 自检结果 ===\n")
    for item, level, detail, hint in results:
        print(f"{MARK[level]} {item}: {detail}")
        if hint and level in (FAIL, WARN):
            print(f"         ↳ {hint}")
    fails = [r for r in results if r[1] == FAIL]
    warns = [r for r in results if r[1] == WARN]
    if engine_table:
        print("\n" + "\n".join(engine_table))
    print("\n=== 结论 ===")
    if not fails and not warns:
        print("全部通过，可以直接回 Zotero 里点翻译。")
    elif fails:
        print(f"{len(fails)} 项失败、{len(warns)} 项警告。按下面顺序处理：")
        for idx, (item, _, detail, hint) in enumerate(fails, 1):
            print(f"  {idx}. {item}: {detail}")
            if hint:
                print(f"     处理: {hint}")
    else:
        print(f"{len(warns)} 项警告，通常不影响翻译，但建议确认：")
        for item, _, detail, hint in warns:
            print(f"  - {item}: {detail}" + (f"（{hint}）" if hint else ""))
    print()
    return 0 if worst in (order[OK], order[SKIP]) else 1


def main() -> int:
    enc_safe()
    parser = argparse.ArgumentParser(description="zotero-pdf2zh 环境自检")
    parser.add_argument("--server", help="zotero-pdf2zh server 目录（含 server.py）")
    parser.add_argument("--port", type=int, default=8890, help="Server 端口，默认 8890")
    parser.add_argument("--no-engine-test", action="store_true", help="跳过引擎联网探测")
    parser.add_argument("--timeout", type=float, default=10.0, help="单个引擎探测超时（秒）")
    args = parser.parse_args()

    print("zotero-pdf2zh doctor · 只读检查，不会修改任何配置")
    server_dir = resolve_server_dir(args.server)
    if server_dir is None:
        add("Server 目录", FAIL, "未找到 zotero-pdf2zh/server",
            "用 --server 指定，或设置环境变量 PDF2ZH_SERVER_DIR")
    else:
        add("Server 目录", OK, str(server_dir))

    check_host_python()
    check_server(args.port)
    check_venv(server_dir)

    prefs = read_pdf2zh_prefs()
    check_plugin_port(prefs, args.port)
    check_engines(prefs, not args.no_engine_test, args.timeout)
    return report()


if __name__ == "__main__":
    sys.exit(main())
