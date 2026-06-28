import time
import random
import simpy
import streamlit as st
import pandas as pd

# -----------------------------
# Streamlit page config
# -----------------------------
st.set_page_config(page_title="Smart Grid SDN + PSO-GA Dashboard", layout="wide")
st.title("Smart Grid Simulation – SDN + PSO-GA + Frequency Bands")

# -----------------------------
# Sidebar parameters
# -----------------------------
st.sidebar.header("Simulation Parameters")

sim_duration = st.sidebar.number_input("Simulation duration (s)", 10, 3600, 120, 10)
dispatch_interval = st.sidebar.number_input("Dispatch interval (s)", 1, 300, 10, 1)
event_interval = st.sidebar.number_input("Event interval (s)", 1, 300, 7, 1)
controller_interval = st.sidebar.number_input("Controller poll interval (s)", 1, 300, 5, 1)

st.sidebar.header("Frequency Bands (Hz)")
low_min = st.sidebar.number_input("Low band min", 45.0, 60.0, 49.2, 0.1)
low_max = st.sidebar.number_input("Low band max", 45.0, 60.0, 50.0, 0.1)
nominal_max = st.sidebar.number_input("Nominal band max", 45.0, 60.0, 50.2, 0.1)

st.sidebar.header("Initial Conditions")
init_gen = st.sidebar.number_input("Initial generation (MW)", 0.0, 200.0, 50.0, 1.0)
init_load = st.sidebar.number_input("Initial load (MW)", 0.0, 200.0, 45.0, 1.0)
init_der = st.sidebar.number_input("Initial DER output (MW)", 0.0, 200.0, 5.0, 1.0)
init_freq = st.sidebar.number_input("Initial frequency (Hz)", 45.0, 60.0, 50.0, 0.1)

# -----------------------------
# Frequency band classifier
# -----------------------------
def classify_frequency(f):
    if f < low_min:
        return "UNDER-FREQUENCY"
    elif low_min <= f < low_max:
        return "Low Frequency Band"
    elif low_max <= f <= nominal_max:
        return "Nominal Frequency"
    else:
        return "OVER-FREQUENCY"

# -----------------------------
# Grid model
# -----------------------------
class GridModel:
    def __init__(self, env, gen, load, der, freq):
        self.env = env
        self.generation = gen
        self.load = load
        self.der_output = der
        self.frequency = freq

    def apply_event(self):
        self.load += random.uniform(-5, 5)
        self.der_output += random.uniform(-2, 2)

        imbalance = (self.load - self.der_output) - self.generation
        self.frequency += imbalance * 0.01 + random.uniform(-0.05, 0.05)
        self.frequency = max(48.0, min(52.0, self.frequency))

    def get_state(self):
        net_demand = self.load - self.der_output
        return {
            "time": self.env.now,
            "generation": self.generation,
            "load": self.load,
            "der_output": self.der_output,
            "net_demand": net_demand,
            "frequency": self.frequency,
            "freq_band": classify_frequency(self.frequency),
        }

# -----------------------------
# PSO-GA engine
# -----------------------------
class PSOGAEngine:
    def __init__(self, env, grid):
        self.env = env
        self.grid = grid

    def run(self):
        state = self.grid.get_state()
        net_demand = state["net_demand"]
        new_gen = max(0, net_demand + 2.0)
        return new_gen

# -----------------------------
# SDN controller
# -----------------------------
class SDNController:
    def __init__(self, env, grid):
        self.env = env
        self.grid = grid

    def apply(self, gen):
        self.grid.generation = gen

# -----------------------------
# SimPy processes
# -----------------------------
def event_process(env, grid, data_log):
    while True:
        yield env.timeout(event_interval)
        grid.apply_event()
        data_log.append(grid.get_state())

def controller_process(env, controller, grid, data_log):
    while True:
        yield env.timeout(controller_interval)
        controller.apply(grid.generation)
        data_log.append(grid.get_state())

def optimisation_process(env, pso, controller, grid, data_log):
    while True:
        yield env.timeout(dispatch_interval)
        gen = pso.run()
        controller.apply(gen)
        state = grid.get_state()
        state["generation"] = gen
        data_log.append(state)

# -----------------------------
# Streamlit session state
# -----------------------------
if "running" not in st.session_state:
    st.session_state.running = False
if "data" not in st.session_state:
    st.session_state.data = []

# -----------------------------
# Control buttons
# -----------------------------
col1, col2 = st.columns(2)
start_btn = col1.button("Start Simulation")
stop_btn = col2.button("Stop Simulation")

# -----------------------------
# Live plot placeholders
# -----------------------------
plot_placeholder = st.empty()
table_placeholder = st.empty()

# -----------------------------
# Simulation runner
# -----------------------------
def run_simulation():
    st.session_state.data = []
    env = simpy.Environment()
    grid = GridModel(env, init_gen, init_load, init_der, init_freq)
    pso = PSOGAEngine(env, grid)
    controller = SDNController(env, grid)

    data_log = st.session_state.data

    env.process(event_process(env, grid, data_log))
    env.process(controller_process(env, controller, grid, data_log))
    env.process(optimisation_process(env, pso, controller, grid, data_log))

    # Run in small steps to allow live updates
    step = 1
    while env.now < sim_duration and st.session_state.running:
        env.run(until=min(env.now + step, sim_duration))

        if len(data_log) > 0:
            df = pd.DataFrame(data_log)
            with plot_placeholder.container():
                st.subheader("Live Time-Series")
                st.line_chart(
                    df.set_index("time")[["frequency", "net_demand", "generation"]]
                )

            with table_placeholder.container():
                st.subheader("Latest State")
                st.write(df.tail(5))

        time.sleep(0.2)

    st.session_state.running = False

# -----------------------------
# Start / stop logic
# -----------------------------
if start_btn and not st.session_state.running:
    st.session_state.running = True
    run_simulation()

if stop_btn:
    st.session_state.running = False

st.markdown("---")
st.markdown("Adjust parameters in the sidebar and click **Start Simulation** to see live updates of frequency, net demand, and PSO‑GA generation, with frequency bands applied to each state.")

