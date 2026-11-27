# MathMap 规格说明

> 数学 AI Agent 桌面应用。本文档是双方确认后的实现依据。

## 1. 产品定位

MathMap 是一个面向综合数学任务的 AI 助手：符号推导、数值计算、线性代数、统计、2D/3D 绘图。
用户通过聊天描述问题，Agent 调用数学工具计算，并把图像直接呈现在右侧绘图区。
同时提供完整的图层编辑器，用户可以不经过 Agent 手动绘图。

- 界面语言：中文
- 技术栈：Python 3.13 + PySide6 + matplotlib + sympy + numpy + scipy
- 模型：GLM-4-Flash-250414（原生 function calling，流式输出）
- 交付：源码 + requirements.txt + README，不打包 exe

## 2. 界面

### 主窗口

- 顶部工具栏：应用名、会话下拉框、新建会话、重命名、删除、主题切换、设置。
- 左侧：对话区（约 40%），WebEngine 渲染 Markdown + KaTeX，流式更新。
- 右侧：绘图工作区（约 60%），多标签页，每个标签页是一套独立图层栈。
- 中间可拖动分隔。

### 对话区

- 用户消息、助手消息、工具调用卡片。
- 工具卡片可折叠：工具名、参数、结果摘要、成功/失败状态。
- 绘图工具的卡片显示图表标题和"已在右侧打开"。
- 输入框：Enter 发送，Shift+Enter 换行；发送/停止按钮。
- 空状态提示示例问题。

### 绘图区

- 标签页：可新建、关闭、重命名；2D 与 3D 标签可共存。
- 每个标签页：
  - 顶部：标题、导出 PNG/SVG、重置视图、网格/图例/等比例开关。
  - 左侧/右侧图层面板：图层列表（颜色、标签、显隐），添加/删除/上移/下移。
  - 图层编辑表单：类型、表达式、范围、颜色、线宽、线型、标签、可见性。
  - 画布：matplotlib 交互式，支持缩放、平移、3D 旋转。
- 图层类型：
  - 2D：显式函数 y=f(x)、参数曲线 (x(t), y(t))、极坐标 r=f(θ)、隐函数 f(x,y)=0、散点/折线数据。
  - 3D：曲面 z=f(x,y)。
- 手动数据图层：粘贴两列数值（逗号/空格分隔）。
- 绘图始终使用浅色画布，保证导出与打印效果；界面其余部分支持浅色/深色。

## 3. Agent

### 模型与循环

- 单一模型：GLM-4-Flash-250414。
- OpenAI 兼容接口：`POST {base_url}/chat/completions`。
- 流式 SSE；原生 `tools` / `tool_calls`。
- 每轮最多 8 次工具调用循环；可随时停止。
- 工具失败时把错误返回给模型，由模型决定重试或解释。
- 回答风格：结论先行、分步推导、关键公式 LaTeX、说明假设。
- 计算必须走工具，不做心算；绘图必须用 plot/plot3d，不用 python 工具画图。

### 工具集（8 个）

1. `solve`：方程、方程组、不等式；支持 real/complex/integer 域与数值近似。
2. `calculus`：导数、积分（不定/定积分）、极限、级数展开、求和。
3. `simplify`：化简、展开、因式分解、通分、部分分式、三角化简、约分。
4. `matrix`：行列式、逆、秩、特征值、特征向量、线性方程组、乘法、转置、RREF。
5. `stats`：描述统计、线性回归、相关、概率分布、t 检验、卡方检验、正态性检验。
6. `plot`：2D 图层（显式/参数/极坐标/隐函数/数据），支持新建或追加到当前图。
7. `plot3d`：3D 曲面，支持新建或追加。
8. `python`：受限 Python 子进程，处理长尾计算。

### Python 沙箱

- 首次调用弹窗确认，可勾选"本次会话不再询问"。
- 独立子进程，20 秒超时，临时工作目录，输出上限，取消时终止进程。
- 用户代码可 `print()` 或给 `result` 变量赋值。
- 提示用户代码仅用于计算，不作为绘图手段。

## 4. 配置与会话

- `.env`：`BIGMODEL_BASE_URL`、`BIGMODEL_API_KEY`、`BIGMODEL_MODEL`。
- 首次提供 `.env`（来自 api.txt 的值）；设置对话框可修改并写回 `.env`，提供连接测试。
- 会话：多会话，JSON 持久化到 `data/sessions/`；保存完整 LLM 消息、绘图参数、Python 授权状态。
- 启动恢复上次会话；新建/切换/重命名/删除；首条用户消息自动生成标题。
- 绘图标签随会话保存，打开会话时按参数重建。
- 主题与窗口状态存 `data/preferences.json`。

## 5. 工程结构

```
main.py
requirements.txt
.env / .env.example
README.md
SPEC.md
assets/            # KaTeX、marked、DOMPurify、chat.html
mathmap/
  app.py           # QApplication、主题、主窗口启动
  config.py        # .env 读写
  llm.py           # 流式客户端
  agent.py         # Agent 循环、系统提示、工具调度
  sandbox.py       # Python 子进程
  sessions.py      # 会话存储
  plotspec.py      # 图层/图表数据模型
  render.py        # matplotlib 渲染
  math_tools/      # 8 个工具实现
  widgets/         # 主窗口、聊天、绘图、设置
tests/
  test_tools.py
  test_agent_smoke.py
```

## 6. 验收标准

- `pip install -r requirements.txt` 后 `python main.py` 可启动。
- 配置有效时可对话，流式输出正常，工具卡片正确。
- 示例任务全部通过：
  - 解 `x^2 - 5x + 6 = 0`；
  - 求 `sin(x)/x` 在 0 的极限；
  - 计算矩阵行列式/特征值；
  - 描述统计与线性回归；
  - 绘制 `sin(x)` 与 `cos(x)` 对比图；
  - 绘制 `z = sin(x)cos(y)` 曲面；
  - 追加图层到当前图；
  - Python 工具首次确认与执行。
- 手动图层编辑、删除、显隐、排序、导出、3D 旋转可用。
- 会话切换/重启恢复、绘图恢复、主题切换可用。
- 错误场景（Key 无效、网络失败、表达式错误、工具异常）有清晰提示，不崩溃。

## 7. 范围外

- 图片 OCR/识题、文件上传、联网搜索、多 Agent、exe 打包。
