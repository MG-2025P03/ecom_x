# test_imports.py
try:
    import matplotlib.pyplot as plt
    print("Matplotlib imported successfully.")
except Exception as e:
    print(f"Error importing Matplotlib: {e}")

try:
    import skfuzzy as fuzz
    print("Scikit-Fuzzy imported successfully.")
except Exception as e:
    print(f"Error importing Scikit-Fuzzy: {e}")
    