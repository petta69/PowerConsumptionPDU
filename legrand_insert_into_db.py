from datetime import datetime, timezone
import random
import time
import mysql.connector
from lib.settings import ReadConfig
from snmp import Engine, SNMPv2c
import re

## Create user
# CREATE USER 'sony'@'localhost' IDENTIFIED BY 'Sony123456';
# GRANT ALL PRIVILEGES ON *.* TO 'sony'@'localhost';


## Create the Power table
# create table Power (id int AUTO_INCREMENT NOT NULL PRIMARY KEY, outlet_no int NOT NULL, event_time DATETIME NOT NULL, power VARCHAR(255) NOT NULL, energy VARCHAR(255) NOT NULL);


config = ReadConfig()

PDU_IP = config.pdu_ip
PDU_IP_2 = config.pdu_ip_2
PDU_PORT = config.pdu_port
UNIT_ID = 1

NO_OUTLETS = config.no_outlets
if NO_OUTLETS == 8:
    NO_OUTLETS = 4

def delete_old_data(num_hour=12):
    try:
        # 1. Establish the connection
        conn = mysql.connector.connect(
            host="localhost",
            user="sony",
            password="Sony123456",
            database="PowerConsumption"
        )
        cursor = conn.cursor()

        # 2. Execute a parameterized query (prevents SQL injection)
        query = "delete from Power where event_time < NOW() - INTERVAL %s HOUR"
        cursor.execute(query, (num_hour,))


    except mysql.connector.Error as err:
        print(f"Database error: {err}")
        return f"Error: {err}"

    finally:
        # 4. Clean up resources
        if 'cursor' in locals(): cursor.close()
        if 'conn' in locals(): conn.close()
        return f"Success: Deleted records older than {num_hour} hours"


def insert_data(outlet_no, event_time, power, energy):
    """
    Inserts a new record into the Power table.
    
    :param outlet_no: The outlet number (int)
    :param event_time: The event time (datetime)
    :param value: The value associated with the event (str)
    """
    # 1. Establish the database connection
    connection = mysql.connector.connect(
        host="localhost",
        user="sony",
        password="Sony123456",
        database="PowerConsumption"
    )
    try:
        # 2. Create a cursor object
        cursor = connection.cursor()

        # 3. Define the parameterized SQL query
        insert_query = """
        INSERT INTO Power (outlet_no, event_time, power, energy) 
        VALUES (%s, %s, %s, %s)
        """
        
        # 4. Define the data as a tuple matching the placeholders
        power_data = (outlet_no, event_time, power, energy)

        # 5. Execute the query
        cursor.execute(insert_query, power_data)

        # 6. Commit the transaction to save changes permanently
        connection.commit()

        # Optional: Get the total rows affected and the auto-incremented ID
        print(f"{cursor.rowcount} record successfully inserted.")
        print(f"Inserted Record ID: {cursor.lastrowid}")

    except mysql.connector.Error as error:
        print(f"Failed to insert record into MySQL table: {error}")

    finally:
        # 7. Always clean up and close your connections
        if connection.is_connected():
            cursor.close()
            connection.close()
            print("MySQL connection is closed.")


def snmp_get_data(pdu_ip):
    try:
        # Initialize the SNMP engine for version 1
        engine = Engine(SNMPv2c)

        # Create a Manager pointing to the target IP and community string
        pdu = engine.Manager(pdu_ip, community=b"public")

        # OID .5 = Power, .8 = Energy
        response_power = pdu.get(
            "1.3.6.1.4.1.28679.18.5.4.3.1.4.1.1.5", 
            "1.3.6.1.4.1.28679.18.5.4.3.1.4.1.1.8", 
            "1.3.6.1.4.1.28679.18.5.4.3.1.4.1.2.5", 
            "1.3.6.1.4.1.28679.18.5.4.3.1.4.1.2.8", 
            "1.3.6.1.4.1.28679.18.5.4.3.1.4.1.3.5", 
            "1.3.6.1.4.1.28679.18.5.4.3.1.4.1.3.8", 
            "1.3.6.1.4.1.28679.18.5.4.3.1.4.1.4.5",
            "1.3.6.1.4.1.28679.18.5.4.3.1.4.1.4.8"
            )

        power_list = [0,0,0,0,0,0,0,0]
        energy_list = [0,0,0,0,0,0,0,0]
        response_dict = {"power": power_list, "energy": energy_list}
        for varbind in response_power:
            # Extract the outlet number from the OID using regex
            match = re.search(r'(\d+)\.(\d+)$', str(varbind.name))
            if match:
                if match.group(2) == '5':
                    outlet_no = int(match.group(1)) - 1
                    response_dict["power"][outlet_no] = varbind.value.value
                elif match.group(2) == '8':
                    outlet_no = int(match.group(1)) - 1
                    response_dict["energy"][outlet_no] = varbind.value.value
        print(f"SNMP Response Dictionary: {response_dict}")
        return response_dict
    
    except Exception as e:
        print(f"Error during SNMP GET: {e}")
        return {"power": [0]*NO_OUTLETS, "energy": [0]*NO_OUTLETS}


def main():
    while True:
        delete_old_data(num_hour=12)
        iso_utc_now = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')
        event_time = iso_utc_now

        power_values = snmp_get_data(config.pdu_ip)
        power_values_2 = snmp_get_data(config.pdu_ip_2)

        # For test
        # power_values = {"power": [f"{random.uniform(50, 100):.2f}" for _ in range(NO_OUTLETS)],
        #                 "energy": [f"{random.uniform(500, 1500):.2f}" for _ in range(NO_OUTLETS)]}

        for outlet_index in range(0, NO_OUTLETS):
            insert_data(outlet_no=outlet_index, 
                        event_time=event_time, 
                        power=power_values["power"][outlet_index], 
                        energy=power_values["energy"][outlet_index])
            insert_data(outlet_no=outlet_index + 4, 
                        event_time=event_time, 
                        power=power_values_2["power"][outlet_index], 
                        energy=power_values_2["energy"][outlet_index])

#        time.sleep(1)


if __name__ == "__main__":
    main()
