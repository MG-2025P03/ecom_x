# visualization.py
import pandas as pd
import matplotlib.pyplot as plt

# Load simulation results
data = pd.read_csv('data/simulation_results.csv')

# Plotting energy levels
plt.figure(figsize=(10, 5))
plt.plot(data['AgentID'], data['Energy'], label='Energy Level')
plt.title('Agent Energy Levels Over Time')
plt.xlabel('Agent ID')
plt.ylabel('Energy Level')
plt.legend()
plt.show()
