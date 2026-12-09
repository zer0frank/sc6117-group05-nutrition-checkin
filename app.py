from uuid import uuid4

import streamlit as st

import guard
from core import FIELDS, SAMPLE, SOURCE, extract, portion_values, read_image, save, today
from journal import load_plan, local_day
from journal_ui import coach, diary, repeat_meal, target_summary, training
from photo_ui import meal_photo
from ui_language import display

st.set_page_config(page_title="Nutrition Check-in", page_icon="🥗", layout="centered")
guard.gate()  # public deployments only: passcode and banner; no-op locally
st.markdown("""<style>
[data-testid="stAppViewContainer"],[data-testid="stHeader"]{background:#f8f7f3}
[data-testid="stMainBlockContainer"]{max-width:790px;padding:3rem 1.4rem 4rem}
h1,h2,h3{letter-spacing:-.04em;color:#292724}
[data-testid="stRadio"] [role=radiogroup]{gap:0;background:#ebe9e4;border-radius:14px;padding:4px;width:fit-content}
[data-testid="stRadio"] [role=radiogroup] label{margin:0;padding:.45rem .85rem;border-radius:10px}
[data-testid="stRadio"] [role=radiogroup] label>div:first-child:not([data-testid]){position:absolute;opacity:0}
[data-testid="stRadio"] [role=radiogroup] label:has(input:checked){background:white;box-shadow:0 1px 3px #30281921}
[data-testid="stRadio"] label:focus-within{outline:2px solid #b95328}
.st-key-workspace [role=radiogroup]{background:white;border:1px solid #e7e2d9;width:100%;justify-content:space-evenly}
/* The two planner routes belong to Training. */
.st-key-workspace [role=radiogroup] label:has(input:checked),
.st-key-workspace [role=radiogroup]:has(label:nth-last-child(-n+2) input:checked) label:nth-last-child(3){
    background:#a84923!important;color:white!important;font-weight:650;
}
.st-key-workspace label:has(input:checked) p,
.st-key-workspace [role=radiogroup]:has(label:nth-last-child(-n+2) input:checked) label:nth-last-child(3) p{color:white!important}
.st-key-workspace [role=radiogroup] label:nth-last-child(-n+2){display:none}
[data-testid="stButton"] button,[data-testid="stFormSubmitButton"] button{border-radius:12px}
.st-key-intake,.st-key-extra{background:white;border:1px solid #e5e1d9;border-radius:16px;padding:1rem 1.2rem}
.st-key-intake [data-testid="stMetric"]{border-top:1px solid #dedbd3;padding-top:.45rem}
.st-key-intake [data-testid="stMetricValue"]{font-size:1.4rem;font-weight:650}
.st-key-capture_switch{width:fit-content!important;background:#ebe9e4;border-radius:14px;padding:3px}
.st-key-capture_switch button{border:0;border-radius:11px;padding-inline:1rem}
.st-key-capture_switch button[kind="secondary"]{background:transparent}
/* The native drop target contains the button inside its own inline wrapper. */
:is(.st-key-filepick,.st-key-label_upload) [data-testid="stFileUploaderDropzone"]{
    height:2.85rem;min-height:0;padding:0;gap:0;background:transparent;border:0;
}
:is(.st-key-filepick,.st-key-label_upload) [data-testid="stFileUploaderDropzoneInstructions"]{display:none}
:is(.st-key-filepick,.st-key-label_upload) [data-testid="stFileUploaderDropzone"] > span{
    display:flex;width:100%;height:100%;
}
:is(.st-key-filepick,.st-key-label_upload) [data-testid="stFileUploaderDropzone"] button{
    width:100%;height:100%;margin:0;border-radius:12px;background:white;font-size:0;
}
:is(.st-key-filepick,.st-key-label_upload) [data-testid="stFileUploaderDropzone"] button::after{
    content:var(--picker-text);font-size:1rem;
}
.st-key-filepick{--picker-text:"Choose photo"}
.st-key-label_upload{--picker-text:"Choose file"}
.st-key-filepick:has([aria-label="选择照片"]){--picker-text:"选择照片"}
.st-key-label_upload:has([aria-label="营养标签照片"]){--picker-text:"选择文件"}
.st-key-open_cam button{height:2.85rem}
[data-testid="stDialog"] [role="dialog"]{border-radius:20px}
[data-testid="stMainBlockContainer"]{max-width:880px}
[data-testid="stVerticalBlockBorderWrapper"]{background:#fff;border-radius:16px;border-color:#e6dfd4}
[class*="st-key-subnav_"] button:disabled{color:#804021;background:#f6e7d9;border-color:#d6af92;opacity:1}
.st-key-intake{box-shadow:0 5px 22px #39291509}
h1{line-height:1.12}
[class*="st-key-exercise_card_"]{background:#fff;border-radius:16px;border:1px solid #e6dfd4;padding:1.15rem 1.3rem}
[class*="st-key-exercise_card_"] h3{font-size:1.15rem;letter-spacing:0}
[class*="st-key-exercise_card_"] [data-testid="stHorizontalBlock"]{flex-wrap:nowrap;gap:.65rem}
[class*="st-key-exercise_card_"] [data-testid="stColumn"]{min-width:0!important}
@media(max-width:640px){
[class*="st-key-exercise_card_"]{padding:.85rem}
[class*="st-key-exercise_card_"] [data-testid="stColumn"]{width:auto!important;flex:2 1 0!important}
[class*="st-key-exercise_card_"] [data-testid="stColumn"]:first-child{flex:.65 1 0!important}
}
@media(max-width:640px){[data-testid="stMainBlockContainer"]{padding:1.5rem .9rem}.st-key-workspace label{padding:.3rem!important}}
</style>""",unsafe_allow_html=True)
def route(page):
    st.session_state.workspace=page

