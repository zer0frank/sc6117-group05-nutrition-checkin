"""Plan review screen alongside (not in place of) the original meal logger."""
import hashlib
import json

import streamlit as st

from constraints import validate_bundle
from demo_data import catalog, scenarios
from ui_language import check_detail, display, option_formatter, t


def parse(text):
    def bad_constant(value):
        raise ValueError(f'{value} is not a finite JSON number.')
    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('Duplicate JSON field: ' + key)
            result[key] = value
        return result
    return json.loads(text, parse_constant=bad_constant, object_pairs_hook=unique_pairs)


def show_report(title, result):
    st.subheader(display(title))
    passed = sum(c['status'] == 'PASS' for c in result['checks'])
    message = f'{"PASS" if result["valid"] else "FAIL"} — {passed}/{len(result["checks"])} checks passed'
    (st.success if result['valid'] else st.error)(t(message,f'已通过 {passed}/{len(result["checks"])} 项检查'))
    for c in result['checks']:
        with st.expander(f'{display(c["status"])} · {display(c["code"])}', expanded=c['status'] == 'FAIL'):
            for detail in c['details']: st.write(check_detail(detail))
            if c['suggestion']: st.info(t('How to fix: ', '修改建议：') + display(c['suggestion']))


def remember_check_draft():
    # Widget keys are removed when this page is hidden; retain the draft separately.
    st.session_state['check_draft_text'] = st.session_state['plan_json']


