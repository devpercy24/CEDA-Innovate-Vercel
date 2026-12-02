"""Read model for the applicant dashboard.

Everything the redesigned dashboard shows is derived here from existing tables
(ideas, status events, feedback, Idea 360 answers, attachments). Nothing is
stored. Where the portal has no hard rule, the planning constants below are the
single place to change it.
"""
from datetime import datetime, timedelta, timezone
from statistics import mean
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import func, select

from .models import (
    Attachment, Feedback, Idea, Idea360Answer, Idea360Site, IdeaJourney,
    StatusEvent, User, now,
)

# Data-derived review statistics require a minimum sample. The briefing does
# not supply a target decision SLA or mandatory applicant reply deadline.
MIN_SAMPLES_FOR_TYPICAL = 3

STAGES = ['Submission', 'Review', 'Feedback', 'Decision', 'Award']

# status -> index of the stage the idea is currently in (5 = everything done)
CURRENT_STAGE = {
    'draft': 0, 'submitted': 1, 'under_review': 1, 'resubmitted': 1,
    'feedback_requested': 2, 'review_complete': 3, 'rejected': 3,
    'approved': 4, 'awarded': 5,
}
FINAL = ('approved', 'awarded', 'rejected')
CAN_MESSAGE = ('feedback_requested', 'resubmitted', 'review_complete',
               'approved', 'awarded', 'rejected')

STATUS_LABEL = {
    'draft': 'Draft', 'submitted': 'Submitted', 'under_review': 'Under review',
    'feedback_requested': 'Feedback requested', 'resubmitted': 'Resubmitted',
    'review_complete': 'Review complete', 'approved': 'Approved',
    'awarded': 'Awarded', 'rejected': 'Not approved',
}
# colour family used by the status badges in the template
STATUS_TONE = {
    'feedback_requested': 'amber', 'draft': 'grey', 'submitted': 'blue',
    'under_review': 'blue', 'resubmitted': 'blue', 'review_complete': 'blue',
    'approved': 'green', 'awarded': 'green', 'rejected': 'grey',
}


def _fmt(d):
    return f'{d.day} {d:%b}' if d else ''


def local_now():
    try:
        return datetime.now(ZoneInfo('Africa/Gaborone'))
    except ZoneInfoNotFoundError:
        return datetime.now(timezone(timedelta(hours=2)))


def greeting():
    hour = local_now().hour
    return 'Good morning' if hour < 12 else 'Good afternoon' if hour < 18 else 'Good evening'


def _first(events, *statuses):
    return next((e.created_at for e in events if e.to_status in statuses), None)


def stage_states(status):
    if status == 'rejected':
        return ['done', 'done', 'done', 'done', 'todo']
    current = CURRENT_STAGE.get(status, 0)
    return ['done' if i < current else 'current' if i == current else 'todo'
            for i in range(5)]


def _typical_review_days(db):
    """Mean days from creation to first review action, across all ideas."""
    rows = db.execute(
        select(Idea.created_at, func.min(StatusEvent.created_at))
        .join(StatusEvent, StatusEvent.idea_id == Idea.id)
        .where(StatusEvent.to_status.in_(('under_review', 'feedback_requested')))
        .group_by(Idea.id, Idea.created_at)
    ).all()
    days = [(end - start).total_seconds() / 86400 for start, end in rows if end >= start]
    return round(mean(days)) if len(days) >= MIN_SAMPLES_FOR_TYPICAL else None


def _readiness(idea, answers, file_count, site_count):
    def num(key):
        try:
            return float(answers.get(key) or 0)
        except ValueError:
            return 0
    checks = [
        ('Problem defined', 'Define the problem', len((idea.problem or '').strip()) >= 15),
        ('Solution described', 'Describe your solution', len((idea.solution or '').strip()) >= 15),
        ('Impact explained', 'Explain the impact', len((idea.impact or '').strip()) >= 15),
        ('Evidence attached', 'Attach evidence',
         file_count > 0 or answers.get('evidence') in ('pilot', 'interviews')),
        ('Cost estimate added', 'Add a cost estimate', num('startup_cost') > 0),
        ('Location selected', 'Select a location',
         site_count > 0 or answers.get('location') not in (None, '', 'undecided')),
    ]
    items = [{'label': done_label if ok else todo_label, 'done': ok}
             for done_label, todo_label, ok in checks]
    pending = [i for i in items if not i['done']][:2]
    done = [i for i in items if i['done']][:4 - len(pending)]
    percent = round(100 * sum(i['done'] for i in items) / len(items))
    return {'percent': percent, 'items': done + pending,
            'dash': round(percent * 2.64, 1)}  # circle r=42 -> circumference ~263.9


