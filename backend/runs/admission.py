"""四批投档算法（契约 §3.8）。

口径：
- 第 1 批自主招生：按资格 `exam_rank` 升序，计划满即止。
- 第 2 批名额分配：先按梯度、再按志愿轮次，同一「高中 + 初中」名额内按总分降序、同分序号升序竞争。
- 第 3/4 批统招：先按梯度、再按志愿轮次，同一高中计划内按总分降序、同分序号升序竞争。
- 结转只做一次：第 1 批逐高中剩余 → 第 3 批；第 2 批按高中汇总剩余 → 第 3 批；第 4 批独立，不收结转。
"""

from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal

from catalog.models import Choice, Plan, Qualification, Student

from .models import AdmissionResult, ChoiceOutcome, EventLog, PlanBalance, TransferRecord

BATCH_MAX_ORDER = {1: 1, 2: 3, 3: 6, 4: 6}
BATCH3 = 3
BATCH4 = 4

# 分数桶：总分范围 0~750，保留 1 位小数（0.1 分一档），共 7501 个桶。
SCORE_BUCKET_COUNT = 7501
SCORE_MAX_BUCKET = SCORE_BUCKET_COUNT - 1


def _score_bucket(score):
    """把一位小数的总分映射到 0~7500 的整数桶号。"""
    return int((Decimal(score) * 10).to_integral_value(rounding=ROUND_HALF_UP))


def bucket_sort_by_score(group):
    """对同一计划内的候选人按分数桶排序。

    排序结果与原来的排序键
    ``(-total_score, tie_break_no, student.id, choice.id)`` 完全一致：
    总分高的分数桶先取；同一分数桶内按同分序号升序、考生 id、志愿 id 升序。
    总分为合法的 0~750 时直接从高分桶向低分桶扫描（O(n + 7501)）；
    若存在越界分数（模型校验/预检会拦截，正常数据不会出现），
    则退化为对出现的桶号降序排序，保证行为仍与原来一致、不丢考生。
    """
    if not group:
        return []

    buckets = defaultdict(list)
    for choice in group:
        buckets[_score_bucket(choice.student.total_score)].append(choice)

    min_key = min(buckets)
    max_key = max(buckets)
    if 0 <= min_key and max_key <= SCORE_MAX_BUCKET:
        ordered_keys = range(max_key, min_key - 1, -1)
    else:
        ordered_keys = sorted(buckets, reverse=True)

    ordered = []
    for key in ordered_keys:
        bucket = buckets.get(key)
        if not bucket:
            continue
        if len(bucket) > 1:
            bucket.sort(
                key=lambda item: (
                    item.student.tie_break_no,
                    item.student.id,
                    item.id,
                )
            )
        ordered.extend(bucket)
    return ordered


