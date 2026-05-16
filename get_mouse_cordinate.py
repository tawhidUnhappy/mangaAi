import pyautogui
import time

delay = 10
print(f"Move your mouse to the desired position. Recording in {delay} seconds...")
time.sleep(delay)

x, y = pyautogui.position()
print(f"Mouse is at: ({x}, {y})")  # works for dual monitors
