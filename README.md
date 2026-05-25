# agent_for_finicial
a try of agent application

## Agno 中的 Agent 类学习笔记

项目中这一句代码：

```python
from agno.agent import Agent
```

导入的是 Agno 框架中的核心智能体类。你找到的源码位置是：

```text
D:\Programs\Conda\envs\trans\Lib\site-packages\agno\agent\agent.py
```

### 1. Agent 是干嘛的？

`Agent` 可以理解为一个“智能体编排器”。它本身不是大模型，而是把大模型、提示词、工具、记忆、知识库、会话状态、输出格式等能力组织在一起。

在你的旅行规划项目中，`Agent` 主要负责：

- 接收用户输入的问题或任务。
- 把 `description`、`instructions`、当前时间、用户输入等内容组织成模型上下文。
- 调用你配置的模型，例如 `OpenAIChat(...)` 形式接入的 DeepSeek。
- 必要时调用工具，例如联网搜索工具。
- 返回一个 `RunOutput` 对象，其中 `response.content` 就是模型生成的文本结果。

可以把它想象成：

```text
用户输入
  -> Agent 整理任务、规则、工具、上下文
  -> 调用大模型
  -> 需要时调用工具
  -> 返回 RunOutput
```

### 2. Agent 不是模型本身

这一点很重要。

在代码中：

```python
researcher = Agent(
    name="资料检索员",
    role="根据用户偏好搜索旅行目的地、活动安排、住宿建议和相关实用信息",
    model=OpenAIChat(...),
    description=...,
    instructions=[...],
)
```

其中：

- `Agent(...)`：负责“怎么完成任务”的整体组织。
- `OpenAIChat(...)`：负责真正向大模型 API 发请求。
- `description`：告诉模型这个智能体是什么角色。
- `instructions`：告诉模型执行任务时要遵守哪些规则。
- `tools`：告诉 Agent 可以调用哪些外部工具。

所以 `Agent` 更像一个“工作流控制器”，而 `model` 才是实际的语言模型接口。

### 3. Agent 类的整体结构

源码中 `Agent` 的定义大致是：

```python
@dataclass(init=False)
class Agent:
    ...
```

这里有两个关键信息：

- `@dataclass(init=False)`：说明它借用了 dataclass 的字段声明方式，但没有使用 dataclass 自动生成的 `__init__`。
- `class Agent` 内部手写了一个非常长的 `__init__`，用于接收大量配置参数。

也就是说，源码前半部分大量类似下面的内容：

```python
model: Optional[Model] = None
name: Optional[str] = None
session_id: Optional[str] = None
tools: Optional[...] = None
instructions: Optional[...] = None
```

这些是 Agent 支持的配置项。真正把参数保存到对象里的是后面的 `__init__` 方法。

### 4. 最常用的初始化参数

对当前项目来说，最重要的是下面这些参数。

#### model

```python
model=OpenAIChat(...)
```

`model` 指定 Agent 使用哪个大模型。你的项目里用的是 Agno 的 `OpenAIChat` 接口，并通过：

```python
base_url="https://api.deepseek.com"
```

把请求转到 DeepSeek API。

#### name

```python
name="资料检索员"
```

`name` 是这个 Agent 的名字，方便区分不同智能体。比如一个叫“资料检索员”，另一个可以叫“行程规划师”。

#### role

```python
role="根据用户偏好搜索旅行目的地..."
```

`role` 描述 Agent 在任务中的职责。它通常会影响模型对自己身份和任务边界的理解。

#### description

```python
description=dedent("""\
你是一名世界级旅行资料研究员...
""")
```

`description` 是更完整的角色设定。它通常会被加入系统提示词，让模型知道“你是谁、你的目标是什么”。

#### instructions

```python
instructions=[
    "先生成 3 个搜索关键词。",
    "对每个关键词调用 search_google。",
    "输出请使用中文。",
]
```

`instructions` 是具体执行规则。相比 `description`，它更像任务清单或行为约束。

#### tools

```python
tools=[SerpApiTools(api_key=serp_api_key)]
```

`tools` 是 Agent 可以调用的外部工具。比如搜索网页、查数据库、读文件、调用 API 等。

