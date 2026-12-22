"""The vollab website. Run with: streamlit run app/streamlit_app.py"""

import logging

import streamlit as st

logging.basicConfig(level=logging.INFO)
st.set_page_config(page_title="vollab", layout="wide")

st.navigation(
    [
        st.Page("views/data.py", title="1. Option data", default=True),
        st.Page("views/pricing.py", title="2. Pricing and Greeks"),
        st.Page("views/smile.py", title="3. Volatility smile"),
        st.Page("views/surface.py", title="4. Surface and arbitrage"),
        st.Page("views/measures.py", title="5. Desk measures"),
        st.Page("views/premium.py", title="6. Risk premium"),
        st.Page("views/hedging.py", title="7. Hedging lab"),
    ]
).run()
