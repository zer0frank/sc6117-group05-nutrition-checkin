"""A light, week-first planning workspace; the original logger stays separate."""
import hashlib
import html
import json
from copy import deepcopy
from datetime import timedelta

import streamlit as st

from constraints import DAYS, validate_bundle, workout_schema
from demo_data import catalog
from journal import accept, load_plan, local_day, monday, previous_training
from plan_ui import parse, show_report
from planner import FOOD_NAMES, NAMES, RECIPES, demo_history, generate_agent_week
from ui_language import check_detail, display, option_formatter, t

DAY_NAMES = dict(zip(DAYS,['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday']))
GEAR = {'bodyweight':'Bodyweight','dumbbell':'Dumbbells','barbell':'Barbell','bench':'Bench','squat_rack':'Squat rack','cable_machine':'Cable machine'}
ALLERGY_NAMES = {'milk':'Milk','egg':'Egg','fish':'Fish','shellfish':'Shellfish','tree_nuts':'Tree nuts','peanut':'Peanut','wheat':'Wheat','soy':'Soy','sesame':'Sesame'}
DIET_NAMES = {'vegan':'Vegan','vegetarian':'Vegetarian','pescatarian':'Pescatarian','gluten_free':'Gluten-free','dairy_free':'Dairy-free','halal':'Halal (certification required)'}
STYLE = '''<style>
[data-testid="stMainBlockContainer"] {max-width:1180px;padding-top:2rem;}
.week-hero {background:#edf5ef;border:1px solid #cbded1;border-radius:20px;padding:26px 30px;margin:0 0 22px;}
.week-eyebrow {color:#426b53;letter-spacing:.19em;font-size:12px;font-weight:700;}
.week-hero h1 {font-size:36px;color:#173c2b;margin:8px 0;}
.week-hero p {color:#4d6657;margin:0;line-height:1.7;}
.day-label {font-size:12px;letter-spacing:.06em;color:#607568;}
.day-state {font-size:17px;font-weight:700;margin:8px 0;color:#204834;}
.meal-card {border-left:4px solid #799f7f;padding:4px 14px;margin:8px 0 16px;}
.meal-card h4 {margin:0 0 5px;color:inherit;}
</style>'''


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()


def remember_edit(key):
    # Streamlit removes off-screen widget keys. Keep edits separate so day switches
    # do not silently erase a previous day's meal/weight changes.
    edits = dict(st.session_state.get('weekly_edits',{}))
    edits[key] = st.session_state[key]
    st.session_state['weekly_edits'] = edits


