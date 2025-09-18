import streamlit as st
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots
import cvxpy as cp
from scipy.optimize import minimize
import networkx as nx
import warnings
warnings.filterwarnings('ignore')

# Page configuration
st.set_page_config(
    page_title="Double-Sided Electricity Market Dashboard",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS
st.markdown("""
<style>
    .main-header {
        font-size: 2.5rem;
        color: #1f77b4;
        text-align: center;
        margin-bottom: 2rem;
    }
    .problem-box {
        background-color: #f0f8ff;
        padding: 1rem;
        border-radius: 10px;
        border-left: 4px solid #1f77b4;
        margin: 1rem 0;
    }
    .metric-card {
        background-color: white;
        padding: 1rem;
        border-radius: 10px;
        border: 1px solid #ddd;
        text-align: center;
    }
    .generator-card {
        background-color: #ffe6e6;
        padding: 0.5rem;
        border-radius: 5px;
        margin: 0.2rem 0;
    }
    .retailer-card {
        background-color: #e6f3ff;
        padding: 0.5rem;
        border-radius: 5px;
        margin: 0.2rem 0;
    }
</style>
""", unsafe_allow_html=True)

class ElectricityMarket:
    def __init__(self, generators, retailers, network):
        self.generators = generators
        self.retailers = retailers
        self.network = network
        self.market_price = None
        self.dispatched_generation = None
        self.dispatched_demand = None
        self.cleared_quantity = None
        self.generator_revenues = None
        self.retailer_costs = None
        
    def solve_market(self):
        """Solve the double-sided market clearing problem"""
        try:
            # Create supply and demand curves
            supply_bids = []
            demand_bids = []
            
            # Process generator bids (supply)
            for gen_id, gen in enumerate(self.generators):
                for bid_idx, (quantity, price) in enumerate(zip(gen['quantities'], gen['prices'])):
                    supply_bids.append({
                        'quantity': quantity,
                        'price': price,
                        'gen_id': gen_id,
                        'bid_id': bid_idx,
                        'type': 'supply',
                        'cumulative_qty': 0
                    })
            
            # Process retailer bids (demand)
            for ret_id, ret in enumerate(self.retailers):
                for bid_idx, (quantity, price) in enumerate(zip(ret['quantities'], ret['prices'])):
                    demand_bids.append({
                        'quantity': quantity,
                        'price': price,
                        'ret_id': ret_id,
                        'bid_id': bid_idx,
                        'type': 'demand',
                        'cumulative_qty': 0
                    })
            
            # Sort supply bids by price (ascending)
            supply_bids.sort(key=lambda x: x['price'])
            # Sort demand bids by price (descending)
            demand_bids.sort(key=lambda x: x['price'], reverse=True)
            
            # Create cumulative quantities
            cumulative_supply = 0
            for bid in supply_bids:
                bid['cumulative_qty'] = cumulative_supply
                cumulative_supply += bid['quantity']
            
            cumulative_demand = 0
            for bid in demand_bids:
                bid['cumulative_qty'] = cumulative_demand
                cumulative_demand += bid['quantity']
            
            # Find market clearing point
            market_price, cleared_quantity = self._find_market_clearing(supply_bids, demand_bids)
            
            if market_price is None:
                return False
            
            # Store market clearing results first
            self.market_price = market_price
            self.cleared_quantity = cleared_quantity
            
            # Dispatch based on market clearing price and quantity
            dispatched_gen = self._dispatch_generation(supply_bids, cleared_quantity)
            dispatched_demand = self._dispatch_demand(demand_bids, cleared_quantity)
            
            # Store results  
            self.dispatched_generation = dispatched_gen
            self.dispatched_demand = dispatched_demand
            self.supply_bids = supply_bids
            self.demand_bids = demand_bids
            
            # Calculate revenues and costs
            self._calculate_financial_outcomes()
            
            return True
            
        except Exception as e:
            st.error(f"Market solving error: {str(e)}")
            return False
    
    def _find_market_clearing(self, supply_bids, demand_bids):
        """Find the intersection of supply and demand curves"""
        if not supply_bids or not demand_bids:
            return None, None
        
        # Find maximum possible trade quantity
        max_supply = sum(bid['quantity'] for bid in supply_bids)
        max_demand = sum(bid['quantity'] for bid in demand_bids)
        max_quantity = min(max_supply, max_demand)
        
        if max_quantity == 0:
            return None, None
        
        # Build step function for supply and demand
        # Supply curve: price increases with quantity
        # Demand curve: price decreases with quantity
        
        # Find the crossing point by checking each quantity level
        best_quantity = 0
        best_price = None
        
        # Check at each MW increment
        for quantity in range(0, int(max_quantity) + 1, 1):
            supply_price = self._get_supply_price_at_quantity(supply_bids, quantity)
            demand_price = self._get_demand_price_at_quantity(demand_bids, quantity)
            
            if supply_price is not None and demand_price is not None:
                # Market clears where supply price <= demand price
                # The last quantity where this is true is the clearing quantity
                if supply_price <= demand_price:
                    best_quantity = quantity
                    best_price = max(supply_price, demand_price)  # Use higher price
                else:
                    # We've passed the intersection, stop here
                    break
        
        if best_price is not None and best_quantity > 0:
            return best_price, best_quantity
        
        return None, None
    
    def _get_supply_price_at_quantity(self, supply_bids, quantity):
        """Get supply price at given quantity"""
        if quantity == 0:
            return supply_bids[0]['price'] if supply_bids else None
        
        cumulative = 0
        for bid in supply_bids:
            if cumulative < quantity <= cumulative + bid['quantity']:
                return bid['price']
            cumulative += bid['quantity']
            
        # If quantity exceeds total supply, return highest price
        if supply_bids and quantity > cumulative:
            return supply_bids[-1]['price']
        
        return None
    
    def _get_demand_price_at_quantity(self, demand_bids, quantity):
        """Get demand price at given quantity"""
        if quantity == 0:
            return demand_bids[0]['price'] if demand_bids else None
        
        cumulative = 0
        for bid in demand_bids:
            if cumulative < quantity <= cumulative + bid['quantity']:
                return bid['price']
            cumulative += bid['quantity']
            
        # If quantity exceeds total demand, return lowest price
        if demand_bids and quantity > cumulative:
            return demand_bids[-1]['price']
        
        return None
    
    def _dispatch_generation(self, supply_bids, cleared_quantity):
        """Determine generator dispatch based on market clearing"""
        dispatch = {}
        remaining_quantity = cleared_quantity
        
        # Initialize dispatch for all generators
        for gen in self.generators:
            dispatch[gen['name']] = 0
        
        # Only dispatch generators with bids at or below market clearing price
        for bid in supply_bids:
            if remaining_quantity <= 0:
                break
            
            # Only dispatch if bid price is at or below market clearing price
            if bid['price'] <= self.market_price:
                gen_name = self.generators[bid['gen_id']]['name']
                dispatch_qty = min(bid['quantity'], remaining_quantity)
                dispatch[gen_name] += dispatch_qty
                remaining_quantity -= dispatch_qty
            else:
                # Stop dispatching when we reach bids above clearing price
                break
        
        return dispatch
    
    def _dispatch_demand(self, demand_bids, cleared_quantity):
        """Determine retailer dispatch based on market clearing"""
        dispatch = {}
        remaining_quantity = cleared_quantity
        
        # Initialize dispatch for all retailers
        for ret in self.retailers:
            dispatch[ret['name']] = 0
        
        # Only dispatch retailers with bids at or above market clearing price
        for bid in demand_bids:
            if remaining_quantity <= 0:
                break
            
            # Only dispatch if bid price is at or above market clearing price
            if bid['price'] >= self.market_price:
                ret_name = self.retailers[bid['ret_id']]['name']
                dispatch_qty = min(bid['quantity'], remaining_quantity)
                dispatch[ret_name] += dispatch_qty
                remaining_quantity -= dispatch_qty
            else:
                # Stop dispatching when we reach bids below clearing price
                break
        
        return dispatch
    
    def _calculate_financial_outcomes(self):
        """Calculate revenues for generators and costs for retailers"""
        self.generator_revenues = {}
        self.retailer_costs = {}
        
        # Generator revenues (market price * dispatched quantity)
        for gen in self.generators:
            dispatched = self.dispatched_generation.get(gen['name'], 0)
            self.generator_revenues[gen['name']] = dispatched * self.market_price
        
        # Retailer costs (market price * dispatched quantity)
        for ret in self.retailers:
            dispatched = self.dispatched_demand.get(ret['name'], 0)
            self.retailer_costs[ret['name']] = dispatched * self.market_price

class PowerFlowSolver:
    def __init__(self, network):
        self.network = network
        self.solved = False
        self.voltages = None
        self.angles = None
        self.line_flows = None
        self.line_loadings = None
        self.convergence_history = []
        
    def solve_ac_power_flow(self, generation_dispatch, demand_dispatch):
        """Solve AC power flow using Newton-Raphson method"""
        try:
            # Define system base values for per-unit conversion
            S_base = 100.0  # 100 MVA base power
            V_base = 138.0  # 138 kV base voltage (typical transmission)
            
            # Initialize bus data
            buses = self.network['buses']
            n_bus = len(buses)
            
            # Create admittance matrix
            Y_bus = self._build_admittance_matrix()
            
            # Set up power injections (convert MW to per-unit)
            P_gen = np.zeros(n_bus)
            P_load = np.zeros(n_bus)
            Q_load = np.zeros(n_bus)
            
            # Generator injections (convert MW to per-unit)
            for bus_id, bus in enumerate(buses):
                for gen_name, dispatch in generation_dispatch.items():
                    if bus['generators'] and gen_name in bus['generators']:
                        P_gen[bus_id] += dispatch / S_base  # Convert MW to pu
            
            # Load injections (convert MW to per-unit)
            for bus_id, bus in enumerate(buses):
                for ret_name, dispatch in demand_dispatch.items():
                    if bus['retailers'] and ret_name in bus['retailers']:
                        P_load[bus_id] += dispatch / S_base  # Convert MW to pu
                        # Assume power factor of 0.95
                        pf_factor = np.tan(np.arccos(0.95))
                        Q_load[bus_id] += (dispatch / S_base) * pf_factor
            
            # Net power injections (now in per-unit)
            P_net = P_gen - P_load
            Q_net = -Q_load  # Only loads for reactive power
            
            # Display power balance information for debugging
            total_gen_mw = sum(generation_dispatch.values())
            total_load_mw = sum(demand_dispatch.values())
            st.info(f"🔧 **Power Flow Setup**: Base = {S_base} MVA")
            gen_pu = sum(P_gen)
            gen_msg = f"⚡ **Generation**: {total_gen_mw:.1f} MW ({gen_pu:.3f} pu)"
            st.info(gen_msg)
            load_pu = sum(P_load)
            load_msg = f"📊 **Load**: {total_load_mw:.1f} MW ({load_pu:.3f} pu)"
            st.info(load_msg)
            balance_mw = total_gen_mw - total_load_mw
            balance_pu = sum(P_net)
            balance_msg = f"⚖️ **Balance**: {balance_mw:.1f} MW ({balance_pu:.3f} pu)"
            st.info(balance_msg)
            
            # Newton-Raphson iteration
            V = np.ones(n_bus)  # Voltage magnitudes
            theta = np.zeros(n_bus)  # Voltage angles
            
            # Set slack bus (bus 0)
            slack_bus = 0
            V[slack_bus] = buses[slack_bus]['v_magnitude']
            theta[slack_bus] = 0
            
            max_iterations = 50
            tolerance = 1e-6
            self.convergence_history = []
            
            for iteration in range(max_iterations):
                # Calculate power mismatches
                P_calc, Q_calc = self._calculate_power_injections(Y_bus, V, theta)
                
                # Power mismatches (exclude slack bus for P)
                dP = P_net[1:] - P_calc[1:]
                dQ = Q_net[1:] - Q_calc[1:]  # Exclude slack bus for Q as well
                
                mismatch = np.concatenate([dP, dQ])
                max_mismatch = np.max(np.abs(mismatch))
                self.convergence_history.append(max_mismatch)
                
                if max_mismatch < tolerance:
                    self.solved = True
                    break
                
                # Build Jacobian matrix
                J = self._build_jacobian(Y_bus, V, theta)
                
                # Solve for corrections
                try:
                    corrections = np.linalg.solve(J, mismatch)
                except np.linalg.LinAlgError:
                    st.error("❌ **Power Flow Diverged - Jacobian Matrix Singular**")
                    st.error("🚨 **Critical Issue:** System equations cannot be solved")
                    st.error("**Possible Causes:**")
                    st.error("   • Network connectivity issues (isolated buses)")
                    st.error("   • Voltage collapse or instability")
                    st.error("   • Extreme operating conditions")
                    st.error("   • Invalid network parameters")
                    self._diagnose_convergence_failure(
                        P_net, Q_net, Y_bus, V, theta, iteration, max_mismatch
                    )
                    return False
                
                # Update voltage angles and magnitudes
                n_pv = n_bus - 1  # Number of PQ buses (excluding slack)
                theta[1:] += corrections[:n_pv]
                V[1:] += corrections[n_pv:]
            
            if not self.solved:
                # Perform detailed convergence diagnosis
                self._diagnose_convergence_failure(
                    P_net, Q_net, Y_bus, V, theta, iteration, max_mismatch
                )
                return False
            
            # Store results
            self.voltages = V
            self.angles = theta
            
            # Calculate line flows (pass S_base for proper MW conversion)
            self._calculate_line_flows(Y_bus, S_base)
            
            return True
            
        except Exception as e:
            st.error(f"Power flow solving error: {str(e)}")
            return False
    
    def _build_admittance_matrix(self):
        """Build the bus admittance matrix"""
        buses = self.network['buses']
        lines = self.network['lines']
        n_bus = len(buses)
        
        Y_bus = np.zeros((n_bus, n_bus), dtype=complex)
        
        for line in lines:
            from_bus = line['from_bus']
            to_bus = line['to_bus']
            
            # Line impedance
            R = line['resistance']
            X = line['reactance']
            Z = R + 1j * X
            Y_line = 1 / Z
            
            # Charging susceptance (ignored for simplicity)
            B_charging = line.get('susceptance', 0) / 2
            
            # Fill admittance matrix
            Y_bus[from_bus, from_bus] += Y_line + 1j * B_charging
            Y_bus[to_bus, to_bus] += Y_line + 1j * B_charging
            Y_bus[from_bus, to_bus] -= Y_line
            Y_bus[to_bus, from_bus] -= Y_line
        
        return Y_bus
    
    def _calculate_power_injections(self, Y_bus, V, theta):
        """Calculate power injections at each bus"""
        n_bus = len(V)
        P_calc = np.zeros(n_bus)
        Q_calc = np.zeros(n_bus)
        
        for i in range(n_bus):
            for j in range(n_bus):
                Y_mag = abs(Y_bus[i, j])
                Y_angle = np.angle(Y_bus[i, j])
                theta_ij = theta[i] - theta[j]
                
                P_calc[i] += V[i] * V[j] * Y_mag * np.cos(theta_ij - Y_angle)
                Q_calc[i] += V[i] * V[j] * Y_mag * np.sin(theta_ij - Y_angle)
        
        return P_calc, Q_calc
    
    def _build_jacobian(self, Y_bus, V, theta):
        """Build Jacobian matrix for Newton-Raphson"""
        n_bus = len(V)
        n_pq = n_bus - 1  # Number of PQ buses (excluding slack)
        
        # Jacobian size: (2*n_pq) x (2*n_pq)
        J = np.zeros((2 * n_pq, 2 * n_pq))
        
        # J11: dP/dtheta (excluding slack bus)
        for i in range(1, n_bus):  # Skip slack bus
            for j in range(1, n_bus):  # Skip slack bus
                if i == j:
                    # Diagonal elements
                    sum_val = 0
                    for k in range(n_bus):
                        if k != i:
                            Y_mag = abs(Y_bus[i, k])
                            Y_angle = np.angle(Y_bus[i, k])
                            theta_ik = theta[i] - theta[k]
                            sum_val += V[k] * Y_mag * np.sin(theta_ik - Y_angle)
                    J[i-1, j-1] = -V[i] * sum_val
                else:
                    # Off-diagonal elements
                    Y_mag = abs(Y_bus[i, j])
                    Y_angle = np.angle(Y_bus[i, j])
                    theta_ij = theta[i] - theta[j]
                    J[i-1, j-1] = V[i] * V[j] * Y_mag * np.sin(theta_ij - Y_angle)
        
        # J12: dP/dV (excluding slack bus)
        for i in range(1, n_bus):
            for j in range(1, n_bus):
                if i == j:
                    # Diagonal elements
                    sum_val = 0
                    for k in range(n_bus):
                        Y_mag = abs(Y_bus[i, k])
                        Y_angle = np.angle(Y_bus[i, k])
                        theta_ik = theta[i] - theta[k]
                        sum_val += V[k] * Y_mag * np.cos(theta_ik - Y_angle)
                    J[i-1, n_pq + j-1] = sum_val + V[i] * abs(Y_bus[i, i]) * np.cos(np.angle(Y_bus[i, i]))
                else:
                    # Off-diagonal elements
                    Y_mag = abs(Y_bus[i, j])
                    Y_angle = np.angle(Y_bus[i, j])
                    theta_ij = theta[i] - theta[j]
                    J[i-1, n_pq + j-1] = V[i] * Y_mag * np.cos(theta_ij - Y_angle)
        
        # J21: dQ/dtheta (excluding slack bus)
        for i in range(1, n_bus):
            for j in range(1, n_bus):
                if i == j:
                    # Diagonal elements
                    sum_val = 0
                    for k in range(n_bus):
                        if k != i:
                            Y_mag = abs(Y_bus[i, k])
                            Y_angle = np.angle(Y_bus[i, k])
                            theta_ik = theta[i] - theta[k]
                            sum_val += V[k] * Y_mag * np.cos(theta_ik - Y_angle)
                    J[n_pq + i-1, j-1] = V[i] * sum_val
                else:
                    # Off-diagonal elements
                    Y_mag = abs(Y_bus[i, j])
                    Y_angle = np.angle(Y_bus[i, j])
                    theta_ij = theta[i] - theta[j]
                    J[n_pq + i-1, j-1] = -V[i] * V[j] * Y_mag * np.cos(theta_ij - Y_angle)
        
        # J22: dQ/dV (excluding slack bus)
        for i in range(1, n_bus):
            for j in range(1, n_bus):
                if i == j:
                    # Diagonal elements
                    sum_val = 0
                    for k in range(n_bus):
                        Y_mag = abs(Y_bus[i, k])
                        Y_angle = np.angle(Y_bus[i, k])
                        theta_ik = theta[i] - theta[k]
                        sum_val += V[k] * Y_mag * np.sin(theta_ik - Y_angle)
                    J[n_pq + i-1, n_pq + j-1] = sum_val - V[i] * abs(Y_bus[i, i]) * np.sin(np.angle(Y_bus[i, i]))
                else:
                    # Off-diagonal elements
                    Y_mag = abs(Y_bus[i, j])
                    Y_angle = np.angle(Y_bus[i, j])
                    theta_ij = theta[i] - theta[j]
                    J[n_pq + i-1, n_pq + j-1] = V[i] * Y_mag * np.sin(theta_ij - Y_angle)
        
        return J
    
    def _calculate_line_flows(self, Y_bus, S_base=100.0):
        """Calculate power flows on transmission lines"""
        lines = self.network['lines']
        self.line_flows = []
        self.line_loadings = []
        
        for line in lines:
            from_bus = line['from_bus']
            to_bus = line['to_bus']
            
            # Line parameters
            R = line['resistance']
            X = line['reactance']
            Z = R + 1j * X
            Y_line = 1 / Z
            
            # Voltages
            V_from = self.voltages[from_bus] * np.exp(1j * self.angles[from_bus])
            V_to = self.voltages[to_bus] * np.exp(1j * self.angles[to_bus])
            
            # Current flows
            I_from_to = Y_line * (V_from - V_to)
            I_to_from = Y_line * (V_to - V_from)
            
            # Power flows (in per-unit)
            S_from_to = V_from * np.conj(I_from_to)
            S_to_from = V_to * np.conj(I_to_from)
            
            # Convert to MW/MVAr for display
            P_from_to = S_from_to.real * S_base  # Convert pu to MW
            Q_from_to = S_from_to.imag * S_base  # Convert pu to MVAr
            P_to_from = S_to_from.real * S_base  # Convert pu to MW
            Q_to_from = S_to_from.imag * S_base  # Convert pu to MVAr
            
            # Line loading (as percentage of rating)
            S_mag = abs(S_from_to) * S_base  # Convert pu to MVA
            loading = (S_mag / line['rating']) * 100 if line['rating'] > 0 else 0
            
            self.line_flows.append({
                'from_bus': from_bus,
                'to_bus': to_bus,
                'P_from_to': P_from_to,
                'Q_from_to': Q_from_to,
                'P_to_from': P_to_from,
                'Q_to_from': Q_to_from,
                'S_magnitude': S_mag,
                'loading_percent': loading
            })
            
            self.line_loadings.append(loading)

    def _diagnose_convergence_failure(self, P_net, Q_net, Y_bus, V, theta,
                                      final_iteration, final_mismatch):
        """Provide detailed diagnosis of power flow convergence failure"""
        st.error("❌ **Power Flow Convergence Failed**")
        
        # Basic convergence info
        st.error(f"🔄 **Iterations:** {final_iteration + 1} (max: 50)")
        mismatch_msg = (f"📊 **Final Mismatch:** {final_mismatch:.6f} pu "
                        "(target: 1e-6)")
        st.error(mismatch_msg)
        
        # Calculate final power mismatches for analysis
        P_calc, Q_calc = self._calculate_power_injections(Y_bus, V, theta)
        dP = P_net[1:] - P_calc[1:]  # Exclude slack bus
        dQ = Q_net[1:] - Q_calc[1:]  # Exclude slack bus
        
        # Detailed diagnostic analysis
        st.markdown("### 🔍 **Convergence Failure Analysis**")
        
        # 1. Power Balance Issues
        with st.expander("⚡ Power Balance Analysis", expanded=True):
            # Convert per-unit to MW for display (S_base = 100 MVA)
            total_gen = sum(P_net[P_net > 0]) * 100  # Convert pu to MW
            total_load = abs(sum(P_net[P_net < 0])) * 100  # Convert pu to MW
            power_balance = total_gen - total_load
            
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("Total Generation", f"{total_gen:.1f} MW")
            with col2:
                st.metric("Total Load", f"{total_load:.1f} MW")
            with col3:
                delta_str = 'Surplus' if power_balance > 0 else 'Deficit'
                st.metric("Power Balance", f"{power_balance:.1f} MW",
                          delta=delta_str)
            
            if abs(power_balance) > 1.0:
                if power_balance < -10:
                    st.error("🚨 **Critical Issue:** Insufficient generation capacity!")
                    st.error("   → Increase generator dispatch or add generation")
                elif power_balance > 10:
                    st.warning("⚠️ **Issue:** Excess generation capacity")
                    st.warning("   → Reduce generator dispatch or add load")
        
        # 2. Bus-by-bus mismatch analysis
        with st.expander("🔌 Bus Mismatch Analysis", expanded=True):
            bus_data = []
            critical_buses = []
            
            for i in range(len(self.network['buses'])):
                bus = self.network['buses'][i]
                if i == 0:  # Slack bus
                    p_mismatch = 0  # Slack bus absorbs imbalance
                    q_mismatch = 0
                else:
                    p_mismatch = dP[i-1] if i-1 < len(dP) else 0
                    q_mismatch = dQ[i-1] if i-1 < len(dQ) else 0
                
                # Identify critical buses
                if abs(p_mismatch) > 0.01 or abs(q_mismatch) > 0.01:
                    critical_buses.append(i+1)
                
                bus_data.append({
                    'Bus': i + 1,
                    'Name': bus['name'],
                    'Type': bus['type'],
                    'P_net (MW)': f"{P_net[i] * 100:.2f}",  # Convert pu to MW
                    'P_mismatch (pu)': f"{p_mismatch:.4f}",
                    'Q_mismatch (pu)': f"{q_mismatch:.4f}",
                    'Voltage (pu)': f"{V[i]:.4f}",
                    'Angle (deg)': f"{np.degrees(theta[i]):.2f}"
                })
            
            df_bus_analysis = pd.DataFrame(bus_data)
            st.dataframe(df_bus_analysis, use_container_width=True)
            
            if critical_buses:
                st.error(f"🎯 **Critical Buses:** {', '.join(map(str, critical_buses))}")
        
        # 3. Voltage Analysis
        with st.expander("📈 Voltage Analysis", expanded=True):
            voltage_issues = []
            
            for i, v in enumerate(V):
                bus_name = f"Bus {i+1}"
                if v < 0.9:
                    voltage_issues.append(f"🔴 {bus_name}: Low voltage ({v:.3f} pu)")
                elif v > 1.1:
                    voltage_issues.append(f"🔴 {bus_name}: High voltage ({v:.3f} pu)")
                elif v < 0.95:
                    voltage_issues.append(f"🟡 {bus_name}: Marginal voltage ({v:.3f} pu)")
            
            if voltage_issues:
                st.error("⚠️ **Voltage Issues Detected:**")
                for issue in voltage_issues:
                    st.write(f"   • {issue}")
            else:
                st.success("✅ All bus voltages within acceptable range")
        
        # 4. Line Loading Analysis
        with st.expander("🔗 Transmission Analysis", expanded=True):
            if hasattr(self, 'line_flows') and self.line_flows:
                congested_lines = []
                for i, flow in enumerate(self.line_flows):
                    if flow['loading_percent'] > 100:
                        line_name = f"Line {flow['from_bus']+1}-{flow['to_bus']+1}"
                        congested_lines.append(
                            f"{line_name}: {flow['loading_percent']:.1f}%"
                        )
                
                if congested_lines:
                    st.error("🚨 **Line Congestion Detected:**")
                    for line in congested_lines:
                        st.write(f"   • {line}")
                    st.error("   → Transmission capacity exceeded!")
                else:
                    st.info("ℹ️ No transmission congestion detected")
            else:
                st.info("ℹ️ Line flow analysis not available")
        
        # 5. Recommended Actions
        with st.expander("💡 Recommended Actions", expanded=True):
            recommendations = []
            
            # Based on power balance
            if abs(power_balance) > 10:
                if power_balance < 0:
                    recommendations.append(
                        "🔧 Increase generator capacity or dispatch"
                    )
                    recommendations.append(
                        "🔧 Reduce load demand"
                    )
                else:
                    recommendations.append(
                        "🔧 Reduce generator dispatch"
                    )
                    recommendations.append(
                        "🔧 Increase load demand"
                    )
            
            # Based on voltage issues
            low_voltage_buses = [i for i, v in enumerate(V) if v < 0.95]
            if low_voltage_buses:
                recommendations.append(
                    "🔧 Add reactive power support (capacitors/generators)"
                )
                recommendations.append(
                    "🔧 Reduce transmission losses"
                )
            
            # Based on convergence behavior
            if final_mismatch > 1e-3:
                recommendations.append(
                    "🔧 Check network connectivity and parameters"
                )
                recommendations.append(
                    "🔧 Verify generator and load data consistency"
                )
            
            # Based on iterations
            if final_iteration > 30:
                recommendations.append(
                    "🔧 System may be operating near stability limit"
                )
                recommendations.append(
                    "🔧 Consider network reinforcement"
                )
            
            if recommendations:
                st.markdown("**Suggested Solutions:**")
                for rec in recommendations:
                    st.write(f"   • {rec}")
            else:
                st.write("🤔 Complex convergence issue - review system parameters")


def initialize_session_state():
    """Initialize session state variables"""
    if 'generators' not in st.session_state:
        st.session_state.generators = [
            {
                'name': 'Gen1',
                'bus': 0,
                'quantities': [100, 150],
                'prices': [25, 35],
                'min_capacity': 50,
                'max_capacity': 250
            },
            {
                'name': 'Gen2', 
                'bus': 1,
                'quantities': [120, 100],
                'prices': [30, 45],
                'min_capacity': 40,
                'max_capacity': 220
            },
            {
                'name': 'Gen3',
                'bus': 2,
                'quantities': [80, 120],
                'prices': [20, 30],
                'min_capacity': 30,
                'max_capacity': 200
            }
        ]
    
    if 'retailers' not in st.session_state:
        st.session_state.retailers = [
            {
                'name': 'Retailer1',
                'bus': 3,
                'quantities': [150, 100],
                'prices': [60, 40]
            },
            {
                'name': 'Retailer2',
                'bus': 4,
                'quantities': [120, 80],
                'prices': [55, 35]
            },
            {
                'name': 'Retailer3',
                'bus': 2,
                'quantities': [100, 120],
                'prices': [50, 30]
            }
        ]
    
    if 'network' not in st.session_state:
        st.session_state.network = {
            'buses': [
                {'name': 'Bus1', 'type': 'Slack', 'v_magnitude': 1.05, 'generators': ['Gen1'], 'retailers': []},
                {'name': 'Bus2', 'type': 'PV', 'v_magnitude': 1.02, 'generators': ['Gen2'], 'retailers': []},
                {'name': 'Bus3', 'type': 'PQ', 'v_magnitude': 1.00, 'generators': ['Gen3'], 'retailers': ['Retailer3']},
                {'name': 'Bus4', 'type': 'PQ', 'v_magnitude': 1.00, 'generators': [], 'retailers': ['Retailer1']},
                {'name': 'Bus5', 'type': 'PQ', 'v_magnitude': 1.00, 'generators': [], 'retailers': ['Retailer2']}
            ],
            'lines': [
                {'from_bus': 0, 'to_bus': 1, 'resistance': 0.02, 'reactance': 0.08, 'susceptance': 0.10, 'rating': 300},
                {'from_bus': 0, 'to_bus': 3, 'resistance': 0.03, 'reactance': 0.12, 'susceptance': 0.08, 'rating': 250},
                {'from_bus': 1, 'to_bus': 2, 'resistance': 0.025, 'reactance': 0.10, 'susceptance': 0.09, 'rating': 200},
                {'from_bus': 1, 'to_bus': 4, 'resistance': 0.04, 'reactance': 0.15, 'susceptance': 0.06, 'rating': 180},
                {'from_bus': 2, 'to_bus': 3, 'resistance': 0.035, 'reactance': 0.14, 'susceptance': 0.07, 'rating': 220},
                {'from_bus': 2, 'to_bus': 4, 'resistance': 0.03, 'reactance': 0.11, 'susceptance': 0.08, 'rating': 200},
                {'from_bus': 3, 'to_bus': 4, 'resistance': 0.045, 'reactance': 0.18, 'susceptance': 0.05, 'rating': 150}
            ]
        }
    
    if 'market_results' not in st.session_state:
        st.session_state.market_results = None
    
    if 'powerflow_results' not in st.session_state:
        st.session_state.powerflow_results = None

def render_sidebar():
    """Render sidebar configuration"""
    st.sidebar.markdown("## ⚙️ Market Configuration")
    
    # Market solve button
    if st.sidebar.button("🏪 Solve Market", type="primary"):
        solve_market()
    
    if st.sidebar.button("⚡ Solve Power Flow", type="secondary"):
        if st.session_state.market_results:
            solve_power_flow()
        else:
            st.sidebar.error("Solve market first!")
    
    if st.sidebar.button("🔄 Clear Results"):
        st.session_state.market_results = None
        st.session_state.powerflow_results = None
        st.rerun()
    
    # Network configuration
    st.sidebar.markdown("### 🔌 Network Settings")
    
    if st.sidebar.button("📊 Default Network"):
        initialize_session_state()
        st.rerun()

def solve_market():
    """Solve the electricity market"""
    try:
        market = ElectricityMarket(
            st.session_state.generators,
            st.session_state.retailers, 
            st.session_state.network
        )
        
        if market.solve_market():
            st.session_state.market_results = {
                'market': market,
                'price': market.market_price,
                'quantity': market.cleared_quantity,
                'generation_dispatch': market.dispatched_generation,
                'demand_dispatch': market.dispatched_demand,
                'generator_revenues': market.generator_revenues,
                'retailer_costs': market.retailer_costs
            }
            st.success("✅ Market solved successfully!")
        else:
            st.error("❌ Market solving failed!")
            
    except Exception as e:
        st.error(f"Market solving error: {str(e)}")

def solve_power_flow():
    """Solve power flow analysis"""
    try:
        if not st.session_state.market_results:
            st.error("No market results available!")
            return
        
        pf_solver = PowerFlowSolver(st.session_state.network)
        
        generation_dispatch = st.session_state.market_results['generation_dispatch']
        demand_dispatch = st.session_state.market_results['demand_dispatch']
        
        if pf_solver.solve_ac_power_flow(generation_dispatch, demand_dispatch):
            st.session_state.powerflow_results = {
                'solver': pf_solver,
                'voltages': pf_solver.voltages,
                'angles': pf_solver.angles,
                'line_flows': pf_solver.line_flows,
                'line_loadings': pf_solver.line_loadings,
                'convergence': pf_solver.convergence_history
            }
            st.success("✅ Power flow solved successfully!")
        else:
            st.error("❌ Power flow solving failed!")
            
    except Exception as e:
        st.error(f"Power flow solving error: {str(e)}")

def render_market_setup():
    """Render market setup interface"""
    st.markdown("## 🏪 Market Setup")
    
    # Show info about dynamic updates
    st.info("💡 **Dynamic Configuration**: Generators and retailers are automatically created based on bus assignments in the Network Topology. Modify bus data to add/remove participants.")
    
    col1, col2 = st.columns(2)
    
    with col1:
        st.markdown("### 🔴 Generator Bids (Supply)")
        
        for i, gen in enumerate(st.session_state.generators):
            with st.expander(f"Generator: {gen['name']} (Bus {gen['bus'] + 1})", expanded=True):
                st.markdown('<div class="generator-card">', unsafe_allow_html=True)
                
                # Generator parameters
                col1_gen, col2_gen = st.columns(2)
                with col1_gen:
                    gen['min_capacity'] = st.number_input(
                        f"Min Capacity (MW)", 
                        min_value=0, max_value=500, 
                        value=gen['min_capacity'],
                        key=f"gen_min_{i}"
                    )
                with col2_gen:
                    gen['max_capacity'] = st.number_input(
                        f"Max Capacity (MW)", 
                        min_value=gen['min_capacity'], max_value=1000,
                        value=gen['max_capacity'],
                        key=f"gen_max_{i}"
                    )
                
                # Bid 1
                st.markdown("**Bid 1 (Lower Cost):**")
                col1_bid1, col2_bid1 = st.columns(2)
                with col1_bid1:
                    gen['quantities'][0] = st.number_input(
                        "Quantity 1 (MW)", 
                        min_value=0, max_value=gen['max_capacity'],
                        value=gen['quantities'][0],
                        key=f"gen_q1_{i}"
                    )
                with col2_bid1:
                    gen['prices'][0] = st.number_input(
                        "Price 1 ($/MWh)", 
                        min_value=0.0, max_value=200.0,
                        value=float(gen['prices'][0]),
                        key=f"gen_p1_{i}"
                    )
                
                # Bid 2
                st.markdown("**Bid 2 (Higher Cost):**")
                col1_bid2, col2_bid2 = st.columns(2)
                with col1_bid2:
                    gen['quantities'][1] = st.number_input(
                        "Quantity 2 (MW)", 
                        min_value=0, max_value=gen['max_capacity'] - gen['quantities'][0],
                        value=gen['quantities'][1],
                        key=f"gen_q2_{i}"
                    )
                with col2_bid2:
                    gen['prices'][1] = st.number_input(
                        "Price 2 ($/MWh)", 
                        min_value=gen['prices'][0], max_value=200.0,
                        value=float(gen['prices'][1]),
                        key=f"gen_p2_{i}"
                    )
                
                st.markdown('</div>', unsafe_allow_html=True)
    
    with col2:
        st.markdown("### 🔵 Retailer Bids (Demand)")
        
        for i, ret in enumerate(st.session_state.retailers):
            with st.expander(f"Retailer: {ret['name']} (Bus {ret['bus'] + 1})", expanded=True):
                st.markdown('<div class="retailer-card">', unsafe_allow_html=True)
                
                # Bid 1
                st.markdown("**Bid 1 (Higher Price):**")
                col1_bid1, col2_bid1 = st.columns(2)
                with col1_bid1:
                    ret['quantities'][0] = st.number_input(
                        "Quantity 1 (MW)", 
                        min_value=0, max_value=500,
                        value=ret['quantities'][0],
                        key=f"ret_q1_{i}"
                    )
                with col2_bid1:
                    ret['prices'][0] = st.number_input(
                        "Price 1 ($/MWh)", 
                        min_value=0.0, max_value=200.0,
                        value=float(ret['prices'][0]),
                        key=f"ret_p1_{i}"
                    )
                
                # Bid 2
                st.markdown("**Bid 2 (Lower Price):**")
                col1_bid2, col2_bid2 = st.columns(2)
                with col1_bid2:
                    ret['quantities'][1] = st.number_input(
                        "Quantity 2 (MW)", 
                        min_value=0, max_value=500,
                        value=ret['quantities'][1],
                        key=f"ret_q2_{i}"
                    )
                with col2_bid2:
                    ret['prices'][1] = st.number_input(
                        "Price 2 ($/MWh)", 
                        min_value=0.0, max_value=ret['prices'][0],
                        value=float(ret['prices'][1]),
                        key=f"ret_p2_{i}"
                    )
                
                st.markdown('</div>', unsafe_allow_html=True)

def _update_bus_configuration(edited_buses_df):
    """Update bus configuration and regenerate generators/retailers lists"""
    try:
        # Update network bus configuration
        for i, row in edited_buses_df.iterrows():
            bus_idx = int(row['Bus']) - 1  # Convert to 0-based index
            
            # Update bus properties
            st.session_state.network['buses'][bus_idx]['type'] = row['Type']
            st.session_state.network['buses'][bus_idx]['v_magnitude'] = row['V_nom']
            
            # Parse generators and retailers from comma-separated strings
            generators = []
            if row['Generators'] and row['Generators'].strip():
                generators = [g.strip() for g in row['Generators'].split(',') if g.strip()]
            
            retailers = []
            if row['Retailers'] and row['Retailers'].strip():
                retailers = [r.strip() for r in row['Retailers'].split(',') if r.strip()]
            
            # Update bus assignments
            st.session_state.network['buses'][bus_idx]['generators'] = generators
            st.session_state.network['buses'][bus_idx]['retailers'] = retailers
        
        # Regenerate generator and retailer lists based on new bus assignments
        _regenerate_generators_list()
        _regenerate_retailers_list()
        
        # Clear existing results to force re-analysis
        st.session_state.market_results = None
        st.session_state.powerflow_results = None
        
        st.success("✅ Bus configuration updated successfully!")
        st.info("🔄 Market and power flow results cleared - please re-run analysis")
        
    except Exception as e:
        st.error(f"Error updating bus configuration: {str(e)}")

def _regenerate_generators_list():
    """Regenerate generators list based on current bus assignments"""
    new_generators = []
    existing_gen_dict = {gen['name']: gen for gen in st.session_state.generators}
    
    # Collect all generator names from all buses
    all_generator_names = set()
    for bus_idx, bus in enumerate(st.session_state.network['buses']):
        for gen_name in bus.get('generators', []):
            all_generator_names.add((gen_name, bus_idx))
    
    # Create generators based on bus assignments
    for gen_name, bus_idx in all_generator_names:
        if gen_name in existing_gen_dict:
            # Update existing generator with new bus assignment
            existing_gen = existing_gen_dict[gen_name].copy()
            existing_gen['bus'] = bus_idx
            new_generators.append(existing_gen)
        else:
            # Create new generator with default parameters
            new_generators.append({
                'name': gen_name,
                'bus': bus_idx,
                'quantities': [100, 150],  # Default bid quantities
                'prices': [30, 45],        # Default bid prices
                'min_capacity': 50,
                'max_capacity': 250
            })
    
    st.session_state.generators = new_generators

def _regenerate_retailers_list():
    """Regenerate retailers list based on current bus assignments"""
    new_retailers = []
    existing_ret_dict = {ret['name']: ret for ret in st.session_state.retailers}
    
    # Collect all retailer names from all buses
    all_retailer_names = set()
    for bus_idx, bus in enumerate(st.session_state.network['buses']):
        for ret_name in bus.get('retailers', []):
            all_retailer_names.add((ret_name, bus_idx))
    
    # Create retailers based on bus assignments
    for ret_name, bus_idx in all_retailer_names:
        if ret_name in existing_ret_dict:
            # Update existing retailer with new bus assignment
            existing_ret = existing_ret_dict[ret_name].copy()
            existing_ret['bus'] = bus_idx
            new_retailers.append(existing_ret)
        else:
            # Create new retailer with default parameters
            new_retailers.append({
                'name': ret_name,
                'bus': bus_idx,
                'quantities': [120, 100],  # Default bid quantities
                'prices': [50, 35]         # Default bid prices
            })
    
    st.session_state.retailers = new_retailers

def render_network_topology():
    """Render network topology visualization"""
    st.markdown("## 🔌 Network Topology")
    
    # Create network graph
    G = nx.Graph()
    
    # Add nodes
    for i, bus in enumerate(st.session_state.network['buses']):
        G.add_node(i, name=bus['name'], type=bus['type'])
    
    # Add edges
    edge_labels = {}
    for line in st.session_state.network['lines']:
        G.add_edge(line['from_bus'], line['to_bus'])
        edge_labels[(line['from_bus'], line['to_bus'])] = f"R={line['resistance']:.3f}\nX={line['reactance']:.3f}"
    
    # Create layout
    pos = nx.spring_layout(G, seed=42, k=2, iterations=50)
    
    # Create plotly figure
    fig = go.Figure()
    
    # Add edges
    for edge in G.edges():
        x0, y0 = pos[edge[0]]
        x1, y1 = pos[edge[1]]
        
        fig.add_trace(go.Scatter(
            x=[x0, x1, None], 
            y=[y0, y1, None],
            mode='lines',
            line=dict(width=2, color='gray'),
            hoverinfo='none',
            showlegend=False
        ))
    
    # Add nodes
    node_colors = {'Slack': 'red', 'PV': 'blue', 'PQ': 'green'}
    
    for node in G.nodes():
        x, y = pos[node]
        bus = st.session_state.network['buses'][node]
        
        # Node info
        generators = bus.get('generators', [])
        retailers = bus.get('retailers', [])
        info_text = f"Bus {node + 1}: {bus['name']}<br>"
        info_text += f"Type: {bus['type']}<br>"
        if generators:
            info_text += f"Generators: {', '.join(generators)}<br>"
        if retailers:
            info_text += f"Retailers: {', '.join(retailers)}"
        
        fig.add_trace(go.Scatter(
            x=[x], y=[y],
            mode='markers+text',
            marker=dict(
                size=30,
                color=node_colors.get(bus['type'], 'gray'),
                line=dict(width=2, color='white')
            ),
            text=[f"Bus {node + 1}"],
            textposition="middle center",
            textfont=dict(color="white", size=10),
            hovertext=info_text,
            hoverinfo='text',
            name=bus['type'],
            showlegend=False
        ))
    
    fig.update_layout(
        title="Power System Network Topology",
        showlegend=True,
        hovermode='closest',
        margin=dict(b=20,l=5,r=5,t=40),
        annotations=[
            dict(
                text="Red=Slack, Blue=PV, Green=PQ",
                showarrow=False,
                xref="paper", yref="paper",
                x=0.005, y=-0.002,
                xanchor='left', yanchor='bottom',
                font=dict(size=12)
            )
        ],
        xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
        yaxis=dict(showgrid=False, zeroline=False, showticklabels=False)
    )
    
    st.plotly_chart(fig, use_container_width=True)
    
    # Network data table
    st.markdown("### 📊 Network Data")
    
    col1, col2 = st.columns(2)
    
    with col1:
        st.markdown("**Bus Data:**")
        bus_data = []
        for i, bus in enumerate(st.session_state.network['buses']):
            bus_data.append({
                'Bus': i + 1,
                'Name': bus['name'],
                'Type': bus['type'],
                'V_nom': bus['v_magnitude'],
                'Generators': ', '.join(bus.get('generators', [])) or '',
                'Retailers': ', '.join(bus.get('retailers', [])) or ''
            })
        
        df_buses = pd.DataFrame(bus_data)
        
        # Create editable bus dataframe
        edited_buses = st.data_editor(
            df_buses,
            column_config={
                'Bus': st.column_config.NumberColumn(
                    'Bus #',
                    disabled=True,
                    help='Bus number (cannot be edited)'
                ),
                'Name': st.column_config.TextColumn(
                    'Bus Name',
                    disabled=True,
                    help='Bus name (cannot be edited)'
                ),
                'Type': st.column_config.SelectboxColumn(
                    'Bus Type',
                    options=['Slack', 'PV', 'PQ'],
                    help='Bus type: Slack (reference), PV (generator), PQ (load)'
                ),
                'V_nom': st.column_config.NumberColumn(
                    'V_nom (pu)',
                    min_value=0.9,
                    max_value=1.1,
                    step=0.01,
                    format="%.3f",
                    help='Nominal voltage magnitude in per unit'
                ),
                'Generators': st.column_config.TextColumn(
                    'Generators',
                    help='Comma-separated list of generators (e.g., Gen1, Gen2)'
                ),
                'Retailers': st.column_config.TextColumn(
                    'Retailers',
                    help='Comma-separated list of retailers'
                )
            },
            use_container_width=True,
            hide_index=True
        )
        
        # Check for changes and update bus data
        if not edited_buses.equals(df_buses):
            st.info("📝 Bus data has been modified")
            
            # Update button
            if st.button("🔄 Update Bus Configuration", type="primary"):
                _update_bus_configuration(edited_buses)
                st.rerun()
    
    with col2:
        st.markdown("**Line Data:**")
        line_data = []
        for i, line in enumerate(st.session_state.network['lines']):
            line_data.append({
                'Line_ID': i,
                'From': line['from_bus'] + 1,
                'To': line['to_bus'] + 1,
                'R (pu)': line['resistance'],
                'X (pu)': line['reactance'],
                'B (pu)': line['susceptance'],
                'Rating (MW)': line['rating']
            })
        
        df_lines = pd.DataFrame(line_data)
        
        # Create editable dataframe
        edited_lines = st.data_editor(
            df_lines,
            column_config={
                'Line_ID': st.column_config.NumberColumn(
                    'Line ID',
                    disabled=True,
                    help='Line identifier (cannot be edited)'
                ),
                'From': st.column_config.NumberColumn(
                    'From Bus',
                    disabled=True,
                    help='From bus number (cannot be edited)'
                ),
                'To': st.column_config.NumberColumn(
                    'To Bus',
                    disabled=True,
                    help='To bus number (cannot be edited)'
                ),
                'R (pu)': st.column_config.NumberColumn(
                    'R (pu)',
                    min_value=0.0,
                    max_value=1.0,
                    step=0.001,
                    format="%.4f",
                    help='Line resistance in per unit'
                ),
                'X (pu)': st.column_config.NumberColumn(
                    'X (pu)',
                    min_value=0.0,
                    max_value=1.0,
                    step=0.001,
                    format="%.4f",
                    help='Line reactance in per unit'
                ),
                'B (pu)': st.column_config.NumberColumn(
                    'B (pu)',
                    min_value=0.0,
                    max_value=1.0,
                    step=0.001,
                    format="%.4f",
                    help='Line susceptance in per unit'
                ),
                'Rating (MW)': st.column_config.NumberColumn(
                    'Rating (MW)',
                    min_value=0,
                    max_value=1000,
                    step=10,
                    help='Line rating in MW'
                )
            },
            use_container_width=True,
            hide_index=True
        )
        
        # Update network data if changes are made
        if not edited_lines.equals(df_lines):
            st.info("📝 Line data has been modified")
            
            # Update button
            if st.button("💾 Update Line Data", type="primary"):
                # Update the network data with edited values
                for i, row in edited_lines.iterrows():
                    line_id = int(row['Line_ID'])
                    line = st.session_state.network['lines'][line_id]
                    line['resistance'] = float(row['R (pu)'])
                    line['reactance'] = float(row['X (pu)'])
                    line['susceptance'] = float(row['B (pu)'])
                    line['rating'] = int(row['Rating (MW)'])
                
                # Clear previous power flow results since network changed
                st.session_state.powerflow_results = None
                
                st.success("✅ Line data updated successfully!")
                msg = ("ℹ️ Previous power flow results cleared. "
                       "Re-solve with new data.")
                st.info(msg)
                st.rerun()


def render_market_results():
    """Render market clearing results"""
    st.markdown("## 📈 Market Results")
    
    if not st.session_state.market_results:
        st.info("Solve the market first to see results.")
        return
    
    market_data = st.session_state.market_results
    
    # Market summary
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        st.metric("Market Price", f"${market_data['price']:.2f}/MWh")
    
    with col2:
        st.metric("Cleared Quantity", f"{market_data['quantity']:.1f} MW")
    
    with col3:
        total_revenue = sum(market_data['generator_revenues'].values())
        st.metric("Total Generator Revenue", f"${total_revenue:,.0f}")
    
    with col4:
        total_cost = sum(market_data['retailer_costs'].values())
        st.metric("Total Retailer Cost", f"${total_cost:,.0f}")
    
    # Supply and demand curves
    st.markdown("### 📊 Supply and Demand Curves")
    
    market = market_data['market']
    
    # Build supply curve
    supply_quantities = [0]
    supply_prices = [0]
    cumulative_supply = 0
    
    for bid in market.supply_bids:
        supply_quantities.extend([cumulative_supply, cumulative_supply + bid['quantity']])
        supply_prices.extend([bid['price'], bid['price']])
        cumulative_supply += bid['quantity']
    
    # Build demand curve
    demand_quantities = [0]
    demand_prices = [200]  # Start high
    cumulative_demand = 0
    
    for bid in market.demand_bids:
        demand_quantities.extend([cumulative_demand, cumulative_demand + bid['quantity']])
        demand_prices.extend([bid['price'], bid['price']])
        cumulative_demand += bid['quantity']
    
    # Add final point for demand
    demand_quantities.append(cumulative_demand)
    demand_prices.append(0)
    
    fig_market = go.Figure()
    
    # Supply curve
    fig_market.add_trace(go.Scatter(
        x=supply_quantities,
        y=supply_prices,
        mode='lines',
        name='Supply',
        line=dict(color='red', width=3),
        fill='tonexty'
    ))
    
    # Demand curve
    fig_market.add_trace(go.Scatter(
        x=demand_quantities,
        y=demand_prices,
        mode='lines',
        name='Demand',
        line=dict(color='blue', width=3),
        fill='tozeroy'
    ))
    
    # Market clearing point
    fig_market.add_trace(go.Scatter(
        x=[market_data['quantity']],
        y=[market_data['price']],
        mode='markers',
        name='Market Clearing',
        marker=dict(size=15, color='green', symbol='star')
    ))
    
    # Add vertical line at clearing quantity
    fig_market.add_vline(
        x=market_data['quantity'], 
        line_dash="dash", 
        line_color="green",
        annotation_text=f"Cleared: {market_data['quantity']:.1f} MW"
    )
    
    # Add horizontal line at clearing price
    fig_market.add_hline(
        y=market_data['price'], 
        line_dash="dash", 
        line_color="green",
        annotation_text=f"Price: ${market_data['price']:.2f}/MWh"
    )
    
    fig_market.update_layout(
        title="Market Clearing: Supply and Demand",
        xaxis_title="Quantity (MW)",
        yaxis_title="Price ($/MWh)",
        showlegend=True
    )
    
    st.plotly_chart(fig_market, use_container_width=True)
    
    # Dispatch results
    col1, col2 = st.columns(2)
    
    with col1:
        st.markdown("### 🔴 Generator Dispatch")
        
        gen_results = []
        for gen in st.session_state.generators:
            gen_name = gen['name']
            dispatch = market_data['generation_dispatch'].get(gen_name, 0)
            revenue = market_data['generator_revenues'].get(gen_name, 0)
            
            gen_results.append({
                'Generator': gen_name,
                'Bus': gen['bus'] + 1,
                'Dispatch (MW)': f"{dispatch:.1f}",
                'Revenue ($)': f"{revenue:,.0f}",
                'Capacity Factor (%)': f"{(dispatch/gen['max_capacity']*100):.1f}"
            })
        
        df_gen = pd.DataFrame(gen_results)
        st.dataframe(df_gen, use_container_width=True)
    
    with col2:
        st.markdown("### 🔵 Retailer Dispatch")
        
        ret_results = []
        for ret in st.session_state.retailers:
            ret_name = ret['name']
            dispatch = market_data['demand_dispatch'].get(ret_name, 0)
            cost = market_data['retailer_costs'].get(ret_name, 0)
            total_bid = sum(ret['quantities'])
            
            ret_results.append({
                'Retailer': ret_name,
                'Bus': ret['bus'] + 1,
                'Dispatch (MW)': f"{dispatch:.1f}",
                'Cost ($)': f"{cost:,.0f}",
                'Fill Rate (%)': f"{(dispatch/total_bid*100 if total_bid > 0 else 0):.1f}"
            })
        
        df_ret = pd.DataFrame(ret_results)
        st.dataframe(df_ret, use_container_width=True)

def render_power_flow_results():
    """Render power flow analysis results"""
    st.markdown("## ⚡ Power Flow Analysis")
    
    if not st.session_state.powerflow_results:
        st.info("Solve power flow first to see results.")
        return
    
    if not st.session_state.market_results:
        st.warning("No market results available for power flow analysis.")
        return
    
    pf_data = st.session_state.powerflow_results
    market_data = st.session_state.market_results
    
    # Convergence summary
    st.markdown("### 🎯 Power Flow Convergence")
    
    col1, col2, col3 = st.columns(3)
    
    with col1:
        st.metric("Iterations", len(pf_data['convergence']))
    
    with col2:
        final_error = pf_data['convergence'][-1] if pf_data['convergence'] else 0
        st.metric("Final Error", f"{final_error:.2e}")
    
    with col3:
        converged = final_error < 1e-6 if pf_data['convergence'] else False
        st.metric("Status", "✅ Converged" if converged else "❌ Diverged")
    
    # Convergence plot
    if pf_data['convergence']:
        fig_conv = go.Figure()
        
        fig_conv.add_trace(go.Scatter(
            x=list(range(1, len(pf_data['convergence']) + 1)),
            y=pf_data['convergence'],
            mode='lines+markers',
            name='Max Power Mismatch',
            line=dict(color='blue', width=2),
            marker=dict(size=6)
        ))
        
        fig_conv.update_layout(
            title="Power Flow Convergence",
            xaxis_title="Iteration",
            yaxis_title="Max Power Mismatch (pu)",
            yaxis_type="log"
        )
        
        st.plotly_chart(fig_conv, use_container_width=True)
    
    # Bus results
    st.markdown("### 🔌 Bus Voltage Results")
    
    bus_results = []
    for i, bus in enumerate(st.session_state.network['buses']):
        voltage = pf_data['voltages'][i]
        angle_deg = np.degrees(pf_data['angles'][i])
        
        # Calculate power injections
        gen_power = sum(
            market_data['generation_dispatch'].get(gen, 0) 
            for gen in bus.get('generators', [])
        )
        load_power = sum(
            market_data['demand_dispatch'].get(ret, 0) 
            for ret in bus.get('retailers', [])
        )
        net_injection = gen_power - load_power
        
        bus_results.append({
            'Bus': i + 1,
            'Name': bus['name'],
            'Type': bus['type'],
            'Voltage (pu)': f"{voltage:.4f}",
            'Angle (deg)': f"{angle_deg:.2f}",
            'Gen (MW)': f"{gen_power:.1f}",
            'Load (MW)': f"{load_power:.1f}",
            'Net (MW)': f"{net_injection:.1f}"
        })
    
    df_bus = pd.DataFrame(bus_results)
    st.dataframe(df_bus, use_container_width=True)
    
    # Line flow results
    st.markdown("### 🔗 Transmission Line Flows")
    
    line_results = []
    congested_lines = []
    
    for i, flow in enumerate(pf_data['line_flows']):
        line = st.session_state.network['lines'][i]
        
        # Check for congestion (>90% loading)
        if flow['loading_percent'] > 90:
            congested_lines.append(f"Line {flow['from_bus']+1}-{flow['to_bus']+1}")
        
        line_results.append({
            'From Bus': flow['from_bus'] + 1,
            'To Bus': flow['to_bus'] + 1,
            'P Flow (MW)': f"{flow['P_from_to']:.1f}",
            'Q Flow (MVAr)': f"{flow['Q_from_to']:.1f}",
            'S Magnitude (MVA)': f"{flow['S_magnitude']:.1f}",
            'Rating (MVA)': line['rating'],
            'Loading (%)': f"{flow['loading_percent']:.1f}",
            'Status': '🔴 Congested' if flow['loading_percent'] > 90 else 
                     '🟡 High Load' if flow['loading_percent'] > 70 else '🟢 Normal'
        })
    
    df_lines = pd.DataFrame(line_results)
    st.dataframe(df_lines, use_container_width=True)
    
    # Congestion alerts
    if congested_lines:
        st.error(f"⚠️ **Transmission Congestion Detected!**")
        st.error(f"Congested lines: {', '.join(congested_lines)}")
    else:
        st.success("✅ No transmission congestion detected")
    
    # Voltage profile
    st.markdown("### 📊 System Voltage Profile")
    
    fig_voltage = go.Figure()
    
    bus_numbers = list(range(1, len(pf_data['voltages']) + 1))
    voltages = pf_data['voltages']
    angles_deg = np.degrees(pf_data['angles'])
    
    # Voltage magnitudes
    fig_voltage.add_trace(go.Scatter(
        x=bus_numbers,
        y=voltages,
        mode='lines+markers',
        name='Voltage Magnitude (pu)',
        line=dict(color='blue', width=3),
        marker=dict(size=8),
        yaxis='y1'
    ))
    
    # Voltage angles (secondary y-axis)
    fig_voltage.add_trace(go.Scatter(
        x=bus_numbers,
        y=angles_deg,
        mode='lines+markers',
        name='Voltage Angle (deg)',
        line=dict(color='red', width=3),
        marker=dict(size=8),
        yaxis='y2'
    ))
    
    # Add voltage limits
    fig_voltage.add_hline(y=1.05, line_dash="dash", line_color="orange", 
                         annotation_text="Upper Limit (1.05 pu)")
    fig_voltage.add_hline(y=0.95, line_dash="dash", line_color="orange", 
                         annotation_text="Lower Limit (0.95 pu)")
    
    fig_voltage.update_layout(
        title="System Voltage Profile",
        xaxis_title="Bus Number",
        yaxis=dict(
            title="Voltage Magnitude (pu)",
            side="left",
            range=[0.9, 1.1]
        ),
        yaxis2=dict(
            title="Voltage Angle (degrees)",
            side="right",
            overlaying="y"
        ),
        showlegend=True
    )
    
    st.plotly_chart(fig_voltage, use_container_width=True)
    
    # Line loading chart
    st.markdown("### 📈 Transmission Line Loading")
    
    fig_loading = go.Figure()
    
    line_names = [f"Line {flow['from_bus']+1}-{flow['to_bus']+1}" 
                  for flow in pf_data['line_flows']]
    loadings = [flow['loading_percent'] for flow in pf_data['line_flows']]
    
    # Color code by loading level
    colors = ['red' if l > 90 else 'orange' if l > 70 else 'green' 
              for l in loadings]
    
    fig_loading.add_trace(go.Bar(
        x=line_names,
        y=loadings,
        marker_color=colors,
        text=[f"{l:.1f}%" for l in loadings],
        textposition='auto'
    ))
    
    # Add loading limits
    fig_loading.add_hline(y=100, line_dash="dash", line_color="red", 
                         annotation_text="Thermal Limit (100%)")
    fig_loading.add_hline(y=90, line_dash="dash", line_color="orange", 
                         annotation_text="Congestion Alert (90%)")
    
    fig_loading.update_layout(
        title="Transmission Line Loading",
        xaxis_title="Transmission Line",
        yaxis_title="Loading (%)",
        showlegend=False
    )
    
    st.plotly_chart(fig_loading, use_container_width=True)

def main():
    """Main application function"""
    initialize_session_state()
    
    # Header
    st.markdown('<h1 class="main-header">⚡ Double-Sided Electricity Market Dashboard</h1>', 
                unsafe_allow_html=True)
    
    st.markdown("""
    <div class="problem-box">
    <h3>🎯 Learning Objectives</h3>
    <p>This dashboard demonstrates:</p>
    <ul>
        <li><strong>Double-sided electricity markets</strong> with generator supply and retailer demand bids</li>
        <li><strong>Market clearing mechanism</strong> finding equilibrium price and quantity</li>
        <li><strong>Transmission network constraints</strong> using AC power flow analysis</li>
        <li><strong>Congestion management</strong> and system operational limits</li>
    </ul>
    </div>
    """, unsafe_allow_html=True)
    
    # Sidebar
    render_sidebar()
    
    # Main content tabs
    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "🏪 Market Setup", 
        "🔌 Network Topology",
        "📈 Market Results",
        "⚡ Power Flow Analysis",
        "📚 Theory & Concepts"
    ])
    
    with tab1:
        render_market_setup()
    
    with tab2:
        render_network_topology()
    
    with tab3:
        render_market_results()
    
    with tab4:
        render_power_flow_results()
    
    with tab5:
        st.markdown("## 📚 Theory and Concepts")
        
        st.markdown("""
        ### 🏪 Double-Sided Electricity Markets
        
        **Market Structure:**
        - **Generators** submit supply bids (quantity, price) in ascending price order
        - **Retailers/Load** submit demand bids (quantity, price) in descending price order  
        - **Market operator** finds clearing price where supply meets demand
        
        **Key Concepts:**
        - **Market Clearing Price**: Single price paid by all buyers and received by all sellers
        - **Economic Dispatch**: Generators dispatched in merit order (lowest cost first)
        - **Consumer Surplus**: Benefit to buyers paying less than their bid price
        - **Producer Surplus**: Benefit to sellers receiving more than their bid price
        
        ### ⚡ AC Power Flow Analysis
        
        **Power Flow Equations:**
        - **Active Power**: P = V²G - VV'(G cos θ + B sin θ)
        - **Reactive Power**: Q = -V²B - VV'(G sin θ - B cos θ)
        - **Newton-Raphson Method**: Iterative solution of nonlinear equations
        
        **System Constraints:**
        - **Voltage Limits**: Typically 0.95 ≤ V ≤ 1.05 per unit
        - **Thermal Limits**: Line flows ≤ thermal rating
        - **Power Balance**: Generation = Load + Losses at each bus
        
        ### 🚦 Congestion Management
        
        **Congestion occurs when:**
        - Transmission lines approach thermal limits (>90% loading)
        - Voltage constraints are violated
        - System stability margins are exceeded
        
        **Market Impact:**
        - **Congestion costs**: Additional payments to manage constraints
        - **Locational pricing**: Different prices at different locations
        - **Re-dispatch**: Changing generation to relieve congestion
        """)
        
        # Interactive quiz section
        st.markdown("### 🧠 Quick Quiz")
        
        quiz_col1, quiz_col2 = st.columns(2)
        
        with quiz_col1:
            st.markdown("**Question 1:** What happens to market price when demand increases?")
            q1_answer = st.radio(
                "Choose the best answer:",
                ["Price decreases", "Price increases", "Price stays the same", "Cannot determine"],
                key="q1"
            )
            
            if st.button("Show Answer 1"):
                if q1_answer == "Price increases":
                    st.success("✅ Correct! Higher demand shifts the demand curve right, increasing equilibrium price.")
                else:
                    st.error("❌ Incorrect. Higher demand typically increases market clearing price.")
        
        with quiz_col2:
            st.markdown("**Question 2:** What causes transmission congestion?")
            q2_answer = st.radio(
                "Choose the best answer:",
                ["Low demand", "High line impedance", "Line flow exceeding thermal limit", "Low generation"],
                key="q2"
            )
            
            if st.button("Show Answer 2"):
                if q2_answer == "Line flow exceeding thermal limit":
                    st.success("✅ Correct! Congestion occurs when power flow approaches or exceeds line thermal limits.")
                else:
                    st.error("❌ Incorrect. Congestion is primarily caused by thermal limit violations.")
    
    # Footer
    st.markdown("---")
    st.markdown("""
    <div style="text-align: center; color: #666;">
    <p><strong>Double-Sided Electricity Market & Power Flow Dashboard</strong></p>
    <p>Demonstrating Market Clearing • Power Flow • Congestion Analysis</p>
    </div>
    """, unsafe_allow_html=True)

if __name__ == "__main__":
    main()