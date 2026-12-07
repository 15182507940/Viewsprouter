"""大模型封装（OpenAI 兼容 SDK，默认 DeepSeek）。

只负责发请求收 JSON，不碰编排逻辑。支持 MOCK_MODE 降级跑通流程。
"""
import os
import json


def _openai_class():
    """按需导入 openai。

    为什么不在模块顶层导入：openai 的 types 树有上千个子模块，单独导入就要
    0.88 秒 —— 占 app.py 全部启动导入耗时（1.31 秒）的 67%。而只有真要建
    客户端时才需要它，MOCK 模式、只读工具、界面刷新一律用不上。
    把它挪到函数里，就只在「真正要连大模型」的那一次付这笔钱。
    """
    from openai import OpenAI
    return OpenAI


class LLM:
    def __init__(self, mock=False, api_key=None, base_url=None, model=None):
        self.mock = mock
        self.model = model or "deepseek-chat"
        if not mock:
            try:
                OpenAI = _openai_class()
            except ImportError:
                raise RuntimeError("openai 包未安装，请 pip install openai 或启用 MOCK_MODE")
            # 推理/增强模型（v4-pro、reasoner）长提示词会超过 40s；普通模型保持 40s
            # 快速失败。第三方网关（北邮等）链路更长、排队更久，统一放宽到 240s，
            # 否则长提示词会在 90s 处直接把整次检测打断。可用 LLM_TIMEOUT 覆盖。
            resolved_base = (base_url or os.getenv("LLM_BASE_URL")
                             or os.getenv("DEEPSEEK_BASE_URL")
                             or "https://api.deepseek.com").rstrip("/")
            third_party = "api.deepseek.com" not in resolved_base
            if third_party:
                default_timeout = 240.0
            else:
                default_timeout = 90.0 if ("v4" in self.model or "reasoner" in self.model) else 40.0
            try:
                timeout = float(os.getenv("LLM_TIMEOUT") or default_timeout)
            except (TypeError, ValueError):
                timeout = default_timeout
            self.timeout = timeout
            self._kw = dict(
                api_key=api_key or os.getenv("DEEPSEEK_API_KEY"),
                base_url=resolved_base,
                timeout=timeout,  # SDK 默认 600 秒，模型慢/网络挂起时会无限卡住
                max_retries=1,    # SDK 默认自动重试 2 次，429 限流时会反复退避等待
            )
            self._OpenAI = OpenAI
            self._need_http_client = False   # 版本坑：必须自造 http_client 才能构造
            self._ipv4_locked = False        # 已确认 IPv6 走不通，本进程后续一律 IPv4
            self.client = self._build_client()
        self._mock_steps = iter([])

    # --- 客户端构造与线路回退 ---------------------------------------------

    def _http_client(self, ipv4_only=False):
        """自造 httpx 客户端。

        ipv4_only=True 借 local_address="0.0.0.0" 强制 AF_INET —— 这是 httpx 里
        唯一「只走 IPv4」的开关。connect 单独给 8 秒：一次握手失败要尽快换下一条
        线路，不能跟着整体 timeout 一起干等几十秒。
        """
        import httpx
        transport = httpx.HTTPTransport(local_address="0.0.0.0") if ipv4_only else None
        return httpx.Client(timeout=httpx.Timeout(self.timeout, connect=8.0),
                            transport=transport)

    def _build_client(self, ipv4_only=False):
        want_custom = ipv4_only or self._need_http_client
        if not want_custom:
            try:
                return self._OpenAI(**self._kw)
            except TypeError as e:
                # 版本坑（12-02 验收机器、12-08 main 安装包都踩到过）：
                # openai<1.36 内部会调 httpx.Client(proxies=...)，httpx>=0.28 已删掉
                # 这个参数——构造客户端就抛 TypeError，且发生在后台线程、主循环之前，
                # 前端一个事件都收不到，看着就是「永远 0%、卡住」。
                if "proxies" not in str(e):
                    raise
                print("[LLM] openai 与 httpx 版本不兼容（proxies 参数已移除），改用自带 http_client")
                self._need_http_client = True
        return self._OpenAI(http_client=self._http_client(ipv4_only), **self._kw)

    def _switch_ipv4(self):
        """IPv6 线路握手被掐时切到 IPv4，并在本进程内锁死这个选择。

        12-08 实测：api.deepseek.com 的 9 条 AAAA 记录 TCP 都通，但 TLS 握手一律
        EOF → openai 报 APIConnectionError('Connection error.') 且 2 秒就失败，
        界面显示「网络超时」，其实网是通的，只是 IPv6 走不过去。curl 有
        happy-eyeballs 会自动落回 IPv4，所以命令行能连、Python 直连却连不上。
        切一次就够了，没必要每次请求都先失败一遍。
        """
        if self._ipv4_locked:
            return False
        self._ipv4_locked = True
        old = self.client
        try:
            self.client = self._build_client(ipv4_only=True)
        except Exception as e:
            print("[LLM] 切换 IPv4 失败：%s: %s" % (type(e).__name__, e))
            return False
        try:
            old.close()
        except Exception:
            pass
        print("[LLM] 已改为 IPv4 直连（IPv6 线路 TLS 握手失败）")
        return True

    @staticmethod
    def _is_conn_error(e):
        """只认「线路没通」这一类错。

        超时不算：换线路救不了，白等一轮。真超时要原样抛给上层，让它按
        「响应超时」去提示用户，而不是被误判成 IPv6 的锅。
        """
        low = ("%s %s" % (type(e).__name__, e)).lower()
        if "timeout" in low or "timed out" in low:
            return False
        return any(h in low for h in ("connection", "connect error", "connecterror",
                                      "ssl", "eof occurred", "getaddrinfo",
                                      "name resolution"))

    def _create(self, **kw):
        """所有请求的统一出口：连接类错误自动改走 IPv4 重试一次。"""
        try:
            return self.client.chat.completions.create(**kw)
        except Exception as e:
            if self._ipv4_locked or not self._is_conn_error(e):
                raise
            print("[LLM] 连接失败（%s: %s），改走 IPv4 重试" % (type(e).__name__, str(e)[:100]))
            if not self._switch_ipv4():
                raise
            return self.client.chat.completions.create(**kw)

    def chat(self, messages, tools=None, temperature=0.3):
        """返回 dict: {content: str, tool_call: {name, args} | None}."""
        if self.mock:
            return self._mock_next()
        # 用实例级 timeout（而非 client 默认值）：辅助模型能在网关慢时设成 30s
        # 快速降级到规则，主循环仍保留 240s，二者互不拖累。
        resp = self._create(
            model=self.model, messages=messages, tools=tools, temperature=temperature,
            timeout=self.timeout,
        )
        msg = resp.choices[0].message
        tc = None
        if msg.tool_calls:
            call = msg.tool_calls[0]
            try:
                args = json.loads(call.function.arguments)
            except (json.JSONDecodeError, TypeError):
                args = {}
            tc = {"name": call.function.name, "args": args}
        return {"content": msg.content or "", "tool_call": tc}

    def chat_stream(self, messages, tools=None, temperature=0.3, on_delta=None):
        """流式版 chat：边收边调 on_delta(text)，返回值与 chat() 完全一致。

        为什么要返回同样的结构：上层（规划/执行/工具循环）不用区分流式与非流式，
        只有「要不要实时显示文字」这一点不同。流式传输中途失败时退回非流式再试一次，
        避免网络抖动让整轮对话直接失败。
        """
        if self.mock or on_delta is None:
            r = self.chat(messages, tools=tools, temperature=temperature)
            if on_delta and r.get("content"):
                on_delta(r["content"])
            return r

        try:
            stream = self._create(
                model=self.model, messages=messages, tools=tools,
                temperature=temperature, stream=True, timeout=self.timeout,
            )
            pieces, calls = [], {}
            for chunk in stream:
                choices = getattr(chunk, "choices", None) or []
                if not choices:
                    continue
                delta = getattr(choices[0], "delta", None)
                if delta is None:
                    continue
                text = getattr(delta, "content", None)
                if text:
                    pieces.append(text)
                    try:
                        on_delta(text)
                    except Exception:
                        pass          # 前端断开不该影响后端把话说完
                for tcd in (getattr(delta, "tool_calls", None) or []):
                    idx = getattr(tcd, "index", 0) or 0
                    slot = calls.setdefault(idx, {"name": "", "args": ""})
                    fn = getattr(tcd, "function", None)
                    if fn is not None:
                        if getattr(fn, "name", None):
                            slot["name"] += fn.name
                        if getattr(fn, "arguments", None):
                            slot["args"] += fn.arguments
            tc = None
            if calls:
                first = calls[min(calls)]
                if first["name"]:
                    try:
                        args = json.loads(first["args"]) if first["args"].strip() else {}
                    except (json.JSONDecodeError, TypeError):
                        args = {}
                    tc = {"name": first["name"], "args": args}
            return {"content": "".join(pieces), "tool_call": tc}
        except Exception as e:
            print(f"[LLM] 流式失败，退回非流式：{type(e).__name__}: {e}")
            return self.chat(messages, tools=tools, temperature=temperature)

    def set_mock_plan(self, steps):
        """注入 mock 步骤序列：[{thought, tool, args}, ...]。
        最后一个 tool 为 'finish' 时主循环结束。"""
        self._mock_steps = iter(steps)

    def _mock_next(self):
        try:
            s = next(self._mock_steps)
        except StopIteration:
            return {"content": "全部完成", "tool_call": {"name": "finish", "args": {}}}
        return {
            "content": s.get("thought", ""),
            "tool_call": {"name": s["tool"], "args": s.get("args", {})} if s.get("tool") else None,
        }