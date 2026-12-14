# -*- coding: utf-8 -*-
"""安装包入口。

用 runpy 执行 frontend/app.py，使 __file__ 指向打包资源根目录（_MEIPASS），
从而与源码目录布局保持一致：config/、frontend/、backend/、bin/。

窗口模式没有控制台，启动失败时用户只会看到“程序没反应”，
因此这里把启动阶段和异常堆栈写入用户数据目录的 logs/startup.log。
"""
import multiprocessing
import os
import runpy
import sys
import traceback


def _log_paths():
    """启动日志候选路径：优先用户数据目录，最后回退临时目录。"""
    paths = []
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        paths.append(os.path.join(local_app_data, "JJYB_AI_SmartCut", "logs", "startup.log"))
    paths.append(os.path.join(
        os.path.expanduser("~"), "Library", "Application Support", "JJYB_AI_SmartCut", "logs", "startup.log"
    ))
    temp_dir = os.environ.get("TEMP") or os.environ.get("TMP") or os.path.expanduser("~")
    paths.append(os.path.join(temp_dir, "heihu_startup.log"))
    return paths


def _write_log(text):
    for path in _log_paths():
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(text + "\n")
            return
        except Exception:
            continue


_STD_STREAMS = []


def _ensure_std_streams():
    """窗口模式没有控制台，sys.stdout/sys.stderr 为 None。

    日志和第三方库一旦写控制台就会抛 AttributeError，进而掩盖真实错误，
    这里补成 UTF-8 流（无控制台时写入空设备），并把已有流改为 UTF-8 容错编码。
    """
    for name in ("stdout", "stderr"):
        stream = getattr(sys, name, None)
        if stream is None:
            try:
                stream = open(os.devnull, "w", encoding="utf-8")
                _STD_STREAMS.append(stream)
                setattr(sys, name, stream)
            except Exception:
                continue
        else:
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def main():
    bundle_root = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(sys.executable))
    if bundle_root not in sys.path:
        sys.path.insert(0, bundle_root)
    _ensure_std_streams()
    _write_log("=== startup === bundle_root=%s" % bundle_root)
    try:
        runpy.run_path(os.path.join(bundle_root, "frontend", "app.py"), run_name="__main__")
    except SystemExit as exc:
        _write_log("exit code=%s" % exc.code)
        raise
    except BaseException:
        _write_log("traceback:\n" + traceback.format_exc())
        raise
    _write_log("app.py returned")


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()