"""各实体的 CSV 列定义（首行为英文列名）。"""

ENTITY_SPECS = {
    'high_schools': {
        'label': '高中',
        'required': ('code', 'name', 'school_type'),
        'optional': ('district', 'status'),
    },
    'junior_schools': {
        'label': '初中',
        'required': ('code', 'name'),
        'optional': ('district', 'status'),
    },
    'students': {
        'label': '考生',
        'required': ('student_no', 'name', 'junior_school_code', 'total_score', 'tie_break_no'),
        'optional': ('is_public_eligible', 'status'),
    },
    'plans': {
        'label': '招生计划',
        'required': ('year', 'high_school_code', 'batch', 'category', 'initial_quota'),
        'optional': ('junior_school_code', 'control_line', 'status'),
    },
    'qualifications': {
        'label': '自主招生资格',
        'required': ('student_no', 'high_school_code', 'exam_rank'),
        'optional': ('status', 'remark'),
    },
    'choices': {
        'label': '志愿',
        'required': ('student_no', 'batch', 'order_no', 'high_school_code', 'plan_category'),
        'optional': ('plan_junior_school_code',),
    },
}

FIELD_LABELS = {
    'code': '编号',
    'name': '名称',
    'school_type': '学校类型',
    'district': '所属区',
    'status': '状态',
    'student_no': '考生号',
    'junior_school_code': '初中编号',
    'total_score': '总分',
    'tie_break_no': '同分序号',
    'is_public_eligible': '公办报考资格',
    'year': '招生年份',
    'high_school_code': '高中编号',
    'batch': '批次',
    'category': '计划类别',
    'plan_category': '计划类别',
    'plan_junior_school_code': '计划所属初中编号',
    'initial_quota': '计划数',
    'control_line': '控制线',
    'exam_rank': '考核排名',
    'remark': '备注',
    'order_no': '志愿序号',
}


def columns_of(entity):
    spec = ENTITY_SPECS[entity]
    return list(spec['required']) + list(spec['optional'])