如果 Agent 没有工具，它就只能依靠模型已有知识和你传入的上下文回答。

#### add_datetime_to_context

```python
add_datetime_to_context=True
```

这个参数会把当前日期时间加入上下文。对旅行、新闻、金融这类强依赖时间的信息很有用。

### 5. __init__ 方法做了什么？

源码里的 `__init__` 很长，但核心逻辑可以概括为几步：

1. 接收所有配置参数。
2. 把这些参数保存成 `self.xxx`。
3. 对部分参数做兼容处理或默认值处理。
4. 初始化工具列表、模型、记忆、知识库、会话等内部状态。
5. 最后调用 `_init.get_models(self)` 处理模型相关配置。

例如源码中会做类似这样的事情：

```python
self.model = model
self.name = name
self.session_id = session_id
self.session_state = session_state
self.tools = list(tools)
self.instructions = instructions
self.add_datetime_to_context = add_datetime_to_context
```

这说明 `Agent(...)` 初始化时并不会立刻执行任务，它只是先把“这个智能体应该如何工作”配置好。

### 6. Agent 的 run 方法

你的项目里最关键的调用是：

```python
research_results = researcher.run(
    f"请调研 {destination} 的 {num_days} 天旅行方案",
    stream=False,
)
```

`run()` 的作用是：让 Agent 真正执行一次任务。

源码中 `run()` 支持很多参数，例如：

- `input`：本次输入，可以是字符串、消息列表、字典、Pydantic 对象等。
- `stream`：是否流式输出。
- `user_id`：用户 ID。
- `session_id`：会话 ID。
- `session_state`：本次运行携带的状态。
- `audio`、`images`、`videos`、`files`：多模态输入。
- `knowledge_filters`：知识库检索过滤条件。
- `output_schema`：结构化输出格式。
- `debug_mode`：是否开启调试模式。

不过源码里的 `run()` 本身并不直接写完整执行逻辑，而是委托给：

```python
return _run.run_dispatch(...)
```

这说明 Agno 把复杂运行逻辑拆到了 `agno.agent._run` 模块里。`Agent.run()` 更像一个统一入口。

### 7. run 方法返回什么？

当你写：

```python
response = planner.run(prompt, stream=False)
```

返回的是一个 `RunOutput` 对象。

所以你后面通常会写：

```python
st.session_state.itinerary = response.content
```

这里的：

- `response`：完整运行结果对象。
- `response.content`：模型最终生成的主要文本内容。

如果开启流式输出：

```python
agent.run("你好", stream=True)
```

返回的就不再是单个 `RunOutput`，而可能是一个迭代器，用来逐步产生输出事件或内容片段。

### 8. get_system_message 方法

源码里还有一个重要方法：

```python
def get_system_message(...):
    return _messages.get_system_message(...)
```

它的作用是构造系统消息。系统消息通常包含：

- Agent 的角色描述。
- `description`。
- `instructions`。
- 当前时间。
- 工具说明。
- 记忆或历史上下文。
- 知识库检索结果。

也就是说，你传给 `Agent` 的很多配置，最终都会被整理进系统消息或上下文里，再发给模型。

### 9. tools 工具机制

`Agent` 支持工具调用。工具可以来自：

- `Toolkit`，例如 `SerpApiTools`。
- 普通 Python 函数。
- Agno 的 `Function` 对象。
- 字典形式的工具定义。

源码中有：

```python
def add_tool(...)
def set_tools(...)
def get_tools(...)
```

这些方法说明工具可以在初始化时传入，也可以在之后动态添加或替换。

在旅行规划项目里，如果使用：

```python
tools=[SerpApiTools(api_key=serp_api_key)]
```

Agent 就可以在模型需要搜索时调用 SerpAPI 搜索工具。

### 10. session_state：Agno Agent 的状态

注意这里有两个容易混淆的 `session_state`：

```python
st.session_state
```

这是 Streamlit 的页面会话状态，用来保存网页交互中的变量。

```python
Agent(session_state=...)
```

这是 Agno Agent 自己的会话状态，用来给 Agent 运行过程携带状态信息。

两者不是同一个对象，只是名字相似。

在你的代码中：

```python
st.session_state.itinerary = response.content
```

