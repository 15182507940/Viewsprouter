# Viewsprouter 团队测试台账 · 云端服务

纯 Python 标准库（`http.server` + `sqlite3`），零第三方依赖。
监听 `PORT` 环境变量并绑定 `0.0.0.0`。

## 启动

```bash
python server.py
```

发布平台会自动注入 `PORT`。本地自测可 `PORT=8000 python server.py`。

## 配置

优先级：环境变量 > 同目录 `config.json` > 安全默认值。

| 项 | 环境变量 | config.json | 说明 |
|---|---|---|---|
| 管理员口令 | `VP_ADMIN_KEY` | `admin_key` | 拉全量名单用，**只有分发者知道**，绝不随 exe 分发 |
| 团队邀请码 | `VP_INVITE_CODE` | `invite` | 测试者登记时要填，防止陌生人乱登记 |
| SQLite 路径 | `VP_DB` | `db` | 默认系统临时目录（沙箱源码目录可能只读） |
| 关闭脱敏摘要 | `VP_PEERS=0` | — | 关掉主页下拉的「谁在测」摘要 |

`config.json` 含管理员口令，**不进 git**（已在 `.gitignore`），但必须随服务端一起发布。
队友 clone 仓库后没有这个文件，跑一次 `python gen_config.py` 就会生成随机口令与邀请码并打印出来。

## 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/` | 网页版名单看板（输管理员口令查看） |
| GET | `/api/health` | 健康检查 |
| GET | `/api/privacy` | 隐私声明（存什么 / 拒收什么） |
| GET | `/api/peers` | 脱敏摘要：昵称 / 版本 / 报告数 / 是否在线 |
| GET | `/api/roster?key=` | 全量名单（需管理员口令） |
| POST | `/api/register` | 登记测试者（需邀请码） |
| POST | `/api/beat` | 心跳上报 |

## 隐私硬约束

服务端**只接受** `invite / name / machine / version / build / platform / reports`
（心跳为 `uid / token / version / build / reports`）这些字段，请求体上限 8KB。
键名里出现 `records / rows / title / content / report_html / csv / sample /
history / author / tag / keyword / metrics / psych / resource / dialog / asks /
watched / video / bvid / url` 中任意一个，**整单 400 拒绝**。
客户端另有一层字段白名单，双层拦截。

即：云端只存昵称、机器名、版本、构建戳、系统、报告数量、在线时间。
**绝不接收观看记录、视频标题、报告正文、对话内容或 API key。**

## 数据持久性

SQLite 落在进程所在机器的本地磁盘。发布沙箱重建或重新发布会重置数据，
这是课程演示级台账，不要当长期用户数据库用。

## 自测

```bash
python selftest.py     # 32 项，进程内起服务线程走真实 HTTP
```
