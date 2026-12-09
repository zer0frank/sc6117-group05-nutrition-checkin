import json
import re
from contextlib import closing
from datetime import date
from hashlib import sha256
from uuid import uuid4

import streamlit as st

import sgfoodid
import vision
from core import FIELDS, connect, portion_values, save
from ui_language import chinese, display, t


def recognition_error(message):
    match = re.fullmatch(r"(.+): .+ \(HTTP (\d+)\)\.", message)
    if match:
        service, code = match.groups()
        reason = {"401":"请检查 API 密钥", "403":"请检查密钥权限", "429":"已达到服务配额或请求频率上限"}.get(code,"请求失败")
        return t(message, f"{service}：{reason}（HTTP {code}）")
    if message.endswith(" is unavailable. Please retry."):
        return t(message, message.split(" is unavailable.")[0] + " 暂时无法连接，请重试。")
    return display(message)


@st.cache_data(ttl=86400, max_entries=256, show_spinner=False)
def nutrition_matches(query):
    cache_key = "sg1|" + query.casefold()  # versioned: older USDA-only entries are not reused
    with closing(connect()) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS food_cache (query TEXT PRIMARY KEY, checked TEXT, matches TEXT)")
        previous = db.execute("SELECT checked,matches FROM food_cache WHERE query=?", (cache_key,)).fetchone()
    if previous and previous[0] == date.today().isoformat():
        return json.loads(previous[1]), previous[0]
    try:
        matches = vision.lookup(query)
    except ValueError:
        if previous:
            return json.loads(previous[1]), previous[0]
        raise
    if matches:
        with closing(connect()) as db, db:
            db.execute("INSERT OR REPLACE INTO food_cache VALUES (?,?,?)",
                       (cache_key, date.today().isoformat(), json.dumps(matches)))
    return matches, date.today().isoformat()


def meal_photo(text_mode=False):
    note = ""
    if text_mode:
        with st.form("meal_description"):
            description = st.text_area(t('Describe your meal', '描述这餐吃了什么'), placeholder=t('Chicken rice, half the rice and one boiled egg', '鸡饭，半份米饭，加一个水煮蛋'),max_chars=1000)
            submitted = st.form_submit_button(t('Analyse meal', '分析餐食'))
        if submitted:
            st.session_state.pop("photo_run", None)
            st.session_state["submitted_description"] = description.strip()
        note = st.session_state.get("submitted_description", "")
        if not note:
            return
        data = None
    else:
        cn=st.session_state.get("capture_chinese",False)
        cam, pick=st.columns([1.2,1])
        if cam.button("拍照" if cn else "Take photo",type="primary",width="stretch",key="open_cam"):
            st.session_state["camera_open"]=not st.session_state.get("camera_open",False)
        def use_file():
            st.session_state.camera_open=False
        with pick.container(key="filepick"):
            uploaded=st.file_uploader("选择照片" if cn else "Choose photo",type=["jpg","jpeg","png","webp"],
                                      key="meal_upload",on_change=use_file,label_visibility="collapsed")
        method="Use camera" if st.session_state.get("camera_open") else "Upload photo"
        photo=st.camera_input("拍摄餐食" if cn else "Photograph your meal",key="meal_camera") if method=="Use camera" else uploaded
        with st.expander("份量备注" if cn else "Portion note"):
            note=st.text_input("份量或做法" if cn else "Portion or preparation",max_chars=500,key="portion_note")
        if photo is None:
            st.session_state.pop("photo_run", None)
            return
        data = photo.getvalue()
        if method == "Upload photo":
            try:
                st.image(data, width=420)
            except OSError:
                st.error(t('Could not preview this image. Choose another photo.', '无法预览图片，请重新选择。'))
                return
    fingerprint = sha256((data or b"") + note.encode()).hexdigest()
    run = st.session_state.get("photo_run", {})
    if run.get("image") != fingerprint:
        run = {"image": fingerprint, "token": uuid4().hex}
        st.session_state.photo_run = run
        try:
            with st.spinner(t('Identifying the meal and its portions…', '正在识别餐食和份量…')):
                run["result"] = vision.recognize(data, note) if note else vision.recognize(data)
        except ValueError as err:
            run["error"] = str(err)
    if "error" in run:
        st.error(recognition_error(run["error"]))
        if st.button(t('Retry recognition', '重新识别')):
            del st.session_state.photo_run
            st.rerun()
        return
    result = run["result"]
    if not result["items"]:
        st.warning(t('No food identified. Try a closer photo with the meal in view.', '未识别到食物，请靠近餐食重新拍摄。'))
        return
    if run.get("saved"):
        st.success(t('Meal saved. Start a new entry to log another meal.', '已记入饮食日记。'))
        return
    st.subheader(t('Review the meal', '核对餐食'))
    token = run["token"]
    dish_key = token + ("dish_zh" if chinese() else "dish")
    suggested = t(result["dish"], result.get("dish_zh") or result["dish"])
    def remember_name():
        run["edited_name"] = st.session_state[dish_key]
    name = st.text_input(t("Meal name", "餐食名称"), run.get("edited_name", suggested),
                         key=dish_key, on_change=remember_name)
    st.caption(t(result["uncertainty"], result.get("uncertainty_zh") or result["uncertainty"]))
    totals = [0.0] * 4
    weight = 0.0
    evidence = []
    ready = True
    for index, item in enumerate(result["items"]):
        with st.container(border=True):
            key = f"{token}_{index}"
            st.markdown("**" + t(item["food"], item.get("food_zh") or item["food"]) + "**")
            grams = st.number_input(t('Amount eaten (g)', '食用量（g）'), min_value=0.0, value=float(item["grams"]), key=key+"g")
            if grams == 0:
                continue
            query = st.text_input(t('Food to look up', '营养检索词（英文）'), item["food"], key=key+"q").strip()
            try:
                matches, reference_date = nutrition_matches(query) if query else ({}, "")
            except ValueError as err:
                st.warning(recognition_error(str(err)))
                ready = False
                continue
            if not matches:
                st.warning(t('No complete nutrition reference found. Edit the search term or enter 0 g to omit.', '未找到完整的营养数据，请修改检索词，或将食用量设为 0 跳过。'))
                ready = False
                continue
            selected = st.selectbox(t('Nutrition reference per 100 g', '营养参考（每 100 g）'), list(matches), key=key+query+"ref")
            st.caption(t('Reference retrieved ', '数据查询日期：') + reference_date)
            serving = sgfoodid.standard_serving_g(selected)
            if serving:
                st.caption(t(f'Standard serving in the database: {serving:g} g. ', f'数据库标准份量：{serving:g} g。')
                           + sgfoodid.ATTRIBUTION)
                def use_serving(k=key + "g", g=serving, m=key + "m"):
                    st.session_state[k] = g * st.session_state[m]
                st.radio(t('Portion vs standard serving', '相对标准份量'), [0.5, 0.75, 1.0, 1.5, 2.0],
                         index=None, horizontal=True, key=key + "m", on_change=use_serving,
                         format_func=lambda x: f"{x:g}×")
            part = portion_values(100, matches[selected], grams)
            totals = [a+b for a, b in zip(totals, part)]
            weight += grams
            evidence.append(f"{grams:g} g {selected}")
    if ready and weight:
        st.write(" · ".join(f"{display(label)}: {v:.1f}" for label, v in zip(FIELDS, totals)))
    if st.button(t('Confirm and log meal', '确认并记录餐食'), type="primary", disabled=not (ready and weight and name.strip())):
        save(token, name, "Nutrition references: " + "; ".join(evidence), weight, totals, weight)
        run["saved"] = True
        st.rerun()
