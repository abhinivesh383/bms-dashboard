import streamlit as st
import pandas as pd
from datetime import time

st.set_page_config(layout="wide")

st.title("BMS Scheduler Compliance Dashboard")

uploaded_file = st.file_uploader("Upload Asset Log CSV", type=["csv"])

# ---------- 12 HOUR INPUT ----------
def time_input_12hr(label):
    col1, col2, col3 = st.columns(3)
    hour = col1.selectbox(f"{label} Hour", list(range(1, 13)))
    minute = col2.selectbox(f"{label} Minute", list(range(0, 60)))
    am_pm = col3.selectbox(f"{label} AM/PM", ["AM", "PM"])

    if am_pm == "PM" and hour != 12:
        hour += 12
    if am_pm == "AM" and hour == 12:
        hour = 0

    return time(hour, minute)

# ---------- SCHEDULE ----------
st.subheader("🟢 ON Schedule")
on_start = time_input_12hr("ON Start")
on_end = time_input_12hr("ON End")

st.subheader("🔴 OFF Schedule")
off_start = time_input_12hr("OFF Start")
off_end = time_input_12hr("OFF End")

power_kw = st.number_input("Asset Power (kW)", value=3.5)

# ---------- RUN BUTTON ----------
run = st.button("Run Analysis")

# ---------- VALIDATION ----------
if run:
    if uploaded_file is None:
        st.error("Please upload a CSV file first")
        st.stop()

    if on_start == on_end:
        st.error("ON schedule start and end time cannot be same")
        st.stop()

    if off_start == off_end:
        st.error("OFF schedule start and end time cannot be same")
        st.stop()

# ---------- PROCESS ----------
if run and uploaded_file:

    df = pd.read_csv(uploaded_file)

    # Handle formats
    if df.shape[1] == 3:
        df.columns = ["timestamp", "status", "mode"]
    elif df.shape[1] == 2:
        df.columns = ["timestamp", "status"]
        df["mode"] = ""
    else:
        st.error("Unsupported CSV format")
        st.stop()

    # Clean
    df = df[df["timestamp"] != "Date & Time"]
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
    df = df.dropna(subset=["timestamp"])

    df["status"] = df["status"].replace("", "Off").fillna("Off")

    df = df.sort_values("timestamp").reset_index(drop=True)

    # Create intervals
    df["next_time"] = df["timestamp"].shift(-1)
    df = df.dropna()

    df["duration_min"] = (df["next_time"] - df["timestamp"]).dt.total_seconds() / 60

    # ---------- LOGIC ----------
    def in_range(t, start, end):
        if start < end:
            return start <= t <= end
        else:
            return t >= start or t <= end

    results = []
    fluctuation_count = 0

    for i in range(len(df)):
        row = df.iloc[i]
        t = row["timestamp"].time()
        actual = row["status"]

        expected_on = in_range(t, on_start, on_end)
        expected_off = in_range(t, off_start, off_end)

        if expected_on:
            result = "Correct" if actual == "On" else "Not Running"
        elif expected_off:
            result = "Correct" if actual == "Off" else "Energy Waste"
        else:
            result = "Undefined"

        results.append(result)

        # Fluctuation detection
        if i > 0:
            prev = df.iloc[i - 1]
            if row["status"] != prev["status"]:
                diff = (row["timestamp"] - prev["timestamp"]).total_seconds() / 60
                if diff < 10:
                    fluctuation_count += 1

    df["result"] = results

    # ---------- METRICS ----------
    downtime = df[df["result"] == "Not Running"]["duration_min"].sum()
    waste = df[df["result"] == "Energy Waste"]["duration_min"].sum()

    waste_kwh = (waste / 60) * power_kw
    compliance = (len(df[df["result"] == "Correct"]) / len(df)) * 100

    # ---------- DASHBOARD ----------
    st.subheader("📊 Summary")

    col1, col2, col3 = st.columns(3)
    col1.metric("❌ Not Running (min)", round(downtime, 2))
    col2.metric("⚠️ Energy Waste (min)", round(waste, 2))
    col3.metric("🟢 Compliance %", round(compliance, 2))

    st.write(f"⚡ Energy Wasted: {round(waste_kwh,2)} kWh")

    if fluctuation_count > 5:
        st.warning(f"⚠️ Frequent ON/OFF fluctuations detected ({fluctuation_count} times)")

    # ---------- TIMELINE ----------
    timeline = df.copy()

    timeline["start"] = timeline["timestamp"]
    timeline["end"] = timeline["next_time"]

    timeline["expected"] = timeline["start"].apply(
        lambda x: "ON" if in_range(x.time(), on_start, on_end) else "OFF"
    )

    timeline["actual"] = timeline["status"]
    timeline["issue"] = timeline["result"]

    timeline_view = timeline[["start", "end", "expected", "actual", "issue"]]

    st.subheader("📊 Timeline Analysis")
    st.dataframe(timeline_view)

    # ---------- ISSUE BREAKDOWN ----------
    st.subheader("🚨 Issue Breakdown")

    st.write("❌ Should be ON but OFF")
    st.dataframe(timeline_view[timeline_view["issue"] == "Not Running"])

    st.write("⚠️ Should be OFF but RUNNING")
    st.dataframe(timeline_view[timeline_view["issue"] == "Energy Waste"])

    # ---------- COLOR TABLE ----------
    def color_rows(row):
        if row["result"] == "Not Running":
            return ["background-color: red"] * len(row)
        elif row["result"] == "Energy Waste":
            return ["background-color: orange"] * len(row)
        else:
            return ["background-color: lightgreen"] * len(row)

    st.subheader("📈 Detailed Data (Color Coded)")
    st.dataframe(df.style.apply(color_rows, axis=1))

else:
    st.info("👉 Upload CSV, configure schedule, then click 'Run Analysis'")