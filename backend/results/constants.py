"""结果域共享常量：契约 §1.7 未录取原因码中文映射。"""

REASON_TEXT = {
    'BELOW_CITY_CONTROL_LINE': '低于全市公办高中最低控制线',
    'BELOW_PLAN_CONTROL_LINE': '低于该计划控制线',
    'QUALIFICATION_MISSING': '不具备自主招生资格',
    'NOT_IN_QUALIFICATION_LIST': '不在该校资格名单内',
    'QUOTA_NOT_OWNED': '不属于该初中获得的名额',
    'QUOTA_EXHAUSTED': '所属初中名额已用完',
    'PLAN_FULL': '计划已满',
    'NOT_SELECTED': '同轮次排序未入围',
    'ADMITTED_IN_PREVIOUS_BATCH': '前一批次已录取',
    'ADMITTED_BY_PRIOR_CHOICE': '前序志愿已录取',
    'INVALID_CHOICE': '志愿为空、重复或不属于该批次',
    'INVALID_PLAN': '计划不存在或不适用于该考生',
    'NO_CHOICE': '未填报该批次志愿',
    'UNKNOWN': '原因待确认',
}

UNKNOWN_REASON = 'UNKNOWN'

REASON_CODE_ENUM = [{'value': code, 'label': label} for code, label in REASON_TEXT.items()]