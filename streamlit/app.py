import os
import streamlit as st
import requests
import pandas as pd
from PIL import Image
from io import BytesIO
from urllib.parse import urlencode
import json
import time
import streamlit.components.v1 as components

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")

st.set_page_config(page_title="Receipt Processor", layout="wide")
st.title("Receipt Processor — Upload & Dashboard")

st.sidebar.header("Upload Receipt")
uploaded = st.sidebar.file_uploader("Upload receipt (image or PDF)", type=["png","jpg","jpeg","tiff","pdf"])

use_llm = st.toggle("Use Smart Mode (OCR + LLM)", value=False)  
admin_pass = st.sidebar.text_input("Admin passcode (for Delete)", type="password")

if uploaded:
    # Preview image (if not PDF); otherwise show a note
    if uploaded.type and uploaded.type.lower() == "application/pdf":
        st.info("PDF uploaded. The backend will OCR all pages. Preview not shown here.")
    else:
        try:
            st.image(Image.open(BytesIO(uploaded.getvalue())), caption="Preview", use_column_width=True)
        except Exception:
            pass

    if st.button("Process Receipt"):
        files = {"file": (uploaded.name, uploaded.getvalue(), uploaded.type)}
        data = {"use_llm": str(use_llm).lower()}
        with st.spinner("Processing..."):
            try:
                resp = requests.post(f"{BACKEND_URL}/upload", files=files, data=data, timeout=300)
                if resp.status_code == 200:
                    result = resp.json()
                    st.success(f"Receipt processed with {'LLM' if use_llm else 'OCR-only'} mode ")
                    if isinstance(result, dict) and result.get("llm_error"):
                        st.warning("LLM fallback used due to error. See details below.")
                        st.json(result.get("llm_error"))
                    st.json(result)
                else:
                    st.error(f"Error: {resp.text}")
            except Exception as e:
                st.error(f"Error contacting backend: {e}")

st.sidebar.markdown("---")
st.sidebar.header("Filters")
vendor_filter = st.sidebar.text_input("Vendor contains")
category_filter = st.sidebar.text_input("Category (exact)")
payment_filter = st.sidebar.text_input("Payment method contains")
include_archived = st.sidebar.checkbox("Include archived", value=False)

refresh = st.sidebar.button("Apply filters / Refresh")

st.markdown("## Receipts")

# Fetch receipts list
params = {
    "skip": 0,
    "limit": 100,
}
if vendor_filter:
    params["vendor"] = vendor_filter
if category_filter:
    params["category"] = category_filter
if payment_filter:
    params["payment"] = payment_filter
if include_archived:
    params["include_archived"] = "true"

try:
    resp = requests.get(f"{BACKEND_URL}/receipts", params=params, timeout=60)
    receipts = resp.json() if resp.status_code == 200 else []
except Exception as e:
    st.error(f"Failed to load receipts: {e}")
    receipts = []

if receipts:
    df = pd.DataFrame([
        {
            "id": r.get("id"),
            "vendor": r.get("vendor"),
            "date": r.get("date"),
            "total": r.get("total"),
            "payment": r.get("payment"),
            "archived_at": r.get("archived_at"),
        }
        for r in receipts
    ])
    st.dataframe(df, use_container_width=True)

    # Selection
    ids = [r.get("id") for r in receipts]
    id_to_row = {r.get("id"): r for r in receipts}
    selected_id = st.selectbox("Select a receipt to preview/actions", options=ids, format_func=lambda i: f"#{i} - {id_to_row[i].get('vendor','')} ({id_to_row[i].get('date','')})")

    if selected_id:
        r = id_to_row[selected_id]
        col1, col2 = st.columns([2,1])
        with col1:
            st.subheader("Preview")
            file_url = r.get("file_url")
            fname = r.get("filename","")
            if file_url:
                if fname.lower().endswith(".pdf"):
                    components.iframe(file_url, height=600)
                else:
                    try:
                        st.image(file_url, caption=fname, use_column_width=True)
                    except Exception:
                        st.info("Preview not available for this file.")
            st.subheader("Details")
            st.json({k: r.get(k) for k in ["vendor","date","total","payment","categories"]})

        with col2:
            st.subheader("Actions")
            if r.get("archived_at"):
                if st.button("Unarchive"):
                    a = requests.post(f"{BACKEND_URL}/receipts/{selected_id}/unarchive", timeout=60)
                    if a.status_code == 200:
                        st.success("Unarchived. Refresh to update list.")
                    else:
                        st.error(a.text)
            else:
                if st.button("Archive"):
                    a = requests.post(f"{BACKEND_URL}/receipts/{selected_id}/archive", timeout=60)
                    if a.status_code == 200:
                        st.success("Archived. Refresh to update list.")
                    else:
                        st.error(a.text)

            st.markdown("---")
            del_click = st.button("Delete (soft)")
            if del_click:
                if not admin_pass:
                    st.warning("Enter admin passcode in sidebar.")
                else:
                    d = requests.post(f"{BACKEND_URL}/receipts/{selected_id}/delete", data={"passcode": admin_pass}, timeout=60)
                    if d.status_code == 200:
                        st.success("Deleted. Will purge after 10 days. Refresh to update list.")
                    else:
                        st.error(d.text)
            else:
                st.info("No receipts found")

st.markdown("---")
st.header("Recent Receipts (latest 20)")
try:
    resp = requests.get(f"{BACKEND_URL}/receipts", params={"limit": 20})
    if resp.status_code == 200:
        receipts = resp.json()
        df = pd.DataFrame(receipts)
        if not df.empty:
            df['categories_summary'] = df['categories'].apply(lambda x: ', '.join([f"{k}:{v}" for k,v in (x or {}).items()]))
            st.dataframe(df[['id','vendor','date','total','payment','categories_summary','created_at']])
            st.bar_chart(df['total'].fillna(0))
            # show selected receipt raw text
            sel = st.selectbox("Select receipt ID to view full text", options=df['id'].tolist())
            if sel:
                sel_row = df[df['id']==sel].iloc[0]
                st.subheader("Parsed Raw Text")
                st.text(sel_row['raw_text'])
        else:
            st.info("No receipts yet — upload one from the sidebar")
    else:
        st.error("Could not fetch receipts")
except Exception as e:
    st.error(f"Backend error: {e}")
