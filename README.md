# 🏪⚡ Electricity Market & Power Flow Analysis Dashboard

An interactive Streamlit dashboard for electricity market simulation and power flow analysis, designed for educational purposes in power systems engineering.

## 🚀 Features

### 📊 Market Operations
- **Double-sided Market Clearing**: Generator and retailer bid processing
- **Supply-Demand Curves**: Interactive visualization of market dynamics
- **Generator Dispatch**: Optimal allocation based on market clearing
- **Market Results Analysis**: Revenue, costs, and efficiency metrics

### ⚡ Power Flow Analysis
- **AC Power Flow**: Newton-Raphson method with proper per-unit conversion
- **Voltage Analysis**: Bus voltage magnitudes and angles
- **Line Flow Analysis**: Power flows and transmission line loading
- **Convergence Diagnostics**: Comprehensive failure analysis and troubleshooting

### 🔬 Advanced Features  
- **Optimal Power Flow**: CVXPY-based optimization for cost-minimal dispatch
- **Market vs Optimal Comparison**: Efficiency analysis between market and engineering optimization
- **Network Topology Visualization**: PyPSA-powered professional network visualization
- **Editable Line Parameters**: Real-time network modification capabilities

### 🔍 Diagnostic Tools
- **Convergence Analysis**: Detailed power flow failure diagnosis
- **Power Balance Checking**: Generation/load mismatch detection  
- **Voltage Issue Identification**: Low/high voltage problem analysis
- **Transmission Congestion**: Line overload detection and analysis

## 🛠️ Technical Implementation

### Core Technologies
- **Streamlit**: Web-based interactive dashboard framework
- **PyPSA v0.35.2**: Professional power system analysis and visualization
- **CVXPY**: Mathematical optimization for optimal power flow
- **NumPy/Pandas**: Numerical computing and data processing
- **Plotly**: Interactive charts and visualizations
- **NetworkX**: Graph-based network analysis (fallback)

### Power System Modeling
- **Per-Unit System**: 100 MVA base, 138 kV transmission voltage
- **AC Power Flow**: Newton-Raphson method with proper unit conversion
- **Market Clearing**: Double-sided auction with merit order dispatch
- **Network Model**: 5-bus test system with realistic parameters

## 📋 Installation & Setup

### Prerequisites
```bash
Python 3.8+
pip or conda package manager
```

### Dependencies Installation
```bash
pip install streamlit pandas numpy matplotlib plotly networkx pypsa cvxpy
```

### Running the Dashboard
```bash
streamlit run Dashboard-Week8.py
```

## 🎯 Educational Objectives

### Learning Outcomes
- Understanding electricity market mechanics
- Power flow analysis fundamentals  
- Per-unit system calculations
- Network topology visualization
- Market efficiency concepts
- Power system optimization

### Use Cases
- **Course Material**: Power systems engineering courses
- **Research Tool**: Market design and analysis
- **Training Platform**: Utility and consulting professionals
- **Student Projects**: Hands-on power systems experience

## 🔧 System Architecture

### Dashboard Structure
```
├── Market Setup & Configuration
├── Market Results & Analysis  
├── Network Topology (PyPSA)
├── Power Flow Analysis
└── Theory & Concepts
```

### Key Classes
- `ElectricityMarket`: Market clearing and dispatch logic
- `PowerFlowSolver`: AC power flow with diagnostics
- Interactive UI components with real-time updates

## 📈 Recent Enhancements

### Version 2.0 Features
- ✅ **PyPSA Integration**: Professional power system visualization
- ✅ **Per-Unit System Fix**: Proper MW to pu conversion throughout
- ✅ **Optimal Power Flow**: Mathematical optimization with dispatch comparison
- ✅ **Enhanced Diagnostics**: Comprehensive convergence failure analysis
- ✅ **Editable Network**: Real-time line parameter modification
- ✅ **Market Efficiency Analysis**: Comparison between market and optimal dispatch

### Bug Fixes Applied
- Fixed unit consistency issues in power flow calculations
- Resolved convergence failures through proper per-unit conversion  
- Enhanced error handling with detailed diagnostic information
- Improved market clearing algorithm for accurate dispatch

## 🎓 Academic Context

**Course**: ELEC ENG 4087/7087 - Power Systems Analysis
**Institution**: University Engineering Program
**Purpose**: Interactive learning tool for electricity markets and power flow analysis

## 🤝 Contributing

This dashboard is designed for educational use. Contributions for additional features, bug fixes, or educational enhancements are welcome.

## 📞 Support

For technical issues or educational questions, please refer to course materials or contact the instructor.

---
*Developed for academic purposes in power systems engineering education.*