def plan_checks():
    st.title(t('Workout & meal plan checks', '训练与餐食计划检查'))
    st.caption(t('Review a full week before accepting a plan. Every edit automatically rechecks both plans.', '修改后会自动重新检查整周计划。'))
    st.warning(t('Demo rules and synthetic ingredient data. PASS means the supplied data meets these rules; it is not medical clearance or an allergen-free guarantee. Verify real product labels, prices and cross-contact information.', '示例使用模拟食材数据和检查规则。'))
    cases = scenarios()
    if 'plan_case' not in st.session_state:
        st.session_state['plan_case'] = st.session_state.get('loaded_case', cases[0]['name'])
    selected = st.selectbox(t('Demo scenario', '示例场景'), [c['name'] for c in cases], format_func=option_formatter(), key='plan_case')
    case = next(c for c in cases if c['name'] == selected)
    if st.session_state.get('loaded_case') != selected:
        st.session_state['check_draft_text'] = json.dumps(case['bundle'], indent=2)
        st.session_state['plan_json'] = st.session_state['check_draft_text']
        st.session_state['loaded_case'] = selected
        st.session_state.pop('accepted_plan', None)
    if 'plan_json' not in st.session_state:
        st.session_state['plan_json'] = st.session_state.get('check_draft_text', json.dumps(case['bundle'], indent=2))
    if st.button(t('Restore selected example', '恢复所选示例'), key='restore_check_example', help='Replace the editor contents with the selected demo scenario.'):
        st.session_state['plan_json'] = json.dumps(case['bundle'], indent=2)
        st.session_state['check_draft_text'] = st.session_state['plan_json']
        st.session_state.pop('accepted_plan', None)
    st.markdown(t('**Edit inputs, then click outside the editor to recheck.** Start with a scenario; the profile contains equipment, days, rest rules, budgets, allergies and preferences. The previous workout is the completed prior week.', '编辑后点击输入框外即可查看检查结果。'))
    raw = st.text_area(t('Profile and weekly plans (JSON)', '个人设置与每周计划（JSON）'), key='plan_json', height=340, on_change=remember_check_draft)
    st.session_state['check_draft_text'] = raw
    with st.expander(t('Input help and reviewed demo ingredients', '输入说明与示例食材')):
        st.write(t('Use Mon–Sun exactly once. An empty exercises list means rest. Sets/reps are positive integers; weight_kg is external weight (0 for bodyweight). Keep exercise IDs stable for history comparisons. Equipment must match the exercise catalog.', '周一至周日（Mon–Sun）各出现一次。动作列表留空表示休息。组数和次数为正整数，自重动作的 weight_kg 填 0。动作编号应与训练记录一致，器械应与动作目录一致。'))
        st.write(t('Meal ingredient servings multiply catalog cost and nutrition. Budgets use SGD per day and per seven-day week. Supported diets: vegan, vegetarian, pescatarian, gluten_free, dairy_free, halal (requires an explicit evidence tag). nutrition_targets={} means no targets requested; otherwise supply both training and rest ranges.', '食材份数用于计算费用和营养值。预算单位为新元。设置营养目标时，需同时填写训练日和休息日范围。'))
        st.write(t('Demo progression policy: +20% maximum repetitions/load-volume, +10% peak weight; these are configurable test thresholds, not medical recommendations. Missing history blocks acceptance.', '示例默认训练量增幅上限为 20%，重量增幅上限为 10%。确认计划前需提供上周记录。'))
        st.json(catalog())
    if not raw.strip():
        st.session_state.pop('accepted_plan', None)
        st.warning(t('No plan to check. Click "Restore selected example" above, or paste a complete plan into the editor. Acceptance stays disabled until a plan passes the checks.', '请恢复示例或粘贴完整计划。'))
        st.button(t('Accept checked plan', '确认计划'), disabled=True, key='accept_plan')
        return
    try:
        bundle = parse(raw)
        result = validate_bundle(bundle, catalog())
    except (ValueError, RecursionError) as err:
        st.session_state.pop('accepted_plan', None)
        if isinstance(err, json.JSONDecodeError):
            st.error(f'Invalid plan format at line {err.lineno}, column {err.colno}. Check JSON quotes, commas and brackets, or click "Restore selected example" to start again.')
        else:
            st.error('FAIL — input cannot be checked: ' + str(err))
        st.button(t('Accept checked plan', '确认计划'), disabled=True, key='accept_plan')
        return
    fingerprint = hashlib.sha256(json.dumps(bundle, sort_keys=True).encode()).hexdigest()
    accepted = st.session_state.get('accepted_plan')
    if accepted and (accepted != fingerprint or not result['valid']):
        st.session_state.pop('accepted_plan', None)
        st.info(t('Inputs changed. Previous acceptance was cleared; review the new results.', '输入已更改，请重新确认检查结果。'))
    if result['valid']:
        st.success(t('PASS — both plans satisfy the configured demo constraints. Ready for review and acceptance.', '检查通过，可以确认计划。'))
    else:
        st.error(t('FAIL — blocked draft. This plan cannot be accepted as compatible; resolve every failed check.', '请修正所有未通过的检查项。'))
    show_report('Workout constraint checker', result['workout'])
    show_report('Nutrition constraint checker', result['meals'])
    if result['meals'].get('daily_totals'):
        st.subheader(t('Calculated meal totals · SGD / kcal / protein g', '餐食合计（新元 / 千卡 / 蛋白质克数）'))
        st.dataframe(result['meals']['daily_totals'], column_config={k:display(k) for k in result['meals']['daily_totals'][0]}, hide_index=True)
        with st.expander(t('Draft grocery quantities · catalog servings', '采购份数')):
            st.json(result['meals']['grocery'])
    if st.button(t('Accept checked plan', '确认计划'), disabled=not result['valid'], key='accept_plan'):
        # Revalidate at the action boundary; never accept a cached/model-supplied flag.
        if validate_bundle(bundle, catalog())['valid']:
            st.session_state['accepted_plan'] = fingerprint
    if st.session_state.get('accepted_plan') == fingerprint and result['valid']:
        st.success(t('Accepted for this session — checks passed for these exact inputs.', '本次计划已确认。'))
        st.download_button(t('Download accepted demo plan', '下载已确认的计划'), json.dumps(bundle, indent=2), 'checked-plan.json', 'application/json')
    st.caption(t('Plan acceptance is session-only. Actual meal logging remains separate and does not certify a meal or plan as safe.', '确认结果仅在本次会话有效。'))
