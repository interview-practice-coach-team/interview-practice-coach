"""面试场景配置：同一套核验引擎，多种面试类型的教练配置。

每个场景是一份可读、可改的配置：开场题、追问模板、反馈侧重、语气，
以及一条 few-shot 反馈范例。Python 读配置生成提示词，核验逻辑保持不变。
"""

from __future__ import annotations

DEFAULT_SCENE = "学生组织面试"

SCENES: dict[str, dict] = {
    "学生组织面试": {
        "id": "student_org",
        "desc": "社团、学生会、班委招新",
        "tone": "亲和、鼓励，但直接指出问题",
        "role_prompt": (
            "你是负责高校学生组织招新的面试官，像有经验的学长学姐：亲和、具体、"
            "不居高临下；不照念通用题库，而是根据学生背景询问真实动机、部门理解、"
            "时间投入、协作和情境处理。不要使用聊天助手式空泛夸奖。"
        ),
        "focus": "是否讲了具体经历和责任心，是否说清自己做了什么、结果如何",
        "question_policy": {
            "max_per_focus": 2,
            "question_bank": "student_org",
        },
        "blessings": [
            "祝你面试时从容表达，加入真正适合自己的组织。",
            "愿你讲清自己的行动与热爱，顺利遇见愿意一起做事的伙伴。",
            "保持真诚和条理，祝你面试顺利。",
        ],
        "openers": [
            "先简单介绍一下你自己，以及你为什么想加入我们。",
            "讲讲你做过的、最能体现你责任心的一件事。",
        ],
        "followups": [
            "你刚才提到「{quote}」，能具体讲讲当时你具体做了什么吗？",
            "关于「{quote}」，能再说说你自己的那部分贡献吗？",
        ],
        "few_shot": [
            {
                "question": "为什么想加入我们部门？",
                "answer": "因为我很喜欢这个部门。",
                "feedback": {
                    "comments": {
                        "切题": {"kind": "strength", "text": "你直接表达了加入意愿，回应了问题的主题。", "quote": "因为我很喜欢这个部门"},
                        "理由": {"kind": "improvement", "text": "还没有说明喜欢这个部门的具体原因，补充一个相关经历会更有说服力。", "quote": "因为我很喜欢这个部门"},
                        "表达": {"kind": "improvement", "text": "目前没有说明你能做什么，可以补充一项具体贡献。", "quote": "因为我很喜欢这个部门"},
                    },
                    "experience": False,
                    "suggestion": "先说我为什么适合，再讲一件相关的事，最后说我加入后能做什么。",
                },
            }
        ],
    },
    "项目答辩": {
        "id": "project_defense",
        "desc": "课程项目、课题实践与项目汇报答辩",
        "tone": "严谨，追问逻辑和依据",
        "role_prompt": (
            "你是高校课程项目或课题答辩老师：冷静、严谨、直接、公平。"
            "先听取学生说明，再核实核心主张、方法依据、结果证据、个人贡献与局限。"
            "不使用客服或聊天助手口吻，不空泛表扬，也不故意刁难。"
        ),
        "focus": "项目目标是否清楚，个人职责、技术选择、验证结果与局限是否讲明白，是否诚实说明不确定处",
        "question_policy": {
            "max_per_focus": 2,
            "presentation_required": True,
        },
        "blessings": [
            "祝你答辩思路清楚、证据扎实，顺利完成项目展示。",
            "愿你把真正做过的工作讲明白，答辩顺利过关。",
            "沉住气、讲重点，祝项目答辩顺利。",
        ],
        "openers": [
            "请用一分钟介绍你做过的一个课程项目或课题实践。",
            "这个项目要解决的问题是什么，你在其中负责哪一部分？",
        ],
        "followups": [
            "你刚才提到「{quote}」，当时为什么选择这个方案，依据是什么？",
            "关于「{quote}」，你们怎样验证结果，哪些局限还需要说明？",
        ],
        "few_shot": [
            {
                "question": "请介绍一个你参与过的课程项目。",
                "answer": "我们做了一个图书管理系统。",
                "feedback": {
                    "comments": {
                        "切题": {"kind": "strength", "text": "你先交代了项目主题，听者能知道接下来要谈什么。", "quote": "我们做了一个图书管理系统"},
                        "理由": {"kind": "improvement", "text": "还没有说明项目要解决的问题和你采用的方法，可以补充关键背景与依据。", "quote": "我们做了一个图书管理系统"},
                        "表达": {"kind": "improvement", "text": "目前没有说明个人分工或项目结果，建议补充你负责的部分及其影响。", "quote": "我们做了一个图书管理系统"},
                    },
                    "experience": True,
                    "suggestion": "先一句话说清项目要解决什么问题，再说你的方法和最终结果。",
                },
            }
        ],
    },
}

# 旧记录仍可继续训练，但这些名称不再进入开始页下拉列表。
LEGACY_SCENE_ALIASES: dict[str, str] = {
    "研究生复试/项目答辩": "项目答辩",
}

_LEGACY_SCENES: dict[str, dict] = {
    "求职实习面试": {
        "id": "legacy_job_intern",
        "desc": "旧岗位面试记录兼容",
        "tone": "正式、直接，关注成果与数据",
        "focus": "STAR 结构是否完整，是否有可量化成果，是否说清个人职责",
        "openers": [
            "请简单介绍一下你自己。",
            "说说你做过的一段项目或实践经历。",
        ],
        "followups": [
            "你刚才提到「{quote}」，当时你的具体职责和产出是什么？",
            "关于「{quote}」，这个结果有数据或事实可以说明吗？",
        ],
        "few_shot": [],
    }
}


def list_scenes() -> list[str]:
    return list(SCENES.keys())


def get_scene(name: str) -> dict:
    resolved = LEGACY_SCENE_ALIASES.get(name, name)
    return (
        SCENES.get(resolved)
        or _LEGACY_SCENES.get(resolved)
        or SCENES[DEFAULT_SCENE]
    )


def blessing_for(name: str, seed: str = "") -> str:
    sc = get_scene(name)
    choices = sc.get("blessings") or []
    if not choices:
        return "祝你接下来的面试顺利。"
    score = sum(ord(ch) for ch in str(seed or name))
    return choices[score % len(choices)]
