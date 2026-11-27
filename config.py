from urllib.parse import quote_plus

CURRENT_DATABASE = "postgresql"

DB_USERNAME = "postgres.eophzxexqegvwclwajlw"
DB_PASSWORD = "tba/DU37CDTvZp&"
DB_HOST = "aws-1-us-east-1.pooler.supabase.com"
DB_PORT = 6543
DB_NAME = "postgres"

if CURRENT_DATABASE == "sqlite":
    SQLALCHEMY_DATABASE_URI = f"sqlite:///{SQLITE_DATABASE_PATH}"
elif CURRENT_DATABASE == "mysql":
    SQLALCHEMY_DATABASE_URI = (
        f"mysql+mysqlconnector://{DB_USERNAME}:{quote_plus(DB_PASSWORD)}"
        f"@{DB_HOST}:{DB_PORT}/{DB_NAME}"
    )
elif CURRENT_DATABASE == "postgresql":
    SQLALCHEMY_DATABASE_URI = (
        f"postgresql://{DB_USERNAME}:{quote_plus(DB_PASSWORD)}"
        f"@{DB_HOST}:{DB_PORT}/{DB_NAME}?sslmode=require"
    )