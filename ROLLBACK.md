# Viewsprouter · 回滚预案

源码定稿后，出问题时能在 5 分钟内退回上一个可用版本，且**用户数据不丢**。
本文覆盖两条路径：exe 分发包回退、源码回退。先读「关键前提」再动手。

---

## 关键前提（决定回退会不会丢数据）

**用户数据全部在包目录之外，回退只替换 exe 目录，不碰数据：**

| 数据 | 位置 | 回退时 |
|---|---|---|
| API key | `%APPDATA%\Viewsprouter\key.env` | **不动** |
| 报告 / 采集数据 / 会话 / 插件 / 去重状态 | `%LOCALAPPDATA%\Viewsprouter\workspace\` | **不动** |
| 运行日志 | `%LOCALAPPDATA%\Viewsprouter\exe\logs\backend.log` | **不动** |
| 程序本体 | 你分发时给的 `Viewsprouter\` 文件夹 | ← 只替换这里 |

推论：**不要删除或重命名 `%APPDATA%\Viewsprouter` 和 `%LOCALAPPDATA%\Viewsprouter`**。
只要不碰这两个目录，回退前后用户的钥匙、报告、历史档案原样保留。

回滚包从哪来：`_exe_build/build_exe.py` 每次打包会**自动**把旧 `out/Viewsprouter`
归档成 `_exe_build/out-prev-<时间戳>/Viewsprouter/`（源码第 263-265 行），无需手动备份。

---

## 场景 A：exe 分发包回退（给已经拿到 exe 的同学换回旧版）

### 第 0 步：先认清目录层级（最容易拷错的地方）

```
_exe_build/
├── out/
│   └── Viewsprouter/            ← 当前版，顶层直接是 exe（分发的就是这个文件夹）
│       ├── Viewsprouter.exe
│       ├── _internal/
│       ├── START-HERE.txt
│       └── 查看日志.bat
└── out-prev-20261129-105849/
    └── Viewsprouter/            ← 旧版备份，比上面多一层 out-prev-xxx
        ├── Viewsprouter.exe
        └── ...
```

**要拷的是 `out-prev-20261129-105849/Viewsprouter/` 这个文件夹本身**，
不是它的父目录 `out-prev-20261129-105849/`。拷错层级会导致对方双击不到 exe。

### 回退步骤（5 分钟）

1. **关闭程序**：让对方关掉浏览器页面，等约 3 秒后端自动退出；
   若没退出，在任务管理器结束 `Viewsprouter.exe` 进程。
   ⚠️ 不关就覆盖，Windows 会提示"文件正在使用"，或覆盖一半导致包损坏。

2. **保留当前版（别删）**：把对方手上的 `Viewsprouter\` 文件夹改名为
   `Viewsprouter-新版备份\`。万一回退后还有问题，可以再换回来。

3. **拷入旧版**：把 `_exe_build/out-prev-20261129-105849/Viewsprouter/`
   整个文件夹复制到对方原来放包的位置，并确认文件夹名字是 `Viewsprouter`。

4. **验证**：双击 `Viewsprouter.exe`，等 1~2 秒看浏览器是否打开 `127.0.0.1:8000`；
   进去后确认：① 原来的 API key 还在（不用重新填）；② 历史报告还在。
   两项都在才算回退成功。

5. **记录**：在群里说明"已回退到旧版，新版问题已记录"，避免对方自己又升级回去。

> 校验和说明：`gen_checksums.py verify` 只能验**带 `SHA256SUMS.txt` 的包**。
> v1.7 之前的旧回滚包没有这个文件（脚本是 v1.7 才加的），对旧包跑 verify 会报"找不到"。
> 这不代表包坏了——用第 4 步的"能启动 + key/报告还在"判定即可。
> 从 v1.7 起每次构建都会生成校验和，之后的回滚包可以正常 verify。

### 场景 A 验收判据

- [ ] 旧版 exe 能启动，浏览器正常打开
- [ ] 用户的 key 和历史报告未丢失
- [ ] 当前版已改名保留，可随时再换回
- [ ] 全程未触碰 `%APPDATA%\Viewsprouter` 和 `%LOCALAPPDATA%\Viewsprouter`

---

## 场景 B：源码回退（开发机上改错了，要退回上一个 tag）

当前基线 tag：v1.4（冻结）→ v1.5（构建）→ v1.6（门禁）→ v1.7（发布打包）。
最新的**经过全量验证**的基线是 `v1.6`（41/41 测试通过）；v1.7 只加了文档和脚本。

```bash
cd "C:/Users/49982/Desktop/Viewsprouter-branch-20261119"

# 1. 先看工作区有没有未提交改动，有就存起来（别丢）
git status --short
git stash push -m "回退前保存的现场"

# 2. 确认目标 tag 存在，然后回退源码（用分支，避免 detached HEAD）
git tag -l
git checkout -b rollback-v1.6 v1.6

# 3. 验证：跑质量门禁快速模式 + 启动
cd minibuddy && py -3.14 check.py --quick
cd .. && 双击 启动.bat

# 4. 如果要长期在这个版本上修 bug，就继续在 rollback-v1.6 分支上改；
#    如果只是临时看一眼，回 main：
git checkout main
git stash pop          # 把第 1 步存起来的改动放回来
```

⚠️ **不要**用 `git reset --hard` 回退——它会直接丢弃未提交改动，且如果之后又 push，
会改写远端历史，队友拉代码时会冲突。用分支回退是可逆的。

### 场景 B 验收判据

- [ ] `git status` 干净，或改动已被 stash 保存
- [ ] 回退后 `check.py --quick` 两关全绿
- [ ] 启动后页面正常、key 和历史报告仍在
- [ ] 主分支 `main` 未被改写，可随时切回

---

## 发布前必做（保持回滚能力）

每次重新构建/发布前，确认上一版回滚包还在：

```bash
# 看现有回滚包（按时间倒序）
ls -dt _exe_build/out-prev-*

# 构建：build_exe.py 会自动把当前 out 归档成新的 out-prev-<时间戳>
py -3.14 build.py

# 构建后核验：新产物校验和 + 回滚包仍在
py -3.14 _exe_build/gen_checksums.py
py -3.14 _exe_build/gen_checksums.py verify
```

**规矩**：至少保留最近 2 个 `out-prev-*` 回滚包。磁盘紧张时只删更早的，
删之前先确认那批版本确实不会再被用户用到。

---

## 已知边界

- 云端团队台账的数据在服务端 SQLite（WorkBuddy 托管沙箱），**不在本机回滚包里**。
  回退客户端不会改变云端名单；重新发布服务端反而会重置数据库。
- 旧版 exe 若带更旧的 `START-HERE.txt`，使用者看到的说明可能和新版不同——
  功能回退了，说明文档自然也是旧版的，这是预期行为。
- 未签名 exe 首次运行仍会被 SmartScreen 拦一次，点「更多信息」→「仍要运行」。
