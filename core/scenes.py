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
        "focus": "是否讲了具体经历和责任心，是否说清自己做了什么、结果如何",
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
    "求职实习面试": {
        "id": "job_intern",
        "desc": "实习、校招、岗位面试",
        "tone": "正式、直接，关注成果与数据",
        "focus": "STAR 结构是否完整，是否有可量化的成果，是否说清个人职责",
        "openers": [
            "请简单介绍一下你自己。",
            "说说你最有成就感的一段项目或实习经历。",
        ],
        "followups": [
            "你刚才提到「{quote}」，当时你的具体职责和产出是什么？",
            "关于「{quote}」，这个结果有数据可以说明吗？",
        ],
        "few_shot": [
            {
                "question": "说说你最有成就感的一段经历。",
                "answer": "我在学生会负责过迎新活动。",
                "feedback": {
                    "comments": {
                        "切题": {"kind": "strength", "text": "你给出了具体的迎新活动经历，回答有清楚的事实起点。", "quote": "我在学生会负责过迎新活动"},
                        "理由": {"kind": "improvement", "text": "还没有说明你在活动中采取了哪些行动，补上个人做法能体现你的贡献。", "quote": "我在学生会负责过迎新活动"},
                        "表达": {"kind": "improvement", "text": "还缺少活动结果，可以补充参与人数或实际影响。", "quote": "我在学生会负责过迎新活动"},
                    },
                    "experience": True,
                    "suggestion": "用 STAR 结构：背景一句话、行动两三句、结果带数字。",
                },
            }
        ],
    },
    "研究生复试/项目答辩": {
        "id": "grad_defense",
        "desc": "考研复试、课题与项目答辩",
        "tone": "严谨，追问逻辑和依据",
        "focus": "回答是否有清晰逻辑、是否给出依据、是否诚实说明不确定处",
        "openers": [
            "请介绍一下你本科期间印象最深的一个课程项目。",
            "你为什么选择这个方向？",
        ],
        "followups": [
            "你刚才提到「{quote}」，能说说你当时的依据或方法吗？",
            "关于「{quote}」，如果条件变化，你的结论还成立吗？",
        ],
        "few_shot": [
            {
                "question": "介绍一下你做过的一个课程项目。",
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


def list_scenes() -> list[str]:
    return list(SCENES.keys())


def get_scene(name: str) -> dict:
    return SCENES.get(name) or SCENES[DEFAULT_SCENE]