def _hero(idea, ctx):
    ref, sub = idea.reference, ctx['submitted_on']
    chat = ('Chat with a consultant', '/chat')
    view = ('View submission', f'/ideas/{idea.id}')
    s = idea.status
    if s == 'draft':
        step = ctx['journey_step']
        return dict(pill='Draft', headline='Finish your idea to send it for review',
                    body=f'You are on step {step} of 5. Complete the remaining steps and submit when ready.',
                    primary=('Continue Idea 360', f'/journey/{idea.id}/{step}'), secondary=None)
    if s == 'submitted':
        return dict(pill='Submitted', headline='Your idea is waiting for a reviewer',
                    body=f'We received it on {sub}. The review team will update the application when it is assigned.',
                    primary=view, secondary=chat)
    if s in ('under_review', 'resubmitted'):
        return dict(pill='In review', headline='Your idea is being reviewed',
                    body='Evaluators are scoring your idea. We will message you if they need anything.',
                    primary=view, secondary=chat)
    if s == 'feedback_requested':
        note = (ctx['latest_message'] or {}).get('text', '')
        ask = (note[:140].rstrip() + '…') if len(note) > 140 else note
        body = f'{ask} ' if ask else 'The evaluator asked for more detail. '
        body += 'Review the feedback and reply through the portal.'
        return dict(pill='In feedback', headline='Your idea needs one more detail', body=body,
                    primary=('Respond now', '#reply'), secondary=chat)
    if s == 'review_complete':
        return dict(pill='Review complete', headline='Review complete. A decision is next',
                    body='The adjudication panel is making its decision.', primary=view, secondary=chat)
    if s == 'approved':
        return dict(pill='Approved', headline='Your idea was approved',
                    body='Your award is being prepared. We will confirm next steps here.',
                    primary=view, secondary=chat)
    if s == 'awarded':
        return dict(pill='Awarded', headline='Your award has been granted',
                    body=f'{ref} is complete. A consultant can walk you through next steps.',
                    primary=view, secondary=chat)
    return dict(pill='Decision made', headline='A decision was made on your idea',
                body='Open your submission to read the outcome and talk to a consultant about what to do next.',
                primary=view, secondary=chat)


def _next_steps(idea, ctx):
    s = idea.status
    if s == 'draft':
        rows = [('You finish the remaining steps', 'now'), ('You submit for review', ''),
                ('Evaluators score your idea', 'after assignment'), ('Adjudication panel decides', 'after review')]
    elif s == 'submitted':
        rows = [('A reviewer is assigned', 'pending'), ('Evaluators score your idea', 'after assignment'),
                ('Adjudication panel decides', 'after review'), ('Award and next steps', 'if approved')]
    elif s in ('under_review', 'resubmitted'):
        rows = [('Evaluators score your idea', 'in progress'),
                ('They may ask you for details', 'if needed'),
                ('Adjudication panel decides', 'after review'), ('Award and next steps', 'if approved')]
    elif s == 'feedback_requested':
        rows = [('You reply with the details', 'action required'),
                ('Evaluators re-score', 'after reply'),
                ('Adjudication panel decides', 'after review'), ('Award and next steps', 'if approved')]
    elif s == 'review_complete':
        rows = [('Adjudication panel decides', 'pending'), ('You hear the outcome', 'when confirmed'),
                ('Award and next steps', 'if approved')]
    elif s == 'approved':
        rows = [('Award is prepared', 'in progress'), ('CEDA confirms next steps', 'when available')]
    elif s == 'awarded':
        rows = [('Award granted', ctx['decision_date'] or ''), ('Talk to a consultant about next steps', '')]
    else:
        rows = [('Decision recorded', ctx['decision_date'] or ''),
                ('Talk to a consultant about next steps', '')]
    return [{'label': a, 'when': b, 'current': i == 0} for i, (a, b) in enumerate(rows)]


ACTIVITY = {
    'submitted': ('Idea submitted', None, 'done'),
    'under_review': ('Review started', 'Evaluators are scoring it', 'done'),
    'resubmitted': ('Idea resubmitted', 'Back with evaluators', 'done'),
    'review_complete': ('Review completed', 'Awaiting the panel decision', 'done'),
    'approved': ('Idea approved', 'Award is being prepared', 'done'),
    'awarded': ('Award granted', None, 'done'),
    'rejected': ('Decision recorded', 'Open the idea for the outcome', 'quiet'),
}


def _activity(ideas, events_by_idea, limit=4):
    rows = []
    for idea in ideas:
        evs = events_by_idea.get(idea.id, [])
        if not any(e.to_status == 'submitted' for e in evs) and idea.status != 'draft':
            rows.append((idea.created_at, 'Idea submitted', f'Reference {idea.reference}', 'done'))
        for e in evs:
            if e.to_status == 'feedback_requested':
                waiting = idea.status == 'feedback_requested' and e is next(
                    x for x in reversed(evs) if x.to_status == 'feedback_requested')
                rows.append((e.created_at, 'Feedback requested',
                             'Reply needed' if waiting else 'You replied', 'action' if waiting else 'done'))
            elif e.to_status in ACTIVITY:
                title, sub, tone = ACTIVITY[e.to_status]
                rows.append((e.created_at, title, sub or f'Reference {idea.reference}', tone))
    rows.sort(key=lambda r: r[0], reverse=True)
    return [{'title': t, 'sub': s, 'date': _fmt(d), 'tone': tone} for d, t, s, tone in rows[:limit]]