brand, language = st.columns([3,1])
brand.title("Nutrition Check-in")
def remember_workspace():
    st.session_state["language_route"] = st.session_state.get("workspace", "Meal log")

cn = language.toggle("中文",key="capture_chinese",on_change=remember_workspace)
if "language_route" in st.session_state:
    route(st.session_state.pop("language_route"))
def t(en,zh):
    return zh if cn else en

nav, actions = st.columns([3,1])
labels={"Meal log":t("Capture","记餐"),"Diary":t("Diary","日记"),"Training":t("Training","训练")}
workspace = nav.radio("Workspace", ["Meal log", "Diary", "Training", "Weekly planner", "Plan checks"],
                     format_func=lambda v:labels.get(v,v),horizontal=True,key="workspace",label_visibility="collapsed")
if actions.button(t("Coach","助手"),icon=":material/chat_bubble_outline:",key="daily_coach",width="stretch"):
    coach()
if workspace in ("Training","Weekly planner","Plan checks"):
    for col, page, label in zip(st.columns(3),("Training","Weekly planner","Plan checks"),("Training log","Weekly plan","Plan checks")):
        col.button(t(label, {"Training log":"训练日志","Weekly plan":"每周计划","Plan checks":"计划检查"}[label]),on_click=route,args=(page,),width="stretch",key="subnav_"+page.split()[0],disabled=page==workspace)
if workspace == "Diary":
    diary()
    st.stop()
if workspace == "Training":
    training()
    st.stop()
if workspace == "Weekly planner":
    from planner_ui import weekly_planner
    weekly_planner()
    st.stop()
if workspace == "Plan checks":
    from plan_ui import plan_checks
    plan_checks()
    st.stop()
st.subheader(t("Log a meal","记录餐食"))
def set_input(value):
    st.session_state["meal_mode"] = value

mode = st.session_state.get("meal_mode", "Meal photo")
label_mode = mode in ("Sample label", "Paste label text", "Upload a label")

# Draw the highlight from the active form on every visit.
with st.container(horizontal=True, gap=None, key="capture_switch"):
    for key, caption, active, target in (
        ("entry_meal", t("Meal", "餐食"), not label_mode, "Meal photo"),
        ("entry_label", t("Food label", "营养标签"), label_mode, "Upload a label"),
    ):
        st.button(caption, key=key, type="primary" if active else "secondary",
                  on_click=set_input, args=(mode if active else target,))
if mode in ("Meal photo", "Describe meal"):
    meal_photo(text_mode=mode == "Describe meal")
elif mode == "Usual meals":
    repeat_meal()
elif mode == "Sample label":
    st.image(str(SAMPLE), width=310)
    st.caption("Teaching transcription of the Quaker Old Fashioned Oats label. [Original packaging](" + SOURCE + ")")
    source = SOURCE
elif mode == "Upload a label":
    uploaded = st.file_uploader(t('Nutrition label photo','营养标签照片'), type=["jpg", "jpeg", "png"], key="label_upload")
    if uploaded is not None:
        try:
            st.image(uploaded.getvalue(), width=420)
        except OSError:
            st.error("Could not preview this image. Choose another label photo.")
    source = "User-provided label photo"
