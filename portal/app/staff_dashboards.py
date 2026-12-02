"""Read models for the three staff dashboards."""
from collections import Counter, defaultdict
from datetime import timedelta
from statistics import mean

from sqlalchemy import and_, func, select

from .models import Assignment, Audit, Criterion, EvaluationReview, Idea, IdeaClassification, Score, StatusEvent, User, now

STAGES = {
    'submitted': ('Assignment', 3),
    'resubmitted': ('Reassignment', 3),
    'under_review': ('Evaluation', 10),
    'feedback_requested': ('Applicant response', 7),
    'review_complete': ('Adjudication', 5),
}
FINAL = ('approved', 'awarded', 'rejected')
CAPACITY = 15
SCORE_SPREAD = 2


def status_events(db, idea_ids):
    events = defaultdict(list)
    for event in db.scalars(
        select(StatusEvent).where(StatusEvent.idea_id.in_(idea_ids))
        .order_by(StatusEvent.created_at, StatusEvent.id)
    ):
        events[event.idea_id].append(event)
    return events


def stage_start(idea, events):
    return next((event.created_at for event in reversed(events[idea.id])
                 if event.to_status == idea.status), idea.updated_at or idea.created_at)


def admin_overview(db):
    today = now()
    ideas = list(db.scalars(select(Idea).where(Idea.status != 'draft').order_by(Idea.id)))
    events = status_events(db, select(Idea.id).where(Idea.status != 'draft'))
    counts = Counter(idea.status for idea in ideas)
    priorities = dict(db.execute(select(IdeaClassification.idea_id, IdeaClassification.priority)).all())
    assigned = defaultdict(list)
    workload = Counter()
    names = {}
    active_evaluators = set()
    signed = select(EvaluationReview.id).where(
        EvaluationReview.idea_id == Assignment.idea_id,
        EvaluationReview.evaluator_id == Assignment.evaluator_id).exists()
    for assignment, person, status, pending in db.execute(
        select(Assignment, User, Idea.status, ~signed).join(User, User.id == Assignment.evaluator_id)
        .join(Idea, Idea.id == Assignment.idea_id).where(Idea.status.in_(STAGES))
    ):
        names[person.id] = f'{person.first_name} {person.last_name}'
        eligible = person.is_active and person.role == 'evaluator' and person.verified
        if eligible:
            active_evaluators.add(person.id)
        if pending:
            assigned[assignment.idea_id].append(person.id)
            if eligible and status == 'under_review':
                workload[person.id] += 1

    rows = []
    ages = defaultdict(list)
    for idea in ideas:
        if idea.status not in STAGES:
            continue
        label, target = STAGES[idea.status]
        started = stage_start(idea, events)
        days = max(0, (today - started).days)
        ages[idea.status].append(days)
        overdue = today >= started + timedelta(days=target)
        group, action, anchor = {
            'submitted': ('assign', 'Assign evaluators', 'assignment'),
            'resubmitted': ('assign', 'Assign evaluators', 'assignment'),
            'under_review': ('review', 'Check review', 'assignment'),
            'feedback_requested': ('feedback', 'Check response', 'progress'),
            'review_complete': ('decision', 'Review for approval', 'decision'),
        }[idea.status]
        priority = priorities.get(idea.id, 'normal')
        rows.append(dict(idea=idea, label=label, target=target, days=days, overdue=overdue,
                         action=action, anchor=anchor, group=group, priority=priority,
                         people=', '.join(names[id] + (' (unavailable)' if id not in active_evaluators else '')
                                          for id in assigned[idea.id]) or '—',
                         can_remind=group == 'review' and overdue and
                                    any(id in active_evaluators for id in assigned[idea.id])))
    rows.sort(key=lambda row: (not row['overdue'], row['priority'] != 'urgent',
                               row['priority'] != 'high', -(row['days'] - row['target'])))
    attention = [
        ('Overdue evaluations', [row for row in rows if row['group'] == 'review' and row['overdue']], 'Check reviews', 'danger'),
        ('Ideas waiting for evaluation teams', [row for row in rows if row['group'] == 'assign'], 'Open assignments', 'warning'),
        ('Overdue applicant responses', [row for row in rows if row['group'] == 'feedback' and row['overdue']], 'Check responses', 'warning'),
        ('Cases waiting for adjudication', [row for row in rows if row['group'] == 'decision'], 'Check handoffs', 'neutral'),
    ]
    bottlenecks = [(label, round(mean(ages[key]), 1), target)
                   for key, (label, target) in STAGES.items() if ages[key]]
    first_submissions = [
        next((event.created_at for event in events[idea.id] if event.to_status == 'submitted'), idea.created_at)
        for idea in ideas
    ]
    month = today.replace(day=1)
    months = []
    for _ in range(6):
        months.append((month.strftime('%b'), sum(date.year == month.year and date.month == month.month
                                                  for date in first_submissions)))
        month = (month - timedelta(days=1)).replace(day=1)
    decided = sum(counts[key] for key in FINAL)
    result = [
        ('Total submissions', len(ideas), 'Across all submitted ideas'),
        ('Awaiting assignment', len(attention[1][1]), 'Ready for an evaluation team'),
        ('Approval rate', f'{100 * (counts["approved"] + counts["awarded"]) / decided:.0f}%' if decided else '—', 'Share of final decisions'),
        ('Overdue evaluations', len(attention[0][1]), 'At or past the 10-day target'),
    ]
    return dict(metrics=result, rows=rows, attention=attention, bottlenecks=bottlenecks,
                pipeline=[(label, counts[key]) for key, (label, _) in STAGES.items()] +
                         [('Final decisions', decided)], months=months[::-1],
                workload=[(names[id], count) for id, count in workload.most_common()],
                capacity=CAPACITY, overloaded=sum(count > CAPACITY for count in workload.values()),
                history=[idea for idea in reversed(ideas) if idea.status in FINAL])


