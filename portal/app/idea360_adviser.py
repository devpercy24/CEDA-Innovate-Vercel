"""Grounded, deterministic retrieval adviser; never substitutes for human evaluation.

Knowledge playbooks are curated local source material, not live market research or
model training. All figures come from the applicant's validated answers.
"""
from functools import lru_cache
from pathlib import Path
from decimal import Decimal, InvalidOperation
import re
import json

@lru_cache(maxsize=1)
def playbooks():
    return json.loads((Path(__file__).parent/'knowledge'/'sector_playbooks.json').read_text(encoding='utf-8'))

TOPIC_SIGNALS = {
    'Livestock and animal farming': (r'\bcattle\b',r'\bcow\b',r'\bcows\b',r'\bgoat',r'\bpoultry\b',r'\bchicken',r'\bherd',r'\bmilk\b',r'\bbeef\b',r'\blivestock\b'),
    'Crop production and horticulture': (r'\bcrop',r'\bvegetable',r'\bmaize\b',r'\bplant',r'\bgreenhouse',r'\bharvest'),
    'Water management and irrigation': (r'\birrigat',r'\bwater-saving\b',r'\bwater supply',r'\bpump'),
    'Transport and logistics': (r'\bdelivery',r'\bcourier',r'\btransport',r'\blogistic',r'\bfleet'),
    'Waste recovery and recycling': (r'\brecycl',r'\bwaste\b',r'\breuse',r'\brefurbish'),
    'Education and training': (r'\bstudent',r'\bschool',r'\btraining',r'\blearning'),
    'Digital systems and automation': (r'\bapp\b',r'\bsoftware',r'\bplatform',r'\bautomati',r'\bdigital'),
    'Renewable energy': (r'\bsolar',r'\bwind power',r'\brenewable',r'\bbattery'),
    'Financial services': (r'\bpayment',r'\bbank',r'\bfinance',r'\bsaving',r'\bloan'),
    'Health services': (r'\bhealth',r'\bclinic',r'\bpatient',r'\bmedical'),
}

def find_proposal_topics(answers):
    """Use the applicant's actual words, not the sector alone, for tailored advice."""
    text=' '.join(str(answers.get(k,'')) for k in ('title','problem','solution','impact')).lower()
    return [topic for topic,patterns in TOPIC_SIGNALS.items()
            if any(re.search(pattern,text) for pattern in patterns)]

def advice_for(answers):
    sector=answers.get('sector','other')
    pack=playbooks().get(sector,playbooks()['other'])
    topics=find_proposal_topics(answers)
    actions=list(pack['actions'])
    questions=list(pack['questions'])
    strengths=[]
    gaps=[]
    title=str(answers.get('title','Your idea')).strip()[:160]
    if answers.get('evidence')=='pilot':
        strengths.append('Pilot sales or signed customer interest have been identified; retain the supporting evidence.')
    elif answers.get('evidence')=='interviews':
        strengths.append('Customer interviews are a useful starting point for validating demand.')
        actions.insert(0,'Record interview counts, customer objections and evidence of willingness to pay.')
    elif answers.get('evidence')=='desk':
        gaps.append('Published or secondary research alone does not establish local customer demand.')
        actions.insert(0,'Interview potential paying customers in your selected market.')
    elif answers.get('evidence')=='assumption':
        gaps.append('The proposed market has not yet been tested with customers.')
        actions.insert(0,'Validate demand with customer interviews or a small paid trial before scaling.')
    if answers.get('competitors') in ('none','unsure'):
        gaps.append('Competing and substitute solutions need a closer comparison.')
        questions.append('Why would customers switch from current manual, informal or alternative methods?')
    if answers.get('permits')=='unsure':
        gaps.append('Applicable regulatory approvals have not been confirmed.')
        actions.append('Contact the relevant regulator and document which approvals are required.')
    if sector=='agriculture' and 'Water management and irrigation' in topics:
        if answers.get('water_source')=='unknown':
            gaps.append('Water source and reliability have not been confirmed.')
        if answers.get('land_access') in ('unknown','permission'):
            gaps.append('Land access or land-use permission is not yet secured.')
    try:
        cost=Decimal(str(answers['startup_cost']))
        available=Decimal(str(answers['funding_available']))
        revenue=Decimal(str(answers['monthly_revenue']))
        monthly_cost=Decimal(str(answers['monthly_cost']))
        if cost>available:
            gap=cost-available
            gaps.append('The stated startup funding gap is BWP '+f'{gap:,.2f}'+'.')
            actions.append('Identify how the startup funding gap would be closed before committing spending.')
        if revenue<=monthly_cost:
            gaps.append('Expected monthly running costs equal or exceed expected monthly sales.')
            actions.append('Validate unit economics, prices, volume and recurring expenses with a conservative scenario.')
        else:
            strengths.append('Projected monthly sales exceed projected running costs, based on applicant estimates only.')
    except (KeyError,InvalidOperation,TypeError,ValueError):
        pass
    # Specific next steps follow user-authored topic cues, rather than fixed templates.
    tailored = {
      'Livestock and animal farming':'For this livestock-related idea, describe the target animal group, relevant husbandry or veterinary support, and a small-scale field test.',
      'Crop production and horticulture':'For this crop-related idea, test seasonal demand, yields, input prices and distribution for the actual crops mentioned.',
      'Water management and irrigation':'For this water-related proposal, verify water access and measure the proposed improvement against the current practice.',
      'Transport and logistics':'For this logistics proposal, map the routes, delivery frequency, handling requirements and cost per completed service.',
      'Waste recovery and recycling':'For this recovery proposal, track input volumes, safe handling, recovered output quality and reliable purchasers.',
      'Education and training':'For this education proposal, define the learners, a practical learning outcome and a small delivery pilot.',
      'Digital systems and automation':'For this digital proposal, test a working prototype on the devices your intended customers actually use.',
      'Renewable energy':'For this energy proposal, validate load requirements, installation conditions, maintenance and replacement costs.',
      'Financial services':'For this financial proposal, validate payment flows, customer safeguards, fraud risks and relevant approvals.',
      'Health services':'For this health-related proposal, document qualified oversight, user safety and any medical-data requirements.',
    }
    for topic in topics[:3]:actions.insert(0,tailored[topic])
    if topics:
        questions.insert(0,'What evidence would prove the proposed '+topics[0].lower()+' solution works better than the current approach?')
    if answers.get('main_risk'):
        questions.append('How will you monitor and reduce the chosen main risk before launch?')
    if answers.get('location')=='undecided':
        gaps.append('The proposed operating location has not yet been selected.')
    return {'idea_title':title,'sector_focus':(' / '.join(topics[:2]) if topics else pack['focus']), 'proposal_topics':topics[:4],
            'strengths':strengths[:4], 'gaps':gaps[:6],
            'actions':list(dict.fromkeys(actions))[:7],
            'review_questions':list(dict.fromkeys(questions))[:6],
            'source':'Sector guidance library + applicant information',
            'evidence_status':'Guidance is based on supplied answers. Independent market and regulatory verification remains necessary.'}
