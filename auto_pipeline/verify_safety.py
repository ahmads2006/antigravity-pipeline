import time
import sys
import os

# Add parent dir to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from monitor import monitor

def test_monitor_init():
    print("--- Safety System Initialization Test ---")
    
    # Check GPU Detection
    if monitor._gpu_handle:
        print("✅ GPU Handle detected.")
    else:
        print("❌ GPU Handle NOT detected. (Check drivers/NVML)")
    
    # Check Keyboard Listener (Passive check)
    print("✅ Keyboard listener should be running in background.")
    
    # Check Thresholds Logic (Mock/Read)
    status = monitor._check_hardware_health()
    print(f"Current System Health Status: {status}")
    
    print("\nPress 'P' to test manual pause detection (Wait 5s)...")
    start = time.time()
    while time.time() - start < 5:
        if monitor._is_paused:
            print(f"✅ Manual pause detected! Reason: {monitor._pause_reason}")
            print("Press 'R' to resume...")
            while monitor._is_paused and time.time() - start < 10:
                time.sleep(0.5)
            if not monitor._is_paused:
                print("✅ Manual resume detected!")
            break
        time.sleep(0.5)
    else:
        print("ℹ️ Manual pause test timed out or not triggered.")

    print("\nTest Finished.")
    monitor.close()

if __name__ == "__main__":
    test_monitor_init()