def evaluator_overview(db, user):
    today = now()
    assignments = list(db.execute(
        select(Idea, Assignment.created_at).join(Assignment, Assignment.idea_id == Idea.id)
        .where(Assignment.evaluator_id == user.id)
    ))
    idea_ids = {idea.id for idea, _ in assignments}
    events = status_events(db, idea_ids)
    reviews = {row.idea_id: row for row in db.scalars(
        select(EvaluationReview).where(EvaluationReview.evaluator_id == user.id))}
    saved = set(db.scalars(select(Score.idea_id).where(Score.evaluator_id == user.id)))
    queue = []
    for idea, assigned_at in assignments:
        if idea.id in reviews and idea.status != 'feedback_requested':
            continue
        if idea.status not in ('under_review', 'feedback_requested'):
            continue
        waiting = idea.status == 'feedback_requested'
        due = None if waiting else max(assigned_at, stage_start(idea, events)) + timedelta(days=STAGES['under_review'][1])
        state = 'Awaiting applicant' if waiting else 'In progress' if idea.id in saved else 'Not started'
        queue.append(dict(idea=idea, due=due, state=state, overdue=bool(due and due <= today),
                          action={'Awaiting applicant': 'Open', 'In progress': 'Continue', 'Not started': 'Review'}[state]))
    queue.sort(key=lambda row: (row['due'] is None, row['due'] or today, row['idea'].id))
    active = [row for row in queue if row['due']]
    panel_total = db.scalar(select(func.count(Assignment.id)).where(Assignment.idea_id.in_(idea_ids)))
    panel_done = db.scalar(select(func.count(EvaluationReview.id)).join(
        Assignment, and_(Assignment.idea_id == EvaluationReview.idea_id,
                         Assignment.evaluator_id == EvaluationReview.evaluator_id)
    ).join(Idea, Idea.id == EvaluationReview.idea_id).where(
        EvaluationReview.idea_id.in_(idea_ids), Idea.status != 'feedback_requested'))
    completed = sorted(((idea, reviews[idea.id]) for idea, _ in assignments
                        if idea.id in reviews and idea.status != 'feedback_requested'),
                       key=lambda pair: pair[1].submitted_at, reverse=True)
    mine = defaultdict(list)
    peers = defaultdict(list)
    for criterion_id, value, evaluator_id in db.execute(
        select(Score.criterion_id, Score.value, Score.evaluator_id)
        .join(EvaluationReview, and_(Score.idea_id == EvaluationReview.idea_id,
                                     Score.evaluator_id == EvaluationReview.evaluator_id))
        .where(Score.idea_id.in_([idea.id for idea, _ in completed]))
    ):
        (mine if evaluator_id == user.id else peers)[criterion_id].append(value)
    comparison = [(criterion.name, mean(mine[criterion.id]), mean(peers[criterion.id]) if peers[criterion.id] else None)
                  for criterion in db.scalars(select(Criterion).order_by(Criterion.id)) if mine[criterion.id]]
    activity_labels = {
        'evaluation.scorecard_submit': 'Evaluation submitted',
        'evaluation.submit': 'Evaluation submitted',
        'evaluation.feedback_request': 'Clarification requested',
    }
    activity = list(db.execute(
        select(Idea, Audit.action, Audit.created_at).join(Audit, Audit.entity_id == Idea.id)
        .where(Audit.user_id == user.id, Audit.entity_type == 'idea',
               Audit.action.in_(activity_labels), Idea.id.in_(idea_ids))
        .order_by(Audit.created_at.desc(), Audit.id.desc()).limit(5)
    ))
    return dict(queue=queue, completed=completed,
                activity=[(idea, activity_labels[action], date) for idea, action, date in activity], workload=len(active), capacity=CAPACITY,
                panel_total=panel_total, panel_done=panel_done, comparison=comparison,
                next_review=active[0] if active else None,
                metrics=[('Assigned ideas', len(assignments), f'{len(queue) - len(active)} awaiting applicant'),
                         ('Not started', sum(row['state'] == 'Not started' for row in active), 'Open assignments'),
                         ('In progress', sum(row['state'] == 'In progress' for row in active), 'Saved scores'),
                         ('Completed', len(completed), 'Submitted scorecards')])