这是把模型生成的行程保存到 Streamlit 页面状态中，方便用户后续下载。

而如果你写：

```python
agent = Agent(
    session_state={"city": "北京"},
    add_session_state_to_context=True,
)
```

这是把 `city` 这样的状态传给 Agent，并允许它进入模型上下文。

### 11. 记忆、知识库和历史上下文

`Agent` 源码里还有很多高级能力参数，例如：

- `memory_manager`：管理用户记忆。
- `enable_agentic_memory`：启用智能体记忆能力。
- `update_memory_on_run`：每次运行后更新记忆。
- `knowledge`：接入知识库。
- `add_knowledge_to_context`：把知识库内容加入上下文。
- `add_history_to_context`：把历史对话加入上下文。
- `num_history_runs`：加入最近多少轮历史。
- `db`：持久化存储会话、记忆或运行结果。

这些参数说明 `Agent` 不只是一次性调用模型，它也可以变成一个有记忆、有知识库、有会话历史的长期智能体。

你的当前项目暂时没有重点使用这些能力，所以先理解概念即可。

### 12. 同步和异步方法

源码中可以看到很多方法都有同步和异步两个版本：

```python
run(...)
arun(...)

get_system_message(...)
aget_system_message(...)

get_session(...)
aget_session(...)
```

通常规律是：

- 不带 `a` 的方法是同步方法。
- 带 `a` 的方法是异步方法，适合在 `async/await` 程序中使用。

在 Streamlit 项目中，一般直接用同步的：

```python
agent.run(...)
```

就足够了。

### 13. 当前项目中的 Agent 执行流程

以旅行规划项目为例，可以拆成两类 Agent。

第一个是资料检索 Agent：

```python
researcher = Agent(
    name="资料检索员",
    role="搜索旅行资料",
    model=OpenAIChat(...),
    description=...,
    instructions=...,
    tools=[SerpApiTools(...)]
)
```

它负责搜索目的地相关资料。

第二个是行程规划 Agent：

```python
planner = Agent(
    name="行程规划师",
    role="生成旅行行程",
    model=OpenAIChat(...),
    description=...,
    instructions=...
)
```

它负责根据搜索结果生成最终行程。

整体流程是：

```text
用户输入目的地和天数
  -> researcher.run(...) 搜索资料
  -> 得到 research_results.content
  -> planner.run(...) 生成行程
  -> 得到 response.content
  -> 保存到 st.session_state.itinerary
  -> 页面展示并允许下载
```

### 14. 一句话总结

`Agent` 是 Agno 框架中负责“组织大模型完成任务”的核心类。它把模型、提示词、工具、知识库、记忆和会话包装成一个可运行的智能体；调用 `Agent.run(...)` 时，才会真正执行一次任务并返回 `RunOutput`。

## Streamlit 常用元素学习笔记

Streamlit 中的“元素”可以理解为页面组件：它们负责显示内容、收集输入、组织布局、展示状态和处理文件。下面按用途整理常见元素及其作用。

### 1. 文本展示元素

文本展示元素用于在页面上显示标题、说明文字、普通文本、代码或公式。

- `st.title()`：显示页面主标题。
- `st.header()`：显示一级分区标题。
- `st.subheader()`：显示二级标题。
- `st.caption()`：显示小号说明文字。
- `st.write()`：最通用的输出函数，可以显示文本、变量、表格、图表等内容。
- `st.markdown()`：显示 Markdown 格式文本。
- `st.code()`：显示代码块。
- `st.latex()`：显示 LaTeX 数学公式。

示例：

```python
st.title("AI 旅行规划助手")
st.caption("根据目的地自动生成旅行计划")
st.write("欢迎使用！")
```

### 2. 用户输入元素

用户输入元素用于让用户在页面上输入参数、选择选项或触发操作。

- `st.text_input()`：单行文本输入，例如 API Key、用户名、目的地。
- `st.text_area()`：多行文本输入，例如长段需求描述。
- `st.number_input()`：数字输入，例如旅行天数、预算、数量。
- `st.slider()`：滑块输入，适合选择分数、比例或范围。
- `st.selectbox()`：下拉框，只能选择一个选项。
- `st.multiselect()`：多选下拉框，可以选择多个选项。
- `st.radio()`：单选按钮，适合少量互斥选项。
- `st.checkbox()`：复选框，适合开关类设置。
- `st.button()`：按钮，点击后触发对应逻辑。
- `st.file_uploader()`：文件上传组件。

