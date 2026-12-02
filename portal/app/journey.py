"""Idea 360 guided intake: finite steps, validated choices, transparent calculations.

The engine never guesses market facts, location suitability or funding approvals.
All values are applicant-provided assumptions, not CEDA endorsements.
"""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from fastapi import HTTPException

SECTORS = [
    ('agriculture', 'Agriculture, livestock & agritech'), ('energy', 'Energy & sustainability'),
    ('digital', 'Digital products & services'), ('manufacturing', 'Manufacturing'),
    ('health', 'Health & wellbeing'), ('finance', 'Financial inclusion'),
    ('services', 'Services & community'), ('other', 'Other innovation'),
]
CUSTOMERS = [('households','Households'),('farmers','Farmers & growers'),('smes','Small businesses'),('enterprises','Established businesses'),('public','Public institutions'),('other','Other groups')]
COMPETITORS = [('local','Existing local providers'),('imports','Imported alternatives'),('manual','Manual or informal solutions'),('none','No direct competitor identified'),('unsure','Not sure yet')]
EVIDENCE = [('pilot','Pilot sales / signed interest'),('interviews','Customer interviews'),('desk','Secondary research'),('assumption','Not validated yet')]
CHANNELS = [('direct','Direct sales'),('online','Online / mobile'),('resellers','Retailers / agents'),('b2b','Institutional contracts'),('mixed','Several channels')]
LOCATIONS = [('gaborone','Gaborone'),('south_east','South-East'),('kweneng','Kweneng'),('southern','Southern'),('central','Central'),('north_east','North-East'),('north_west','North-West'),('ghanzi','Ghanzi'),('kgatleng','Kgatleng'),('kgalagadi','Kgalagadi'),('countrywide','Across Botswana'),('undecided','Not decided')]
RISKS = [('finance','Capital or cash-flow shortfall'),('market','Low customer adoption'),('delivery','Supplier or delivery delays'),('permits','Permits and regulatory clearance'),('staff','Skills and staffing'),('environment','Water, climate or environmental factors'),('other','Another challenge')]
WATER = [('borehole','Borehole'),('surface','Surface / river'),('municipal','Municipal supply'),('harvest','Rainwater harvesting'),('unknown','Still assessing')]
LAND = [('owned','Owned / secured'),('leased','Leased'),('permission','Permission being sought'),('unknown','Still assessing')]

STEPS = [
    {'id':1, 'title':'Your idea', 'eyebrow':'THE FOUNDATION', 'subtitle':'Tell us what you want to change.', 'duration':'About 2 minutes'},
    {'id':2, 'title':'Market & location', 'eyebrow':'THE OPPORTUNITY', 'subtitle':'Choose the people and places that matter.', 'duration':'About 1 minute'},
    {'id':3, 'title':'Delivery & risk', 'eyebrow':'THE PLAN', 'subtitle':'Outline your starting point and key uncertainty.', 'duration':'About 1 minute'},
    {'id':4, 'title':'Costs & returns', 'eyebrow':'THE BUSINESS CASE', 'subtitle':'Enter your estimates in Botswana pula (BWP).', 'duration':'About 1 minute'},
    {'id':5, 'title':'Review & submit', 'eyebrow':'THE FINAL CHECK', 'subtitle':'Add the impact, check the details and submit.', 'duration':'About 2 minutes'},
]

FIELDS = {
    1:('title','sector','problem','solution'),
    2:('customers','competitors','evidence','channel','location','alternate_location','water_source','land_access'),
    3:('project_months','team_size','main_risk','permits'),
    4:('startup_cost','funding_available','monthly_revenue','monthly_cost'),
    5:('impact',),
}
CHOICES = {
    'sector':SECTORS,'customers':CUSTOMERS,'competitors':COMPETITORS,
    'evidence':EVIDENCE,'channel':CHANNELS,'location':LOCATIONS,'alternate_location':LOCATIONS,
    'water_source':WATER,'land_access':LAND,
    'project_months':[(str(x),f'{x} month'+('' if x==1 else 's')) for x in (1,3,6,9,12,18,24,36)],
    'team_size':[('1','Just me'),('2-5','2–5 people'),('6-10','6–10 people'),('10+','More than 10')],
    'main_risk':RISKS, 'permits':[('yes','Yes, already identified'),('no','Not required as far as I know'),('unsure','Need to check')]
}
REQUIRED = {
    1:('title','sector','problem','solution'),
    2:('customers','competitors','evidence','channel','location'),
    3:('project_months','team_size','main_risk','permits'),
    4:('startup_cost','funding_available','monthly_revenue','monthly_cost'),
    5:('impact',),
}
AMOUNTS = ('startup_cost','funding_available','monthly_revenue','monthly_cost')

def visible_fields(step,sector):
    fields=list(FIELDS[step]);
    if step==2 and sector!='agriculture':
        fields=[f for f in fields if f not in ('water_source','land_access')]
    return fields