class BatchEngine:
    """在一个运行内逐批执行；余额与已录取状态跨批次保留。"""

    def __init__(self, run, cancel_check=None):
        self.run = run
        self.version = run.data_version
        self.cancel_check = cancel_check or (lambda: False)
        self.cancelled = False

        rules = run.rules or {}
        self.city_line = Decimal(str(rules.get('city_control_line') or 0))
        self.tier_lines = [Decimal(str(item)) for item in (rules.get('tier_lines') or [])]

        self.students = {
            student.id: student
            for student in Student.objects.filter(
                data_version=self.version, status=Student.STATUS_ACTIVE
            )
        }
        self.plans = {
            plan.id: plan
            for plan in Plan.objects.filter(
                data_version=self.version, status=Plan.STATUS_ACTIVE
            ).select_related('high_school', 'junior_school')
        }
        self.balances = {}
        for row in PlanBalance.objects.filter(run=run):
            if row.plan_id is None:
                continue
            self.balances[row.plan_id] = {
                'row': row,
                'batch': row.batch,
                'high_school_id': row.high_school_id,
                'junior_school_id': row.junior_school_id,
                'initial': row.initial_quota,
                'transferred_in': row.transferred_in,
                'transferred_out': row.transferred_out,
                'admitted': row.admitted_count,
                'remaining': row.remaining_quota,
            }

        self.admitted_students = dict(
            AdmissionResult.objects.filter(run=run).values_list('student_id', 'batch')
        )
        self.committed_admitted = len(self.admitted_students)

        self.pending_results = []
        self.pending_outcomes = {}
        self.pending_events = []
        self.pending_transfers = []
        self.seen_student_ids = set()

    # ------------------------------------------------------------------ 公共入口

    def run_batch(self, batch):
        """执行并返回 True；协作式取消返回 False（本批结果全部丢弃）。"""
        self._reset_buffers()
        if batch == 1:
            return self._run_batch1()
        if batch == 2:
            return self._run_batch2()
        return self._run_unified(batch)

    def commit(self):
        """由执行器在同一事务内调用，落库并清空缓冲。"""
        run = self.run
        if self.pending_results:
            AdmissionResult.objects.bulk_create(
                [AdmissionResult(run=run, **item) for item in self.pending_results]
            )
        if self.pending_outcomes:
            ChoiceOutcome.objects.bulk_create(
                [
                    ChoiceOutcome(run=run, choice_id=choice_id, **item)
                    for choice_id, item in self.pending_outcomes.items()
                ]
            )
        if self.pending_events:
            EventLog.objects.bulk_create([EventLog(run=run, **item) for item in self.pending_events])
        if self.pending_transfers:
            TransferRecord.objects.bulk_create(
                [TransferRecord(run=run, **item) for item in self.pending_transfers]
            )
        rows = []
        for balance in self.balances.values():
            row = balance['row']
            row.transferred_in = balance['transferred_in']
            row.transferred_out = balance['transferred_out']
            row.admitted_count = balance['admitted']
            row.remaining_quota = balance['remaining']
            rows.append(row)
        if rows:
            PlanBalance.objects.bulk_update(
                rows,
                [
                    'transferred_in',
                    'transferred_out',
                    'admitted_count',
                    'remaining_quota',
                ],
            )
        self.committed_admitted += len(self.pending_results)
        summary = {
            'admitted_count': len(self.pending_results),
            'remaining_quota': self.batch_remaining(),
        }
        self._reset_buffers()
        return summary

    def batch_remaining(self, batch=None):
        total = 0
        for balance in self.balances.values():
            if batch is not None and balance['batch'] != batch:
                continue
            total += balance['remaining']
        return total

    # ------------------------------------------------------------------ 批次实现

    def _run_batch1(self):
        qualification_ranks = {
            (item.student_id, item.high_school_id): item.exam_rank
            for item in Qualification.objects.filter(data_version=self.version, status='valid')
        }
        choices = list(
            Choice.objects.filter(data_version=self.version, batch=1).select_related(
                'student', 'plan', 'high_school'
            )
        )
        ranked = []
        for choice in choices:
            if choice.student_id not in self.students:
                continue
            if choice.plan_id not in self.plans:
                self._mark(choice, 'invalid', 'INVALID_PLAN', None, None)
                continue
            rank = qualification_ranks.get((choice.student_id, choice.high_school_id))
            ranked.append(((0 if rank is not None else 1, rank or 10 ** 9, choice.id), choice))
        ranked.sort(key=lambda item: item[0])

        for _, choice in ranked:
            self.seen_student_ids.add(choice.student_id)
            plan = self.plans[choice.plan_id]
            balance = self.balances.get(plan.id)
            if balance is None:
                self._mark(choice, 'invalid', 'INVALID_PLAN', None, plan)
                continue
            if choice.student_id in self.admitted_students:
                self._mark(choice, 'not_reached', 'ADMITTED_IN_PREVIOUS_BATCH', None, plan)
                continue
            if (choice.student_id, choice.high_school_id) not in qualification_ranks:
                self._reject(choice, 'QUALIFICATION_MISSING', None, None, plan, balance)
                continue
            score = choice.student.total_score
            line_reason = self._line_reason(score, plan)
            if line_reason:
                self._reject(choice, line_reason, None, None, plan, balance)
                continue
            if balance['remaining'] <= 0:
                self._reject(choice, 'PLAN_FULL', None, None, plan, balance)
                continue
            self._admit(choice, plan, 1, 1, balance, tier=None)

        self._apply_transfers(1)
        self._finalize(1)
        return not self.cancelled

    def _run_batch2(self):
        buckets = defaultdict(list)
        choices = list(
            Choice.objects.filter(data_version=self.version, batch=2).select_related(
                'student', 'student__junior_school', 'plan', 'plan__junior_school', 'high_school'
            )
        )
        for choice in choices:
            if choice.student_id not in self.students:
                continue
            self.seen_student_ids.add(choice.student_id)
            plan = self.plans.get(choice.plan_id)
            balance = self.balances.get(choice.plan_id)
            if plan is None or balance is None or plan.batch != 2:
                self._mark(choice, 'invalid', 'INVALID_PLAN', None, plan)
                continue
            if choice.student_id in self.admitted_students:
                self._mark(choice, 'not_reached', 'ADMITTED_IN_PREVIOUS_BATCH', None, plan)
                continue
            if plan.junior_school_id is None:
                self._mark(choice, 'invalid', 'INVALID_PLAN', None, plan)
                continue
            if plan.junior_school_id != choice.student.junior_school_id:
                self._reject(choice, 'QUOTA_NOT_OWNED', None, None, plan, balance)
                continue
            score = choice.student.total_score
            line_reason = self._line_reason(score, plan)
            if line_reason:
                self._reject(choice, line_reason, None, None, plan, balance)
                continue
            tier_index = self._tier_index(score)
            if tier_index is None:
                self._reject(choice, 'BELOW_CITY_CONTROL_LINE', None, None, plan, balance)
                continue
            if not 1 <= choice.order_no <= BATCH_MAX_ORDER[2]:
                self._mark(choice, 'invalid', 'INVALID_CHOICE', None, plan)
                continue
            buckets[(tier_index, choice.order_no)].append(choice)

        for tier_index, line in enumerate(self.tier_lines):
            for order in range(1, BATCH_MAX_ORDER[2] + 1):
                if self._check_cancel(line, order):
                    return False
                self._compete(buckets.get((tier_index, order), []), 2, line, order)

        self._apply_transfers(2)
        self._finalize(2)
        return not self.cancelled

    def _run_unified(self, batch):
        buckets = defaultdict(list)
        choices = list(
            Choice.objects.filter(data_version=self.version, batch=batch).select_related(
                'student', 'plan', 'high_school'
            )
        )
        max_order = BATCH_MAX_ORDER[batch]
        for choice in choices:
            if choice.student_id not in self.students:
                continue
            self.seen_student_ids.add(choice.student_id)
            plan = self.plans.get(choice.plan_id)
            balance = self.balances.get(choice.plan_id)
            if plan is None or balance is None or plan.batch != batch:
                self._mark(choice, 'invalid', 'INVALID_PLAN', None, plan)
                continue
            if choice.student_id in self.admitted_students:
                self._mark(choice, 'not_reached', 'ADMITTED_IN_PREVIOUS_BATCH', None, plan)
                continue
            score = choice.student.total_score
            line_reason = self._line_reason(score, plan)
            if line_reason:
                self._reject(choice, line_reason, None, None, plan, balance)
                continue
            tier_index = self._tier_index(score)
            if tier_index is None:
                self._reject(choice, 'BELOW_CITY_CONTROL_LINE', None, None, plan, balance)
                continue
            if not 1 <= choice.order_no <= max_order:
                self._mark(choice, 'invalid', 'INVALID_CHOICE', None, plan)
                continue
            buckets[(tier_index, choice.order_no)].append(choice)

        for tier_index, line in enumerate(self.tier_lines):
            for order in range(1, max_order + 1):
                if self._check_cancel(line, order):
                    return False
                self._compete(buckets.get((tier_index, order), []), batch, line, order)

        self._finalize(batch)
        return not self.cancelled

    # ------------------------------------------------------------------ 内部工具

    def _reset_buffers(self):
        self.pending_results = []
        self.pending_outcomes = {}
        self.pending_events = []
        self.pending_transfers = []
        self.seen_student_ids = set()

    def _check_cancel(self, tier, order):
        if self.cancel_check():
            self.cancelled = True
            self._update_progress(tier, order)
            return True
        self._update_progress(tier, order)
        return False

    def _update_progress(self, tier, order):
        self.run.__class__.objects.filter(pk=self.run.id).update(
            current_tier=tier,
            current_choice_order=order,
            processed_students=len(self.seen_student_ids),
            admitted_count=self.committed_admitted + len(self.pending_results),
        )

    def _tier_index(self, score):
        for index, line in enumerate(self.tier_lines):
            if score >= line:
                return index
        return None

    def _line_reason(self, score, plan):
        if score < self.city_line:
            return 'BELOW_CITY_CONTROL_LINE'
        if plan.control_line is not None and score < plan.control_line:
            return 'BELOW_PLAN_CONTROL_LINE'
        return ''

    def _compete(self, candidates, batch, tier, order):
        if not candidates:
            return
        groups = defaultdict(list)
        for choice in candidates:
            groups[choice.plan_id].append(choice)
        for plan_id, group in groups.items():
            plan = self.plans[plan_id]
            balance = self.balances[plan_id]
            # 分数桶排序：高分桶先取，同分桶内按同分序号/考生 id/志愿 id 升序。
            for choice in bucket_sort_by_score(group):
                if choice.student_id in self.admitted_students:
                    self._mark(choice, 'not_reached', 'ADMITTED_BY_PRIOR_CHOICE', tier, plan)
                    continue
                if balance['remaining'] > 0:
                    self._admit(choice, plan, batch, order, balance, tier=tier)
                else:
                    self._reject(choice, 'PLAN_FULL', tier, order, plan, balance)

    def _admit(self, choice, plan, batch, order, balance, tier):
        before = balance['remaining']
        balance['remaining'] -= 1
        balance['admitted'] += 1
        after = balance['remaining']
        score = choice.student.total_score
        self.pending_results.append(
            {
                'student_id': choice.student_id,
                'batch': batch,
                'plan_id': plan.id,
                'high_school_id': plan.high_school_id,
                'choice_order': order,
                'total_score': score,
                'tie_break_no': choice.student.tie_break_no,
                'admitted_order': balance['admitted'],
            }
        )
        self.admitted_students[choice.student_id] = batch
        self.pending_outcomes[choice.id] = {
            'status': 'admitted',
            'reason_code': '',
            'score_at_admission': score,
        }
        self._add_event(
            choice,
            'admit',
            batch,
            tier,
            order,
            result='admitted',
            reason='',
            message=f'{choice.student.student_no} 被 {plan.high_school.name} 第 {batch} 批录取',
            high_school_id=plan.high_school_id,
            before=before,
            after=after,
        )

    def _reject(self, choice, reason, tier, order, plan, balance):
        self.pending_outcomes[choice.id] = {
            'status': 'not_admitted',
            'reason_code': reason,
            'score_at_admission': None,
        }
        self._add_event(
            choice,
            'reject',
            choice.batch,
            tier,
            order,
            result='rejected',
            reason=reason,
            message=f'{choice.student.student_no} 第 {choice.batch} 批志愿未录取：{reason}',
            high_school_id=plan.high_school_id if plan else None,
            before=balance['remaining'] if balance else None,
            after=balance['remaining'] if balance else None,
        )

    def _mark(self, choice, status, reason, tier, plan):
        self.pending_outcomes[choice.id] = {
            'status': status,
            'reason_code': reason,
            'score_at_admission': None,
        }
        self._add_event(
            choice,
            'skip',
            choice.batch,
            tier,
            choice.order_no,
            result=status,
            reason=reason,
            message=f'{choice.student.student_no} 第 {choice.batch} 批志愿跳过：{reason}',
            high_school_id=plan.high_school_id if plan else choice.high_school_id,
            before=None,
            after=None,
        )

    def _add_event(self, choice, event_type, batch, tier, order, result, reason, message,
                   high_school_id, before, after):
        self.pending_events.append(
            {
                'batch': batch,
                'tier': tier,
                'choice_order': order,
                'event_type': event_type,
                'student_id': choice.student_id,
                'student_no': choice.student.student_no,
                'high_school_id': high_school_id,
                'result': result,
                'reason_code': reason or '',
                'balance_before': before,
                'balance_after': after,
                'message': message,
            }
        )

    def _apply_transfers(self, from_batch):
        """把第一批/第二批剩余计划一次性转入第三批，来源余额清零。"""
        source_balances = [
            balance for balance in self.balances.values() if balance['batch'] == from_batch
        ]
        totals = defaultdict(int)
        for balance in source_balances:
            remaining = balance['remaining']
            if remaining <= 0:
                continue
            totals[balance['high_school_id']] += remaining
            balance['transferred_out'] += remaining
            balance['remaining'] = 0

        batch3_balances = defaultdict(list)
        for balance in self.balances.values():
            if balance['batch'] == BATCH3:
                batch3_balances[balance['high_school_id']].append(balance)

        for high_school_id, amount in totals.items():
            if amount <= 0:
                continue
            targets = sorted(batch3_balances.get(high_school_id, []), key=lambda item: item['row'].plan_id or 0)
            for target in targets:
                target['transferred_in'] += amount
                target['remaining'] += amount
                break
            self.pending_transfers.append(
                {
                    'high_school_id': high_school_id,
                    'from_batch': from_batch,
                    'to_batch': BATCH3,
                    'amount': amount,
                    'remark': f'第 {from_batch} 批剩余计划一次性转入第三批',
                }
            )
            self.pending_events.append(
                {
                    'batch': from_batch,
                    'tier': None,
                    'choice_order': None,
                    'event_type': 'transfer',
                    'student': None,
                    'student_no': '',
                    'high_school_id': high_school_id,
                    'result': 'transfer',
                    'reason_code': '',
                    'balance_before': amount,
                    'balance_after': 0,
                    'message': f'第 {from_batch} 批剩余 {amount} 个计划转入第三批',
                }
            )

    def _finalize(self, batch):
        """补齐本批所有志愿的处理结果，避免前端出现缺失志愿。"""
        choices = Choice.objects.filter(data_version=self.version, batch=batch).values_list(
            'id', 'student_id'
        )
        for choice_id, student_id in choices:
            if choice_id in self.pending_outcomes:
                continue
            if self.admitted_students.get(student_id) == batch:
                status, reason = 'not_reached', 'ADMITTED_BY_PRIOR_CHOICE'
            elif student_id in self.admitted_students:
                status, reason = 'not_reached', 'ADMITTED_IN_PREVIOUS_BATCH'
            else:
                status, reason = 'not_admitted', 'NOT_SELECTED'
            self.pending_outcomes[choice_id] = {
                'status': status,
                'reason_code': reason,
                'score_at_admission': None,
            }
