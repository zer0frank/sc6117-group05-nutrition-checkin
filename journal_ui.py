from datetime import timedelta
from uuid import uuid4

import streamlit as st

from constraints import EXERCISES, validate_bundle
from core import FIELDS, portion_values, save, today
from demo_data import catalog
from journal import accept, day_plan, load_plan, local_day, meals_for_week, recent_meals, record_session, reschedule, session
from ui_language import check_detail, display, option_formatter, t


def target_summary(day, rows, bundle):
    if bundle:
        exercises, _, target = day_plan(bundle, day)
        if target is None:
            st.caption(t("No nutrition target was specified for this day.", '当天未设置营养目标。'))
            return
        kcal = sum(r['totals'][0] for r in rows)
        protein = sum(r['totals'][1] for r in rows)
        st.caption(t(f"{'Training' if exercises else 'Rest'} day · target {target['min_kcal']:.0f}–{target['max_kcal']:.0f} kcal · protein ≥ {target['min_protein_g']:g} g", f"{'训练日' if exercises else '休息日'}目标 · {target['min_kcal']:.0f}–{target['max_kcal']:.0f} kcal · 蛋白质 ≥ {target['min_protein_g']:g} g"))
        st.write(t(f"{max(0,target['min_kcal']-kcal):.0f} kcal to the lower energy target · {max(0,target['min_protein_g']-protein):.1f} g to the protein target", f"距离能量下限还差 {max(0,target['min_kcal']-kcal):.0f} kcal，距离蛋白质目标还差 {max(0,target['min_protein_g']-protein):.1f} g"))


def diary():
    st.title(t("Food diary", '饮食日记'))
    day = st.date_input(t("Review date", '查看日期'), value=local_day(), max_value=local_day())
    week = meals_for_week(day)
    rows = week[day.isoformat()]
    _, bundle = load_plan(day)
    target_summary(day, rows, bundle)
    for col, i in zip(st.columns(4), range(4)):
        col.metric(display(FIELDS[i]), f"{sum(r['totals'][i] for r in rows):.1f}")
    for row in rows:
        with st.expander(f"{row['name']} · {row['grams']:g} g"):
            st.write(dict(zip(map(display, FIELDS), row['totals'])))
            st.caption(row['source'])
    if not rows:
        st.info(t("No meals recorded on this date.", '当天还没有餐食记录。'))
    st.subheader(t("Week in review", '本周摄入'))
    summary = [{display("Date"): k, display("Meals"): len(v), **{display(label): round(sum(r['totals'][i] for r in v),1) if v else None
                for i,label in enumerate(FIELDS)}} for k,v in week.items()]
    st.dataframe(summary, hide_index=True, width="stretch")


def training():
    st.title(t("Training log", '训练日志'))
    today_date = local_day()
    if "training_date_input" not in st.session_state:
        st.session_state.training_date_input = st.session_state.get("training_date", today_date)
    day = st.date_input(t("Session date", "训练日期"), max_value=today_date, key="training_date_input")
    st.session_state.training_date = day
    revision, bundle = load_plan(day)
    status, saved = session(day)
    if bundle:
        exercises, _, _ = day_plan(bundle, day)
        kind = display("Training day" if exercises else "Rest day")
        st.markdown(f"**{day:%Y-%m-%d}　·　{kind}**")
        st.caption(t(f"Saved plan v{revision} · {status}", f"已保存计划 v{revision} · {display(status)}"))
    else:
        st.caption(t("Record completed sets to build a baseline for next week's plan.", '记录实际完成的组数，作为下周计划的依据。'))
        names = st.multiselect(t("Exercises", '训练动作'),sorted(EXERCISES), default=list(dict.fromkeys(row["Exercise"] for row in saved)),
                               placeholder=t("Choose options","选择动作"), format_func=lambda name, fmt=option_formatter():fmt(name.replace("_"," ").title()),key=f"manual_{day}")
        exercises = []
        for name in names:
            prior = [row["Set"] for row in saved if row["Exercise"]==name]
            count = st.number_input(display(name.replace("_"," ").title())+t(" · sets"," · 组数"),1,30,max(prior,default=3),key=f"manual_{day}_{name}")
            exercises.append(dict(id=name,name=name.replace("_"," ").title(),sets=count,weight_kg=0))
        if not exercises:
            return
    if not exercises:
        st.write(t("Scheduled rest day", '今天是休息日'))
        if saved:
            st.dataframe([{display(k): display(v.replace("_", " ").title()) if k=="Exercise" else v for k,v in row.items()} for row in saved], hide_index=True)
        return
    statuses = ["Completed", "Partial", "Missed"]
    prefix = f"session_{day}_{revision}"
    outcome = st.radio(t("Session outcome", '完成情况'), statuses, format_func=option_formatter(), index=statuses.index(status) if status in statuses else 0,
                       key=prefix+"status", horizontal=True)
    actual = []
    if outcome != "Missed":
        st.caption(t("Enter completed repetitions for each set. Leave skipped sets at zero.", '填写每组实际完成的次数，跳过的组填 0。'))
        for exercise in exercises:
            with st.container(border=True, key="exercise_card_"+exercise["id"]):
                st.subheader(display(exercise["name"]))
                headers = st.columns([0.65, 2, 2])
                for column, heading in zip(headers, (t("Set","组"), t("Reps","次数"), t("Weight (kg)","重量（kg）"))):
                    column.caption(heading)
                for n in range(1,exercise["sets"]+1):
                    old = next((x for x in saved if x["Exercise"]==exercise["id"] and x["Set"]==n), {})
                    key = f"{prefix}_{exercise['id']}_{n}"
                    row_label,a,b = st.columns([0.65, 2, 2], vertical_alignment="center")
                    row_label.write(f"**{n:02d}**")
                    reps = a.number_input(t(f"Set {n} · reps", f"第 {n} 组次数"),0,500,int(old.get("Reps",0)),key=key+"r",label_visibility="collapsed")
                    kg = b.number_input(t("Weight (kg)", '重量（kg）'),0.0,value=float(old.get("Weight (kg)",exercise["weight_kg"])),key=key+"w",label_visibility="collapsed")
                    if reps:
                        actual.append({"Exercise":exercise["id"],"Set":n,"Reps":reps,"Weight (kg)":kg})
    if outcome == "Completed" and len(actual) < sum(e["sets"] for e in exercises):
        st.caption(t("Record every set to mark the session completed, or select Partial.", '请记录每组次数，或选择“部分完成”。'))
    complete = outcome != "Completed" or len(actual) == sum(e["sets"] for e in exercises)
    if st.button(t("Save session", '保存训练'), type="primary", disabled=not complete):
        try:
            record_session(day,outcome,actual)
            st.rerun()
        except ValueError as err:
            st.error(display(str(err)))
    if status == "Missed" and bundle:
        options = [day+timedelta(days=i) for i in range(1,7-day.weekday())]
        options = [d for d in options if d>=local_day() and not day_plan(bundle,d)[0] and session(d)[0]=="Unlogged"]
        if not options:
            st.info(t("No later unlogged rest day remains this week.", '本周没有可用于补练的休息日。'))
            return
        dest = st.selectbox(t("Move missed session to", '补练日期'),options,format_func=lambda d:t(d.strftime("%a %d %b"),d.isoformat()))
        proposal = reschedule(bundle,day,dest)
        checks = validate_bundle(proposal,catalog())
        if checks["valid"]:
            st.write(t(f"{day:%a} becomes a rest day. The workout, planned meals and training targets move to {dest:%a}.", f"{day:%m/%d} 调整为休息日，训练、餐食和目标移至 {dest:%m/%d}。"))
            if st.button(t("Accept schedule change", '确认调整')):
                try:
                    accept(day,proposal,revision)
                    st.rerun()
                except ValueError as err:
                    st.error(display(str(err)))
        else:
            for part in ("workout","meals"):
                for check in checks[part]["checks"]:
                    if check["status"]=="FAIL":
                        st.warning(check_detail(check["details"][0]))