def settings(start):
    with st.expander(t('01  ·  Goals & constraints', '目标与限制'), expanded='weekly_candidate' not in st.session_state):
        a,b,c = st.columns(3)
        goal = a.selectbox(t('Goal for this week', '本周目标'),['Maintain','Cut','Bulk'],format_func=option_formatter(),key='weekly_goal')
        desired_days = b.number_input(t('Maximum training days per week', '每周最多训练天数'),min_value=0,max_value=6,value=3,key='weekly_day_limit')
        days = c.multiselect(t('Available training days', '可训练日期'),DAYS,default=['Mon','Wed','Fri'],format_func=lambda x, fmt=option_formatter():fmt(DAY_NAMES[x]),placeholder=t('Choose options','请选择'),key='weekly_days')
        equipment = st.multiselect(t('Available equipment', '可用器械'),list(GEAR),default=['bodyweight','dumbbell'],format_func=lambda x, fmt=option_formatter():fmt(GEAR[x]),placeholder=t('Choose options','请选择'),key='weekly_equipment')
        a,b = st.columns(2)
        allergies = a.multiselect(t('Allergens to avoid', '需避开的过敏原'),list(ALLERGY_NAMES),default=['peanut'],format_func=lambda x, fmt=option_formatter():fmt(ALLERGY_NAMES[x]),placeholder=t('Choose options','请选择'),key='weekly_allergens')
        diets = b.multiselect(t('Dietary preferences', '饮食偏好'),list(DIET_NAMES),default=['vegan'],format_func=lambda x, fmt=option_formatter():fmt(DIET_NAMES[x]),placeholder=t('Choose options','请选择'),key='weekly_diets')
        excluded = st.multiselect(t('Ingredients to exclude', '排除食材'),list(FOOD_NAMES),format_func=lambda x, fmt=option_formatter():fmt(FOOD_NAMES[x]),placeholder=t('Choose options','请选择'),key='weekly_excluded')
        a,b,c = st.columns(3)
        daily = a.number_input(t('Daily budget · SGD', '每日预算（新元）'),min_value=0.0,value=15.0,step=1.0,key='weekly_daily_budget')
        weekly = b.number_input(t('Weekly budget · SGD', '每周预算（新元）'),min_value=0.0,value=100.0,step=5.0,key='weekly_budget')
        rest = c.number_input(t('Minimum rest days per week', '每周至少休息天数'),min_value=1,max_value=7,value=2,key='weekly_rest')
        presets = {'Maintain':(2100,1800,80,70),'Cut':(1800,1600,80,70),'Bulk':(2400,2100,95,85)}
        tc,rc,tp,rp = presets[goal]
        a,b,c,d = st.columns(4)
        tc = a.number_input(t('Training-day calories · kcal', '训练日能量（kcal）'),min_value=1,value=tc,key='weekly_train_kcal_'+goal)
        rc = b.number_input(t('Rest-day calories · kcal', '休息日能量（kcal）'),min_value=1,value=rc,key='weekly_rest_kcal_'+goal)
        tp = c.number_input(t('Training-day minimum protein · g', '训练日最低蛋白质（g）'),min_value=0,value=tp,key='weekly_train_protein_'+goal)
        rp = d.number_input(t('Rest-day minimum protein · g', '休息日最低蛋白质（g）'),min_value=0,value=rp,key='weekly_rest_protein_'+goal)
        st.caption(t('Calorie checks allow ±10% of your target. Training and rest days use separate targets.', '训练日和休息日分别计算，能量允许上下浮动 10%。'))
        mode = st.radio(t('Training history source', '训练记录来源'),['Demo: built-in previous week','My training log','My history: paste completed workouts','No training history yet'],format_func=option_formatter(),key='weekly_history_mode',horizontal=True)
        previous = demo_history() if mode.startswith('Demo:') else None
        if mode.startswith('Demo:'):
            st.caption(t('Using fictional demo history: three exercises on Monday, Wednesday and Friday. This is not your actual training record.', '示例记录包含周一、周三和周五的三项训练动作。'))
        elif mode == 'My training log':
            previous, _ = previous_training(start)
            st.caption(t('Uses completed sets from the previous calendar week. For unequal sets, the baseline uses the lowest recorded repetitions and weight for each exercise that day.', '使用上周实际完成的训练组。同一天各组数据不同时，取该动作最低次数和重量。'))
            if previous is None:
                st.info(t('No sets recorded last week. Enter actual sets in Training or select an explicit history source.', '上周没有训练记录。请到训练日志补录，或选择其他记录来源。'))
        elif mode.startswith('My history:'):
            text = st.text_area(t('Completed workouts from last week (JSON)', '上周完成的训练（JSON）'),value=json.dumps(demo_history(),ensure_ascii=False,indent=2),height=220,key='weekly_history_json')
            confirmed = st.checkbox(t('I have replaced the example with my actual completed workouts', '我已填入自己实际完成的训练'),key='weekly_history_confirm')
            if confirmed:
                try:
                    previous = parse(text)
                    workout_schema(previous)
                except (ValueError,RecursionError) as err:
                    st.error('Previous-week history could not be checked: '+str(err)); previous = None
        else:
            st.info(t('You can preview a draft, but acceptance is blocked without a training baseline.', '补充训练记录后即可确认计划。'))
        with st.expander(t('Recovery, progression and health review', '恢复、训练进度与健康情况')):
            a,b,c = st.columns(3)
            streak = a.number_input(t('Maximum consecutive training days', '最多连续训练天数'),min_value=1,max_value=6,value=2,key='weekly_streak')
            volume = b.number_input(t('Maximum volume increase · %', '最大训练量增幅（%）'),min_value=0.0,max_value=100.0,value=20.0,key='weekly_volume')
            load = c.number_input(t('Maximum weight increase · %', '最大重量增幅（%）'),min_value=0.0,max_value=100.0,value=10.0,key='weekly_load')
            progression = st.slider(t('Requested weight increase this week · %', '本周预期重量增幅（%）'),0,50,0,key='weekly_progression')
            flags = st.multiselect(t('Conditions needing professional review', '需要专业评估的情况'),['Pain','Pregnancy','Existing health condition'],format_func=option_formatter(),placeholder=t('Choose options','请选择'),key='weekly_health')
    profile = dict(equipment=equipment,available_days=days,max_training_days=desired_days,min_rest_days=rest,
                   max_consecutive_days=streak,max_volume_increase_pct=volume,max_load_increase_pct=load,
                   allergens=allergies,dietary_preferences=diets,excluded_ingredients=excluded,
                   daily_budget_sgd=daily,weekly_budget_sgd=weekly,health_flags=flags,
                   nutrition_targets={'training':dict(min_kcal=tc*.9,max_kcal=tc*1.1,min_protein_g=tp),
                                      'rest':dict(min_kcal=rc*.9,max_kcal=rc*1.1,min_protein_g=rp)})
    return dict(profile=profile,previous=previous,progression=progression,goal=goal,history_source=mode)


