"""学生组织面试的精选问题与确定性兜底选题。"""

from __future__ import annotations

STUDENT_ORG_BANK: list[dict] = [
    {"id": "org-self-intro", "category": "常见问题", "topic_id": "self_intro", "focus": "动机与个人特点", "priority": 3, "tags": [], "question": "请用一分钟介绍自己，并说清你最希望加入这个组织的原因。"},
    {"id": "org-motivation", "category": "常见问题", "topic_id": "motivation", "focus": "加入动机", "priority": 3, "tags": [], "question": "你为什么想加入我们组织？除了“想锻炼自己”，你具体期待参与什么工作？"},
    {"id": "org-department-choice", "category": "常见问题", "topic_id": "department_choice", "focus": "对部门的选择", "priority": 3, "tags": ["role"], "question": "为什么选择这个部门，而不是同一组织里的其他部门？"},
    {"id": "org-role-understanding", "category": "常见问题", "topic_id": "role_understanding", "focus": "岗位理解", "priority": 3, "tags": ["role"], "question": "你理解这个部门平时主要负责什么工作？请至少说出一项具体任务。"},
    {"id": "org-previous-experience", "category": "常见问题", "topic_id": "experience", "focus": "相关经历", "priority": 2, "tags": [], "question": "过去哪段经历最能说明你适合这个岗位？当时你具体做了什么？"},
    {"id": "org-time-commitment", "category": "常见问题", "topic_id": "time_commitment", "focus": "时间投入", "priority": 3, "tags": [], "question": "如果学习任务和部门临时任务冲突，你通常怎样协调？请结合真实经历回答。"},
    {"id": "org-strengths", "category": "常见问题", "topic_id": "strengths", "focus": "优点与证据", "priority": 2, "tags": [], "question": "你觉得自己最适合这个岗位的优点是什么？请用一个具体例子证明。"},
    {"id": "org-weakness", "category": "常见问题", "topic_id": "weakness", "focus": "不足与改进", "priority": 2, "tags": [], "question": "你目前最需要改进的一项能力是什么？你正在采取什么办法改进？"},
    {"id": "org-failure", "category": "常见问题", "topic_id": "failure", "focus": "面对失误", "priority": 2, "tags": [], "question": "讲一次你组织或合作中没有做好的经历，你后来怎样补救和复盘？"},
    {"id": "org-plan-after-join", "category": "常见问题", "topic_id": "after_join", "focus": "行动设想", "priority": 2, "tags": [], "question": "如果今天加入部门，前两周你准备先熟悉什么、承担什么任务？"},
    {"id": "org-publicity-writing", "category": "组织与部门", "topic_id": "publicity_writing", "focus": "宣传内容判断", "priority": 3, "tags": ["publicity", "role"], "question": "如果要为近期活动写一篇招新或活动推文，你会先确认哪些信息，怎样判断标题和内容是否吸引同学？"},
    {"id": "org-poster-review", "category": "组织与部门", "topic_id": "poster_review", "focus": "视觉与信息层级", "priority": 2, "tags": ["publicity", "role"], "question": "一张校园活动海报发布前，你会检查哪些信息？如果设计同学和你的意见不同，你怎么处理？"},
    {"id": "org-social-media", "category": "组织与部门", "topic_id": "social_media", "focus": "传播渠道", "priority": 2, "tags": ["publicity", "role"], "question": "面对阅读量不稳定，你会怎样选择合适的校园传播渠道并判断效果？"},
    {"id": "org-event-planning", "category": "组织与部门", "topic_id": "event_planning", "focus": "活动统筹", "priority": 3, "tags": ["activity", "role"], "question": "如果要策划一场面向全校的活动，你会先做哪三件事来保证方案能落地？"},
    {"id": "org-budget", "category": "组织与部门", "topic_id": "budget", "focus": "预算与取舍", "priority": 2, "tags": ["activity", "role"], "question": "活动预算被缩减一半时，你会保留哪些环节、删掉哪些环节，依据是什么？"},
    {"id": "org-academic-activity", "category": "组织与部门", "topic_id": "academic_activity", "focus": "学术活动设计", "priority": 2, "tags": ["academic", "role"], "question": "如果要组织一场学习经验分享会，你会怎样确定主题和分享人，避免变成空泛宣讲？"},
    {"id": "org-volunteer-service", "category": "组织与部门", "topic_id": "volunteer_service", "focus": "服务对象理解", "priority": 2, "tags": ["volunteer", "role"], "question": "参与志愿服务时，你认为怎样确认服务对象真正需要什么，而不是只完成自己的任务？"},
    {"id": "org-coordination", "category": "组织与部门", "topic_id": "coordination", "focus": "跨部门协作", "priority": 2, "tags": ["role"], "question": "如果宣传、场地和物资分别由不同同学负责，你会怎样同步进度并尽早发现问题？"},
    {"id": "org-scenario-last-minute", "category": "假设情境", "topic_id": "scenario_change", "focus": "突发调整", "priority": 3, "tags": [], "question": "活动开始前两小时场地突然不能使用，你会按什么顺序处理？"},
    {"id": "org-scenario-absent", "category": "假设情境", "topic_id": "scenario_absent", "focus": "任务补位", "priority": 3, "tags": [], "question": "和你搭档的同学临时请假，他负责的关键部分尚未完成，你会怎么接手和重新分工？"},
    {"id": "org-scenario-conflict", "category": "假设情境", "topic_id": "scenario_conflict", "focus": "分歧处理", "priority": 3, "tags": [], "question": "两位成员对活动方案意见相反，而且都坚持自己的做法，你作为参与者会怎样推动决定？"},
    {"id": "org-scenario-no-signup", "category": "假设情境", "topic_id": "scenario_no_signup", "focus": "冷启动方案", "priority": 3, "tags": ["publicity", "activity"], "question": "活动报名开始两天几乎无人报名，你会先排查什么，再采取哪些措施？"},
    {"id": "org-scenario-complaint", "category": "假设情境", "topic_id": "scenario_complaint", "focus": "公开反馈", "priority": 2, "tags": [], "question": "有人在校园平台公开质疑活动安排不公平，你暂时无法判断全部事实，会怎样回应和处理？"},
    {"id": "org-scenario-budget-cut", "category": "假设情境", "topic_id": "scenario_budget_cut", "focus": "资源受限", "priority": 2, "tags": ["activity"], "question": "原定赞助突然取消，但活动已经宣传出去，你会怎样调整方案并向参与者说明？"},
    {"id": "org-scenario-speaker", "category": "假设情境", "topic_id": "scenario_speaker", "focus": "应急沟通", "priority": 2, "tags": ["activity", "academic"], "question": "分享会开始前主讲人无法到场，现场已经有人入场，你会怎样安排接下来30分钟？"},
    {"id": "org-scenario-leader", "category": "假设情境", "topic_id": "scenario_leader", "focus": "责任边界", "priority": 2, "tags": [], "question": "你发现负责人确定的安排可能违反学校规定，但他要求你先照做，你会怎么处理？"},
    {"id": "org-scenario-mistake", "category": "假设情境", "topic_id": "scenario_mistake", "focus": "纠错透明", "priority": 2, "tags": ["publicity"], "question": "你发布的推文出现了错误时间和地点，已经有同学转发，你会怎样更正？"},
    {"id": "org-scenario-multitask", "category": "假设情境", "topic_id": "scenario_multitask", "focus": "优先级判断", "priority": 2, "tags": [], "question": "同一晚有三项任务同时催你，你怎样判断先做哪一项，并让其他人知道进度？"},
]

