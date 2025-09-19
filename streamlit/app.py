import os
import streamlit as st
import requests
import pandas as pd
from PIL import Image
from io import BytesIO

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")

st.set_page_config(page_title="Receipt Processor", layout="wide")
st.title("Receipt Processor — Upload & Dashboard")

st.sidebar.header("Upload Receipt")
uploaded = st.sidebar.file_uploader("Upload receipt image", type=["png","jpg","jpeg","tiff"])
if uploaded:
    st.sidebar.write("Uploading to backend...")
    files = {"file": (uploaded.name, uploaded.getvalue(), uploaded.type)}
    try:
        resp = requests.post(f"{BACKEND_URL}/upload", files=files)
        if resp.status_code == 200:
            data = resp.json()
            st.sidebar.success("Uploaded and processed!")
            st.sidebar.json(data)
            st.image(Image.open(BytesIO(uploaded.getvalue())), caption="Uploaded receipt", use_column_width=True)
        else:
            st.sidebar.error(f"Upload failed: {resp.text}")
    except Exception as e:
        st.sidebar.error(f"Error contacting backend: {e}")

st.sidebar.markdown("---")
st.sidebar.header("Filters")
vendor_filter = st.sidebar.text_input("Vendor contains")
category_filter = st.sidebar.text_input("Category (exact)")
payment_filter = st.sidebar.text_input("Payment method contains")

if st.sidebar.button("Apply filters / Refresh"):
    try:
        params = {}
        if vendor_filter:
            params["vendor"] = vendor_filter
        if category_filter:
            params["category"] = category_filter
        if payment_filter:
            params["payment"] = payment_filter
        resp = requests.get(f"{BACKEND_URL}/receipts", params=params)
        if resp.status_code == 200:
            receipts = resp.json()
            df = pd.DataFrame(receipts)
            if not df.empty:
                # expand categories dict into string summary
                df['categories_summary'] = df['categories'].apply(lambda x: ', '.join([f"{k}:{v}" for k,v in (x or {}).items()]))
                st.write(f"Found {len(df)} receipts")
                st.dataframe(df[['id','vendor','date','total','payment','categories_summary','created_at']])
                st.bar_chart(df['total'].fillna(0))
            else:
                st.info("No receipts found")
        else:
            st.error(f"Error: {resp.text}")
    except Exception as e:
        st.error(f"Error contacting backend: {e}")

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
