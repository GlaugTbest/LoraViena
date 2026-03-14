import serial, time
s = serial.Serial('COM5', 115200, timeout=1)
data = ''
start = time.time()
while time.time() - start < 20:
    b = s.read(s.in_waiting or 1)
    if b:
        data += b.decode('utf-8', errors='replace')
    time.sleep(0.05)
s.close()
print(data)
