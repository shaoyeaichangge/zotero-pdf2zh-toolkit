# zotero-pdf2zh 部署与排障工具包

给 [zotero-pdf2zh](https://github.com/guaguastandup/zotero-pdf2zh)（Zotero 里的 PDF 翻译插件）的 **Server 端**补一层「启动器 + 自检 + 脱敏配置模板」。

工具包不含、也不再分发上游的任何源码或二进制。它只负责三件上游没做的事：**挑对 Python**、**定位在跑的 Server**、**告出到底哪个引擎挂了**。

```
bin/启动PDF2zh.bat   双击即启动，不再依赖 PATH 里排第一的 python
bin/诊断PDF2zh.bat   一键自检：依赖 / 端口 / 虚拟环境 / 插件端口 / 每个引擎实测
scripts/doctor.py    自检实现，只用标准库，Python 3.8+ 都能跑
config/config.toml.example   pdf2zh_next 配置字段参考（所有 api_key 已清空）
```

## 它解决了什么

| 痛点 | 常见现象 | 这里的做法 |
| --- | --- | --- |
| 启动脚本写死 `python server.py`，而 PATH 里第一个 python 未必装了 flask | 双击 bat 一闪而过 / `ModuleNotFoundError: No module named 'flask'` | 依次验证候选解释器的 `flask / pypdf / toml`，选中真正能跑的那个再启动 |
| 翻译失败只报一句「操作失败，请查看详细日志。」 | 分不清是网络、Key 失效还是余额不足 | 对插件里配置的**每个**引擎发一次 1 token 的真实请求，直接给出 200 / 401 / 402 / 超时 |
| 端口、虚拟环境、插件配置分散在三处 | 怀疑插件连错端口，又不知道环境版本 | 读 Zotero `prefs.js` 比对端口，读 `config/venv.json` 与环境下 `pdf2zh_next` 的实际版本 |

## 快速开始

1. **Server 用的 Python 要有 Server 依赖**（只在第一次需要）：

   ```
   pip install flask pypdf toml packaging
   ```

   Anaconda 用户就在 Anaconda Prompt 里执行，装到 base 环境即可。翻译本身用的是独立环境，不用你手动装。

2. **放置工具包**，二选一：

   - 把整个 `zotero-pdf2zh-toolkit` 目录放到 `zotero-pdf2zh` 根目录旁边（会自动找 `../server`）；
   - 或者任意位置，用环境变量指向 Server：

     ```
     set PDF2ZH_SERVER_DIR=D:\zotero-pdf2zh\server
     ```

3. **双击 `bin\启动PDF2zh.bat`**。窗口里会打印 Server 目录、所用解释器、监控页地址。端口已在监听时不会重复启动，直接打开监控页 `http://127.0.0.1:8890/`。

4. **翻译失败时先双击 `bin\诊断PDF2zh.bat`**，按输出里的「结论」顺序处理。

> 命令行参数可以直接透传给自检脚本，例如 `诊断PDF2zh.bat --no-engine-test` 跳过联网探测、`--port 8890` 改端口。

## 自检输出长什么样

```
=== zotero-pdf2zh 自检结果 ===

[OK]   Server 目录: D:\zotero-pdf2zh\server
[OK]   宿主 Python: 3.12.4 · 依赖齐全 (E:\Program Files\Anaconda3\python.exe)
[OK]   Server 状态: 运行中 · 端口 8890 · v4.1.8
[OK]   翻译环境: pdf2zh-next==2.9.0 · E:\Program Files\Anaconda3\envs\zotero-pdf2zh-next-venv
[OK]   插件 Server 地址: http://127.0.0.1:8890 与 Server 端口一致
[FAIL] 当前引擎: openailiked → 无法连接 · timed out
         ↳ 在插件面板把引擎改为 silicon（已实测可用）

=== 引擎明细（* 为当前激活）===
     引擎         模型                       Key            探测结果
  --------------------------------------------------------------------
     silicon      Qwen/Qwen2.5-72B-Instruct  sk-demo***00aa  HTTP 402 · 余额不足：账户欠费
  *  openailiked  agnes-3.0-flash            wk-demo***11bb  无法连接 · timed out

=== 结论 ===
1 项失败、0 项警告。按下面顺序处理：
  1. 当前引擎: openailiked → 无法连接 · timed out
     处理: 在插件面板把引擎改为 silicon（已实测可用）
```

Key 只显示首尾几位，自检过程**只读**：不改配置、不写文件、不启动/停止任何服务。

## 故障速查

| 自检/现象 | 含义 | 处理 |
| --- | --- | --- |
| `宿主 Python` FAIL 缺依赖 | 启动脚本用的解释器没装 Server 依赖 | `pip install flask pypdf toml packaging`，或用 `PDF2ZH_PYTHON` 指定正确的解释器 |
| `Server 状态` FAIL 无监听 | Server 没起来，插件连不上 | 先跑 `启动PDF2zh.bat`，看窗口里第一处报错 |
| `翻译环境` WARN 找不到 venv | 首次使用还没建环境 | 启动一次 Server，它会自动创建；失败时看它的日志 |
| `插件 Server 地址` FAIL 不一致 | 插件指向的端口不是 Server 的端口 | 在插件设置里改成 `http://127.0.0.1:8890` |
| 引擎 `无法连接 · timed out` | 域名不可达：被墙、DNS 污染、中转站挂了 | 挂代理，或换国内可直连的引擎 |
| 引擎 `HTTP 401` | Key 无效/过期 | 在插件面板重新填 Key |
| 引擎 `HTTP 402 余额不足` | Key 有效，账户欠费 | 充值，或换引擎 |
| 引擎 `HTTP 429` | 限流或免费额度用尽 | 调低插件里的 QPS，或换引擎 |
| 引擎 `HTTP 404 / 400` | 模型名在该接口不存在 | 改成该服务商文档里的模型名 |
| 翻译到一半失败、`translated` 里只有原 PDF 没有 `compare.pdf` | 卡在引擎调用阶段 | 用自检看引擎；这也正是「操作失败」最常见的来源 |

## 一次真实复盘（2026-12-11）

现象：Zotero 里点翻译，两次都在 30–45 秒后失败，`translated` 目录只留下了原 PDF，没有产物。插件和 Server 窗口都只有一句「操作失败，请查看详细日志。」。

排查到的事实：

1. Server 本身完全正常：`/health` 返回 `v4.1.8`，端口 8890 与插件设置一致，翻译环境里 `pdf2zh-next==2.9.0`。
2. 插件当时激活的引擎是某个第三方 OpenAI 兼容中转（域名已脱敏）。该域名解析到与本服务无关的 IP 段，TCP 直接超时——**网络层就不通**，与 Key、模型名无关。
3. 插件里另一个备用引擎（硅基流动）网络可达，但请求返回 `HTTP 402 余额不足`。

结论：两个引擎都不可用，所以表现成「插件坏了」。实际是**一个需要代理、一个需要充值**。

教训写进了工具：失败信息不该只有「操作失败」，应该直接告诉你是超时、是 401 还是 402。这就是 `doctor.py` 存在的理由。

## 适用与限制

- 目标版本：zotero-pdf2zh Server `v4.1.8`、`pdf2zh_next 2.9.0`；`v4.x` 一般通用。
- 引擎探测只针对 **OpenAI 兼容类**引擎（通过 `apiUrl` + `apiKey` 调 `/chat/completions`）。DeepL、腾讯机器翻译等非该形态的引擎会显示「未测试」，不代表不可用。
- 自检读的是 Zotero 当前 profile 的 `prefs.js`。Zotero 有多个 profile 时，取最近修改的那个。
- `.bat` 内容保持纯 ASCII，是为了在任何控制台代码页（936 / 65001）下都不会乱码或解析错行；中文提示由 Python 输出，Windows 下按 Unicode 写控制台，不受代码页影响。

## 安全

- 仓库内**不含任何密钥**：配置模板里所有 `*api_key` 均为 `null`，第三方中转地址已替换成占位。
- `doctor.py` 从 `prefs.js` 读 Key 只用于当场探测，输出时掩码处理，不外传、不落盘。
- 探测会产生一次约 4 token 的极小请求，会出现在你的服务商账单里（可忽略）。

## License

本仓库脚本：MIT，见 [LICENSE](LICENSE)。

`zotero-pdf2zh` 及其依赖（`pdf2zh` / `pdf2zh_next` / BabelDOC）版权归各自作者所有，本仓库不再分发其代码或二进制，请从上游获取。
