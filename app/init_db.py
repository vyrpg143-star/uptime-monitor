"""Create the tables. Runs once, before the web and checker containers start."""
from app.db import Base, make_engine

if __name__ == "__main__":
    Base.metadata.create_all(make_engine())
    print("Database tables are ready")