else:
    pasted = st.text_area(t('Label text','营养标签原文'), placeholder="Serving size 40 g\nCalories 150\nTotal fat 3 g\nTotal carbohydrate 27 g\nProtein 5 g")
    source = "User-provided label text"

if mode not in ("Meal photo", "Describe meal", "Usual meals") and st.button(t('Read label','识别标签'), type="primary"):
    st.session_state.pop("draft", None)
    try:
        if mode == "Sample label":
            raw = read_image(SAMPLE.read_bytes())
        elif mode == "Upload a label":
            if not uploaded:
                raise ValueError("Choose a photo first.")
            raw = read_image(uploaded.getvalue())
        else:
            raw = pasted.strip()
        if not raw:
            raise ValueError("No readable text found. Paste the label text or try another photo.")
        st.session_state.draft = (uuid4().hex, source, raw, extract(raw), mode)
    except ValueError as err:
        st.error(display(str(err)))

draft = st.session_state.get("draft")
if draft and draft[4] == mode:
    token, source, raw, values, _ = draft
    st.subheader(t('Confirm your portion','核对食用份量'))
    with st.expander(t('Text read from the label','标签识别原文')):
        st.text(raw)
    if None in values:
        st.warning(t('Some fields could not be read. Check the label and fill in the blanks.','请对照标签补全未识别的项目。'))
    name = st.text_input(t('Food name','食物名称'), "Old fashioned oats" if mode == "Sample label" else "", key=token+"name")
    basis = st.number_input(t('Reference serving (g)','参考份量（g）'), value=values[0], min_value=0.0, key=token+"basis")
    nutrients = [col.number_input(display(label), value=value, min_value=0.0, key=token+label)
                 for col, label, value in zip(st.columns(4), FIELDS, values[1:])]
    grams = st.number_input(t('How much did you eat? (g)','实际食用量（g）'), value=None, min_value=0.0, key=token+"grams")
    try:
        totals = portion_values(basis, nutrients, grams)
    except ValueError:
        totals = None
    if totals is not None:
        st.write(t('Your portion • ','本次摄入 · ') + " · ".join(f"{label}: {v:g}" for label, v in zip(map(display, FIELDS), totals)))
    if st.button(t('Confirm and log meal','确认并记录餐食'), disabled=totals is None or not name.strip()):
        save(token, name, source, basis, nutrients, grams)
        del st.session_state.draft
        st.session_state.notice = t('Meal saved to today’s log.','已记入今天的饮食日记。')
        st.rerun()
if st.session_state.pop("notice", None):
    st.success(t('Meal saved to today’s log.','已记入今天的饮食日记。'))
if mode in ("Describe meal","Usual meals","Sample label","Paste label text"):
    st.button(t("Back to photo","返回拍照"),on_click=set_input,args=("Meal photo",))
with st.expander(t("More ways to log","更多记录方式")):
    for col, value, label in zip(st.columns(4),("Describe meal","Usual meals","Sample label","Paste label text"),
                                (t("Describe meal","文字记餐"),t("Usual meals","常吃餐食"),t("Sample label","标签示例"),t("Paste label text","粘贴标签"))):
        col.button(label,on_click=set_input,args=(value,),key="more_"+value,width="stretch")
rows=today()
with st.container(key="intake"):
    st.markdown("**"+t("Today’s intake","今日摄入")+"**")
    totals=[sum(r["totals"][i] for r in rows) for i in range(4)]
    st.metric(t("Energy (kcal)","能量 (kcal)"), f"{totals[0]:g}")
    for col,i,label in zip(st.columns(3),range(1,4),(t("Protein (g)","蛋白质 (g)"),t("Carbs (g)","碳水 (g)"),t("Fat (g)","脂肪 (g)"))):
        col.metric(label,f"{totals[i]:g}")
if rows:
    for r in rows:
        with st.expander(f"{r['name']} · {r['grams']:g} g · {r['totals'][0]:g} kcal"):
            st.write(dict(zip(map(display,FIELDS), r["totals"])))
            st.caption(t(f"Reference serving: {r['basis']:g} g • Source: ", f"参考份量：{r['basis']:g} g · 来源：") + r["source"])


target_summary(local_day(), rows, load_plan(local_day())[1])

st.button(t("Open weekly plan","打开周计划"),on_click=route,args=("Weekly planner",),width="stretch")