def applicant_dashboard(db, user, ideas, selected_id=None):
    """Return the template context for the applicant dashboard."""
    today = now()
    ids = [i.id for i in ideas]
    events_by_idea = {i: [] for i in ids}
    if ids:
        for e in db.scalars(select(StatusEvent).where(StatusEvent.idea_id.in_(ids))
                            .order_by(StatusEvent.created_at, StatusEvent.id)):
            events_by_idea[e.idea_id].append(e)

    pending = [i for i in ideas if i.status == 'feedback_requested']
    by_id = {i.id: i for i in ideas}
    idea = by_id.get(selected_id) or (pending[0] if pending else (ideas[0] if ideas else None))

    base = {
        'greeting': greeting(), 'pending_replies': len(pending), 'idea': None,
        'tabs': [], 'cards': [], 'activity': _activity(ideas, events_by_idea),
    }
    for i in ideas:
        states = stage_states(i.status)
        base['cards'].append({
            'id': i.id, 'title': i.title, 'reference': i.reference,
            'label': STATUS_LABEL.get(i.status, i.status), 'tone': STATUS_TONE.get(i.status, 'grey'),
            'states': states, 'selected': idea is not None and i.id == idea.id,
        })
    base['tabs'] = [{'id': c['id'], 'title': c['title'], 'selected': c['selected']} for c in base['cards'][:5]]
    if not idea:
        base['subtitle'] = 'Start your first idea. It takes about seven minutes.'
        return base

    evs = events_by_idea[idea.id]
    submitted_at = _first(evs, 'submitted') or idea.created_at
    review_at = _first(evs, 'under_review', 'feedback_requested')
    feedback_at = _first(evs, 'feedback_requested')
    decision_at = _first(evs, 'approved', 'rejected', 'review_complete')
    award_at = _first(evs, 'awarded')
    states = stage_states(idea.status)
    est = {}  # Do not invent official completion dates.
    actual = {0: submitted_at, 1: review_at, 2: feedback_at, 3: decision_at, 4: award_at}
    stages = []
    for n, name in enumerate(STAGES):
        d = actual[n] if states[n] != 'todo' else None
        stages.append({'name': name, 'state': states[n], 'date': _fmt(d),
                       'est': f'Est. {_fmt(est[n])}' if states[n] == 'todo' and n in est else ''})
    final = idea.status in FINAL
    in_flight = idea.status not in ('draft',) and not final

    # feedback thread -------------------------------------------------------
    msgs = list(db.scalars(select(Feedback).where(Feedback.idea_id == idea.id).order_by(Feedback.id)))
    from_staff = [m for m in msgs if m.author_id != idea.owner_id]
    latest = from_staff[-1] if from_staff else None
    author = db.get(User, latest.author_id) if latest else None
    latest_message = ({'text': latest.message, 'date': _fmt(latest.created_at),
                       'role': (author.role.title() if author else 'Evaluator')} if latest else None)

    # decision card -----------------------------------------------------------
    review_days = (review_at - submitted_at).days if review_at else None
    typical = _typical_review_days(db)
    decision = None
    if idea.status != 'draft':
        decision = {
            'label': 'Decision' if final else 'Decision status',
            'date': _fmt(decision_at or award_at) if final else 'Pending',
            'day_text': 'Decided' if final else 'No published timeline',
            'value': 100 if final else (20 * sum(v == 'done' for v in states) + 10),
            'review_days': review_days, 'typical': typical,
            'faster': review_days is not None and typical is not None and review_days < typical,
            'ref': f'{idea.reference} · Submitted {_fmt(submitted_at)}',
        }

    step = db.scalar(select(IdeaJourney.current_step).where(IdeaJourney.idea_id == idea.id)) or 1
    ctx = {
        'submitted_on': _fmt(submitted_at), 'journey_step': step,
        'latest_message': latest_message, 'decision_date': _fmt(decision_at or award_at),
    }

    answers = {a.question_key: a.answer for a in db.scalars(
        select(Idea360Answer).where(Idea360Answer.idea_id == idea.id))}
    file_count = db.scalar(select(func.count()).select_from(Attachment).where(Attachment.idea_id == idea.id)) or 0
    site_count = db.scalar(select(func.count()).select_from(Idea360Site).where(Idea360Site.idea_id == idea.id)) or 0

    waiting = len(pending)
    if waiting:
        action = 'One action is waiting for you.' if waiting == 1 else f'{waiting} actions are waiting for you.'
    else:
        action = 'Nothing needs your attention right now.'
    base.update({
        'idea': idea, 'status_label': STATUS_LABEL.get(idea.status, idea.status),
        'hero': _hero(idea, ctx), 'stages': stages, 'decision': decision,
        'tracker': {'show_today': in_flight, 'today': _fmt(today),
                    'reply_by': ''},
        'readiness': _readiness(idea, answers, file_count, site_count),
        'message': latest_message, 'staff_message_count': len(from_staff),
        'can_message': idea.status in CAN_MESSAGE, 'awaiting_reply': idea.status == 'feedback_requested',
        'next_steps': _next_steps(idea, ctx),
        'subtitle': action,
    })
    return base
