import {
  choiceApi,
  highSchoolApi,
  juniorSchoolApi,
  planApi,
  qualificationApi,
  studentApi,
} from '@/api'

export const BATCH_OPTIONS = [
  { value: 1, label: '第一批（自主招生）' },
  { value: 2, label: '第二批（名额分配）' },
  { value: 3, label: '第三批（统招）' },
  { value: 4, label: '第四批（统招）' },
]

export const CATEGORY_OPTIONS = [
  { value: 'self_recruit', label: '自主招生' },
  { value: 'quota', label: '名额分配' },
  { value: 'unified', label: '统招' },
]

export const SCHOOL_TYPE_OPTIONS = [
  { value: 'batch3', label: '第三批高中' },
  { value: 'batch4', label: '第四批高中' },
]

export const STATUS_OPTIONS = [
  { value: 'active', label: '启用' },
  { value: 'inactive', label: '停用' },
]

export const entityConfigs = {
  'high-schools': {
    title: '高中',
    api: highSchoolApi,
    needVersionLock: true,
    defaultOrdering: 'id',
    orderings: [
      { value: 'id', label: 'ID 升序' },
      { value: 'code', label: '编号升序' },
      { value: 'name', label: '名称升序' },
    ],
    filters: [{ prop: 'keyword', label: '关键字', type: 'input', placeholder: '编号或名称' }],
    columns: [
      { prop: 'id', label: 'ID', width: 80 },
      { prop: 'code', label: '学校编号', minWidth: 110 },
      { prop: 'name', label: '学校名称', minWidth: 160 },
      { prop: 'school_type', label: '学校类型', type: 'school_type', width: 130 },
      { prop: 'district', label: '所在区', minWidth: 110 },
      { prop: 'status', label: '状态', type: 'status', width: 100 },
    ],
    fields: [
      { prop: 'code', label: '学校编号', type: 'input', required: true, maxlength: 32 },
      { prop: 'name', label: '学校名称', type: 'input', required: true, maxlength: 64 },
      { prop: 'school_type', label: '学校类型', type: 'select', required: true, options: SCHOOL_TYPE_OPTIONS },
      { prop: 'district', label: '所在区', type: 'input', maxlength: 32 },
    ],
  },
  'junior-schools': {
    title: '初中',
    api: juniorSchoolApi,
    needVersionLock: true,
    defaultOrdering: 'id',
    orderings: [
      { value: 'id', label: 'ID 升序' },
      { value: 'code', label: '编号升序' },
      { value: 'name', label: '名称升序' },
    ],
    filters: [{ prop: 'keyword', label: '关键字', type: 'input', placeholder: '编号或名称' }],
    columns: [
      { prop: 'id', label: 'ID', width: 80 },
      { prop: 'code', label: '学校编号', minWidth: 110 },
      { prop: 'name', label: '学校名称', minWidth: 160 },
      { prop: 'district', label: '所在区', minWidth: 110 },
      { prop: 'status', label: '状态', type: 'status', width: 100 },
    ],
    fields: [
      { prop: 'code', label: '学校编号', type: 'input', required: true, maxlength: 32 },
      { prop: 'name', label: '学校名称', type: 'input', required: true, maxlength: 64 },
      { prop: 'district', label: '所在区', type: 'input', maxlength: 32 },
    ],
  },
  students: {
    title: '考生',
    api: studentApi,
    needVersionLock: true,
    defaultOrdering: '-total_score',
    orderings: [
      { value: '-total_score', label: '总分降序' },
      { value: 'total_score', label: '总分升序' },
      { value: 'student_no', label: '考生编号升序' },
      { value: 'tie_break_no', label: '同分序号升序' },
      { value: 'id', label: 'ID 升序' },
    ],
    filters: [
      { prop: 'keyword', label: '关键字', type: 'input', placeholder: '编号或姓名' },
      { prop: 'junior_school_id', label: '所属初中', type: 'select', optionSource: 'junior_schools' },
      { prop: 'min_score', label: '最低总分', type: 'number', min: 0, max: 750 },
      { prop: 'max_score', label: '最高总分', type: 'number', min: 0, max: 750 },
    ],
    columns: [
      { prop: 'student_no', label: '考生编号', minWidth: 120 },
      { prop: 'name', label: '姓名', minWidth: 100 },
      { prop: 'junior_school_name', label: '所属初中', minWidth: 130 },
      { prop: 'total_score', label: '总分', width: 90 },
      { prop: 'tie_break_no', label: '同分序号', width: 100 },
      { prop: 'is_public_eligible', label: '公办资格', type: 'boolean', width: 100 },
      { prop: 'status', label: '状态', type: 'status', width: 100 },
    ],
    fields: [
      { prop: 'student_no', label: '考生编号', type: 'input', required: true, maxlength: 32 },
      { prop: 'name', label: '姓名', type: 'input', required: true, maxlength: 64 },
      { prop: 'junior_school_id', label: '所属初中', type: 'select', required: true, optionSource: 'junior_schools' },
      { prop: 'total_score', label: '总分', type: 'number', required: true, min: 0, max: 750 },
      { prop: 'tie_break_no', label: '同分序号', type: 'number', required: true, min: 1 },
      { prop: 'is_public_eligible', label: '具备公办高中报考资格', type: 'switch' },
    ],
  },
  plans: {
    title: '招生计划',
    api: planApi,
    needVersionLock: true,
    defaultOrdering: '-id',
    orderings: [
      { value: '-id', label: 'ID 降序' },
      { value: 'id', label: 'ID 升序' },
      { value: 'batch', label: '批次升序' },
      { value: 'initial_quota', label: '计划数升序' },
    ],
    filters: [
      { prop: 'year', label: '年份', type: 'number', min: 2000, max: 2100 },
      { prop: 'batch', label: '批次', type: 'select', options: BATCH_OPTIONS },
      { prop: 'high_school_id', label: '高中', type: 'select', optionSource: 'high_schools' },
      { prop: 'junior_school_id', label: '初中', type: 'select', optionSource: 'junior_schools' },
      { prop: 'category', label: '类别', type: 'select', options: CATEGORY_OPTIONS },
    ],
    columns: [
      { prop: 'id', label: 'ID', width: 80 },
      { prop: 'high_school_name', label: '高中', minWidth: 150 },
      { prop: 'batch', label: '批次', type: 'batch', width: 100 },
      { prop: 'category', label: '类别', type: 'category', width: 120 },
      { prop: 'junior_school_name', label: '初中（第二批）', minWidth: 130 },
      { prop: 'initial_quota', label: '初始计划数', width: 110 },
      { prop: 'control_line', label: '计划控制线', width: 110, type: 'nullable' },
      { prop: 'status', label: '状态', type: 'status', width: 100 },
    ],
    fields: [
      { prop: 'year', label: '招生年份', type: 'number', required: true, min: 2000, max: 2100 },
      { prop: 'high_school_id', label: '高中', type: 'select', required: true, optionSource: 'high_schools' },
      { prop: 'batch', label: '批次', type: 'select', required: true, options: BATCH_OPTIONS },
      { prop: 'category', label: '计划类别', type: 'select', required: true, options: CATEGORY_OPTIONS },
      {
        prop: 'junior_school_id',
        label: '初中（仅第二批必填）',
        type: 'select',
        optionSource: 'junior_schools',
        visibleWhen: (form) => Number(form.batch) === 2,
        requiredWhen: (form) => Number(form.batch) === 2,
      },
      { prop: 'initial_quota', label: '初始计划数', type: 'number', required: true, min: 0 },
      { prop: 'control_line', label: '计划控制线（可空）', type: 'number', min: 0, max: 750 },
    ],
  },
  qualifications: {
    title: '自主招生资格',
    api: qualificationApi,
    needVersionLock: true,
    defaultOrdering: 'exam_rank',
    orderings: [
      { value: 'exam_rank', label: '考核排名升序' },
      { value: '-exam_rank', label: '考核排名降序' },
      { value: 'id', label: 'ID 升序' },
    ],
    filters: [
      { prop: 'keyword', label: '关键字', type: 'input', placeholder: '考生编号、姓名或备注' },
      { prop: 'high_school_id', label: '高中', type: 'select', optionSource: 'high_schools' },
      {
        prop: 'status',
        label: '资格状态',
        type: 'select',
        options: [
          { value: 'valid', label: '有效' },
          { value: 'invalid', label: '无效' },
        ],
      },
    ],
    columns: [
      { prop: 'id', label: 'ID', width: 80 },
      { prop: 'student_no', label: '考生编号', minWidth: 120 },
      { prop: 'student_name', label: '考生姓名', minWidth: 100 },
      { prop: 'high_school_name', label: '高中', minWidth: 150 },
      {
        prop: 'status',
        label: '资格状态',
        width: 100,
        type: 'enum',
        group: 'qualification_status',
      },
      { prop: 'exam_rank', label: '考核排名', width: 100 },
      { prop: 'remark', label: '备注', minWidth: 160 },
    ],
    fields: [
      { prop: 'student_id', label: '考生', type: 'student', required: true },
      { prop: 'high_school_id', label: '高中', type: 'select', required: true, optionSource: 'high_schools' },
      {
        prop: 'status',
        label: '资格状态',
        type: 'select',
        required: true,
        options: [
          { value: 'valid', label: '有效' },
          { value: 'invalid', label: '无效' },
        ],
      },
      { prop: 'exam_rank', label: '考核排名', type: 'number', required: true, min: 1 },
      { prop: 'remark', label: '备注', type: 'textarea', maxlength: 200 },
    ],
  },
  choices: {
    title: '志愿',
    api: choiceApi,
    needVersionLock: true,
    defaultOrdering: 'id',
    orderings: [
      { value: 'id', label: 'ID 升序' },
      { value: 'batch', label: '批次升序' },
      { value: 'order_no', label: '志愿序号升序' },
    ],
    filters: [
      { prop: 'keyword', label: '关键字', type: 'input' },
      { prop: 'batch', label: '批次', type: 'select', options: BATCH_OPTIONS },
    ],
    columns: [
      { prop: 'id', label: 'ID', width: 80 },
      { prop: 'student_no', label: '考生编号', minWidth: 120 },
      { prop: 'student_name', label: '考生姓名', minWidth: 100 },
      { prop: 'batch', label: '批次', type: 'batch', width: 100 },
      { prop: 'order_no', label: '志愿序号', width: 100 },
      { prop: 'high_school_name', label: '高中', minWidth: 150 },
      { prop: 'plan_id', label: '计划 ID', width: 100 },
    ],
    fields: [
      { prop: 'student_id', label: '考生', type: 'student', required: true },
      { prop: 'batch', label: '批次', type: 'select', required: true, options: BATCH_OPTIONS },
      { prop: 'order_no', label: '志愿序号', type: 'number', required: true, min: 1 },
      { prop: 'high_school_id', label: '高中', type: 'select', required: true, optionSource: 'high_schools' },
      { prop: 'plan_id', label: '计划', type: 'plan', required: true },
    ],
  },
}

export function getEntityConfig(entityPath) {
  return entityConfigs[entityPath] || null
}