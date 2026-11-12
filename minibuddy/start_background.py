"""在后台启动 app.py：没有控制台窗口，日志写 backend.log。

为什么不用 `start /b python app.py` 或 PowerShell 的 -WindowStyle Hidden：
  · `start /b` 仍然占着当前控制台，run.bat 一关窗口，子进程跟着被结束；
  · -WindowStyle Hidden 只是把窗口藏起来，进程仍属于原来的控制台会话。
这里用 DETACHED_PROCESS + CREATE_NO_WINDOW 让子进程**彻底脱离**当前控制台：
没有窗口、父进程退出也不影响它，日志直接重定向到文件。

用法：python start_background.py   （由 run.bat 调用）
"""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LOGDIR = os.path.join(HERE, "logs")
LOG = os.path.join(LOGDIR, "backend.log")
os.makedirs(LOGDIR, exist_ok=True)

DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_NO_WINDOW = 0x08000000


def main():
    py = sys.executable
    # 用 pythonw 启动更稳妥：即使创建标志失效，它本身也不会弹控制台
    pyw = os.path.join(os.path.dirname(py), "pythonw.exe")
    if os.path.exists(pyw):
        py = pyw

    with open(LOG, "ab", buffering=0) as log:
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        log.write(("\n===== %s  启动 =====\n" % stamp).encode("utf-8"))
        try:
            proc = subprocess.Popen(
                [py, "-u", "app.py"],
                cwd=HERE,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=log,
                creationflags=DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW,
                close_fds=True,
            )
        except Exception as e:
            print(f"[X] 启动失败：{e}")
            return 1
    print(f"[后台] 已启动，PID {proc.pid}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
