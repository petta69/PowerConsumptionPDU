import struct
from datetime import datetime
from pymodbus.client import ModbusTcpClient
from lib.settings import ReadConfig


config = ReadConfig()

PDU_IP = config.pdu_ip
PDU_PORT = config.pdu_port
UNIT_ID = 1

NO_OUTLETS = config.no_outlets

# Xerus PDU Register Map:
# Outlet base address = 0x8000 + (outlet_index * 0x0100)
# Outlet 1 (index 0) base = 0x8000
# Active Power (W) offset = 0x12 (2 registers / 32-bit float)
OUTLET_1_POWER_ADDR = 0x8012
OUTLET_2_POWER_ADDR = 0x8112
OUTLET_3_POWER_ADDR = 0x8212
OUTLET_4_POWER_ADDR = 0x8312
OUTLET_5_POWER_ADDR = 0x8412
OUTLET_6_POWER_ADDR = 0x8512
OUTLET_7_POWER_ADDR = 0x8612
OUTLET_8_POWER_ADDR = 0x8712
OUTLET_9_POWER_ADDR = 0x8812

client = ModbusTcpClient(PDU_IP, port=PDU_PORT)

def read_outlet_power(outlet_index):
    if outlet_index < 1 or outlet_index > NO_OUTLETS:
        raise ValueError(f"Outlet index must be between 1 and {NO_OUTLETS}")

    # Calculate the base address for the specified outlet
    base_address = 0x8000 + ((outlet_index - 1) * 0x0100)
    power_address = base_address + 0x12  # Active Power offset

    if client.connect():
        response = client.read_holding_registers(
            address=power_address,
            count=2,
            device_id=UNIT_ID
        )

        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        if not response.isError():
            raw_bytes = struct.pack(">HH", response.registers[0], response.registers[1])
            watts = struct.unpack(">f", raw_bytes)[0]
            print(f"[{timestamp}] Outlet {outlet_index} Power: {watts:.2f} W")
        else:
            print(f"[{timestamp}] Modbus error: {response}")

        client.close()
    else:
        print(f"[{timestamp}] Failed to connect to PDU at {PDU_IP}:{PDU_PORT}")

def main():
    for outlet_index in range(1, NO_OUTLETS + 1):
        read_outlet_power(outlet_index)



if __name__ == "__main__":
    main()