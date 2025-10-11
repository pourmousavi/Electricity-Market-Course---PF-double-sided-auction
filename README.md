# 🏪⚡ Electricity Market & DC OPF Dashboard

An interactive Streamlit dashboard for double-sided electricity market simulation, DC power flow, and optimal power flow (DC OPF). Built for teaching power systems and markets.

## 🚀 What you can do

### 📊 Market (Only Market)
- Double-sided market clearing with generator and retailer bid blocks
- Dispatch tables, revenues/costs, and summary metrics

### 🔌 Network Topology
- View/edit line parameters: R, X, B and Rating (MW)
- Bus list and simple topology presentation

### ⚡ DC OPF Results
- Welfare-maximizing DC OPF with nodal power balance at all buses (no separate system-wide balance)
- LMPs by bus (Average LMPs shown as reference)
- Transmission line flows vs limits (limits = line Rating in MW)
- “DC OPF Solution” expander with the complete mathematical formulation using actual values
- “LMP Diagnostics” expander with raw duals and priced LMPs

### 🔁 Market vs DC OPF
- Side-by-side comparison of dispatch, prices, and total cost
- DC power flow from Market dispatch for angle/line-flow comparison vs OPF

## 🧠 Modeling highlights (DC)

- DC power flow assumptions: |V| = 1 pu, small angles, no reactive power
- Base power S_base = 100 MVA
- Line flows: P_ij = B_ij (θ_i − θ_j) × S_base (MW), with B_ij = 1/X_ij (pu)
- Thermal limits enforced as |P_ij| ≤ Rating_MW
- Slack/reference bus angle fixed (θ_slack = 0)
- LMPs extracted from nodal equality duals with correct sign: LMP = −dual
- “Average LMPs” replaces “System LMP” to avoid dual degeneracy/confusion

## 🛠️ Tech stack

- Streamlit, NumPy, Pandas, Plotly, NetworkX
- CVXPY (with Clarabel/OSQP/ECOS as available) for DC OPF

## ▶️ Run it

Prerequisites
- Python 3.10+ (3.12 recommended)

Install (example)
```bash
pip install streamlit pandas numpy plotly networkx cvxpy clarabel osqp ecos
```

Start the app
```bash
streamlit run Dashboard-Week8.py
```

Recommended workflow
1) Open the sidebar and click “Only Market”
2) Then click “DC OPF”
3) Explore “⚡ DC OPF Results” (LMPs, flows/limits, diagnostics, and the formulation expander)
4) Use “🔁 Market vs DC OPF” for comparisons

## 🧾 Tabs overview

- Market Setup & Configuration
- Market Results
- Network Topology
- ⚡ DC OPF Results (with “DC OPF Solution” formulation expander)
- 🔁 Market vs DC OPF
- Theory & Concepts

## 📈 Recent improvements

- Correct LMP sign (LMP = −dual); removed redundant system-wide balance
- Standardized “Average LMPs” naming across the UI
- DC power flow from Market results for apples-to-apples angle/flow comparison
- Transmission limits in DC OPF Results now match “Line Data” ratings
- Fixed off-by-one line labels in flows table
- Moved the full mathematical formulation expander into DC OPF Results
- Quieter DC OPF solve output (just a short success + caption)
- Targeted style cleanup and line wrapping

## 🎓 Context

Course: ELEC ENG 4087/7087 — Power Systems Analysis
Purpose: An interactive learning tool for electricity markets and DC OPF

## 🤝 Contributing

This dashboard is for educational use. PRs for clarity, teaching aids, or small features are welcome.

## 📞 Support

Please refer to course materials or contact the instructor for assistance.

---
Built for power systems engineering education.