_CATEGORY_ORDER = {"常见问题": 0, "组织与部门": 1, "假设情境": 2}
_BACKGROUND_TAGS = {
    "宣传": "publicity",
    "推文": "publicity",
    "新媒体": "publicity",
    "海报": "publicity",
    "活动": "activity",
    "文体": "activity",
    "学术": "academic",
    "学习": "academic",
    "志愿": "volunteer",
    "服务": "volunteer",
}


def _asked_counts(record: dict) -> dict[str, int]:
    counts: dict[str, int] = {}
    for turn in record.get("rounds", []):
        topic = str(turn.get("question_topic_id") or "")
        if topic:
            counts[topic] = counts.get(topic, 0) + 1
    return counts


def student_org_candidates(record: dict, limit: int = 30) -> list[dict]:
    background = str(record.get("background") or "")
    preferred_tags = {
        tag
        for keyword, tag in _BACKGROUND_TAGS.items()
        if keyword in background
    }
    asked = _asked_counts(record)
    ranked = []
    for index, item in enumerate(STUDENT_ORG_BANK):
        count = asked.get(item["topic_id"], 0)
        if count >= 2:
            continue
        score = item["priority"] + (2 if preferred_tags.intersection(item["tags"]) else 0)
        ranked.append(
            (
                count,
                -score,
                _CATEGORY_ORDER[item["category"]],
                index,
                {**item, "asked_count": count},
            )
        )
    ranked.sort(key=lambda row: row[:4])
    return [row[-1] for row in ranked[: max(1, int(limit))]]


def select_student_org_target(record: dict) -> dict:
    candidates = student_org_candidates(record, limit=1)
    if candidates:
        return candidates[0]
    return {
        "id": "org-general-reflection",
        "category": "常见问题",
        "topic_id": "reflection",
        "focus": "复盘能力",
        "priority": 1,
        "tags": [],
        "question": "如果重来一次，你会改变刚才那段经历中的哪一步？为什么？",
        "asked_count": 0,
    }


def safe_bank_question(target: dict) -> tuple[str, str]:
    return str(target.get("question") or "请换一个相关经历，说明你的判断依据。"), ""
