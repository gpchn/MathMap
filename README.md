# MathMap

MathMap 是一个中文数学 AI 桌面助手：在左侧用自然语言提问，Agent 调用符号计算、数值计算、线性代数、统计和绘图工具，右侧实时显示可交互的 2D / 3D 图像。

- 界面：PySide6 桌面应用，聊天区 + 单画布绘图区，统一浅色主题
- 模型：智谱 BigModel `GLM-4-Flash-250414`（OpenAI 兼容接口，原生 function calling）
- 渲染：QWebEngine + KaTeX + marked + DOMPurify，支持 Markdown、行内 / 独立公式
- 绘图：QWebEngine + Plotly 画布，支持缩放、平移、3D 旋转、PNG / SVG 导出
- 会话：多会话 JSON 持久化，重启后恢复对话、图表与 Python 授权状态

## 功能

### 8 个数学工具

| 工具 | 能力 |
| --- | --- |
| `solve` | 方程、方程组、不等式；实数 / 复数 / 整数 / 正数解域 |
| `calculus` | 导数、不定积分、定积分、极限、级数展开、求和 |
| `simplify` | 化简、展开、因式分解、通分、部分分式、三角化简、约分 |
| `matrix` | 行列式、逆、秩、特征值、特征向量、线性方程组、乘法、转置、RREF |
| `stats` | 描述统计、线性回归、相关、概率分布、t 检验、卡方检验、正态性检验 |
| `plot` | 2D 显式函数、参数曲线、极坐标、隐函数、数据点 |
| `plot3d` | 3D 曲面 `z = f(x, y)` |
| `python` | 受限 Python 子进程，用于专用工具无法完成的长尾计算 |

### 绘图工作区

- 层级：会话 → 图 → 图层；右侧只有一块画布，图的历史入口在聊天里的图片卡片
- 点击聊天卡片切换右侧图；同一张图追加/修改后，卡片原地刷新
- 图层可添加、删除、显示 / 隐藏；参数由 Agent 或工具生成
- 画布只读：不能拖动或修改图元，只支持缩放、平移、3D 旋转等查看操作
- 显式函数默认标注零点、极值、交点：只画小圆点，悬停查看名称与坐标
- 2D 使用自适应采样和断点检测，`tan(x)`、`1/x` 不会被渐近线尖峰压扁
- 隐函数支持 `x^2 + y^2 = 1` 或 `x^2 + y^2 - 1` 写法，由 contourpy 提取等值线
- 导出 PNG（2 倍分辨率）或 SVG（仅 2D）；界面与画布统一浅色，保证打印效果

### Python 沙箱

- 首次调用弹出代码确认框，可勾选“本次会话不再询问”
- 独立子进程运行，20 秒超时，临时工作目录，输出长度限制
- 点击停止按钮会终止子进程
- 用户代码可以 `print()`，也可以给 `result` 变量赋值

## 环境要求

- Python 3.10+（推荐 3.12 / 3.13）
- Windows 10/11（当前主要在 Windows 上测试；Qt WebEngine 跨平台可用）
- 可访问智谱 BigModel API 的网络

## 安装

