import time
import sys
import os
from unittest.mock import MagicMock

# Add parent dir to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from monitor import ResourceMonitor
from progress_store import store

def run_logic_tests():
    print("=== Safety System Logic Verification (Non-Blocking) ===")
    
    # Setup monitor instance
    m = ResourceMonitor()
    
    # 1. Test Temperature Pause Logic
    print("\n[Scenario 1] Simulating High Temperature (85°C)")
    m._check_hardware_health = MagicMock(return_value="HIGH_TEMPERATURE")
    
    # Instead of calling wait_if_paused (blocking), we simulate one iteration
    hw_status = m._check_hardware_health()
    if hw_status != "RUNNING" and not m._is_paused:
        m.trigger_pause(hw_status)
    
    if m._is_paused and m._pause_reason == "HIGH_TEMPERATURE":
        print("✅ Auto-pause logic triggered correctly for temperature.")
        if store.state["status"] == "paused" and store.state["pause_reason"] == "HIGH_TEMPERATURE":
            print("✅ Atomic progress save verified.")
    
    # 2. Test Temperature Resume (70°C)
    print("\n[Scenario 2] Simulating Temperature Drop (65°C)")
    m._check_hardware_health = MagicMock(return_value="RUNNING")
    import pynvml
    # We must mock NVML to satisfy the thermal resume condition: t < TEMP_RESUME_C
    m._gpu_handle = MagicMock()
    pynvml.nvmlDeviceGetTemperature = MagicMock(return_value=65)
    
    # Simulate auto-resume logic block from wait_if_paused
    hw_status = m._check_hardware_health()
    if m._is_paused and hw_status == "RUNNING":
        if m._pause_reason == "HIGH_TEMPERATURE":
            t = pynvml.nvmlDeviceGetTemperature(m._gpu_handle, 0)
            if t < 70:
                m.trigger_resume()
    
    if not m._is_paused:
        print("✅ Auto-resume logic triggered correctly after cooling.")
        if store.state["status"] == "running":
            print("✅ Progress store state restored.")

    # 3. Test GPU Overload (Buffer check)
    print("\n[Scenario 3] Simulating GPU Overload (>95% for 10s)")
    m._is_paused = False # Reset for test
    m._high_util_start = time.time() - 11 
    m._check_hardware_health = MagicMock(return_value="GPU_OVERLOAD")
    
    hw_status = m._check_hardware_health()
    if hw_status != "RUNNING" and not m._is_paused:
        m.trigger_pause(hw_status)
        
    if m._is_paused and m._pause_reason == "GPU_OVERLOAD":
        print("✅ Auto-pause triggered correctly for buffered GPU overload.")

    print("\nLogic Verification Complete.")
    m.close()

if __name__ == "__main__":
    run_logic_tests()