def coach():
    st.dialog(t("Your nutrition coach", "营养与训练助手"))(_coach_body)()


def _coach_body():
    day = local_day()
    rows = today()
    _, bundle = load_plan(day)
    st.write(t(f"Today you logged **{len(rows)} meals** and **{sum(r['totals'][0] for r in rows):.0f} kcal**.", f"今天已记录 **{len(rows)} 餐**，共 **{sum(r['totals'][0] for r in rows):.0f} kcal**。"))
    def navigate(destination):
        st.session_state.workspace = destination
    shortcuts = (("Daily progress","Diary"),("Workout log","Training"),("Plan meals","Weekly planner"))
    for col,(label,destination) in zip(st.columns(3),shortcuts):
        if col.button(display(label),on_click=navigate,args=(destination,),width="stretch"):
            st.rerun()
    if st.button(t("Manage workout schedule", '调整训练安排'),on_click=navigate,args=("Training",),width="stretch"):
        st.rerun()
    with st.form("daily_question"):
        question = st.text_input(t("Ask about today's meals or workout", '想了解今天的饮食或训练？'), max_chars=600)

        send = st.form_submit_button(t("Send", '发送'),type="primary")
    if send and question.strip():
        from vision import ask_about_log
        details = dict(date=day.isoformat(), meals=[r["name"] for r in rows],
                       totals={label:round(sum(r["totals"][i] for r in rows),2) for i,label in enumerate(FIELDS)},
                       plan=day_plan(bundle,day) if bundle else None, training=session(day))
        try:
            with st.spinner(t("Reading your log…", '正在读取记录…')):
                st.write(ask_about_log(question,details, language=t("English","Simplified Chinese")))
        except ValueError as err:
            st.error(display(str(err)))


def repeat_meal():
    meals = recent_meals()
    if not meals:
        st.info(t("Your confirmed meals will appear here for quick logging.", '确认过的餐食会显示在这里。'))
        return
    name = st.selectbox(t("Previously confirmed meal", '已记录的餐食'), list(meals))
    meal = meals[name]
    grams = st.number_input(t("Portion today (g)", '本次份量（g）'), min_value=0.1, value=float(meal["grams"]), key="repeat_"+name)
    totals = portion_values(meal["basis"], meal["label"], grams)
    st.caption(meal["source"])
    st.write(" · ".join(f"{label}: {v:.1f}" for label,v in zip(FIELDS,totals)))
    token = st.session_state.setdefault("repeat_token",uuid4().hex)
    if st.button(t("Log this portion", '记录这份餐食'),type="primary"):
        save(token,name,meal["source"],meal["basis"],meal["label"],grams)
        st.session_state.pop("repeat_token")
        st.session_state.notice = True
        st.rerun()
