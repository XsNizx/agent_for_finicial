import streamlit as st
from textwrap import dedent
from agno.agent import Agent
import re
from agno.run.agent import RunOutput
from agno.models.openai import OpenAIChat
from agno.tools.serpapi import SerpApiTools
from icalendar import Calendar, Event
from datetime import datetime, timedelta

DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEEPSEEK_MODEL = "deepseek-v4-pro"

DEEPSEEK_EXTRA_BODY = {"thinking": {"type": "disabled"}}
DEEPSEEK_ROLE_MAP = {
    "system": "system",
    "user": "user",
    "assistant": "assistant",
    "tool": "tool",
    "model": "assistant",
}

def generate_ics_content(plan_text: str, start_date: datetime = None) -> bytes:
    """
    根据旅行计划文本生成 ICS 日历文件。

    参数:
        plan_text: AI 生成的旅行计划文本。
        start_date: 行程开始日期；如果不传入，则默认从今天开始。

    返回:
        bytes: 可直接用于下载的 ICS 日历文件二进制内容。
    """
    # 创建一个标准 iCalendar 日历对象；后续每一天的行程都会作为 Event 加入其中。
    cal = Calendar()
    cal.add('prodid', '-//AI Travel Planner//github.com//')
    cal.add('version', '2.0')

    # 如果调用方没有指定行程开始日期，就以当前日期作为第 1 天。
    if start_date is None:
        start_date = datetime.today()

    # 尝试按“第 N 天”或“Day N”拆分行程。
    # 中文提示词会让模型倾向输出“第1天”，但保留英文格式兼容旧的输出结果。
    day_pattern = re.compile(
        r'(?:第\s*(\d+)\s*天|Day\s+(\d+))[:：\s]+(.*?)(?=(?:第\s*\d+\s*天|Day\s+\d+)|$)',
        re.DOTALL | re.IGNORECASE,
    )
    days = day_pattern.findall(plan_text)

    if not days:
        # 如果没有识别到逐日结构，就把整段行程作为一个全天事件写入日历，
        # 这样用户仍然可以下载完整计划，而不会因为格式不匹配导致空文件。
        event = Event()
        event.add('summary', "旅行行程")
        event.add('description', plan_text)
        event.add('dtstart', start_date.date())
        event.add('dtend', start_date.date())
        event.add("dtstamp", datetime.now())
        cal.add_component(event)
    else:
        # 将每一天的文本内容转换为一个全天日历事件。
        # 这里没有解析具体小时，是为了兼容不同模型输出风格，并减少误拆分风险。
        for chinese_day_num, english_day_num, day_content in days:
            day_num = int(chinese_day_num or english_day_num)
            current_date = start_date + timedelta(days=day_num - 1)

            # 为当前日期创建一个事件，事件描述中保留当天完整行程。
            event = Event()
            event.add('summary', f"第 {day_num} 天行程")
            event.add('description', day_content.strip())

            # 只写日期、不写具体时间，表示全天事件。
            event.add('dtstart', current_date.date())
            event.add('dtend', current_date.date())
            event.add("dtstamp", datetime.now())
            cal.add_component(event)

    # icalendar 库会把日历对象序列化为符合 ICS 规范的字节串。
    return cal.to_ical()



st.title("一个帮你做旅行计划的 agent 助手 👋")
# todo
st.caption("使用 DeepSeek 和 Serp 自动检索目的地信息，并生成个性化旅行行程")

if 'itinerary' not in st.session_state:
    st.session_state.itinerary = None

deepseek_api_key = st.text_input("请输入 DeepSeek API Key", type="password")

serp_api_key = st.text_input("请输入用于搜索功能的 SerpAPI Key", type="password")

