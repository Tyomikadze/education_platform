# wsgi.py
import sys
import os

# Путь к проекту
path = '/home/tyomikadze/education_platform'
if path not in sys.path:
    sys.path.append(path)

from app import app as application  # Flask app