def adjudicator_overview(db):
    ideas = list(db.scalars(select(Idea).where(Idea.status.in_(('review_complete', *FINAL)))
                            .order_by(Idea.updated_at.desc(), Idea.id.desc())))
    pending = [idea for idea in ideas if idea.status == 'review_complete']
    pending_ids = [idea.id for idea in pending]
    reviews = defaultdict(list)
    for review in db.scalars(select(EvaluationReview).where(EvaluationReview.idea_id.in_(pending_ids))):
        reviews[review.idea_id].append(review)
    criteria = list(db.scalars(select(Criterion).where(Criterion.is_active.is_(True)).order_by(Criterion.id)))
    values = defaultdict(list)
    for score in db.scalars(select(Score).join(EvaluationReview, and_(
        EvaluationReview.idea_id == Score.idea_id, EvaluationReview.evaluator_id == Score.evaluator_id
    )).where(Score.idea_id.in_(pending_ids))):
        values[score.idea_id, score.criterion_id].append(score.value)
    rows = []
    for idea in pending:
        scores = [review.weighted_score for review in reviews[idea.id]]
        spread = round(max(scores) - min(scores), 2) if scores else None
        recommendations = {review.recommendation for review in reviews[idea.id]}
        rows.append(dict(idea=idea, scores=scores, spread=spread,
                         total=mean(scores) if scores else None,
                         flagged=(spread is not None and spread >= SCORE_SPREAD) or len(recommendations) > 1,
                         cells=[mean(values[idea.id, criterion.id]) if values[idea.id, criterion.id] else None
                                for criterion in criteria]))
    rows.sort(key=lambda row: (row['total'] is None, -(row['total'] or 0), row['idea'].id))
    flags = [row for row in rows if row['flagged']]
    axes = {criterion.name.casefold(): index for index, criterion in enumerate(criteria)}
    impact_index = axes.get('expected impact', axes.get('impact'))
    feasibility_index = axes.get('feasibility')
    positions = []
    if impact_index is not None and feasibility_index is not None:
        for index, row in enumerate(rows, 1):
            impact, feasibility = row['cells'][impact_index], row['cells'][feasibility_index]
            if impact is not None and feasibility is not None:
                positions.append((index, row['idea'], feasibility, impact))
    history = [idea for idea in ideas if idea.status in FINAL]
    today = now()
    month_start = today.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    decisions_this_month = db.scalar(select(func.count(StatusEvent.id)).where(
        StatusEvent.to_status.in_(('approved', 'rejected')), StatusEvent.created_at >= month_start))
    totals = [row['total'] for row in rows if row['total'] is not None]
    return dict(rows=rows, flags=flags, criteria=criteria, history=history, positions=positions,
                shortlist=[row for row in rows if row['total'] is not None and not row['flagged']][:3],
                metrics=[('Ready for decision', len(pending), 'Completed evaluations'),
                         ('Panel disagreements', len(flags), 'Split recommendations or ≥2 point spread'),
                         ('Decisions this month', decisions_this_month, 'Approvals and rejections'),
                         ('Average score', f'{mean(totals) / 2:.1f} / 5' if totals else '—', 'Across cases awaiting decision')])