if deepseek_api_key and serp_api_key:
    researcher = Agent(
        name="资料检索员",
        role="根据用户偏好搜索旅行目的地、活动安排、住宿建议和相关实用信息",
        model=OpenAIChat(
            id=DEEPSEEK_MODEL,
            api_key=deepseek_api_key,
            base_url=DEEPSEEK_BASE_URL,
            role_map=DEEPSEEK_ROLE_MAP,
            extra_body=DEEPSEEK_EXTRA_BODY,
        ),
        description=dedent(
            """\
        你是一名世界级旅行资料研究员。用户会提供旅行目的地和计划旅行天数。
        你的任务是先生成适合搜索的关键词，用于查找当地景点、活动、交通、住宿、美食和注意事项。
        随后你需要逐项联网搜索、分析搜索结果，并返回最符合用户需求的 10 条高质量资料。
        """
        ),
        instructions=[
            "根据用户给出的旅行目的地和旅行天数，先生成 3 个与目的地、天数和旅行体验相关的搜索关键词。",
            "对每个搜索关键词调用 `search_google`，并认真分析搜索结果。",
            "综合所有搜索结果，筛选出最符合用户旅行偏好的 10 条相关资料。",
            "请重视资料质量，优先选择可信、具体、信息较新的来源。",
            "输出请使用中文，必要的英文地名或机构名可以保留原文。",
        ],
        tools=[SerpApiTools(api_key=serp_api_key)],
        add_datetime_to_context=True,
    )

    planner = Agent(
        name="行程规划师",
        role="根据用户偏好和检索资料生成旅行行程草案",
        model=OpenAIChat(
            id=DEEPSEEK_MODEL,
            api_key=deepseek_api_key,
            base_url=DEEPSEEK_BASE_URL,
            role_map=DEEPSEEK_ROLE_MAP,
            extra_body=DEEPSEEK_EXTRA_BODY,
        ),
        description=dedent(
            """\
        你是一名资深旅行规划师。用户会提供旅行目的地、计划旅行天数，以及资料检索员整理出的搜索结果。
        你的目标是生成一份结构清晰、内容具体、符合用户需求与偏好的中文旅行行程草案。
        """
        ),
        instructions=[
            "根据旅行目的地、旅行天数和检索结果，生成包含每日活动、住宿建议、交通提示和必要注意事项的行程草案。",
            "请按“第1天：...”这样的格式组织行程，便于后续导出日历文件。",
            "确保行程结构清晰、信息充分、表达自然，并兼顾节奏、距离、体力消耗和体验多样性。",
            "在可能的情况下引用或说明事实来源，不要编造景点信息、营业情况或交通信息。",
            "注意整体质量，重点关注清晰度、连贯性、可执行性和用户实际体验。",
            "不得抄袭原文；需要使用来源信息时，请用自己的话概括，并保留必要归因。",
            "输出请使用中文，必要的英文地名、酒店名或官方机构名可以保留原文。",
        ],
        add_datetime_to_context=True,
    )

    destination = st.text_input("你想去哪里旅行？")
    num_days = st.number_input("你计划旅行多少天？", min_value=1, max_value=30, value=7)
    # 让用户手动选择行程开始日期；如果不选择，默认使用今天。
    # st.date_input 返回的是 date 对象，后面导出 ICS 时会转换成 datetime。
    selected_start_date = st.date_input("请选择行程开始日期", value=datetime.today().date())

    col1, col2 = st.columns(2)

    with col1:
        if st.button("生成旅行行程"):
            with st.spinner("正在检索目的地资料..."):
                research_results: RunOutput = researcher.run(
                    f"请调研 {destination} 的 {num_days} 天旅行方案，重点关注景点、活动、住宿、交通、美食和注意事项。",
                    stream=False,
                )

                # 在页面上提示用户检索已完成，接下来会进入行程生成阶段。
                st.write("资料检索已完成")

            with st.spinner("正在生成你的个性化行程..."):
                # 第二步：把检索结果交给规划 Agent，由它整合资料并生成可执行的中文行程。
                prompt = f"""
                目的地：{destination}
                旅行天数：{num_days} 天
                行程开始日期：{selected_start_date}
                检索结果：{research_results.content}

                请基于以上资料生成一份详细的中文旅行行程。
                请按“第1天：主题”这样的格式组织每天内容，并尽量包含：
                1. 上午、下午、晚上建议安排；
                2. 交通或路线提示；
                3. 餐饮、住宿或区域选择建议；
                4. 重要注意事项；
                5. 资料来源或依据说明。
                """
                response: RunOutput = planner.run(prompt, stream=False)

                # 保存生成结果，避免用户点击下载按钮时行程内容丢失。
                st.session_state.itinerary = response.content
                st.write(response.content)

    with col2:
        if st.session_state.itinerary:
            # 将行程文本转换成 ICS 文件内容，方便导入系统日历、Google Calendar 等工具。
            # generate_ics_content 需要 datetime，所以这里把用户选择的 date 转成当天 00:00 的 datetime。
            itinerary_start_datetime = datetime.combine(selected_start_date, datetime.min.time())
            ics_content = generate_ics_content(
                st.session_state.itinerary,
                start_date=itinerary_start_datetime,
            )

            # 提供下载按钮；浏览器会把 data 中的字节内容保存为 .ics 文件。
            st.download_button(
                label="下载日历格式行程（.ics）",
                data=ics_content,
                file_name="travel_itinerary.ics",
                mime="text/calendar"
            )
