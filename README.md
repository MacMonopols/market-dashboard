# market-dashboard

A static market dashboard: `index.html` (YTD Dashboard), `longterm.html`
(Long-Term Summary), and `hyperscaler-capex.html` (Hyperscaler Capex), backed
by `fetch_data.py`.

The "Vol & Options" nav entry opens `vol-options.html`, a static snapshot
generated and pushed here daily by a separate repo (do not edit it by hand).
Its refresh button opens the interactive Streamlit app
(`https://market-vol-dashboard.streamlit.app`).