def validate_step(step,values,sector='other'):
    """Strict server-side whitelist. Never trust the browser's selection lists."""
    if step not in FIELDS:raise HTTPException(404,'Unknown stage')
    validated={}
    allowed=visible_fields(step,sector)
    for key in allowed:
        value=values.get(key,'')
        if not isinstance(value,str):raise HTTPException(422,f'Invalid {key}')
        value=value.strip()
        if key in REQUIRED[step] and not value:raise HTTPException(422,f'Please complete {key.replace("_"," ")}')
        if key in CHOICES and value and value not in dict(CHOICES[key]):
            raise HTTPException(422,f'Choose a valid {key.replace("_"," ")} option')
        if key in AMOUNTS:
            try:num=Decimal(value)
            except InvalidOperation:raise HTTPException(422,f'Enter a valid BWP amount for {key}')
            if not num.is_finite() or not (0<=num<=Decimal('1000000000')):
                raise HTTPException(422,'Amounts must be between 0 and 1 billion BWP')
            value=str(num.quantize(Decimal('.01'),rounding=ROUND_HALF_UP))
        if key=='title' and not 5<=len(value)<=160:
            raise HTTPException(422,'Idea title must be 5–160 characters')
        if key in ('problem','solution','impact') and not 25<=len(value)<=2500:
            raise HTTPException(422,f'{key.title()} must contain 25–2500 characters')
        validated[key]=value
    if step==2 and sector=='agriculture':
        for key in ('water_source','land_access'):
            if not validated.get(key):raise HTTPException(422,'Please select both water and land readiness')
    return validated

def validate_complete(answers):
    sector=answers.get('sector','other')
    for step in range(1,6):
        validate_step(step,{k:answers.get(k,'') for k in visible_fields(step,sector)},sector)
    return True

def choice_label(key,value):return dict(CHOICES.get(key,())).get(value,value or 'Not supplied')

def summarize(answers):
    """Deterministic report: explicitly labels estimates and evidence gaps."""
    amounts={k:Decimal(answers[k]) for k in AMOUNTS}
    capital=amounts['startup_cost']; pledged=amounts['funding_available']
    monthly=amounts['monthly_revenue']-amounts['monthly_cost']
    funding_gap=max(Decimal('0'),capital-pledged)
    payback=(capital/monthly) if monthly>0 else None
    def money(x):return f'{x.quantize(Decimal(".01"),rounding=ROUND_HALF_UP):,.2f}'
    risks=[]
    evidence=answers.get('evidence')
    if evidence in ('assumption','desk'):
        risks.append({'level':'High' if evidence=='assumption' else 'Medium','title':'Customer demand','detail':'Validate willingness to pay with interviews or a paid pilot.'})
    if answers.get('permits')=='unsure':
        risks.append({'level':'Medium','title':'Regulatory readiness','detail':'Confirm applicable approvals before committing capital.'})
    if answers.get('sector')=='agriculture' and answers.get('water_source')=='unknown':
        risks.append({'level':'High','title':'Water availability','detail':'Verify supply, seasonal variability and permission to use the source.'})
    if funding_gap>0:
        risks.append({'level':'High','title':'Funding gap','detail':f'BWP {money(funding_gap)} is not covered by stated available funds.'})
    if monthly<=0:
        risks.append({'level':'High','title':'Operating position','detail':'Monthly operating costs equal or exceed projected revenue.'})
    if not risks:risks.append({'level':'Check','title':'Assumptions need validation','detail':'Collect quotations, market evidence and relevant approvals before investment.'})
    scenarios=[]
    for label,factor in [('Conservative',Decimal('.75')),('Base',Decimal('1')),('Optimistic',Decimal('1.25'))]:
        cash=amounts['monthly_revenue']*factor-amounts['monthly_cost']
        scenarios.append({'label':label,'monthly_cash':money(cash)})
    sector=answers.get('sector','other')
    return {
        'sector':choice_label('sector',sector),'market':choice_label('customers',answers['customers']),
        'competition':choice_label('competitors',answers['competitors']),
        'demand_evidence':choice_label('evidence',answers['evidence']),
        'location':choice_label('location',answers['location']),
        'alternate_location':choice_label('alternate_location',answers.get('alternate_location','')) if answers.get('alternate_location') else None,
        'timeline':choice_label('project_months',answers['project_months']),
        'main_risk':choice_label('main_risk',answers['main_risk']),
        'capital':money(capital),'available':money(pledged),'funding_gap':money(funding_gap),
        'monthly_revenue':money(amounts['monthly_revenue']), 'monthly_cost':money(amounts['monthly_cost']),
        'monthly_cash':money(monthly),
        'payback_months': (str((payback.quantize(Decimal('.1')))) if payback is not None else 'Not achievable from current monthly assumptions'),
        'scenarios':scenarios,'risks':risks,
        'advice':('Test on a small pilot before scaling; compare supplier quotations and confirm local regulations.'),
        'assumptions':'Applicant estimates only. Excludes taxes, debt payments, depreciation, financing and verified market conditions.',
    }
