import sqlite3

def setup_database():
    conn = sqlite3.connect('kheti_tracker.db')
    cursor = conn.cursor()
    
    # Table for Crops
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS Khet_Fasal (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            khet_name TEXT,
            fasal_name TEXT,
            sowing_date DATE,
            status TEXT
        )
    ''')
    
    # Table for Expenses
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS Expense (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date DATE,
            khet_name TEXT,
            fasal_name TEXT,
            category TEXT,
            item TEXT,
            amount INTEGER,
            vendor_name TEXT,
            payment_type TEXT
        )
    ''')
    
    conn.commit()
    conn.close()
    print("✅ Database tables ekdum ready hain!")

if __name__ == '__main__':
    setup_database()