示例：

```python
destination = st.text_input("你想去哪里？")
days = st.number_input("旅行天数", min_value=1, max_value=30, value=7)

if st.button("生成行程"):
    st.write(f"正在为你规划 {destination} 的 {days} 天行程")
```

### 3. 数据展示元素

数据展示元素用于展示表格、指标和结构化数据。

- `st.dataframe()`：显示交互式表格，可以滚动、排序。
- `st.table()`：显示静态表格。
- `st.metric()`：显示关键指标，例如收益率、价格、准确率。
- `st.json()`：格式化展示 JSON 数据。

示例：

```python
st.metric("预计预算", "5000 元", "+8%")
st.dataframe(df)
```

### 4. 图表展示元素

图表展示元素用于可视化数据。

- `st.line_chart()`：显示折线图。
- `st.bar_chart()`：显示柱状图。
- `st.area_chart()`：显示面积图。
- `st.pyplot()`：显示 Matplotlib 图表。
- `st.plotly_chart()`：显示 Plotly 图表。
- `st.altair_chart()`：显示 Altair 图表。

示例：

```python
st.line_chart(data)
```

### 5. 布局元素

布局元素用于组织页面结构，让界面更清晰。

- `st.sidebar`：侧边栏，常用于放参数设置。
- `st.columns()`：多列布局。
- `st.tabs()`：标签页布局。
- `st.expander()`：可展开或收起的内容区域。
- `st.container()`：容器，用于组织一组元素。
- `st.divider()`：分割线。

示例：

```python
col1, col2 = st.columns(2)

with col1:
    st.button("生成")

with col2:
    st.button("下载")
```

### 6. 状态与反馈元素

状态与反馈元素用于告诉用户当前程序正在做什么，或者操作是否成功。

- `st.spinner()`：显示加载中的提示。
- `st.success()`：显示成功提示。
- `st.info()`：显示普通提示。
- `st.warning()`：显示警告提示。
- `st.error()`：显示错误提示。
- `st.progress()`：显示进度条。
- `st.toast()`：显示短暂弹窗提示。

示例：

```python
with st.spinner("正在生成中..."):
    result = run_model()

st.success("生成完成！")
```

### 7. 文件与媒体元素

文件与媒体元素用于上传、下载或展示图片、音频、视频等内容。

- `st.image()`：显示图片。
- `st.audio()`：播放音频。
- `st.video()`：播放视频。
- `st.download_button()`：提供文件下载按钮。
- `st.file_uploader()`：提供文件上传入口。

示例：

```python
st.image("map.png")
st.download_button("下载行程", data=content, file_name="plan.txt")
```

### 8. 会话状态

Streamlit 的脚本在每次交互时都会从头运行。如果需要保存上一次生成的结果，就要使用 `st.session_state`。

- `st.session_state`：保存页面交互过程中的变量，例如生成结果、登录状态、历史记录等。

示例：

```python
if "itinerary" not in st.session_state:
    st.session_state.itinerary = None

if st.button("生成"):
    st.session_state.itinerary = "这里是生成的行程"

if st.session_state.itinerary:
    st.write(st.session_state.itinerary)
```

### 9. 当前旅行规划项目中用到的元素

在当前旅行规划项目中，已经用到了这些 Streamlit 元素：

- `st.title()`：显示应用标题。
- `st.caption()`：显示应用简介。
- `st.text_input()`：输入 DeepSeek API Key、SerpAPI Key 和目的地。
- `st.number_input()`：输入旅行天数。
- `st.columns()`：把页面分成左右两列。
- `st.button()`：点击后生成旅行行程。
- `st.spinner()`：显示检索和生成过程中的加载提示。
- `st.write()`：展示检索完成提示和生成结果。
- `st.download_button()`：下载 `.ics` 日历文件。
- `st.session_state`：保存已经生成的旅行行程，避免页面刷新后丢失。
