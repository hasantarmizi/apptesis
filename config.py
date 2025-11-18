import os

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'your-secret-key'
    SQLALCHEMY_DATABASE_URI = "mysql+pymysql://root:123456@localhost/db_rekomendasi"
    SQLALCHEMY_TRACK_MODIFICATIONS = False