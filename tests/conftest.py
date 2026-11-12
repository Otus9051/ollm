import os
import sys

# Make the application modules importable when pytest is run from the repo root or tests/.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
