# 小组 Qwen API 客户端

在局域网内，或经 GL.iNet 的 Tailscale 子网路由，使用 Spark 的 LAN API `http://192.168.8.140:8012/v1`，模型名为 `qwen3.6-35b-a3b`。每位成员使用自己的 API key。模型运行在 Spark；你的电脑只运行客户端和实验代码。

## 配置

推荐 Python 3.12。在仓库或客户端包根目录执行：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock.txt
```

把 Spark 所有者交给你的 `teammate.env` 保存为当前目录的 `.env`。也可以按 `.env.example` 填写自己的 key。环境变量优先于 `.env`，连接失败时检查是否设置过旧的 `QWEN_BASE_URL` 或 `QWEN_API_KEY`。

```bash
.venv/bin/python -m clients.qwen_client --models
.venv/bin/python -m clients.qwen_client --prompt 'Return JSON: {"ready":true}'
.venv/bin/python -m clients.qwen_client --prompt 'Describe the room.' --image room.jpg
.venv/bin/python -m clients.qwen_client --prompt 'Explain your navigation plan.' --thinking --stream
```

Windows PowerShell 可以用 `py -3.12 -m venv .venv` 创建环境，随后把上述 `.venv/bin/python` 换成 `.\.venv\Scripts\python.exe`。

## 在实验中调用

```python
from clients.qwen_client import QwenClient

with QwenClient() as client:
    response = client.chat(
        [{"role": "user", "content": "Return JSON with the next room to visit: kitchen."}],
        max_tokens=512,
        temperature=0,
        response_format={"type": "json_object"},
        chat_template_kwargs={"enable_thinking": False},
    )
print(response["choices"][0]["message"]["content"])
print(response["usage"])
```

API 接口兼容 OpenAI 的 `/v1/models`、`/v1/chat/completions` 和 `/v1/completions`；使用 `Authorization: Bearer <你的 key>`。支持图像 data URL、工具调用与 SSE 流式输出。

在 Python 中使用流式输出时，用 `with client.chat(..., stream=True) as events:` 遍历事件；提前退出时连接会关闭。流式响应缺少结束标记或返回错误事件会抛出 `QwenClientError`，已有部分输出应保留为失败记录。CLI 遇到连接、配置或 API 错误会返回非零退出码，不能只依据是否打印过文字判断成功。

客户端包附带回归测试：`.venv/bin/python -m pytest clients/tests -q`。`MANIFEST.json` 记录包内源码哈希。

上限为输入＋输出合计 262,144 token；每次最多一张图，图像处理上限约 1 MP。客户端默认关闭思考以便短 JSON 实验，`--thinking` 会开启思考。两位成员共用单请求模型，同时请求会排队；做正式计时实验时约定独占时段，并记录网络、排队和失败开销。默认超时 900 秒。

401 表示 key 缺失或错误；404 表示接口未开放；502/504 需要所有者检查后端。连接超时时先检查 GL.iNet 的 Tailscale 子网路由是否允许到达 192.168.8.140:8012。不要把 `.env` 或 key 加入 Git。