def edited_candidate(original, revision, foods):
    """Derive the exact current plan before showing any totals or validity badge."""
    bundle = deepcopy(original)
    edits = st.session_state.get('weekly_edits',{})
    for d in bundle['workout']['days']:
        for e in d['exercises']:
            for field in ('sets','reps','weight_kg'):
                e[field] = edits.get(f'edit_{revision}_{d["day"]}_{e["id"]}_{field}',e[field])
    recipe_map = dict(RECIPES)
    for day in bundle['meals']['days']:
        for i,meal in enumerate(day['meals']):
            key = f'meal_{revision}_{day["day"]}_{i}'
            name = edits.get(key+'_recipe',meal['name'])
            factor = edits.get(key+'_portion',1.0)
            if name != meal['name']:
                original_energy = sum(foods[x['id']]['kcal']*x['servings'] for x in meal['ingredients'])
                parts = recipe_map[name]
                raw_energy = sum(foods[iid]['kcal']*amount for iid,amount in parts)
                meal['name'] = name
                meal['ingredients'] = [dict(id=iid,servings=amount*original_energy/raw_energy) for iid,amount in parts]
            for item in meal['ingredients']: item['servings'] *= factor
    return bundle


def weekly_planner():
    st.markdown(STYLE,unsafe_allow_html=True)
    st.title(t("Weekly planner", '每周计划'))
    st.caption(t("Meal prices and nutrition in the planning catalog are teaching estimates.", '餐食价格和营养值为估算值。'))
    start = st.selectbox(t("Week beginning", '起始周一'), [monday(local_day()) + timedelta(weeks=n) for n in (0,1,2)], format_func=t(lambda d:d.strftime("%d %b %Y"),lambda d:d.isoformat()))
    saved_revision, saved_bundle = load_plan(start)
    if saved_bundle:
        with st.expander(t(f"Saved plan · version {saved_revision}", f"已保存计划 · 第 {saved_revision} 版")):
            for workout, meals in zip(saved_bundle['workout']['days'],saved_bundle['meals']['days']):
                st.write(workout['day']+" · "+("Training" if workout['exercises'] else "Rest")+" · "+", ".join(m['name'] for m in meals['meals']))
            st.download_button(t("Export saved plan", '导出已保存的计划'), json.dumps(saved_bundle, indent=2), "saved-week.json", "application/json")
    inputs = settings(start)
    stalled = inputs['history_source']=='My training log' and previous_training(start)[1]
    if stalled:
        st.info(t('Your last two logged sessions were partial. This draft holds working weights and proposes a deload.', '最近两次训练均为部分完成。本周建议维持重量并减少组数。'))
        inputs['progression'] = 0
    inputs['deload'] = st.checkbox(t('Schedule a deload week', '安排减量周'),value=stalled,key=f'deload_{start}_{stalled}',help='Remove one planned set per exercise, keeping at least one. The revised week must pass all checks.')
    signature = digest([start.isoformat(), inputs])
    if st.button(t('Generate my weekly plan', '生成本周计划'),type='primary',key='weekly_generate'):
        try:
            with st.spinner(t("Generating your training week…", "正在生成本周训练计划…")):
                bundle = generate_agent_week(inputs, start)
        except ValueError as err:
            st.session_state.pop("weekly_candidate", None)
            st.session_state.pop("weekly_accepted", None)
            st.error(display(str(err)))
            return
        st.session_state['weekly_base_revision'] = saved_revision
        bundle['context'] = dict(deload=inputs['deload'], goal=inputs['goal'],
                                 history_source=inputs['history_source'], data_source='synthetic_demo',
                                 workout_source='openai_agent')
        st.session_state['weekly_candidate'] = bundle
        st.session_state['weekly_signature'] = signature
        st.session_state['weekly_revision'] = st.session_state.get('weekly_revision',0)+1
        st.session_state['weekly_edits'] = {}
        st.session_state.pop('weekly_accepted',None)
    if 'weekly_candidate' not in st.session_state:
        st.info(t('Generate your plan when ready to see seven days of workouts and meals, a grocery list, and all constraint results.', '生成后可查看七天的训练、餐食和采购清单。'))
        return
    if st.session_state.get('weekly_signature') != signature:
        st.session_state.pop('weekly_accepted',None)
        st.warning(t('Your settings have changed and the previous plan is no longer current. Generate a new plan to apply your dates, budget and dietary limits.', '设置已更改，请重新生成计划。'))
        st.button(t('Accept this weekly plan', '确认本周计划'),disabled=True,key='weekly_accept')
        return
    foods = catalog()
    revision = st.session_state['weekly_revision']
    bundle = edited_candidate(st.session_state['weekly_candidate'],revision,foods)
    result = validate_bundle(bundle,foods)
    current_hash = digest(bundle)
    if st.session_state.get('weekly_accepted') != current_hash or not result['valid']:
        st.session_state.pop('weekly_accepted',None)
    active = sum(bool(d['exercises']) for d in bundle['workout']['days'])
    totals = {d['day']:d for d in result['meals'].get('daily_totals',[])}
    cost = sum(d['cost'] for d in totals.values())
    a,b,c,d = st.columns(4)
    a.metric(t('Training / rest', '训练日 / 休息日'),f'{active} / {7-active} '+t('days','天'))
    b.metric(t('Estimated meal cost', '预计餐费'),f'S${cost:.2f}' if totals else t('Incomplete','数据不全'))
    c.metric(t('Weekly budget', '每周预算'),f'S${inputs["profile"]["weekly_budget_sgd"]:.2f}')
    d.metric(t('Check status', '检查结果'),t('PASS · Ready','通过') if result['valid'] else t('FAIL · Needs changes','需修改'))
    if result['valid']: st.success(t('Both plans pass the current rules. Review each day or make changes to recheck them.', '各项检查均已通过，可按天查看或调整计划。'))
    else:
        st.error(t('This draft needs changes and cannot be accepted. See Constraint checks below for the reasons.', '请先处理下方未通过的检查项。'))
        failed = [c for kind in ['workout','meals'] for c in result[kind]['checks'] if c['status']=='FAIL']
        for check in failed[:3]: st.warning(display(check['code'])+' · '+check_detail(check['details'][0]))
    if active < inputs['profile']['max_training_days']:
        st.info(f'Your availability and rest rules allow {active} training days this week, fewer than your selected maximum.')
    st.subheader(t('02  ·  Your week at a glance', '本周概览'))
    for col,day in zip(st.columns(7),bundle['workout']['days']):
        with col.container(border=True):
            st.markdown(f'<div class="day-label">{day["day"].upper()}</div><div class="day-state">{display(DAY_NAMES[day["day"]])}</div>',unsafe_allow_html=True)
            st.write(display('Training day' if day['exercises'] else 'Rest day'))
            total = totals.get(day['day'])
            st.caption(f'{total["kcal"]:.0f} kcal\n\nS${total["cost"]:.2f}' if total else t('Meals need review','需检查餐食'))
    selected = st.radio(t('Choose a day', '选择日期'),DAYS,format_func=lambda x, fmt=option_formatter():fmt(DAY_NAMES[x]),horizontal=True,key='weekly_selected_day')
    panel = st.radio(t('Plan section', '计划内容'),['Workouts','Meal plan','Grocery list','Constraint checks'],horizontal=True,format_func=option_formatter(),key='weekly_panel',label_visibility='collapsed')
    day = next(d for d in bundle['workout']['days'] if d['day']==selected)
    if panel == 'Workouts':
        st.subheader(display(DAY_NAMES[selected])+' · '+display('Training day' if day['exercises'] else 'Rest & recovery'))
        if not day['exercises']: st.info(t('No strength workout is scheduled today. Keep this time for recovery; meals use your rest-day targets.', '今天安排休息，餐食按休息日目标计算。'))
        for e in day['exercises']:
            with st.container(border=True):
                st.markdown('**'+display(NAMES.get(e['id'],e['name']))+'**')
                st.caption(t('Equipment: ','器械：')+', '.join(display(GEAR.get(x,x)) for x in e['equipment']))
                for col,field,label in zip(st.columns(3),('sets','reps','weight_kg'),('Sets','Reps per set','External weight · kg')):
                    key=f'edit_{revision}_{selected}_{e["id"]}_{field}'
                    if field=='weight_kg': col.number_input(display(label),min_value=0.0,value=float(e[field]),step=0.5,key=key,on_change=remember_edit,args=(key,))
                    else: col.number_input(display(label),min_value=1,value=int(e[field]),step=1,key=key,on_change=remember_edit,args=(key,))
    if panel == 'Meal plan':
        st.subheader(display(DAY_NAMES[selected])+' · '+display('Meal plan'))
        meal_day=next(d for d in bundle['meals']['days'] if d['day']==selected)
        if not meal_day['meals']: st.warning(t('The current ingredient catalog cannot meet all your dietary constraints. Add reviewed ingredients or recipes; allergy requirements will not be relaxed.', '现有食材无法满足所选饮食条件，请补充符合要求的食材或食谱。'))
        for i,meal in enumerate(meal_day['meals']):
            key=f'meal_{revision}_{selected}_{i}'
            kcal=sum(foods[x['id']]['kcal']*x['servings'] for x in meal['ingredients'])
            protein=sum(foods[x['id']]['protein_g']*x['servings'] for x in meal['ingredients'])
            money=sum(foods[x['id']]['cost']*x['servings'] for x in meal['ingredients'])
            st.markdown(f'<div class="meal-card"><h4>{t(["Breakfast","Lunch","Dinner"][i],["早餐","午餐","晚餐"][i])} · {html.escape(display(meal["name"]))}</h4><span>{kcal:.0f} kcal · {t("Protein","蛋白质")} {protein:.1f} g · S${money:.2f}</span></div>',unsafe_allow_html=True)
            st.caption(' / '.join(f'{display(FOOD_NAMES.get(x["id"],x["id"]))} {x["servings"]:.2f} servings (per serving: {foods[x["id"]]["serving"]})' for x in meal['ingredients']))
            a,b = st.columns([2,1])
            names=[name for name,_ in RECIPES]
            a.selectbox(t('Swap meal · rechecks automatically', '更换餐食'),names,format_func=option_formatter(),index=names.index(meal['name']),key=key+'_recipe',on_change=remember_edit,args=(key+'_recipe',))
            factor=st.session_state.get('weekly_edits',{}).get(key+'_portion',1.0)
            b.number_input(t('Portion multiplier', '份量倍数'),min_value=0.1,value=float(factor),step=0.1,key=key+'_portion',on_change=remember_edit,args=(key+'_portion',))
    if panel == 'Grocery list':
        st.subheader(t('03  ·  This week’s grocery list', '本周采购清单'))
        rows=[dict(Ingredient=display(FOOD_NAMES.get(iid,iid)),Reference_serving=foods[iid]['serving'],Servings=round(amount,2),Estimated_cost_SGD=round(amount*foods[iid]['cost'],2)) for iid,amount in result['meals'].get('grocery',{}).items()]
        if rows: st.dataframe(rows,column_config={k:display(k) for k in rows[0]},hide_index=True,width='stretch')
        else: st.info(t('The grocery list will appear once the meal plan contains complete data.', '补全餐食计划后即可查看采购清单。'))
        st.caption(t('Estimates cover portions consumed, not whole packages, waste or delivery. Grocery lists for failed drafts are for review only.', '费用按实际用量估算。'))
    if panel == 'Constraint checks':
        show_report('Workout constraints',result['workout'])
        show_report('Nutrition constraints',result['meals'])
        with st.expander(t('View full plan data', '查看完整计划数据')):
            st.json(bundle)
    st.divider()
    if st.button(t('Accept this weekly plan', '确认本周计划'),type='primary',disabled=not result['valid'] or st.session_state.get('weekly_accepted')==current_hash,key='weekly_accept'):
        try:
            accept(start,bundle,st.session_state['weekly_base_revision'])
            st.session_state['weekly_base_revision'] += 1
            st.session_state['weekly_accepted']=current_hash
        except ValueError as err:
            st.error(display(str(err)))
    if st.session_state.get('weekly_accepted')==current_hash and result['valid']:
        st.success(t('Saved for this week. Open Training to record your sets, or Diary to compare intake with your targets.', '本周计划已保存，可前往训练日志记录训练，或在日记中查看营养目标。'))
        st.download_button(t('Download checked weekly plan', '下载本周计划'),json.dumps(bundle,ensure_ascii=False,indent=2),'weekly-plan.json','application/json',key='weekly_download')