需要 [uv](https://docs.astral.sh/uv/)（仓库已附带 `uv.lock`）：

```powershell
uv sync
uv run python main.py
```

依赖包括 PySide6（含 WebEngine）、numpy、scipy、sympy、contourpy、requests、python-dotenv。

## 配置

在项目根目录创建 `.env`（可以参考 `.env.example`）：

```dotenv
BIGMODEL_BASE_URL=https://open.bigmodel.cn/api/paas/v4/
BIGMODEL_API_KEY=你的_API_Key
BIGMODEL_MODEL=GLM-4-Flash-250414
```

也可以启动后点击右上角「设置」：

- 修改 Base URL、API Key、模型
- 点击「测试连接」验证配置
- 保存后自动写回 `.env`

注意：

- `GLM-4-Flash-250414` 已确认支持结构化 `tool_calls`。其他模型（例如部分推理模型）可能只返回文本而不返回工具调用，不建议替换。
- `.env` 和 `api.txt` 含真实密钥，请勿提交到公开仓库或分享给他人。

## 启动

```powershell
python main.py
```

首次启动会自动创建 `data/` 目录。如果没有配置 API Key，会打开设置对话框。

## 使用

在左下角输入问题，`Enter` 发送，`Shift+Enter` 换行。示例：

- 解方程 `x^2 - 5*x + 6 = 0`，并画出对应抛物线
- 求 `sin(x)/x` 在 `x -> 0` 时的极限，并画图
- 计算矩阵 `[[1,2],[3,4]]` 的特征值与特征向量
- 对数据 `[12,15,18,22,25,30]` 做描述统计
- 画出 `z = sin(x)*cos(y)` 的 3D 曲面

助手回答会先给结论，再给关键步骤或推导，公式使用 LaTeX 渲染。工具调用以可折叠卡片显示，包含参数和结果摘要。

绘图区操作：

- 绘图结果会出现在聊天里的图片卡片；点击卡片切换到右侧画布
- 同一张图追加曲线时，卡片和画布一起更新；新的讲解图会生成新卡片
- 图层列表下方 `＋` 添加图层；选中后出现 `－`
- 画布只读：滚轮缩放、拖动平移，3D 图拖动旋转；悬停可看关键点坐标
- 顶部「导出」菜单选择 PNG / SVG（SVG 仅 2D）；另有重置视图、网格 / 图例 / 等比例

## 目录结构

```
main.py                 启动入口
pyproject.toml          uv 项目与依赖
requirements.txt        Python 依赖（兼容 pip）
.env / .env.example     API 配置
SPEC.md                 产品与实现规格
assets/                 chat.html、plot.html、plot.js、logo、KaTeX、Plotly
mathmap/
  app.py                QApplication、主题、图标
  config.py             .env 读写、数据目录、用户偏好
  llm.py                流式 OpenAI 兼容客户端
  agent.py              Agent 循环、系统提示、工具调度
  sandbox.py            Python 子进程管理
  sandbox_runner.py     子进程引导脚本
  sessions.py           多会话 JSON 存储
  plotspec.py           图 / 图层数据模型
  colors.py             CSS 颜色校验
  sampling.py           自适应采样、断点检测、稳健范围
  annotations.py        零点 / 极值 / 交点推导
  plot_data.py          PlotSpec → Plotly figure 适配层
  math_tools/           8 个工具的实现与注册表
  widgets/              主窗口、聊天、绘图、设置、确认框
data/                   运行时自动创建：sessions、thumbnails、exports、tmp、preferences.json
```

## 实现说明

- 所有计算通过工具完成，模型不负责心算；工具返回的 JSON 是事实来源。
- 工具调用最多 8 轮；每轮流式输出，可随时停止。
- 聊天区与 Agent 之间通过 Qt Signal 通信，网络与沙箱工作在线程中执行，界面保持响应。
- 绘图规格（`PlotSpec`）是可 JSON 序列化的数据，会话保存时只存参数，恢复时重新渲染。
- 表达式解析使用 sympy；2D 显式函数用自适应采样，断点处断开，隐函数用 contourpy 提取等值线。
- 零点/极值/交点由 sympy 与数值求根推导，作为独立散点叠加到图上，不写入模型。
- 画布是 QWebEngineView，Python 生成 Plotly figure 后经 QWebChannel 推送给前端；缩略图与导出由 Plotly `toImage` 完成。
- Python 沙箱使用 `python -I` 独立进程，不导入应用代码。

## 常见问题

**启动时报 Qt WebEngine 相关错误**

确认已安装完整 PySide6（包含 `PySide6-WebEngine`）。如果显卡驱动异常，可尝试设置：

```powershell
$env:QTWEBENGINE_CHROMIUM_FLAGS="--disable-gpu"
python main.py
```

**中文显示为方框**

系统需要安装中文字体（Windows 通常自带 Microsoft YaHei）。Plotly 画布使用 Microsoft YaHei / Segoe UI / Noto Sans CJK 作为回退字体。

**API 返回 401 / 403**

检查 API Key 是否有效、Base URL 是否为 `https://open.bigmodel.cn/api/paas/v4/`，以及账户是否有对应模型权限。

**工具调用不生效**

确认模型为 `GLM-4-Flash-250414`。部分模型不支持原生工具调用，只会输出普通文本。

**Python 工具被拒绝**

首次调用需要在确认框中点击「运行」。如果勾选“本次会话不再询问”，当前会话后续调用会自动允许；新建会话后会重新询问。

## 范围外

图片 OCR / 识题、文件上传、联网搜索、多 Agent 协作、exe 打包均不在当前版本范围内。

## 第三方资源

- [KaTeX](https://katex.org/) 0.16.11（MIT）
- [Plotly.js](https://plotly.com/javascript/) 2.35.2（MIT）
- [marked](https://marked.js.org/)（MIT）
- [DOMPurify](https://github.com/cure53/DOMPurify)（Apache-2.0 / MPL-2.0）
